"""Create or delete a test project on a private instance, for end-to-end checks.

    uv run python scripts/e2e_project.py create MAIN [SUPPORT ...] --email E
        [--workflows a,b] [--wait] [--timeout S] [--api URL]
    uv run python scripts/e2e_project.py delete PROJECT_ID --email E [--api URL]

`create` makes the calls the app makes when a user uploads a document:
`POST /api/projects`, a TUS upload per file, then `POST /api/workflows/start-multiple`
with the workflows the upload step starts (`--workflows` changes them, `''` starts none).
Supporting files are uploaded before the start, as the evals do; the app adds them later.
It prints the project id as soon as the project exists, so a failure later on still
leaves you the id to delete. `--wait` returns once the runs have completed; a workflow
with an approval gate waits for that approval, so it times out.

The API is this checkout's `scripts/e2e_instance.sh` backend unless `--api` names
another one. Requests carry a token minted with `AUTH_SECRET` from `.env` for `--email`,
the address you're signed in with (`/api/auth/session` on the page returns it): the
project belongs to that user, and only that user can open or delete it.
"""

import argparse
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

from evals_inspectai.common import api_client

ROOT = Path(__file__).resolve().parent.parent
BACKEND_PORT_FILE = ROOT / ".e2e" / "backend.port"
# `down` deletes the PID file but keeps the port, which another server may take later.
BACKEND_PID_FILE = ROOT / ".e2e" / "backend.pid"

# What the app's upload step starts (frontend/components/analysis-wizard/use-step-upload.ts).
INITIAL_WORKFLOWS = "document_processing,reference_extraction,document_summarization"


def running(pid_file: Path) -> bool:
    try:
        os.kill(int(pid_file.read_text().strip()), 0)
    except (OSError, ValueError):
        return False
    return True


def default_api() -> str | None:
    """This checkout's e2e_instance.sh backend, while it's running."""
    if not BACKEND_PORT_FILE.is_file() or not running(BACKEND_PID_FILE):
        return None
    return f"http://localhost:{BACKEND_PORT_FILE.read_text().strip()}"


def workflow_list(value: str) -> list[str]:
    return [name.strip() for name in value.split(",") if name.strip()]


async def create(
    main: Path,
    supports: list[Path],
    workflows: list[str],
    wait: bool,
    timeout_s: float = api_client.DEFAULT_TIMEOUT_S,
) -> str:
    project_id = await api_client.create_project(title=main.name)
    print(f"project {project_id}\npage /projects/{project_id}", flush=True)
    files = [(main, api_client.MAIN_ROLE)]
    files += [(support, api_client.SUPPORT_ROLE) for support in supports]
    for path, role in files:
        await api_client.tus_upload_file(project_id, path.name, path.read_bytes(), role)
    if workflows:
        await api_client.start_workflow_types(project_id, workflows)
    if wait:
        await asyncio.gather(
            *(
                api_client.poll_until_complete(project_id, w, timeout_s=timeout_s)
                for w in workflows
            )
        )
    return project_id


async def delete(project_id: str) -> None:
    # The eval client's own client: its long timeout outlasts runs busy in-process.
    async with api_client._build_client() as client:
        resp = await client.delete(f"/api/project/{project_id}")
        resp.raise_for_status()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--api", default=default_api(), help="backend URL")
    common.add_argument(
        "--email", required=True, help="your sign-in email; this user owns the project"
    )
    parser = argparse.ArgumentParser(
        description="Create or delete a test project for an end-to-end check."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser(
        "create", parents=[common], help="create a project from files"
    )
    make.add_argument("main", type=Path, help="the main document")
    make.add_argument("supports", type=Path, nargs="*", help="supporting documents")
    make.add_argument(
        "--workflows", type=workflow_list, default=workflow_list(INITIAL_WORKFLOWS)
    )
    make.add_argument(
        "--wait", action="store_true", help="wait for the workflows to complete"
    )
    make.add_argument(
        "--timeout", type=float, default=api_client.DEFAULT_TIMEOUT_S, help="seconds"
    )
    remove = commands.add_parser("delete", parents=[common], help="delete a project")
    remove.add_argument("project_id")
    return parser.parse_args(argv)


def configure(api: str, email: str) -> None:
    """Point the eval client at `api`, acting as `email`."""
    load_dotenv(ROOT / ".env")
    os.environ["EVAL_API_BASE_URL"] = api
    os.environ["EVAL_USER_EMAIL"] = email
    # A pre-minted token would win over the email and act as someone else.
    os.environ.pop("EVAL_API_AUTH_TOKEN", None)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if not args.api:
        raise SystemExit(
            "No backend: run scripts/e2e_instance.sh up, or pass --api URL."
        )
    configure(args.api, args.email)
    if args.command == "delete":
        asyncio.run(delete(args.project_id))
        print(f"deleted {args.project_id}")
        return
    asyncio.run(
        create(args.main, args.supports, args.workflows, args.wait, args.timeout)
    )


if __name__ == "__main__":
    main()
