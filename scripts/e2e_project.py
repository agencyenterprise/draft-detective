"""Create or delete a test project on a private instance, for end-to-end checks.

    uv run python scripts/e2e_project.py create MAIN [SUPPORT ...] [--email E] [--wait]
    uv run python scripts/e2e_project.py delete PROJECT_ID [--email E]

`create` takes the path the app takes when a user uploads a document:
`POST /api/projects`, a TUS upload per file, then `POST /api/workflows/start-multiple`
with the workflows the upload step starts (pass `--workflows` to change them, or `''`
for none). It prints the project id and its page path. `--wait` returns once those runs
have completed. `delete` removes the project and everything in it.

The API is this checkout's `scripts/e2e_instance.sh` backend unless `--api` names
another one. Requests carry a token minted with `AUTH_SECRET` from `.env` for `--email`:
pass the address you're signed in with, or the project belongs to another user and the
browser can't open it.
"""

import argparse
import asyncio
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

from evals_inspectai.common import api_client

ROOT = Path(__file__).resolve().parent.parent
BACKEND_PORT_FILE = ROOT / ".e2e" / "backend.port"

# What the app's upload step starts (frontend/components/analysis-wizard/use-step-upload.ts).
INITIAL_WORKFLOWS = "document_processing,reference_extraction,document_summarization"


def default_api() -> str | None:
    """This checkout's e2e_instance.sh backend, if it was started."""
    if not BACKEND_PORT_FILE.is_file():
        return None
    return f"http://localhost:{BACKEND_PORT_FILE.read_text().strip()}"


def workflow_list(value: str) -> list[str]:
    return [name.strip() for name in value.split(",") if name.strip()]


async def create(
    main: Path, supports: list[Path], workflows: list[str], wait: bool
) -> str:
    project_id = await api_client.create_project(title=main.name)
    await api_client.tus_upload_file(
        project_id, main.name, main.read_bytes(), api_client.MAIN_ROLE
    )
    for support in supports:
        await api_client.tus_upload_file(
            project_id, support.name, support.read_bytes(), api_client.SUPPORT_ROLE
        )
    if workflows:
        await api_client.start_workflow_types(project_id, workflows)
    if wait:
        for workflow in workflows:
            await api_client.poll_until_complete(project_id, workflow)
    return project_id


async def delete(project_id: str) -> None:
    async with httpx.AsyncClient(
        base_url=api_client._get_base_url(),
        headers={"Authorization": f"Bearer {api_client._get_auth_token()}"},
    ) as client:
        resp = await client.delete(f"/api/project/{project_id}")
        resp.raise_for_status()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--api", default=default_api(), help="backend URL")
    common.add_argument("--email", help="the signed-in user, who will own the project")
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
    remove = commands.add_parser("delete", parents=[common], help="delete a project")
    remove.add_argument("project_id")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    load_dotenv(ROOT / ".env")
    args = parse_args(argv)
    if not args.api:
        raise SystemExit(
            "No backend: run scripts/e2e_instance.sh up, or pass --api URL."
        )
    os.environ["EVAL_API_BASE_URL"] = args.api
    if args.email:
        os.environ["EVAL_USER_EMAIL"] = args.email
    if args.command == "delete":
        asyncio.run(delete(args.project_id))
        print(f"deleted {args.project_id}")
        return
    project_id = asyncio.run(
        create(args.main, args.supports, args.workflows, args.wait)
    )
    print(f"project {project_id}\npage /projects/{project_id}")


if __name__ == "__main__":
    main()
