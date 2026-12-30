# Project Instructions

A Python backend (FastAPI + LangChain, under `lib/`) and a Next.js frontend (under `frontend/`). Rules marked **Always** or **Never** are strict. The rest are defaults to follow unless there's a reason not to.

Deeper docs, read when the task needs them: `DEVELOPMENT.md` (setup, Docker, environment variables, database), `frontend/README.md` (frontend setup and Node version), `evals_inspectai/README.md` (the eval suites and how to choose the model they run), `docs/workflow-runs.md` (a workflow run from start to end, and which file owns each step) and `docs/skill-workflows.md` (workflows declared by a skill file).

## Where things live

| What | Where |
|---|---|
| API endpoints | `lib/api/routers/` (not `routes/`; there is no top-level `api/`) |
| API logic behind them | `lib/api/services/` |
| MCP server and tools | `lib/api/mcp/` |
| App startup, lifespan | `lib/api/main.py` |
| Workflows | `lib/workflows/<name>/` (`manifest.py`, graph, nodes), registered in `lib/workflows/registry.py` |
| Skill-declared workflows | `skills/*/SKILL.md` frontmatter, see `docs/skill-workflows.md` |
| Workflow run lifecycle | `lib/services/workflow_runs/` (service, reaper, gates, start), see `docs/workflow-runs.md` |
| Domain services | `lib/services/` (`projects/`, `files/`, `users.py`, `references/`, ...) |
| Stored files (uploads, extracted images) | `lib/services/storage/`: `get_storage()` in `current.py` |
| LLM agents and tools | `lib/agents/` |
| Database models | `lib/models/`; migrations in `alembic/versions/` |
| Settings | `lib/config/` (`env.py` reads the environment) |
| Tests | `tests/unit/`, `tests/integration/`; shared fixtures in `tests/conftest.py`; test documents (PDFs, DOCX) in `tests/evals/data/` |
| Eval suites | `evals_inspectai/e2e/<workflow>/` |
| Frontend pages | `frontend/app/(authenticated)/`: the UI is `/projects/{id}` (folder `projects/[projectId]/`), while many API routes are `/api/project/{id}` |
| Frontend components | `frontend/components/<feature>/`; `components/shared/` holds app components several features use (`Markdown`, `DocumentImage`, `EmptyState`), `components/ui/` the shadcn primitives and small generic widgets |
| Frontend request path | `frontend/lib/api.ts` (base URL, auth header), `lib/api-client.ts` (configures the generated client), `lib/api-error.ts` (`ApiError`), `components/api-config.tsx` (keeps the token current) |


## Quick Reference

```bash
# Backend (always uv)
uv run dev.py                              # Start the backend (port 8000, auto-reload)
uv run pytest tests/unit                   # Unit tests
uv run pytest tests/integration            # Integration tests (on the *_test database)
uv run pytest tests/path/to/test.py -k "name"
uv run ruff format .                       # Format (CI checks the whole repo)
uv run ruff check .                        # Lint (CI blocks on errors; --fix applies safe fixes)
uv run mypy .                              # Type check (CI blocks on errors)

# Frontend (always pnpm, from frontend/)
cd frontend && pnpm install
cd frontend && pnpm dev
cd frontend && pnpm test                   # Vitest
cd frontend && pnpm run lint
cd frontend && pnpm run openapi-generate   # Regenerate API types

# A private backend + frontend on free ports (see "Running a Private Instance")
scripts/e2e_instance.sh up | restart [backend|frontend] | status | down
```

## Before Handing Back Work

Run the same checks CI runs for the side you touched. A red check here means a red PR.

- **Python changes:** `uv run ruff format .`, `uv run ruff check .`, `uv run mypy .` and `uv run pytest tests/unit`. The tree is Ruff-clean, so run both Ruff commands on the whole repo. Also run the integration tests you touched (`uv run pytest tests/integration/...`); CI runs the whole integration suite.
- **Frontend changes:** `pnpm run lint`, `pnpm test` and `pnpm run build`, from `frontend/`.
- **Backend API changes:** regenerate the frontend types (see below), then run the frontend checks.

If a check fails and you can't fix it, tell the user which one and why. Never hand the work back as finished.

## Running a Private Instance

Other workers' servers and the user's own (:8000, :3000) share this machine. For end-to-end checks, always start your own instance with `scripts/e2e_instance.sh up`. Never reuse a fixed port pair, and never kill a process by port or name pattern.

- `up` picks free ports, starts the backend (no auto-reload; `E2E_RELOAD=1` turns it on) and the frontend pointed at it through `NEXT_PUBLIC_API_URL`. It waits until both answer, then prints the URLs. The first run in a fresh worktree installs `node_modules` and builds `.venv`, and a cold page compile takes about 10 s. Let it finish. `down` stops only what `up` started, `status` shows what's running. PIDs, ports and logs are in `.e2e/`, one instance per checkout.
- **After changing backend code, run `scripts/e2e_instance.sh restart backend`, never `down` then `up`.** `restart` stops and starts the servers on the same ports, so the URLs the user follows stay valid (`restart` alone does both servers, `restart frontend` only the frontend, which needs it only for `.env` or config changes: Next hot-reloads code). It keeps the auto-reload mode `up` chose. If another process took a port meanwhile, it stops with an error instead of moving: run `down` and `up` then. `up` also reuses the checkout's last ports when they're free.
- Open pages at `localhost`, never `127.0.0.1`. The Next dev server blocks its dev resources (`/_next/hmr`) from other hostnames, and the login cookie belongs to `localhost`. Cookies ignore the port, so the user's :3000 login carries over.
- The health route is `/api/health` (`/health` returns 404). Backend logs are plain text with timestamps: the script sets `LOG_RICH_HANDLER=false` unless you set it.
- Shell variables override `.env` and `frontend/.env`. Flags such as `NEXT_PUBLIC_REQUIRE_OPENAI_API_KEY_CONFIG` stay on unless you set them: `NEXT_PUBLIC_REQUIRE_OPENAI_API_KEY_CONFIG=false scripts/e2e_instance.sh up`.
- For a project to check against, `uv run python scripts/e2e_project.py create <file> --email <your sign-in email>` creates one through the app's endpoints and prints its id; `delete <id> --email ...` removes it. Small files to upload: `tests/evals/data/case_1/main_document.md`, `tests/evals/data/cryptocurrency-and-blockchain-minimal/main_document.docx`.
- The instance uses the user's dev database from `.env`, so delete the projects you create. When that database lags your branch's migrations, routes that touch the new columns fail (the log shows `UndefinedColumn`). Ask the user before applying the migrations (see "Always ask before running Alembic").
- To call the API directly, use a Bearer token: `accessToken` from the page's `/api/auth/session`, or `_get_auth_token()` in `evals_inspectai/common/api_client.py`. `api_client.py` follows the frontend's calls, and is the reference for a new one. UI pages live at `/projects/{id}`, while many API routes use `/api/project/{id}`. `GET /api/workflows/{id}` returns `{run, state, cost, state_status}`, not the run itself.

---

## Python Backend Rules

### Always use `uv`, never raw `python`, `pip` or `pytest`

Dependencies are pinned in `uv.lock`. Calling `python` or `pip` directly can pick up a different interpreter or install outside the lockfile.

```bash
# ✅ Correct
uv run python script.py
uv run pytest tests/ -k "test_name"
uv add package-name

# ❌ Incorrect
python script.py
.venv/bin/python script.py
python -m pytest
pip install package-name
```

### Never create an `__init__.py` unless it has a job

The codebase uses implicit namespace packages, and pytest runs with `--import-mode=importlib` to match. Add an `__init__.py` only when it does real work, such as re-exporting members (`lib/models/__init__.py` does this for the database models). Never add an empty or marker one.

```bash
# ✅ Correct
lib/workflows/new_workflow/
├── state.py
├── graph.py
└── nodes/
    └── process.py

# ❌ Incorrect
lib/workflows/new_workflow/
├── __init__.py          # Don't create this
└── nodes/
    ├── __init__.py      # Or this
    └── process.py
```

### Never import inside a function

Always put imports at the top of the file. A lazy import hides a module's dependencies, and a broken import then fails only when that code path runs instead of at startup. The one exception is breaking a circular import, and it must carry a comment saying so.

```python
# ✅ Correct
from lib.services.users import get_user_decrypted_api_key

def api_key_for(user: User) -> str | None:
    return get_user_decrypted_api_key(user)

# ✅ Acceptable - a circular import, explained
# (lib/workflows/document_summarization/nodes/summarize_documents.py)
async def save_title(project_id: str, summary: FileSummary) -> None:
    from lib.services.projects.service import update_project_title  # noqa: PLC0415  circular: projects -> registry -> this node
    await update_project_title(project_id=project_id, title=summary.title)
```

Ruff enforces this (`PLC0415`). An import that must stay inside a function always carries `# noqa: PLC0415` followed by its reason, so the exception is visible where it happens.

Never use `import *` either (Ruff flags it: `F403`, `F405`).

### Always use Pydantic `BaseModel`, never `@dataclass`

One modeling tool across the codebase, and every model gets validation and serialization the same way.

```python
# ✅ Correct
from pydantic import BaseModel, Field

class DocumentMetadata(BaseModel):
    title: str = Field(description="Document title")
    page_count: int
```

### Always use SQLAlchemy 2.0 `select()` with `col()`

Never use the legacy `db.query()` style. Wrap SQLModel columns in `col()` inside `.where()`, `.join()` and similar calls: without it mypy reads `File.project_id == x` as a plain `bool` and reports an error.

```python
# ✅ Correct
from sqlalchemy import select
from sqlmodel import col

stmt = select(File).where(col(File.project_id) == project_id)
stmt = select(File).where(col(File.id).in_(file_ids))

# ❌ Incorrect
db.query(File).filter(File.project_id == project_id).all()   # legacy 1.x
select(File).where(File.project_id == project_id)            # mypy error: bool
```

### Always ask before running Alembic

Alembic changes the user's dev database, which every worker and private instance shares. Never apply a migration without the user's approval. When you change a model in `lib/models/`:

1. Generate the migration and read it. Generating only writes a file. Autogenerate diffs the models against the dev database, so when that database lags or leads your branch it picks up changes that aren't yours: remove them.
2. Check that `down_revision` is the base branch's current head, and that `uv run alembic heads` shows one head after you merge the base in. Deploys run `alembic upgrade head`, which fails on two heads, and CI doesn't catch it.
3. Ask the user whether you may apply it. List the operations it runs and call out any `drop_table` or `drop_column`. Until the branch merges, other checkouts' Alembic commands fail on the revision only your branch knows. Say so.
4. Once they approve, apply it and include it in your change. If the change is dropped, ask before downgrading the database from your checkout: no other checkout has the file to undo it.

```bash
uv run alembic revision --autogenerate -m "description"
uv run alembic upgrade head
```

Ask the same way before any other command that changes the schema (`downgrade`, `stamp`, or `upgrade` to apply migrations a merge brought in).

A pull request that changes a model normally includes its migration in `alembic/versions/`. That's expected: a reviewer should check that the migration matches the model change and follows the base branch's head, not that it exists.

The test database needs no approval: the integration tests migrate it themselves, and `uv run python -m tests.integration_db --reset` rebuilds it. Both only ever touch a database whose name ends in `_test`.

### Never open a stored file yourself

`File.file_path` names a file in the storage. It is not a path to open. Save, read and delete stored files through `get_storage()`: `read()` for the bytes, `local_copy()` for a tool that needs a file on disk (never write to it, or beside it), `stored_file_response()` for a download. Rows spell one file's path in several ways, so compare `get_storage().key(path)`, never the paths themselves. `tests/unit/test_storage_guardrail.py` enforces it, and tests run on an in-memory storage (the `storage` fixture), so a stored path opened directly isn't there.

```python
# ✅ Correct
async with get_storage().local_copy(file.file_path) as path:
    markdown = await convert_to_markdown(path)

# ❌ Incorrect
markdown = await convert_to_markdown(file.file_path)
```

### Type hints

Always annotate function signatures. Always use built-in generics and `|` unions (we're on Python 3.13); Ruff's `UP` rules flag `typing.List`, `Optional` and `Union`.

```python
# ✅ Correct
def process_documents(files: list[File], config: ProcessingConfig | None = None) -> DocumentResult: ...

# ❌ Incorrect
from typing import List, Optional
def process_documents(files: List[File], config: Optional[ProcessingConfig] = None) -> DocumentResult: ...
```

Use `TypedDict` for workflow state.

### Always keep mypy at zero errors

The baseline is zero, so any error mypy reports came from the current work. The `backend.yml` CI workflow runs `uv run mypy .` and blocks the merge on failure.

- After editing a `.py` file (backend, tests or evals), run `uv run mypy <touched paths>`.
- Before finishing, run `uv run mypy .` once. Changes often break untouched files: union narrowing, SQLAlchemy `Select[...]` reassignments and structured-output agent return types are common sources.
- Never use a bare `# type: ignore`. When nothing else works (narrowing with `isinstance`, `cast()`, a better annotation), use `# type: ignore[specific-code]` with a short comment if the reason isn't obvious.
- If mypy misbehaves, `rm -rf .mypy_cache` and retry before assuming a real error.

---

## Frontend Rules

### Check Next.js APIs against the installed docs

We're on Next.js 16, which renamed and removed APIs your training data may still describe (`middleware.ts` is now `proxy.ts`, for one). Before using a Next.js API, config option or file convention you aren't sure of, read its guide in `frontend/node_modules/next/dist/docs/`, which matches the installed version. Heed its deprecation notices.

### Always use `pnpm`, from `frontend/`

Dependencies are pinned in `pnpm-lock.yaml`. `npm` and `yarn` ignore it.

### Never edit `frontend/lib/generated-api/`

The files are generated by Hey API (`@hey-api/openapi-ts`) from the backend's OpenAPI schema and are overwritten on every regeneration. Always run `pnpm run openapi-generate` from `frontend/` after any backend API change (endpoints, request or response types, schemas). It reads the schema from the backend on port 8000, so the backend must be running.

When port 8000 belongs to another checkout's server, generate from a file instead. Importing the app builds the schema without a database or a port:

```bash
uv run python -c "import json; from lib.api.main import app; json.dump(app.openapi(), open('/tmp/openapi.json','w'))"
cd frontend
pnpm exec openapi-ts -i /tmp/openapi.json
git checkout lib/generated-api/client.gen.ts
```

A file input also rewrites the `baseUrl: 'http://localhost:8000' | (string & {});` line in `types.gen.ts`: restore that one line by hand, so `git diff` shows only your real changes.

Never give a new response model the same name as an existing schema. Hey API then renames both to fully qualified names and breaks existing imports, so prefix the new one instead.

### Always convert generated `Date` fields with `new Date()`

Fields the generated types declare as `Date` arrive as ISO strings at runtime: the SDK never applies the generated response transformers. Calling `.toISOString()` or `.getUTCMonth()` on one throws at render time, and TypeScript can't catch it. Always wrap the value in `new Date(...)` before using it as a date (see `components/admin/dashboard/format.ts`).

### Never use `useEffect` for derived state or data fetching

Effects that sync state cause extra renders and stale-value bugs. Use `useEffect` only to sync with something outside React (DOM APIs, subscriptions, timers). Instead:

- **Derived state:** compute it during render (`useMemo` if it's expensive).
- **Side effects of user actions:** do them in the event handler.
- **Data fetching:** use React Query.
- **Resetting state:** change the component's `key`.

```tsx
// ❌ Incorrect
const [fullName, setFullName] = useState("");
useEffect(() => setFullName(`${firstName} ${lastName}`), [firstName, lastName]);
useEffect(() => { fetchData().then(setData); }, [id]);

// ✅ Correct
const fullName = `${firstName} ${lastName}`;
const { data } = useQuery({ queryKey: ["data", id], queryFn: fetchData });
```

### Components and types

- Always build UI from the shadcn/ui components in `frontend/components/ui/` and Tailwind utility classes. Write custom CSS only when Tailwind can't express it.
- Never use `any`. Type component props explicitly.

---

## Code Size

- Keep files around 100–200 lines, 300 at most. Database models, configuration and workflow definitions that need to stay together can run longer.
- Split a file when it mixes responsibilities, not just because it's long.
- Keep functions to about 20 lines. Split longer ones unless splitting would make the code harder to follow.

---

## Skill Files

Skill files under `skills/` must be **environment-agnostic**. Users install them standalone in Claude apps and other agent runtimes, not just in this repo's workflow agents.

- Never reference runtime-specific tool names (e.g. a workflow agent's `view_image`), internal URL schemes or file layouts specific to one runtime.
- Phrase capabilities conditionally: "when you have a way to view images…", "if you can search the document…".
- Runtime-specific wiring (which tool to call, what a `draftdetective://` src means) belongs in the agent's system prompt, next to where the tool is bound.

---

## Testing

### Backend Tests (pytest)

```bash
uv run pytest tests/unit                          # Unit tests
uv run pytest tests/integration                   # Integration tests
uv run pytest tests/path/to/test.py -k "name"     # One file or pattern
```

- `tests/unit/` has no external dependencies.
- `tests/integration/` writes to and deletes from a real Postgres (start it with `docker compose up -d db`). The suite always runs against a separate database: the `.env` database's name with `_test` appended (`ai_reviewer_test` locally), or `TEST_DATABASE_URL` when set. The first integration test creates and migrates it, and rebuilds it when it holds a migration from another branch. The tests refuse any database whose name doesn't end in `_test`, so they never touch the dev data. CI runs the whole suite after the unit tests, in the same job, against a Postgres service.
- Integration tests share that database and run in parallel, so never assume an empty table: create rows with fresh `uuid4` ids and delete them in the fixture's teardown.
- Shared fixtures and helpers (`data_path`, `storage`) are in `tests/conftest.py`. Reuse them before writing new ones.
- Never call a real LLM in a test. Use LangChain's `GenericFakeChatModel` (see `tests/unit/services/chat/test_thread_state.py`) or patch the call.
- Mark async tests with `@pytest.mark.asyncio`.

### Frontend Tests (Vitest)

Vitest runs in jsdom, on the Node version in `frontend/.nvmrc` (26.13.0). CI runs it on every PR.

```bash
cd frontend && pnpm test                              # All tests
cd frontend && pnpm test lib/workflow-state.test.ts   # One file
cd frontend && pnpm test -t "name of the test"        # Tests matching a name
```

- Tests live next to the module they cover, as `*.test.ts`, or `*.test.tsx` when the test renders. `lib/test-render.tsx` has the helpers for mounting a component (`renderInto`, `testQueryClient`, `withQueryClient`).
- Import `describe`/`it`/`expect`/`vi` from `vitest` explicitly; globals are off.
- The `@/` path alias resolves as it does in the app.

#### Test behaviour, not presentation

Frontend tests protect **logic and business rules**: derivation and transformation, state transitions, validation, filtering and sorting, API response mapping, and the decisions a hook, store or component makes.

- **Never test a component that has no logic.** A component that only turns props into markup needs no test. Never write one just to raise coverage.
- **Prefer a plain function or hook when the logic already lives in one,** or when moving it out is small and makes the code clearer. Test that instead of rendering.
- **Render when that's the honest way to reach the behaviour:** a flow driven by user events, effects, queries or a hook. Never restructure a component only to avoid rendering it.
- **Assert on outcomes, never on looks.** A rendered test checks what the logic produced: the arguments a callback received, the requests made, the state reached, whether an action is allowed. Visible text or an attribute may serve as the handle for that outcome, but never assert on styling, layout, icons or wording for its own sake, and never use snapshots.

```tsx
// ✅ Rendered, asserting on behaviour: what the dialog asks to download
await click('Link comments to Draft Detective');
await click('Download');
expect(onDownload).toHaveBeenCalledWith('comments-with-links', { includeEdits: true });

// ❌ Rendered, asserting on presentation
expect(container.querySelector('button')?.className).toContain('bg-muted');
expect(container.textContent).toContain('A long sentence about what the assessment does.');
```

### Evaluations (Inspect AI)

[Inspect AI](https://inspect.ai-safety-institute.org.uk/) evals live under `evals_inspectai/e2e/`, one directory per workflow with a `dataset.yaml` and a task module. They run each workflow end to end against the API, the same way a user triggers it, so **the backend must be running** (`uv run dev.py`).

```bash
uv run inspect eval evals_inspectai/e2e/figures_tables_check/figures_tables_check_e2e.py                 # Full suite
uv run inspect eval evals_inspectai/e2e/figures_tables_check/figures_tables_check_e2e.py --sample-id=1   # One sample (1-indexed)
uv run inspect view                                                                                      # Results dashboard
```

Add `--epochs=3` to repeat a sample (to check determinism) or `--limit=5-10` to run a range. `evals_inspectai/README.md` lists the suites and how to choose the workflow model.

- **Always drive the API through the endpoints the frontend uses.** Never add an eval-only endpoint or shortcut: an eval on its own path stays green while the user's path is broken. Before adding or changing a helper in `evals_inspectai/common/api_client.py`, check what the frontend does for the same action and copy that sequence.
- **Always keep fixtures as inspectable text.** Dataset inputs are markdown, with figures as PNG references (`![](files/figures/<name>.png)`) that `inline_local_images` in `evals_inspectai/common/loaders.py` inlines at upload. Never commit DOCX fixtures: nobody can review a binary in a diff. Draw new figures with `evals_inspectai/files/figures/charts.py`. Use a DOCX only when a sample needs Word-only behaviour, such as declared crops.

---

## Git Conventions

### Never commit or open a PR unless asked

Finish the work, confirm it passes the checks above, then wait. The user reviews changes before they go into git.

### Commit messages

Always use [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<scope>): <description>`. Common types: `feat`, `fix`, `chore`, `refactor`, `test`, `docs`, `style`, `perf`, `ci`, `build`.

```bash
# ✅ Correct
feat(revisions): add revision system for main document replacement
fix(upload): validate single main file per revision
test(revisions): add unit tests for create_new_revision

# ❌ Incorrect
update files
fix bug
WIP
```

### Pull requests

Always target `dev` unless the user names another base branch. Always fill in `.github/pull_request_template.md` for the description.

Every pull request carries exactly one release label, and a required check enforces it. New pull requests default to `release:patch`. Use `release:minor` for a new feature, `release:major` for a breaking change and `norelease` for work that changes nothing a user or deployer sees (CI, tests, docs). Never edit the version in `pyproject.toml`, `uv.lock`, `frontend/package.json`, `.claude-plugin/plugin.json` or `.codex-plugin/plugin.json`: the release workflow sets them all. `CONTRIBUTING.md` explains the release flow.
