# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).


## [v2.18.0] - 2026-12-28

### Added
- Added eight CloudWatch alarms with email notifications through SNS. (#1272)

### Changed
- Disabled Container Insights and removed the dashboard’s “Tasks running” chart. (#1273)
- Updated the architecture diagram and README to show the CloudWatch dashboard. (#1270)

### Fixed
- Corrected the usage dashboard’s “Last active” dates and included users previously left out of the Users tab. (#1274)
- Logged rejected MCP calls as warnings and cancelled model calls as informational events instead of errors. (#1269)
- Allowed database errors during explicit-revision main-file lookups to surface instead of being reported as missing files. (#1269)


## [v2.17.0] - 2026-12-28

### Added
- Added a Pulumi deployment for Draft Detective on AWS. (#1259)
- Added a CloudWatch dashboard for stack health, traffic, resources and API errors. (#1268)
- Added a `LOG_LEVEL` setting for application and request logs. (#1267)
- Added a background startup probe that reports unavailable LLM models without stopping the server. (#1213)
- Added per-user Word add-in conversation and MCP call counts to the usage dashboard. (#1252)

### Changed
- Converted PDFs with OpenDataLoader, except for supporting PDFs, with a plain-text fallback. (#1255)
- Allowed one PDF conversion per API worker at a time. (#1265)
- Opened the Reasoning Map project tab to users with Alpha features enabled while keeping agent conversations admin-only. (#1257)
- Made request logs quieter and more consistent, and showed client addresses on AWS. (#1266)
- Updated wcmatch from 11.2 to 13.0. (#1256)
- Updated docutils from 0.22.4 to 0.23.1. (#1253)

### Fixed
- Kept API and frontend idle connections open longer than the AWS load balancer’s timeout to address occasional 502 errors. (#1264)
- Fixed upload URLs and trailing-slash redirects behind a proxy. (#1259, #1260)
- Fixed `create_revision` to return workflow type values accepted by `run_workflow`. (#1261)
- Prevented PDF picture data from blocking an API worker during conversion. (#1258)
- Limited image data in agent model requests and scaled down oversized images. (#1251)
- Pinned `setup-uv` to a valid version in the example deploy workflow. (#1262)

### Security
- Kept CloudFront origin traffic off the public internet using an internal load balancer and VPC origins. (#1263)
- Masked credentials in request URLs before writing request logs. (#1266)
- Removed a debug log line that contained document passages. (#1267)


## [v2.16.0] - 2026-12-21

### Added
- Added a project workflow for generating and reviewing versioned Reasoning Maps.
- Added an admin-only project tab with map, graph and JSON views, version history, run details and a conversation viewer.

### Changed
- Live Reports now selects and approves a specific Reasoning Map version for downstream planning.
- Matching project and report requests can share a run or reuse a completed result.
- Regeneration and corrections create new map versions without changing the version approved by a report.
- Live Reports now appears in the experimental admin menu.


## [v2.15.0] - 2026-12-18

### Added
- Added an interactive reasoning map graph with chain tracing, search, and weak-spot highlighting. (#1238)

### Changed
- Live reports now retain their original documents in projects, allowing agents to read their figures. (#1245)
- Reasoning maps now check table and figure facts by their numbers, show sections instead of line numbers, and finish checks automatically. (#1229)
- The upload hook now reports when every file in a batch has uploaded, failed, or been cancelled. (#1239)
- Reproducibility Check now judges effect claims by their underlying analysis, and its evaluation fixtures were corrected. (#1234)
- Review Assistant verdicts and headings no longer use em dashes. (#1233)

### Fixed
- Ending a queued workflow run no longer closes an active run’s progress. (#1247)
- Workflow runs cancelled at the end of setup no longer start their graphs. (#1242)
- Fixed jumping in the Document Explorer issues list when scrolling up. (#1244)
- Suppressed PostHog warnings when no PostHog key is configured. (#1241)
- Abbreviation Scan no longer flags clipped words such as “Chem” in names as undefined abbreviations. (#1231)
- Issue reporting now rejects locations past the end of the document. (#1227)
- Backend connection failures now show the action’s fallback error message instead of “Failed to fetch.” (#1226)

### Security
- Addressed Vite and Next.js advisories and updated frontend packages within their major versions. (#1243)
- Addressed orjson advisories and updated Python dependencies, including the LangChain agent stack. (#1224)

### Removed
- The migration to live report projects deletes live reports created before this change. (#1245)


## [v2.14.0] - 2026-12-16

### Added
- Added a Failures tab to the usage dashboard, with failure causes, recent failed runs, document-size breakdowns, and assessment filters. (#1216)
- Added the ability to view and reopen past Word pane conversations for the current document. (#1214)

### Changed
- Live reports now validate reasoning maps and link each claim, fact, and recommendation to its source in the report. (#1219)
- Updated the chat library to version 0.15.40 and its related packages. (#1223)
- Corrected the Railway configuration cutoff to January 1, 2027, and documented the settings to enter before then. (#1222)
- Updated agent guidance to require approval before running migrations and clarified that model-changing PRs normally include migrations. (#1220)

### Fixed
- Fixed reasoning-map matching for ligatures and other Unicode forms in reports. (#1225)
- Fixed messages being sent to another conversation when multiple Word panes are open. (#1218)
- Fixed the failed-runs table to show when runs failed rather than when they were created. (#1217)

### Security
- Updated semver to address a security advisory. (#1223)
- Added tests for the HTML report frame’s isolation and content sanitization. (#1221)


## [v2.13.1] - 2026-12-12

### Fixed
- Raised the conversation agent recursion limit from 60 to 150 graph steps to prevent checks on long reports from failing in the Word pane, chat, and Teams.


## [v2.13.0] - 2026-12-10

### Added
- Added a feedback email link beside “New chat” in the Word add-in. (#1210)
- Added a user-approved reasoning map to live reports before research planning. (#1206)

### Changed
- Updated assessments and chat to use GPT-6.1 Terra, GPT-6.1 Sol, and GPT-6 Luna. (#1207)
- Simplified LLM cost calculation using genai-prices and its applied rates. (#1209)

### Fixed
- Corrected pricing for OpenAI flex and priority calls. (#1209)
- Corrected Anthropic cache-write pricing when usage is reported by cache lifetime. (#1205)


## [v2.12.1] - 2026-12-08

### Changed
- Word add-in document reviews now suggest comments and tracked changes by default, while document questions and reviews with no findings remain chat-only.
- API processes now write to separate daily log files, and the admin logs page groups logs by day with downloadable per-day ZIP archives.

### Removed
- Removed the individual log-file download endpoint.


## [v2.12.0] - 2026-12-07

### Added

- Added a **Download all** button to the admin logs page to download all available log files in a single ZIP archive.
- Added an admin-only endpoint for downloading all listed log files as a ZIP archive.


## [v2.11.0] - 2026-12-04

Added
- Added live report cost totals that update while reports run and include orchestrator and subagent model calls.
- Added live report audience intake questions, audience-fit assessment, and an “Audience changed” caution verdict.

Changed
- Updated run cost calculations to separately price prompt-cache writes and show them in cost breakdowns.
- Updated About This (GER) validators to check every rule in their instructions rather than a fixed number of rules.
- Standardized error-toast handling for annotation saves and Alpha features preference updates.
- Updated frontend packages within their current major versions, including Next and ESLint configuration.

Fixed
- Fixed display math spacing in the document explorer and issue text.
- Fixed concurrent conversion failures when multiple projects convert the same legacy `.doc` file.
- Fixed empty or whitespace-only OpenAI API keys being stored as usable keys.
- Fixed live report recommendation references so each item ID is written individually and can become clickable.
- Fixed the Release label workflow failing on pull requests.
- Fixed a test file-artifacts mock crash after skill scripts create `__pycache__` directories.

Security
- Sanitized HTML rendered from uploaded documents to prevent document content from taking over the viewer’s page or running scripts with their session.
- Prevented nested ZIP archives in uploads from exhausting server memory during document conversion.
- Updated DOMPurify to address reported advisories.


## [v2.10.0] - 2026-12-02

### Added
- Added guided Live Reports for updating published reports with intake, research, briefs, addenda, and change plans.
- Added clickable reference and citation pills in Live Reports that show contextual reference cards.
- Added searchable, paginated selection of past Live Reports.

### Changed
- Updated Live Reports to trace recommendations, claims, facts, and argument checks through report reasoning.
- Updated report and annotation exports to use shared download and error-handling flows.
- Loaded DOCX export, project upload, and agent transcript functionality only when used to reduce initial page load sizes.
- Improved project overview polling performance for large projects.
- Updated `semver` from 3.0.4 to 3.1.3.
- Updated `wcmatch` from 11.0.1 to 11.2.

### Fixed
- Prevented concurrent sharing requests from creating multiple active share links for a project.
- Deleted project share links when their project is deleted.
- Prevented DOCX export errors from exposing server file paths.
- Displayed server-provided reasons when downloads or DOCX exports fail.
- Displayed an error when feedback CSV export fails.
- Improved malformed skill workflow errors to identify the affected skill and file.
- Prevented workflow results from loading images named in issue text.
- Prevented chat answers and agent transcripts from loading images planted by documents.

### Removed
- Retired the previous `live_reports_v2` workflow and its evaluation suite.


## [v2.9.3] - 2026-11-23

### Changed
- Upgraded deepagents, langchain, langgraph, and related provider packages to their latest releases.
- Consolidated frontend mutation outcome notifications while preserving existing toast messages.
- Centralized how cached project overviews apply and refresh saved changes.

### Fixed
- Restored chat replies that could be missing after malformed tool calls.
- Refreshed project overviews when a save completes during their initial load.
- Fixed document outlines incorrectly treating code-fence content as headings.

### Security
- Restricted agent file-reading tools to files belonging to the current project.


## [v2.9.2] - 2026-11-19

### Fixed
- Preserved newly created share links when an older overview refresh completes afterward.
- Preserved newly submitted ratings when an older feedback reload completes afterward.


## [v2.9.1] - 2026-11-17

### Changed
- Updated dnspython from 2.9.0 to 2.9.2.
- Consolidated frontend project mutation and project-save handling.
- Added tests for document explorer line links, Word add-in document reading, and project share-link status behavior.

### Fixed
- Admin feedback exports now neutralize spreadsheet formulas beginning with a line feed as well as other formula prefixes.
- Cleaned up completed and stale TUS upload files.
- Editing project details now refreshes the project list after a rename.
- Revisiting a document line link after navigating away now selects the linked lines again.
- New users are provisioned correctly when their first authenticated requests arrive concurrently.
- Failed attempts to enable project sharing no longer cause an unhandled promise rejection.
- Running assessments can no longer be started again from the Assessments tab.

### Security
- Prevented signed-in users from deleting stored documents through the upload route.
- Neutralized spreadsheet formulas in the admin feedback CSV export.


## [v2.9.0] - 2026-11-16

### Added
- Released Recommendation Check to all users and marked it as New in the assessment picker for 30 days.
- Made assessment presets available to all users while limiting each preset to assessments they can access.
- Added per-project, revision, and workflow-type limits of one running run and one waiting run, except for Review Assistant.
- Added a script and documentation for running private end-to-end instances on available ports.
- Added workflow-run lifecycle documentation and a guide to where related components live.

### Changed
- Updated `opentelemetry-api` from 1.45.1 to 1.45.2.
- Updated `soupsieve` from 2.9 to 4.0.

### Fixed
- Returned readable CORS-enabled JSON 500 responses for unhandled backend errors.
- Standardized frontend API error handling, including chat-stream errors, with clearer fallback messages.


## [v2.8.2] - 2026-11-12

Added
- Shared abbreviation-scan issue rules as a script for use by the skill and external runners.

Changed
- Consolidated OpenAI API key entry into a shared form for the new-assessment wizard and Settings.
- Standardized workflow-run authorization through the project access gate.
- Updated LangGraph, Next.js, and frontend dependencies, including fixes for reported advisories.

Fixed
- Ensured API tokens are updated only after a frontend render commits.
- Configured the API client before the first frontend render so initial requests use the configured backend and authentication token.
- Showed fallback messages when API errors do not include a reason, including validation errors with non-text details.
- Added a retry option when the new-assessment page cannot load account details on deployments requiring API keys.
- Ran queued workflow runs of the same type in creation order.
- Stopped workflow runs that are cancelled or reaped while waiting from starting.
- Preserved reaper cleanup state when a reaped workflow run remains active.
- Updated workflow heartbeats when nodes start to prevent active short-running workflows from being reaped.
- Capped bitmap rendering for rasterized DOCX drawings to limit memory use.

Security
- Limited DOCX drawing rasterization to prevent excessive memory consumption from crafted uploads.


## [v2.8.1] - 2026-11-10

### Changed
- Updated workflow-run documentation and corrected reaper logging to report found stuck runs without claiming they were all failed.
- File downloads now use the central project access gate, allowing administrators to access files in projects shared with them with full-project visibility.

### Fixed
- Workflow progress entries are now batched atomically in the database to prevent races during parallel workflow execution.
- Users are now notified when uploaded files exceed the configured size limit.
- Manual reference-file links are preserved when file matching runs.
- Duration-estimate requests now share a single cache entry regardless of the supplied project ID.

### Security
- LibreOffice conversion timeouts and cancellations now terminate the full converter process group.


## [v2.8.0] - 2026-11-09

### Added
- Released seven Writing Style checks to all users and marked them as New for 30 days.
- Added support for chat turns to continue running after a client disconnects, with running-state tracking, history polling, and cancellation.

### Fixed
- Prevented reference links from overwriting stored file matches when their state can no longer be validated.
- Fixed invalid nested paragraph markup in the unmatched-references confirmation dialog.
- Prevented duplicate scheduling of gated workflow runs and protected terminal workflow statuses from concurrent overwrites.
- Failed document processing with a specific message when the main document cannot be converted or contains no text, cancelling dependent workflows before model calls.
- Reused an existing project when retrying a failed wizard upload or initial workflow start.
- Displayed an error when saving feedback visibility fails instead of silently losing the rating.

### Security
- Restricted LibreOffice document conversion from following linked content and limited direct reference downloads to 100 MB and 180 seconds.
- Limited chat attachment extraction reads in memory to 80 MB.
- Served active file types as downloads with content-type sniffing protection.
- Rejected oversized zip-based documents before they are expanded.


## [v2.7.2] - 2026-11-06

### Changed
- Updated main-file lookup to ensure shared files are not treated as revision-specific main files.

### Fixed
- Fixed uploads to use the latest project, role, and reference properties for each file.
- Fixed the failed-upload dialog so it can be closed after all uploads have completed or failed.
- Fixed backend containers rebuilding the project and requiring PyPI access when starting with `uv run`.


## [v2.7.1] - 2026-11-06

### Changed
- Improved DOCX export performance by avoiding LibreOffice chart rendering when mapping export lines, reducing chart-heavy export times.
- DOCX exports now retain comments for projects whose stored markdown has no chart lines.

### Fixed
- Advocacy & Tone now skips cover-page and publisher boilerplate text, including release notices, disclaimers, permission-to-cite lines, and copyright and trademark lines.


## [v2.7.0] - 2026-11-06

### Added
- Added highlightable issue passages that open issues from the referenced text and anchor Word export comments to the passage.
- Added search to the assessment picker, including search-aware bulk selection actions and a pinned header.

### Changed
- Moved indirect summary sentence checks from Sentence Structure to Active Voice.
- Improved project overview polling performance by reducing run-state and file data reads.
- Improved chat performance by avoiding re-mounting unchanged skill files on later turns.

### Fixed
- Fixed Word tracked-change exports for proposed edits that quote footnote markers.
- Fixed frontend image health checks and corrected Node version documentation.

### Security
- Restricted Teams bot requests to Bot Connector tokens issued for the activity’s service URL.
- Restricted reference downloads to public internet addresses, including redirect destinations.

### Removed
- Removed non-issue feedback support and the `entity_path` feedback field.
- Removed the legacy `chunk_indices` field from issues.


## [v2.6.0] - 2026-11-04

### Added
- Word export comments now lead with proposed-edit status, point to tracked changes, and render supported formatting.
- Suggested actions now include only guidance not covered by proposed edits.

### Changed
- Updated the frontend, Docker image, and release workflow to Node 26.13.0 LTS.
- Improved document-search output by merging overlapping context, preserving trailing context, and accurately reporting result limits.
- Improved chat attachment handling and added coverage for attachment, document-panel, thread-list, and turn-loop behavior.

### Fixed
- Reusing a gated workflow start now returns the existing awaiting-approval run rather than creating a duplicate.
- Users can no longer access or cancel workflow runs that have no associated project.
- Workflow timeouts retain their TIMEOUT reason when cancellation cleanup fails.
- Fixed chat attachment label removal for file names containing quotation marks.
- Fixed duplicate lines, missing context, and incorrect truncation messaging in document search results.

### Security
- Updated `sharp` to 0.35.5 for high-severity frontend advisories.
- Updated `pyasn1` to 0.6.5 and `joserfc` to 1.7.7 to address backend advisories.


## [v2.5.0] - 2026-10-30

Added
- Added Structural Checks (GER), a combined assessment for required report sections, preface content, and author biographies.

Changed
- Structural Checks (GER) reports required sections, preface elements, and author biography rules in a single assessment.
- Updated structural-check behavior for missing sections, author issues, explicit preface requirements, and “Executive Summary” headings.
- Updated documentation and capabilities listings to feature Structural Checks (GER) in place of the retired checks.

Fixed
- Fixed Word for the web comment and tracked-edit placement when paragraphs contain multiple items by writing comments first and applying edits from the end of each paragraph.

Deprecated
- Retired About This (GER) and Document Contents from the picker while retaining them for existing runs.


## [v2.4.0] - 2026-10-29

### Added
- Added the Sentence Structure Writing Style Review check with evaluations and tracked-change rewrite suggestions where applicable.
- Added a “New” badge for newly released workflows in the assessment picker.

### Changed
- Released the Citations & Reference List check from alpha for all users.
- Updated langgraph-sdk from 0.4.4 to 0.4.6.

### Fixed
- Preserved Word equations during DOCX conversion when an individual equation cannot be converted.


## [v2.3.3] - 2026-10-29

### Added
- Added workflow run and project identifiers to embedding error logs.

### Fixed
- Refused Word add-in dialog sessions that lack a tenant ID.

### Security
- Updated FastMCP, Authlib, langgraph-checkpoint-postgres, and dnspython to address dependency advisories.

### Removed
- Removed unused `POST /api/preflight`, `GET /api/issues/{issue_id}`, and `GET /api/feedback/workflow/{workflow_run_id}` routes.


## [v2.3.2] - 2026-10-23

### Fixed
- Hidden severity-tier breakdowns from assessment issue-count tooltips when severity grouping is disabled.
- Preserved uploaded file names for single-file downloads and files included in project ZIP downloads.


## [v2.3.1] - 2026-10-23

Fixed
- DOCX exports now use filenames based on the uploaded document instead of generated document and project identifiers.


## [v2.3.0] - 2026-10-22

### Added
- Added a public API endpoint to download the Microsoft Teams app package for upload to the Teams admin center.

### Changed
- Teams app packages now use the app version, allowing updates by downloading and uploading the latest package.
- Updated Teams package links and developer name to identify Draft Detective and point to the deployment frontend.
- Teams package icons now use the site favicon design.
- Consolidated Teams sign-in setup into the bot app registration and updated Microsoft integration documentation.
- Updated the Microsoft Teams admin guide to use the package download URL instead of building a package from a repository checkout.
- Bumped `opentelemetry-api` from 1.39.1 to 1.45.1.

### Fixed
- Teams package downloads now return a 503 response until the bot is configured or the frontend URL uses HTTPS.

### Removed
- Removed the separate Teams sign-in app registration.
- Removed the Teams app package build script and its app ID options.


## [v2.2.0] - 2026-10-22

### Added
- Added chat usage tracking to the admin dashboard for web, Word, and Teams, including messages, conversations, people, and activity charts.
- Added a browser-based preview of the Word add-in pane at `/addin/preview`.
- Added a Teams suggestions notice and review flow to the Word add-in pane.
- Added support for using a person’s saved OpenAI key for Word and Teams answers, with deployment-key fallback.
- Added a deployment-specific Word add-in manifest at `/addin/manifest.xml`.
- Added an admin guide for setting up Microsoft sign-in, the Word add-in, and the Teams bot.

### Changed
- Updated the Word add-in pane with a Web app link and a more compact layout and text size.
- Updated Microsoft integration documentation, including clearer guidance for returning to registered apps and consolidating developer documentation.
- Updated local development and Docker Compose documentation and configuration to support frontend sign-in.
- Upgraded Pillow to version 13.0.0.

### Fixed
- Fixed Word add-in chat errors being truncated, including long URLs.
- Fixed Docker Compose frontend authentication configuration that caused sign-in requests to fail.

### Security
- Updated Pillow to 13.0.0 to address eight dependency advisories.

### Removed
- Removed manually maintained Word add-in manifest templates and stale manifest files.


## [v2.1.1] - 2026-10-21

### Changed

- Improved DOCX export performance for tracked changes by writing edits in a single batch and removing the rehearsal write, while preserving unchanged output.
- Updated release-note generation to use `gpt-5.6-terra`, with adjusted completion token limits and without a temperature setting.


## [v2.1.0] - 2026-10-21

### Added
- Added Draft Detective chat to the Word add-in, using the /chat skills (no web search), returning comments and tracked changes as one card per answer that pauses until applied or dismissed (#909).
- Added support for preserving figures in documents read by the Word pane or Teams bot, including rendered charts and saved images opened with `view_image` (#909).
- Added a new `conversations` table and related Microsoft Word/Teams conversation tables, linking conversations to users by email when safe (#909).
- Added an experimental **Citations & Reference List** check that validates citation/reference-list consistency and citation house style, with proposed edits for malformed citations (#926).
- Added a per-project “Group issues by severity” setting (default on) that can be changed at creation or later, affecting issue display, share links, and Word export formatting while keeping stored severities unchanged (#922).
- Added tracked-change edits for Reference Error Checker when confident, and made reference-validation issues more readable with titles and short descriptions (#921).
- Added UI feedback showing running/queued assessments directly on the “Run assessments” button and disabled selection of already running/queued assessments in the run dialog (#923).
- Added tests for Microsoft 365 routers to pin Word/Teams routes, Teams error status mapping, and claim release when a Word chat turn fails to start (#928).
- Added tests covering TTL, expiry, and empty-key paths for the MCP OAuth Postgres key-value store, including a strict xfail for rotated `AUTH_SECRET` handling (#918).
- Added a release process that decides release size from PR labels and keeps a dev → main release PR updated, with merging performing version bumps, changelog writing, tagging, GitHub Release publishing, and syncing main back to dev (#933).

### Changed
- Changed Writing Style checks to let the agent assign low/medium/high severity using shared criteria, and updated evals to stop scoring exact severity for these checks (#924).
- Changed frontend server code to use a runtime `API_INTERNAL_URL` when set (falling back to `NEXT_PUBLIC_API_URL`), and set k8s and docker compose to use `http://api:8000` (#930).
- Changed the API Deployment rollout strategy to `Recreate` because the uploads PVC is `ReadWriteOnce` (#930).
- Changed the k8s deploy to make sign-in work by sourcing `AUTH_*` keys for the frontend from `app-secrets` (#915).
- Changed the PR template to better fit agent-written PRs, emphasizing design-level change descriptions, verification, and open questions (#919).
- Changed evals code to share the Review Assistant solver and unify log-viewer layout across suites, with deliberate viewer layout changes (#932).
- Changed workflow manifests to derive state/config types from generic parameters and typed state lookup to remove unchecked casts, with no behavior change (#931).
- Changed project services organization by moving five project service modules into a `lib/services/projects/` package and moving their unit tests accordingly, with behavior and OpenAPI unchanged (#929).
- Changed file upload-processing organization by moving markdown conversion and image extraction into the `lib/services/files/` package and moving related unit tests accordingly, with behavior and OpenAPI unchanged (#914).
- Changed frontend results components by removing optional props that no caller passes and removing redundant local types, with no rendering change (#916).
- Changed the release flow to correctly detect squash/rebase merges, preserve manual release labels, guard reruns, and adjust workflow check names for backend/frontend (#935).
- Changed in-app help to document the per-project “Group issues by severity” switch and how it affects filters (#925).

### Fixed
- Fixed DOCX export so exporting comments works when the main document is a real Word 97 binary `.doc`, producing a `.docx` output (#920).
- Fixed LibreOffice conversion concurrency by giving each conversion its own user profile, addressing failures where conversions could exit without writing output (#920).
- Fixed k8s deployment issues by keeping `.env` files out of the frontend Docker image and correcting `k8s/README.md` to match manifest behavior (#915).
- Fixed `update_user_project` so `publication_date` is only set when included in the request, preventing unrelated PATCHes from wiping the date (#922).

### Security
- Bumped vite and certifi to clear advisories (#930).

### Removed
- Removed unused workflow progress helper functions and removed integration tests that only covered those removed functions (#927).
- Removed the separate “N running” indicator next to the Run assessments button, keeping the details in a popover body component (#923).


## [v2.0.13] - 2026-10-19

### Changed
- Mint GitHub App tokens in `bump-version.yml` and `release-changelog.yml` for version bump and changelog pushes instead of using the `PAT_TOKEN` secret.
- Merge short CI jobs so a PR uses fewer runners by combining `ruff` + `mypy`, unit + integration `pytest`, and Trivy scans into fewer jobs.
- Move MCP auth, discovery, middleware, and storage modules into `lib/api/mcp/` with import-path updates only and no behavior change.
- Move the DOCX export entry point and edit-conflicts modules into `lib/services/docx/` with import-path updates only and no behavior change.
- Gather file-related service modules into `lib/services/files/` with import-path updates only and no behavior change.
- Gather workflow-run lifecycle modules into `lib/services/workflow_runs/` with import-path updates only and no behavior change.
- Move text and markdown helpers into a `lib/services/text/` package and relocate `normalize_whitespace` there with import-path updates only and no behavior change.
- Refactor edit-export logic to share overlap grouping and unplaceable outcomes without changing behavior.

### Fixed
- Report a failure when the reference downloader cannot save a downloaded file instead of reporting success with `file_id=None`.
- Break an import cycle involving `review_assistant`’s manifest that caused `ImportError` when certain modules were imported first.
- Ensure a cancelled abbreviation scan marks unfinished chunks as cancelled.

### Removed
- Remove dead frontend workflow-state lookup code and unused exports, including deleting a test that only covered the removed function.

### Security
- Bump `aiohttp` from 3.14.3 to 3.14.4.

### Added
- Add tests for MCP tool access levels, including an integration access matrix and a regression test guarding import order.
- Add unit tests covering shared workflow reducers and manifest cancel behavior.


## [v2.0.12] - 2026-10-16

### Added
- Replaced the step-by-step Peer Review tab with an output-first Review Assistant that generates selected outputs from unlabeled documents in a single agent run.
- Added a new Review Assistant backend workflow and supporting eval suites and documentation.
- Added DOCX reviewer markup extraction for comments (including threaded replies) and tracked changes.
- Added a Review Assistant Requests API to start requests and list requests across revisions.
- Added a new file role `review_input` that is not tied to a revision.

### Changed
- Updated Review Assistant skills documentation to include input identification guidance, comments-only reviewers, missing inputs handling, and an “Inputs as read” list.
- Updated multiple backend docstrings and documentation to match current behavior, including the `create_revision` MCP tool description and various workflow/tool docstrings.
- Updated `k8s/README.md` deployment instructions and `DEVELOPMENT.md` eval dataset filename guidance.

### Fixed
- Corrected drifted docs and docstrings that no longer matched the code.
- Adjusted download tool docstrings to state that functions raise on failure rather than returning `None`.

### Removed
- Removed the old Peer Review tab, its three workflows, and memo upload paths.
- Removed the `revision_planning_summary`, `reviewer_response_memos`, and `reviewer_coverage_report` workflows.
- Dropped a stale frontend `postcss` dependency override that no longer affected the dependency tree.
- Removed the HTML-report variant of the deep-agent manifest and its precheck hook.


## [v2.0.11] - 2026-10-16

### Added
- Added integration tests for share-link lifecycle and owner-only toggling.
- Added integration tests for the workflow duration estimates service.
- Added integration tests for the feedback write path (upsert, ownership gate, lookup by issue, and delete).
- Added a shared `AgentMessages` type and unit tests covering agent-message serialization across nine workflow state models.
- Added a shared severity ordering utility on the frontend and tests for severity helpers.
- Added a sign-in redirect helper module and new Vitest coverage for callback URL handling and proxy matching.
- Added a new helper for Markdown-to-DOCX conversion and a DOCX export test that asserts blockquote line breaks survive.
- Added a new integration-test database setup (including a pytest plugin) and a CI job that runs the integration suite on every PR.
- Added unit tests for reference state seeding, reference linking, and the reference embedding matcher.
- Added Ruff as the Python formatter and linter, and updated CI to run Ruff formatting and lint checks.

### Changed
- Upgraded Next.js to 16.4.1 and moved `middleware.ts` to `proxy.ts`.
- Upgraded ESLint to 10.12.0.
- Moved the frontend lint setup to eslint-config-next 16 with a native flat config and fixed the reported React hooks issues.
- Upgraded lucide-react to 1.57.0 and replaced the removed GitHub icon in the version badge with an inline SVG.
- Upgraded Uppy to 6.x for `@uppy/core` and `@uppy/tus`.
- Upgraded TypeScript to 6.0.3 and updated `tsconfig.json` to include the needed global types.
- Upgraded `@mohtasham/md-to-docx` to 4.0.1 and ported the blockquote line-break patch.
- Upgraded assistant-ui to 0.15.28 (and related packages) and removed the `@assistant-ui/store` override.
- Moved the `/chat` page onto assistant-ui’s `Thread` and registry components, replacing older edited copies.
- Refactored research workflows to run through the deep-agent manifest and consolidated severity ordering into a shared frontend module.
- Refactored About This validator agents into a shared agent with thin subclasses and consolidated document-explorer line-range helpers.
- Rewrote legacy Python typing aliases to Python 3.13 built-in generics and `|` unions across the repo.
- Updated AGENTS.md and rewrote frontend tests to focus on logic rather than presentation.
- Updated CI workflows so PR commits run once and superseded PR runs are cancelled.

### Fixed
- Fixed reference downloader PDF reading by switching to pypdfium and returning unreadable-file reasons as text so one unreadable file no longer fails the whole reference.
- Fixed auth so sign-in returns to the originally requested page and the proxy skips static files.
- Fixed a flaky rate-limiter integration test by slowing the refill rate in one test.
- Fixed two feedback bugs: run-level feedback overwriting issue feedback (or causing a 500) and unknown `feedback_type` returning a 500 instead of a 422.
- Fixed an admin dashboard ignore-list counting bug so rows without an owner survive the ignore list.
- Fixed a Next.js upgrade regression where the browser tab title reverted after client-side navigation.
- Fixed Alembic migrations for percent-encoded passwords by escaping `%` before passing the URL to Alembic’s config parser.

### Security
- Bumped Next.js to 15.5.28 to fix a critical RCE and a high-severity DoS advisory.
- Reduced frontend `pnpm audit` advisories primarily by upgrading direct dependencies within their majors.

### Removed
- Removed the unused app configs feature (router, service, model, startup seeding, hidden admin `/settings` page, and generated API client) and added a migration that drops the `app_configs` table.
- Removed unused OOXML namespace constants, the unused `tabulate` dependency, and deploy-time `POSTGRES_*` env vars that the API never reads.
- Removed unread backend config keys, an unused LibreOffice PDF conversion method, and a test module that was always skipped.
- Removed dead backend helpers, unused Pydantic models, orphaned frontend components/helpers, and unused dependencies including `nest-asyncio`, `lodash`, `uuid`, and related type packages.


## [v2.0.10] - 2026-10-13

Changed
- Bumped `openai` from 3.3.1 to 3.29.0 in `uv.lock` for inspect-ai 0.3.279.


## [v2.0.9] - 2026-10-13

### Added
- Added annotation sets for Recommendation Check, Inference Validation, and Methodological Alignment to support labeling eval examples.
- Added support for rendering figures in the annotation view, including inline raster images as data URIs.

### Changed
- Changed the abbreviations check to use single schema-constrained calls (one for section extraction and one per chunk) instead of two LLM agents, while keeping the workflow, chunking, catalogue assembly, and issue rules unchanged.
- Changed annotation set specs so each set determines its own item answers, with support for single-issue-kind checks and appending dataset rationales to explanations when present.
- Updated abbreviation-check-related docs and eval documentation to describe single-call behavior and to record new eval runs.

### Fixed
- Fixed abbreviation chunk extraction to salvage complete occurrences from cut-off mid-JSON OpenAI replies and raise a partial extraction error instead of losing the whole chunk.
- Fixed the admin annotated item row “Test case” badge to display the expected answer rather than the item kind.


## [v2.0.8] - 2026-10-13

### Added
- Added a Teams-to-Word “handoff” flow where Teams-requested comments and fixes are stored and later applied by the Word add-in as Draft Detective comments and tracked changes, with results posted back to the Teams thread.
- Added Office single sign-on (with dialog fallback) for the Word add-in, including sign-in and sign-out support.
- Added new Microsoft Word handoff storage, endpoints for annotating comments and applying suggestions, and handoff list/applied/dismissed endpoints.
- Added new Writing Consistency capability to correct verbs whose tense does not fit their sentence, including long-document handling and updated evals/criteria.
- Added new Writing Style Review improvements to catch buried passives and wordiness and to split long documents among sub-agents, with updated evals and tests.
- Added Teams bot support for signing users in from channels and group chats via an Adaptive Card flow, and for reading documents only as the person who asked.

### Changed
- Renamed the “Editorial Review” assessment preset label to “Writing Style Review” in the workflow picker while keeping the existing slug.
- Refactored the Teams bot to drop the Agents SDK `AgentApplication` layer and move the conversation flow out of the router into a service module, with behavior unchanged.
- Updated dependencies: mako 1.3.12 → 1.4.2, fsspec 2025.9.0 → 2026.6.0, multidict 6.7.1 → 6.9.1, next 15.5.24 → 15.5.27 (frontend), and langgraph-sdk 0.4.2 → 0.4.4.

### Fixed
- Fixed reporting so withheld Word edits are reported as not applied.

### Security
- Updated Next.js to 15.5.27, which includes security fixes for multiple advisories and additional security hardening for `next/og`.

### Removed
- Removed the Word add-in’s old behavior, including in-document @mentions and the project-issues view.
- Removed the Teams bot’s app-only Graph reading mode and the Graph host/site allowlists, requiring delegated reads as the asker.
- Removed environment configuration for Azure client credentials and Graph allowlists that are no longer used.


## [v2.0.7] - 2026-10-06

### Added
- Fan-out workflows (reference downloader, reference validation, claim reference validation, abbreviation scan) now show each item’s result as soon as it finishes.
- The project header run activity indicator now shows a percentage when exactly one run with per-item progress is active.
- Authors can now upload final response memos in the Peer Review tab, and the QA coverage report reads and quotes them under each reviewer point.
- MCP adds `get_project_references` and `get_workflow_run` tools to return reference IDs and workflow run state details.

### Changed
- The project page now polls a light project overview endpoint and fetches tab data on demand instead of loading and re-sending a single full project payload.
- MCP `get_project` and `run_workflow` now return a compact summary instead of full project details, with optional document inclusion.
- `POST /api/projects` now returns `ProjectCreated` instead of `ProjectDetailed`.
- DOMPurify was bumped from 3.4.13 to 3.4.16 in the frontend.
- PyJWT was bumped from 2.13.0 to 2.15.0.
- urllib3 was bumped from 2.7.0 to 2.8.0.
- Agent instructions were renamed from `CLAUDE.md` to `AGENTS.md` with unchanged content.
- `AGENTS.md` was updated to correct stale facts and generalize the `__init__.py` rule.

### Fixed
- Fan-out workflow state persistence now updates as each task finishes by streaming and applying per-task updates, restoring partial results behavior.

### Security
- urllib3 was bumped to 2.8.0, which includes fixes for multiple security issues.
- PyJWT was bumped to 2.15.0, which includes a security-related change for deeply nested JWT payloads.

### Removed
- The legacy project page share endpoint `GET /api/projects/{id}/share` was removed.
- `GET /api/project/{id}` was removed.
- MCP `ProjectDetailed` and `get_project_detailed_from_project` were deleted.
- Railway deploy workflows were dropped in favor of Railway auto-deploy.


## [v2.0.6] - 2026-09-30

### Added
- Added a new API client method `get_project_files` (`GET /api/project/{id}/files`).

### Changed
- Migrated `reference_validation_v2` evals from a single final-result match and holistic rubric to per-field labels with deterministic checks and a judged reasoning criterion.
- Migrated `reference_downloader` evals from a single conclusion match to accepted conclusions plus checks of the file the app actually kept, storing only verdicts so no downloaded text reaches the log.
- Updated the `reference-validation` skill with three rules used by the new per-field labels.
- Replaced `dataset.json` with `dataset.yaml` for both `reference_validation_v2` and `reference_downloader` eval datasets.
- Updated eval score documentation and logs, including updating `docs/eval-scores.md` and refreshing `docs/evals/`.

### Removed
- Removed GitHub Actions workflows that deployed to Railway with `railway up` in favor of Railway auto-deploy from the repo.


## [v2.0.5] - 2026-09-30

### Added
- Added a way for users to annotate eval examples in the app, with an `/annotate` flow and an admin `/annotation-results` view.  
- Added an admin export that downloads every annotation set’s results in one JSON file via an “Export all (JSON)” button.  
- Added a full-length report task to the abbreviation checker eval, including a new report dataset and associated files/variants.  
- Added shared source-citation scoring and issue-inventory support for the `literature_review_v2`, `live_reports_v2`, and `methodological_alignment` eval suites, and expanded those suites’ datasets.  
- Added rebuilt and expanded issue-inventory-based eval suites for `inference_validation_v2`, `claim_reference_validation_v2`, and `reviewer_2`.  
- Added support for running e2e evals on the model passed to `inspect eval --model`, including recording and validating the served model.  

### Changed
- Changed the abbreviation checker to stop cataloguing exempt occurrences and updated scope rules so benchmark acronyms are treated as abbreviations and country abbreviations (including UK) are exempt.  
- Changed abbreviation checker eval labels/recording to match the updated exemption and benchmark/country rules, and re-recorded results in `docs/eval-scores.md`.  
- Changed the abbreviation checker’s agents back to `gpt-5.6-terra` for the abbreviation eval update, and also includes a separate change that moved those agents to `gpt-5.6-luna` for lower cost.  
- Changed issue-inventory evals to derive scoring policy from the dataset rather than hand-passed flags, with scores reported as unchanged.  
- Changed the `deepagents` dependency version from 0.4.8 to 0.7.19, with adjustments to preserve line numbering and chat history behavior.  
- Changed abbreviation-scan to skip the Abbreviations-section agent when no section can exist and tightened request limits when it does run.  
- Changed eval suites by removing dead code in `evals_inspectai/` without changing how evals run or score.  
- Changed the abbreviation extraction skill exemptions to avoid recording abbreviations inside URLs and updated examples for statistical notation and common shorthand.  

### Fixed
- Fixed deep agents and their subagents to restore the `write_todos` planning tool by adding `TodoListMiddleware` back.  

### Removed
- Removed dead code from the eval suites in `evals_inspectai/` (including unused imports/constants and test-only loaders) with no scoring or runtime behavior changes.


## [v2.0.4] - 2026-09-28

### Added
- Added a “Demo video” section to the GitHub Pages project overview embedding a new three-minute walkthrough video.
- Added new static HTML mockups, a rendering script, and newly rendered PNG images for the GitHub Pages overview.

### Changed
- Refactored four e2e eval suites (`about_this_ger`, `advocacy_tone_v2`, `document_structure`, `figures_tables_check`) to score against issue inventories instead of DeepDiff title-similarity scoring.
- Updated those four eval suites with 48 new samples, two judged criteria per suite on suggested actions, and deterministic workflow-specific checks.
- Updated issue-inventory tooling to support optional anchors, additional flags for anchors and severities, and passing new flags through the viewer.
- Rewrote the GitHub Pages project overview to focus on design and architecture, updated sections to match current code, and replaced outdated screenshots with synthetic ones.
- Updated `README.md` to point the architecture image at `docs/images/architecture.png`.

### Fixed
- Updated the reference downloader to fall back to the Jina reader on any direct-fetch failure and to avoid calling Jina twice in certain non-PDF failure cases.
- Added unit tests covering Jina fallback behavior for connection errors, timeouts, HTTP errors, empty PDFs, and blocked access scenarios.

### Removed
- Removed the outdated 5-minute demo video from the GitHub Pages overview.
- Removed 10 old images from the docs, including `architecture.png`, `document-processing-pipeline.png`, and eight `*-ex1.png` / `*-ex2.png` screenshots.


## [v2.0.3] - 2026-09-24

### Added
- Added assessment presets to the workflow picker, including Standard Review and Editorial Review.
- Added an Audience Fit experimental check for target audience and technical language, included in the Editorial Review preset.
- Added a Headers & Skimmability check with an issue-inventory eval, and included it in the Editorial Review preset.
- Added a Narrative & Synthesis check with an Inspect eval, and included it in the Editorial Review preset.
- Added publishing of the Inspect AI log viewer on GitHub Pages for committed eval logs in `docs/evals/`.
- Added replay of backend agent conversations into the Inspect transcript for E2E evals.

### Changed
- Re-ran the seven editorial-check evals, replaced the recorded logs, and slimmed `docs/eval-scores.md` to focus on the current baseline.
- Extended Recommendation Check to flag vague, unaddressed, and over-long recommendations, and updated its eval dataset and recorded log.
- Removed runtime-specific details from skill files and moved required runtime details into workflow system prompts.
- Cached mypy results between CI runs.
- Updated the frontend security scan workflow to scan the pnpm lockfile and the Dockerfile base image instead of building the frontend image.
- Updated backend CI to precompile bytecode and size pytest workers to the runner.
- Updated tracked-changes and edit-export tests to build documents from a lean python-docx template.

### Fixed
- Fixed scrolling on the assessments step of the new-project wizard so scrolling over the fixed footer no longer scrolls the whole page and breaks layout.
- Added a PDF quality notice on upload in the new-project wizard when the selected document is a PDF.


## [v2.0.2] - 2026-09-23

### Added
- Added parallel, chunked abbreviation extraction that fans out across line-range chunks and assembles a single catalogue.
- Added new abbreviation-scan v2 workflow components for chunking, per-chunk extraction, catalogue assembly, and updated state schema.
- Added a shared document section splitter so multiple workflows can use the same section logic.
- Added new abbreviation-scan tests covering chunk extraction, catalogue, layout, and nodes.
- Added Codex plugin support.
- Added a Codex marketplace catalog.
- Added proposed edits to issues with inline diffs.
- Added skill-declared workflows with the Active Voice check and inventory evals.
- Added Concision & Precision and Writing Consistency checks with evals.
- Added a document explorer UI that replaces assessment chips with a searchable popover.
- Added a redesigned assessment picker and wizard as single-column lists.
- Added support for `/mcp` and `/mcp/`.

### Changed
- Changed abbreviation-scan to skip the Abbreviations/Glossary section and blank ranges during chunking.
- Changed abbreviation-scan to compute document-wide catalogue fields in code, including occurrence numbering and definition handling.
- Changed abbreviation-scan skill documentation to exempt footnotes/endnotes and additional exempt classes (legal citations, Latin shorthand, statistical notation, magnitude suffixes, state codes in addresses, product/model names, and document identifiers).
- Regenerated the frontend generated API for the new state schema.
- Moved the Recommendation Check onto the issue-inventory eval.
- Improved LLM error diagnostics and HTTP attempt logging.
- Applied proposed edits as tracked changes in the DOCX export.
- Bumped soupsieve from 2.8.4 to 2.9.

### Fixed
- Fixed abbreviation-scan production failures on large documents by replacing the single-agent flow with chunked parallel extraction.
- Fixed frontend rendering of paired dollar amounts as inline math.
- Fixed MCP OAuth issuer for Claude Desktop (FastMCP 4).
- Fixed abbreviation-scan by capping `record_abbreviations` batches at 50 occurrences.
- Fixed flaky untouched-DOCX assertions in tracked-changes tests.

### Removed
- Removed the old single-agent abbreviation checker flow and its associated recording tool.
- Removed a superseded eval report and unreferenced logs.


## [v2.0.1] - 2026-09-23

### Added
- Added new MCP discovery support that serves the protected-resource document for both `/mcp` and `/mcp/`.
- Added unit tests covering MCP OAuth metadata, MCP discovery behavior, frontend `/mcp` redirect behavior, and API URL trailing-slash normalization.
- Added a new shared step layout for the new-project wizard with an optional fixed footer.

### Changed
- Redesigned the assessment picker as a single-column list with updated row styling, badges, tooltips, and a right-aligned run-time estimate column.
- Updated the workflow configuration dialog to be wider with fixed title/buttons, footer-based consent and validation messaging, and a “Run N assessments” button label.
- Redesigned the new-project wizard to use matching chrome and single-column lists, with step actions moved into a fixed footer.
- Upgraded FastMCP to 4.0.5 and the `mcp` SDK to 2.2.0, and removed the FastMCP tasks extra and its dependencies.
- Updated MCP tool annotations to use SDK 2 snake_case names while keeping client-facing output camelCase.
- Changed the MCP setup page route from `/mcp` to `/connect`, updated the “MCP Server” link accordingly, and redirected `/mcp` to the API’s `/mcp/`.
- Reduced the per-call cap for the abbreviation agent’s `record_abbreviations` tool from 200 occurrences to 50 and updated related prompts/messages.

### Fixed
- Fixed MCP connectivity so clients can connect using either `/mcp` or `/mcp/`, and fixed OAuth metadata issuer compatibility with Claude Desktop.
- Fixed abbreviation scans timing out by limiting `record_abbreviations` batches to 50 occurrences per call.
- Fixed a flaky tracked-changes test that intermittently failed due to DOCX byte differences across saves.
- Fixed a validation issue where bulk “Select all” could enable running assessments without web-search consent.


## [v2.0.0] - 2026-09-22

## Added
- Added skill-declared workflows via `SKILL.md` frontmatter, including the new **Active Voice & Clear Actors** workflow and supporting documentation.
- Added **Concision & Precision** and **Writing Consistency** skill-declared workflows with proposed edits and issue-inventory evals recorded in the scores report.
- Added proposed edits to issues (opt-in per workflow) with validation, persistence in a new `issue_edits` table, and display in the document explorer as inline diffs with highlights.
- Added DOCX export support to apply proposed edits as Word tracked changes authored by “Draft Detective,” with conflict handling and per-edit outcomes recorded in comments.
- Added improved LLM error diagnostics and persisted workflow error details, plus per-attempt OpenAI HTTP attempt logging with request IDs, retry counts, and timing metadata.
- Added a “Proposed Edits” badge in the workflow UI for workflows that attach rewrites to issues, driven by a new `proposes_edits` flag on the workflow-types API.
- Added a shared eval log viewer layout extracted for reuse across inventory-style evals.
- Added a Vitest setup for the frontend with initial unit tests.

## Changed
- Replaced document explorer assessment chips with a searchable popover-based assessment filter in the “Filter issues” rail.
- Moved the Recommendation Check eval onto the issue-inventory eval structure and updated related docs and recorded scores.
- Updated eval scoring utilities so expected phrases are checked against text with edits applied and percent signs are treated as units.
- Updated the shared issues skill to make chat issue reporting conversational while preserving structured workflow output requirements.
- Updated the methodology-comparison skill to require `$$...$$` for inline equations and to never use single `$`.

## Fixed
- Fixed markdown rendering so paired dollar amounts no longer render as single-dollar inline math, while `$$...$$` math remains supported.

## Removed
- Removed a superseded GPT-5.4/5.5 eval score report, its unreferenced logs, and remaining references to them from documentation.

## Security
- Bumped `soupsieve` from 2.8.4 to 2.9.


## [v1.0.16] - 2026-09-14

### Added
- Added a Codex-specific marketplace catalog to allow Codex to discover and install the Draft Detective plugin.

### Changed
- Updated plugin packaging and documentation to include the Codex catalog, installation guidance using the repository’s default branch, and refresh commands for existing registrations.

### Fixed
- Fixed Codex installation failing with `plugin draft-detective was not found in marketplace draft-detective` by adding a Codex-specific marketplace catalog.


## [v1.0.15] - 2026-09-14

### Added
- Added Codex plugin support by introducing a Codex plugin manifest so the existing 23 review skills can be packaged for Codex with display metadata and starter prompts.

### Changed
- Documented support for both Claude and Codex clients, including the shared package layout and Codex distribution guidance.
- Asked for web-search consent up front and ran the blocking batch concurrently.
- Added progress notifications on `run_workflow` and dropped duplicated state from project payloads.
- Updated workflow-cost pricing to use `genai-prices` instead of the Langfuse catalog.
- Bumped Next from 15.5.21 to 15.5.24 in `/frontend`.

### Fixed
- Kept the rail's state when selecting an assessment.
- Read file ids from the file table and fixed MCP role serialization.
- Recorded abbreviation-scan occurrences via tool and collapsed issues per abbreviation.


## [v1.0.14] - 2026-09-12

### Added
- Added occurrence reporting support for abbreviation scanning via a new occurrence reporting component.
- Added new tests for occurrence reporting, including recording, deduplication, validation rules, batch limits, and collector isolation.

### Changed
- Updated the abbreviation checker agent guidance to read documents in 200-line chunks and to record occurrences through a tool while reading.
- Changed abbreviation scan output so the abbreviation catalogue no longer travels through the terminal response.
- Reworked abbreviation scan issue generation so rules report at most once per abbreviation and removed severity=NONE emitters.
- Updated the abbreviation scan skill documentation to reflect one issue per abbreviation at its first non-excluded occurrence.
- Rewrote abbreviation scan issue tests to exercise issue building at a higher level and to include volume and ignored-first-occurrence checks.

### Fixed
- Fixed abbreviation scanning silently truncating on long documents by paginating reads.
- Fixed abbreviation scanning reporting too many issues by collapsing reporting to at most one issue per abbreviation.


## [v1.0.13] - 2026-09-11

### Added
- Added MCP progress notifications to `run_workflow` every 30 seconds while a batch runs.
- Added upfront web-search consent checking for the MCP `run_workflow` tool, returning `approval_required` immediately when consent is missing.
- Added `retry_workflow_types` to the MCP `approval_required` response to instruct agents to retry with an exact workflow list.
- Added async helpers to read a project’s main and processed supporting file IDs from the file table.
- Added tests covering workflow runner gates, MCP tool payloads, file ID helpers, progress notifications, and workflow run detail serialization.

### Changed
- Replaced the Langfuse model-price catalog with the `genai-prices` dataset for workflow cost calculation.
- Changed workflow cost computation to require no network, cache, or staleness handling.
- Changed MCP `run_workflow` blocking execution to run its batch concurrently instead of sequentially.
- Changed workflows that need project file IDs to read them from the file table instead of a document-processing run state.
- Changed project payloads so `WorkflowRunDetail` emits the run row without duplicated `state_json` while keeping the hydrated `state`.
- Changed the Assessments tab so the rail stays mounted across assessment selections by rendering it from a layout.
- Changed the Assessments rail so the “Pipeline steps” section starts open when the selected assessment is a pipeline step.
- Changed the Assessments results pane to be keyed by run id so a new selection reads from the top.

### Fixed
- Fixed MCP `list_project_files` to serialize a file’s role as its value (e.g., `main`, `support`) instead of `FileRole.MAIN`.
- Fixed the Assessments tab rail collapsing and scroll position resetting when selecting an assessment.
- Fixed the Assessments tab so selecting a new assessment still resets the results pane scroll to the top.

### Security
- Bumped Next.js from 15.5.21 to 15.5.24 in `/frontend`, including security fixes noted in Next.js release notes.

### Removed
- Removed the Langfuse pricing catalog module used for workflow cost calculation.
- Removed tests for the deleted workflow cost catalog fetching/caching behavior.


## [v1.0.12] - 2026-09-08

### Added
- Added a "Sharing" topic to the in-app help center and linked to it from the share dialog.
- Added routable assessments tab URLs so `/projects/<id>/analyses/<workflow_type>` selects an assessment and `?run=<id>` selects a specific run in both project and share views.
- Added a "View full assessment report" link to every issue in the document explorer that opens the assessment run which raised it.
- Added a shared issue row used across the assessments tab results, the admin feedback sheet, and the Word add-in.

### Changed
- Changed the assessments tab selection to come from the route and query parameters instead of local component state.
- Changed the Word add-in to use the document explorer’s issues list and to select the paragraph in Word when opening a row or using "Select in document."
- Changed the assessments tab so read-only projects no longer offer "Mark resolved."
- Changed the admin feedback sheet to show issues as always-open, read-only rows with no cross link.
- Changed workflow issues list rendering to use the shared row with grouping by severity and one row open at a time.

### Fixed
- Fixed document explorer margin mode so the selected margin note stays level with its paragraph even when earlier paragraphs have dense notes.

### Removed
- Removed the old coloured `DocumentIssueCard` and its virtualized list.


## [v1.0.11] - 2026-09-08

### Added
- Added FastAPI streaming endpoints and supporting services to serve the `/chat` page from the Python backend, including models/skills listing, thread streaming, title generation, and attachment extraction.
- Added chat history persistence via the LangGraph checkpointer, including endpoints to read thread messages and files from the checkpointer and to delete checkpoints.
- Added rewriting of OpenAI internal `filecite` tokens into readable citation text in both streamed output and stored chat history.
- Added consent gates to replace the `human_approval` pseudo-workflow, including a new approvals table, an approval API endpoint, and exposure of gates on the workflow types endpoint.
- Added an "Ignore users" multi-select to the admin usage dashboard, including backend support for excluded user IDs, a default ignored-users endpoint, and frontend UI to manage the selection.

### Changed
- Changed the `/chat` page transport to use the Python backend while keeping the existing assistant-ui runtime, thread list, history, branching, and attachments behavior.
- Changed the chat model picker to offer only `gpt-5.6-terra`, `gpt-5.6-luna`, and `gpt-5.6-sol`, with Terra as the default.
- Changed the app layout so every page uses the v2 `AppBar`, retiring the old v1 Disclosure navigation for secondary routes.
- Changed chat UI runtime wiring to use checkpointed history plus the in-flight turn, and disabled edit/regenerate until checkpoint forking exists.
- Changed admin dashboard usage figures to exclude selected ignored users across all aggregates, with the selection seeded from a default ignore list when available.

### Removed
- Removed Next.js chat API routes, the bundled skills snapshot, and Vercel AI SDK dependencies from the chat implementation.
- Removed the `chat_messages` table and cleared `chat_threads` via migration as part of moving chat history into the LangGraph checkpointer.
- Removed the `ChatMessage` model and related service functions, and added `touch_thread` so a turn bumps `last_updated_at`.
- Removed the `human_approval` workflow and related runner behavior, including removal of `resume_workflow_run`.
- Removed the unused `ChunkWithIndex` Pydantic model and its remaining unused import.
- Removed the old v1 Disclosure nav from `ApplicationShell`, including its mobile hamburger panel and related profile dropdown mobile menu code.


## [v1.0.10] - 2026-09-04

### Added
- Added a `view_image` tool to let figure-sensitive deep-agent workflows view extracted document images.
- Added pagination for the project list and server-side title search.
- Added surfacing of agent messages in the eval transcript for the reference downloader.
- Added logging of fetch outcomes and support for `JINA_API_KEY` in the reference downloader.
- Added an issues empty state in the document explorer.
- Added a new "Skill Files" section to `CLAUDE.md`.

### Changed
- Enabled image viewing (opt-in) for the `figures_tables_check`, `results_extraction`, `inference_validation_v2`, and `recommendation_check` workflows, and wired it for Reviewer 2.
- Updated the simple deep agent to support a `view_images` flag (default off) and pass workflow context as runtime context.
- Updated the simple deep agent manifest base to forward a `view_images` class attribute.
- Updated skills with conditional guidance on when viewing images is worth doing, without naming the tool or URL scheme.
- Restyled the processing errors notice as a chrome banner.
- Moved the methodological-alignment workflow to run on the simple deep agent.
- Moved the references approval banner above the list and kept its button inline.
- Dropped a duplicated loading indicator in the document explorer.

### Fixed
- Fixed workflow cost pricing by pricing OpenAI snapshot names by their alias.

### Security
- Restricted `view_image` to serving only extracted images belonging to the running project to prevent cross-project reads.


## [v1.0.9] - 2026-09-03

### Added
- Added detailed per-reference and per-run logging for the reference downloader, including a tool-usage digest and clearer failure diagnostics.
- Added optional `JINA_API_KEY` support for authenticated requests to the Jina Reader hop, including documentation in `.env.template`.
- Added support in the simple deep agent framework to attach web search tools when a workflow declares `needs_web_search`, and to flow an `llm_timeout` setting to the agent.
- Added new unit tests for reference downloader tool usage and Jina auth, and new unit tests covering simple deep agent tool attachment and timeout override.
- Added/updated methodological alignment E2E evals to read `SimpleDeepAgentOutput` and validate report structure, citations, issue constraints, and dataset `min_issues`.

### Changed
- Changed Methodological Alignment to run on `SimpleDeepAgentManifest` using the `methodology-comparison` skill, producing line-anchored issues and a markdown report rendered by `SimpleDeepAgentResults`.
- Changed the reference downloader to emit INFO/WARNING logs for direct fetches, PDF saves, Jina fallback behavior, reads, and missing/empty file content, and to adjust the shared Postgres rate limiter based on whether `JINA_API_KEY` is set.
- Changed frontend routing/state mapping so Methodological Alignment uses `SimpleDeepAgentResults` and `SimpleDeepAgentState`, and regenerated generated API and skills outputs to reflect the workflow/skill changes.
- Changed workflow-cost pricing to retry model matching by stripping a trailing dated snapshot suffix when no Langfuse pricing entry exists for the reported snapshot name.

### Fixed
- Fixed workflow-cost calculation so dated OpenAI snapshot names are priced by their alias when Langfuse lacks a snapshot-specific entry, preventing empty cost breakdowns in that scenario.

### Removed
- Removed the old Methodological Alignment graph/state/nodes implementation and the two structured-output agents used by that workflow.
- Removed the `ReproducibilityCategory` enum and dropped the old methodological alignment state/config from workflow type unions.
- Removed the dedicated Methodological Alignment results component and removed six retired generated API schemas.


## [v1.0.8] - 2026-09-03

### Added
- Added server-side pagination and title search for the project list, with the frontend loading projects page by page as you scroll.
- Added `search`, `limit`, and `offset` query parameters to the projects list endpoint and updated its response to a paginated shape.
- Added paging and search coverage via a new integration test.

### Changed
- Changed the MCP `list_projects` tool to accept `search`, `limit`, and `offset` and to return `{total, items}` instead of an array.
- Changed project list ordering to be handled on the server by last activity first.
- Changed the frontend projects view to use infinite loading with a debounced search and a keyboard fallback "Load more" button.

### Fixed
- Fixed the References tab approval banner placement by moving it from the bottom of the list to directly under the toolbar and keeping its button inline.


## [v1.0.7] - 2026-09-02

### Added
- Persisted and surfaced reference fetcher agent messages in the reference downloader eval transcript.
- Added an optional `messages` field to `ReferenceFetchResult` in the generated frontend API types.

### Changed
- Updated the reference downloader workflow to keep and store messages returned during reference fetching instead of discarding them.
- Updated the reference downloader eval agent to move per-reference messages into the transcript while removing them from the scored JSON completion to keep it compact.


## [v1.0.6] - 2026-09-02

### Added
- Added an issues column empty state in the Document Explorer.

### Changed
- Restyled the “Unexpected processing errors occurred” notice on the Document Explorer tab as a full-width chrome banner.
- Removed duplicated per-tab loading indicators from the Document Explorer issue surfaces.
- Updated the Document Explorer header status line to show the issue count, falling back to “No issues.”
- Added an optional `collapseLabel` prop to `NewAssessmentButton` so its label can remain visible when reused outside the header.


## [v1.0.5] - 2026-09-01

### Added
- Images embedded in main documents are now extracted, stored as first-class file rows, and rendered in document viewers at the document’s intended size, including native Word charts and EMF/WMF metafiles.
- A new Help Center **Feedback** topic was added, and help links were added from the feedback privacy dialog and the project edit dialog.
- The v2 project header now includes a run activity indicator (with a popover list) and an in-header activity line to replace the floating progress toast.

### Changed
- The redesigned (“v2”) layout is now the default for the home page, projects list, and project view, and `/v2` routes were removed.
- Share pages now render the redesigned read-only project shell and use a shared shell status screen for loading and “link not found” states.
- Claim Reference Validation now reports the full citation resolution chain in its “Citation-to-file mapping” output.
- The Reproducibility Check (`results_extraction`) was moved off structured output onto the simple deep agent, and its eval was rebuilt to expand samples and metrics.

### Fixed
- Extracted DOCX figures now apply Word’s declared crop before being written to disk to prevent squashed or stretched rendering.
- The document explorer loading spinner no longer runs indefinitely while an approval gate is pending by using a gate-aware “active workflow” predicate.
- The workflow progress toast now remains visible while assessments are running even when an approval gate exists.
- v2 header notice banners and the share status badge were adjusted to remain legible and compact on narrow screens.

### Removed
- The classic (“v1”) pages, components, and the hidden Summary tab (and related routes) were deleted as part of making the redesigned layout the default.
- The v2 progress toast was removed in favor of the new header run indicator.

### Security
- A database constraint was added to enforce at most one MAIN document per (project, revision), surfacing violations as the existing 409 Conflict response.


## [v1.0.4] - 2026-09-01

### Added
- Added an admin-only usage dashboard at `/dashboard` with KPI, activity, assessment usage, health, and detail tables backed by `GET /api/admin/dashboard?days=N`.
- Added revision context to admin feedback, including revision fields in the admin feedback API and CSV export, and UI badges showing revision status.
- Added support to link an already-uploaded file to a reference.
- Added a client helper for the manual reference-file link.
- Added an option to step through findings from the document explorer toolbar.
- Added a redesigned project view under `/v2`, including a projects list and a home page for the redesigned layout.
- Added per-tab routing for project tabs.
- Added gating for web-search skills based on the user's consent.

### Changed
- Changed the default theme to light mode and disabled following the operating system color-scheme preference until the user toggles it.
- Changed the toast theming to use the resolved theme so it matches the page theme.
- Changed DOCX export to default downloads to regular comments.
- Changed the document explorer to float margin notes instead of growing the row.
- Changed deep agents to deliver reports and issues via tools.
- Changed internal inference validation to use the simple deep agent.
- Changed models so every agent runs on `gpt-5.6-terra`.
- Changed the Peer Review tab to be hidden behind Alpha features.

### Fixed
- Fixed admins being unable to see feedback on projects shared with them by making the feedback visible read-only where appropriate.
- Fixed workflow run cost not rendering in the assessments tab by upgrading the Langfuse SDK and hardening the price-catalog loader.
- Fixed feedback visibility and issue actions on older revisions, and surfaced which revision feedback was given on in admin feedback.
- Fixed project title not refreshing in place after editing it.
- Fixed CI by pinning pnpm and moving the frontend image to Node 22.
- Fixed `start_workflow` docstring by correcting the function name.
- Fixed workflows to stop surfacing retired workflows and to explain unreadable state.

### Security
- Restricted the new usage dashboard endpoint to admins only.
- Ensured web-search skills are gated on the user's consent.

### Removed
- Removed superseded v1 workflows and the citation suggester.
- Removed claim_extraction, citation_detection, and footnote_extraction workflows.
- Removed chunk_splitting and chunk-derived issue locations.
- Removed unreferenced modules and symbols left over after workflow removals.
- Removed five unreferenced frontend modules.

### Deprecated
- Stopped reporting missing supporting document issues in reference-file matching.


## [v1.0.3] - 2026-08-31

### Added
- Added a projects list at `/v2/projects` and a public v2 home page at `/v2` using the redesigned layout chrome.
- Added a previous/next stepper to the Document Explorer toolbar with a position count and keyboard shortcuts to navigate findings in document order.
- Added a “Web search” column and a “Capabilities that use web search” section to the capabilities skill documentation.

### Changed
- Changed margin-mode notes in the v2 Document Explorer to float over the margin column instead of growing the paragraph row.
- Changed web-search skills to ask for user consent before their first search and to stop if consent is refused.
- Changed backend skill prompt loading and deep-agent skill file mounting to strip interactive-only consent sections.
- Changed the frontend chat system prompt to include the web-search consent rule.
- Changed the frontend skills generation to keep consent sections for chat while dropping only the marker comments.
- Updated the README plugin section to note which checks ask for consent and why.

### Security
- Added a user-consent gate for skills that reach the internet before performing web search, URL fetch, or other web tool usage.

### Removed
- Removed `useRowNotes` from the v2 Document Explorer document view as part of the margin notes layout change.


## [v1.0.2] - 2026-08-30

### Added
- Added a redesigned v2 project view under `/v2/projects/[projectId]` with redesigned tabs for Document Explorer, References, Files, Assessments, and Peer Review, plus a header menu switch to toggle between classic and new layouts while preserving tab and URL hash.
- Added per-tab routes for the project view on both authenticated and shared views (with Document Explorer remaining at the root path to preserve existing links).
- Added a new eval API client helper `link_reference_file` wrapping `POST /api/project/{project_id}/references/{reference_id}/files`.
- Added `GET /api/workflows/{id}/raw-state` and a UI notice for unreadable workflow state that includes a “View raw data” expander.

### Changed
- Moved all agents from the `gpt-5.4-mini` / `gpt-5.4` / `gpt-5.5` stack to a single model, `gpt-5.6-terra`, and re-recorded `docs/eval-scores.md` against it while keeping the superseded numbers in a separate file.
- Updated web-search call sites to use a shared `web_search_tool(model)` helper instead of declaring `{"type": "web_search"}` inline.
- Hid the Peer Review tab, its route, and the reviewer-memo upload role unless the user has Alpha features enabled.
- Changed the DOCX download dialog to default to Regular comments and temporarily hid the Draft Detective add-in export option.
- Rebuilt Internal Inference Validation (`inference_validation_v2`) on the shared simple-deep-agent machinery while keeping its type, name, description, and three-pass + adjudicator behaviour.
- Refreshed eval documentation by re-recording `literature_review_v2` and re-recording seven eval rows previously scored before the tool-call refactor.
- Pinned pnpm in the frontend Docker image and moved the frontend base image to Node 22.

### Fixed
- Fixed project title edits to update the UI immediately by correcting the React Query cache update and invalidating the projects list query.
- Fixed document line-jump navigation so jumping to a document line scrolls the document pane from both entry points.
- Fixed workflow read/start behavior by filtering issues to workflow types that still have a manifest, removing orphan workflow enum members, and returning clearer status for absent vs schema-mismatched workflow state.
- Fixed an uncaught error path when starting removed-but-enum-valid workflow types and fixed revision creation to skip workflow type strings that are no longer enum members.

### Removed
- Removed reporting of `"Missing supporting document for reference"` issues from the reference file matching workflow.
- Removed `chunk_splitting` and the chunk-to-line-range machinery, along with related dependencies and documentation references.
- Removed superseded v1 workflows (`literature_review`, `live_reports`, `advocacy_tone`, `claim_reference_validation`, `reference_validation`) and the deprecated `citation_suggester`, plus related agents and eval content.
- Removed `claim_extraction`, `citation_detection`, and `footnote_extraction` workflows and related agents, models, and helpers.
- Deleted unreferenced backend symbols and frontend utilities left behind by workflow and module removals.
- Deleted five unreferenced frontend modules as a dead-code sweep after the workflow-removal series.


## [v1.0.1] - 2026-08-25

### Added
- Added `POST /api/project/{project_id}/references/{reference_id}/files` to link an already-uploaded supporting file in a project to an extracted reference as a `MANUAL_UPLOAD` match.
- Added `LinkReferenceFileRequest` and `LinkReferenceFileResponse` models.

### Changed
- Regenerated `frontend/lib/generated-api/*` via `pnpm run openapi-generate` after the API change.
- Refactored Markdown-producing deep agents to deliver reports via file-based report delivery and a validated per-run `report_issue` tool.
- Migrated six simple deep-agent workflows, the About This validators, and Reviewer 2 to the new report/issue delivery approach, with Reviewer 2 now writing `/peer-review.md` and `/rebuttal.md`.
- Clarified the Literature Review eval boundary between local implementation notes and empirical user-outcome claims, including a positive counterexample.

### Fixed
- Fixed a docstring in `evals_inspectai/common/api_client.py` to reference `start_workflow_types` instead of the non-existent `start_workflow_by_type`.
- Updated the new reference-file linking endpoint to return 404 when the file is not a `SUPPORT` file of the project's current revision and to map unknown reference or extraction-not-yet-run cases to 409.


## [v1.0.0] - 2026-08-24

### Added
- Added end-to-end evaluation suites for two `review-assistant` workflows: Revision-Planning Summary and Reviewer Coverage Report.
- Added `GET /api/workflow-types/recent-selection` to return a user’s recently used assessment selection for the new-project wizard.
- Added persisted workflow error diagnostics, including an error details payload with traceback, raw LLM output, and response metadata.
- Added a Teams conversation checkpointer backed by Postgres so one Teams thread maps to one persisted LangGraph thread.
- Added UI support to show assessment findings in the Assessments tab, including issue-count indicators and a generic issues-based results view for workflows without a custom view.

### Changed
- Changed `review-assistant` outputs to lead with a decision-grade first-page summary and demote verbatim memo detail behind a page break (with response memos explicitly exempted from the two-part layout).
- Changed `review-assistant` workflows to deliver HTML reports by writing to `/report.html` instead of using structured output, without changing workflow state, the API, or the frontend rendering contract.
- Changed e2e evals to run through the app’s endpoints (create project, TUS upload, start workflows) instead of `POST /api/start-analysis`.
- Changed the new-project wizard to pre-select recommended assessments and use a more compact, two-column assessment picker with Select all / Deselect all.
- Changed the new-project wizard to pre-check assessments based on the user’s most recent project, with first-time users falling back to the previous default set.
- Changed the user-facing label for experimental workflows and features from “Beta” to “Alpha” (display strings only).
- Changed Teams handling so each turn re-reads the document from SharePoint as the current asker, while persisting the conversation thread state.

### Fixed
- Fixed a response-model bug on `/api/workflows/start-multiple` surfaced by the new peer-review e2e eval suites.
- Fixed loss of completed work when provider-truncated structured output caused parsing failures by salvaging complete items from partial JSON fragments.
- Fixed a SharePoint tool bug where a document with no comments could leave a previous document’s `/comments.md` in place.
- Fixed frontend workflow status display so completed runs with recovered (warning) errors are not always shown as “Failed.”

### Removed
- Removed the “Help us understand your context” step from project creation and removed the `domain` and `target_audience` fields across the API, services, workflow config, database columns, prompts, tests, and frontend UI.
- Removed `POST /api/start-analysis` and deleted code used only by that endpoint, leaving TUS as the only upload path.
- Removed the deprecated “Research & Writing Assistant” category to hide Literature Review and Live Reports from Draft Detective UI surfaces while keeping the workflows registered and runnable by type.
- Removed the QA Screener flag and related backend filtering used only to render a badge.
- Removed Literature Review and Live Reports from the generated frontend skills bundle and related UI surfaces (slash-command menu, skill catalogue, and `load_skill` reachability).


## [v0.5.47] - 2026-08-11

### Added
- Added a Teams bot that can answer questions about a Word document when mentioned in a channel or chat, loading the document from SharePoint read-only.
- Added Teams SSO delegated document reading so the Teams bot reads documents as the requesting user and refuses documents the user cannot open.
- Added a Peer Review Assistant with reviewer memos, response memos, and a consolidated coverage report rendered as HTML reports with a Download PDF button.
- Added a Peer Review tab that runs the full review-assistant cycle in four steps and allows attaching reviewer memos to the specific draft they reviewed.
- Added a standalone authenticated chat page at `/chat` with DB-persisted threads, attachments (PDF/DOCX), slash-command access to repo skills, a chain-of-thought UI, and a read-only document panel.
- Added DOCX/PDF export for the SimpleDeepAgent “Report” output via a reusable Markdown download component.
- Added support in the Files tab to list and download every main-document revision, with the latest marked as current.

### Changed
- Changed the Teams bot sign-in flow to use the SDK’s `AgentApplication` + `Authorization`, with new Teams user auth configuration options.
- Changed the Teams bot packaging to include `token.botframework.com` in `validDomains`.
- Changed peer-review workflows so they no longer auto-rerun on new revision creation.
- Changed the workflow picker behavior so peer-review workflows are kept out of the assessment picker while remaining registered for historical runs.
- Changed the MCP `list_files` tool to return all files including every main-document revision.
- Updated `@hey-api/openapi-ts` to 0.99.0, regenerated the frontend API client, and adapted the config to the new API.
- Updated dependencies: `dompurify` to 3.4.13, `langgraph-checkpoint-postgres` to 3.1.1, `cryptography` to 50.0.0, `aiohttp` to 3.14.3, `next-auth` to 5.0.0-beta.32, `next` to 15.5.21, `pyasn1` to 0.6.4, `pillow` to 12.3.0, `nltk` to 3.10.0, `soupsieve` to 2.8.4, and `minimatch` to 9.0.9.
- Updated documentation by removing the legacy `advocacy_tone` (v1) row from the eval scores table and reconciling derived figures.

### Fixed
- Fixed a trap where reviewer memos could be attached to the wrong revision, which could silently break comparison workflows.
- Fixed a bug where blocked peer-review runs could appear as successful results due to an indistinguishable guard message.
- Fixed a SimpleDeepAgent DOCX export issue where multi-line blockquotes lost line breaks.
- Fixed a Replace main document dialog overflow issue caused by long filenames.
- Fixed a workflow selector count bug where workflows absent from every category inflated the selected count.

### Security
- Improved Teams bot document access by supporting delegated reading via Teams SSO so Graph applies the requesting user’s permissions.
- Updated `next` to 15.5.21, which includes multiple security fixes.
- Updated `next-auth` to 5.0.0-beta.32, which picks up `@auth/core` security fixes and fixes auth checks failing open on provider configuration errors.
- Updated `cryptography` to 50.0.0, which includes a security issue fix (CVE-2026-69247).
- Updated `pyasn1` to 0.6.4, a security release addressing multiple CVEs (CVE-2026-59884, CVE-2026-59885, CVE-2026-59886).

### Deprecated
- Deprecated the MCP WebSocket transport and the experimental tasks API by updating `mcp` to 1.28.1.

### Removed
- Removed the legacy `advocacy_tone` (v1) entry from `docs/eval-scores.md`.
- Removed the `peer_review_assistant` workflow category.


## [v0.5.46] - 2026-07-10

### Added
- Added InspectAI end-to-end eval suites for Methodological Alignment, Reproducibility Check (`results_extraction`), and Reviewer 2.
- Added `docs/eval-scores.md` to track current Inspect AI eval numbers for every end-to-end eval and link to raw run logs.
- Added 18 raw Inspect log files under `docs/evals/*.eval` linked from the eval scores report.
- Updated `README.md` with a “Three ways to use Draft Detective” section covering Claude Code plugin/skills, MCP server, and web app usage.
- Expanded `README.md` “What it checks” with short descriptions per check in the app’s display order.
- Updated `ABOUT.md` to include Recommendation Check and About This.
- Updated `docs/index.md` to include missing current analyses: Recommendation Check, Reviewer 2, Document Contents, Figures & Tables Check, and Abbreviation Scan.

### Changed
- Completed migration of workflow state off the LangGraph checkpointer onto `workflow_runs.state_json`, making `state_json` the single source of truth.
- Changed workflow run creation so each new run gets a fresh thread id and can seed prior state via `prior_self_state`.
- Updated `evals_inspectai/README.md`, `DEVELOPMENT.md`, and `CLAUDE.md` to reflect an e2e-only eval layout and remove internal-eval documentation.
- Refreshed `README.md`, `ABOUT.md`, and `docs/index.md` to remove the obsolete “QA Screener vs regular workflow” separation and align with current workflows.

### Fixed
- Fixed the History thread-reuse bug by replacing cross-run thread reuse with a fresh thread id per run plus explicit prior-state seeding.
- Fixed a stale-read issue where cancelled/edited runs showed pre-cleanup state via the checkpointer by migrating remaining readers to `read_workflow_run_state` loaded with `include_state=True`.
- Corrected the Reviewer 2 eval rubric `target_answer` to match `skills/reviewer-2/SKILL.md`.

### Security
- Scanned the added eval logs for secrets (including `.env` values, model API keys, JWTs, and `Authorization` headers) and found zero matches.

### Removed
- Removed the `evals_inspectai/internal/` eval tree in favor of e2e-only coverage.
- Removed the LangGraph checkpointer entirely (code and infrastructure) after completing the `state_json` cutover.
- Removed the deprecated Citation Suggester from `ABOUT.md`.


## [v0.5.45] - 2026-07-06

### Added
- Added a committed `ABOUT.md` file and a new public `GET /api/about` endpoint to serve About-page content.
- Added new skills: `citation-support`, `abbreviation-extraction`, `abbreviation-scan`, `about-this-preface`, and `about-this-authors`.
- Added new evaluation samples for `advocacy_tone_v2` and updated citation-validation eval datasets/scorers to use the new evidence-alignment labels.
- Added unit tests covering About-page content reading and new/updated skill-based agents and skill loading.

### Changed
- Updated the Advocacy & Tone check to flag standalone imperative/normative words (Urgent, Requires, Must, Critical, Essential, Ensure/ensuring) under the existing “Advocacy Language Detected” title with in-context carve-outs.
- Migrated `claim_reference_validation_v2` citation validation from the 6-category `TruthfulnessLabel` taxonomy to the four-value `EvidenceAlignmentLevel` taxonomy.
- Converted `claim_reference_validation_v2` substantiation judgment into the `citation-support` skill and updated the citation validator to load its prompt from the skill plus environment guidance.
- Converted `abbreviation_scan_v2` into two portable skills while keeping the backend deterministic compliance engine intact, and updated the abbreviation checker to load its extraction prompt from the new skill.
- Moved About-page content from `app_configs` to `ABOUT.md`, and updated the frontend About page to fetch from the new API endpoint.
- Stopped customizing `about_this_ger` and `advocacy_tone_v2` via `app_configs` and switched them to use skill files as the single source of truth.

### Removed
- Removed the admin “App Settings” (`/settings`) nav link from the profile dropdown (desktop and mobile).
- Deleted `lib/config_keys/about_page.py` after moving its content to `ABOUT.md`.
- Deleted the `advocacy_tone_v2` custom config-injection node and related config keys, and removed the `about_this_ger` config keys.
- Deleted the `advocacy_tone_v2` node/config unit test after removing the node/config.


## [v0.5.44] - 2026-06-29

### Added
- Added a richer RAND-aligned truthfulness taxonomy and an `addresses_specific_claim` gate to `claim_reference_validation_v2`.
- Added a cross-project document-summary cache that reuses prior summaries for identical files by `content_hash`.
- Added a manual reference-link helper that links the sole reference to the sole supporting file when a project has exactly one of each and they’re unmatched.
- Added `gpt-4.1` to the model registry.
- Added deployment-configurable settings for `advocacy_tone_v2` via an `app_configs` text key (`advocacy_tone_v2.config`) editable in the Application Settings UI.
- Added new portable skills: `advocacy-tone`, `reference-extraction`, `reproducibility-check`, `methodology-extraction`, `methodology-comparison`, `literature-review`, and `live-reports`.
- Added/updated evals and datasets for `claim_reference_validation_v2` and added an e2e task + dataset for `advocacy_tone_v2`.

### Changed
- Changed `claim_reference_validation_v2` agent output and persisted state to use `truthfulness_label`, keeping deprecated `evidence_alignment` optional for backward compatibility and rendering legacy runs via a fallback.
- Changed `claim_verifier` so `evidence_alignment` is optional and shares taxonomy types.
- Changed `reference_extraction` so `ReferenceExtractorV2Agent` loads its system prompt from the `reference-extraction` skill and appends backend-only environment guidance.
- Changed `results_extraction` so `ResultsExtractorAgent` loads its prompt from the `reproducibility-check` skill and appends the document as a plain `HumanMessage`.
- Changed `methodological_alignment` so both agent prompts load from composed skills and append per-run inputs as plain `HumanMessage`.
- Changed `literature_review_v2` and `live_reports_v2` nodes to load portable skills and append per-run inputs (extracted bibliography and publication date), with backend system prompts owning the output contract.
- Changed `advocacy_tone` by replacing the old workflow with `advocacy_tone_v2`, a `SimpleDeepAgent` driven by the `advocacy-tone` skill, while keeping v1 registered so old projects still load.
- Changed the eval client to accept `Path` supporting files and forward an optional `publication_date`.
- Regenerated frontend API types and wired the new `ADVOCACY_TONE_V2` workflow type in the frontend.

### Fixed
- Fixed the dominant `claim_reference_validation_v2` labeling error by forcing `false_not_in_text` when a source does not address the claim’s specific assertion.

### Removed
- Removed legacy `subjectivity_threshold` and `context_k` fields from `advocacy_tone_v2` customization.


## [v0.5.43] - 2026-06-22

### Added
- Added a v2 Literature Review workflow using the simple deep agent pattern that returns `report_markdown` plus issues and is now the version offered in the workflow picker.
- Added a v2 Live Reports workflow using the simple deep agent pattern that returns `report_markdown` plus issues and is now the version offered in the workflow picker.
- Added a standalone, user-invocable `reference-download` skill and broadened the entry-point router skill to surface it.
- Added new end-to-end Inspect AI evals for `literature_review_v2` and `live_reports_v2`.

### Changed
- Updated `SimpleDeepAgent` to accept an optional `tools` argument forwarded to `create_deep_agent`.
- Renamed `skills/assessments/` to `skills/capabilities/` and updated the router to list “Assessments” and “Reference tools”.
- Regenerated the generated API to include new enum values for `literature_review_v2` and `live_reports_v2`.
- Updated `upload_and_start_analysis` to accept an optional `publication_date` argument forwarded to `/api/start-analysis`.

### Security
- Bumped pyjwt from 2.12.0 to 2.13.0.
- Bumped pydantic-settings from 2.12.0 to 2.14.2.
- Bumped cryptography from 46.0.7 to 48.0.1.

### Deprecated
- Hid the deprecated Citation Suggester workflow from the workflow selection picker.

### Removed
- Removed v1 Literature Review from the workflow picker while keeping it registered for existing runs.
- Removed v1 Live Reports from the workflow picker while keeping it registered for existing runs.

### Fixed
- Bumped aiohttp from 3.14.0 to 3.14.1.
- Bumped starlette from 1.0.1 to 1.3.1.
- Bumped python-multipart from 0.0.27 to 0.0.31.
- Bumped langchain from 1.2.15 to 1.3.9.
- Bumped langchain-anthropic from 1.4.0 to 1.4.6.
- Bumped langsmith from 0.8.0 to 0.8.18.


## [v0.5.42] - 2026-06-15

### Added
- Added Tier 1 assessment skills under `skills/` for figures/tables checks, document contents checks, and recommendation checks.
- Added new `GET /api/workflow-types/duration-estimates?project_id=` endpoint to provide median run-duration estimates per workflow type.
- Added a frontend duration-estimates hook and UI helpers to display `~X min` / `~X hr` badges in the assessment pickers.
- Added new skills `skills/reviewer-2/SKILL.md` and `skills/inference-validation/SKILL.md`.
- Added unit tests for skill prompt loading and manifest prompt resolution.

### Changed
- Renamed the Claude plugin from `skills` to `draft-detective` and updated marketplace metadata and keywords.
- Updated Tier 1 assessment workflow manifests to reference skill files as the single source of truth instead of embedding duplicated prompt text.
- Moved and generalized the skill prompt loader so any agent can source its prompt from a skill.
- Updated `reviewer_2` to load its system prompt from the new `reviewer-2` skill.
- Redesigned the inference validation workflow into a single deep agent that fans out to detection sub-agents and consolidates via a separate adjudicator sub-agent, driven by the `inference-validation` skill.
- Added the `aiotools` dependency and regenerated the generated API client for the new endpoint.

### Removed
- Removed the embedded `_USER_PROMPT` blocks from the Tier 1 workflow manifests in favor of skill references.
- Removed the old inference validation v2 multi-node workflow files and reduced `inference_synthesizer` to consolidated data contracts (agent class removed).


## [v0.5.41] - 2026-06-11

### Added
- Added backend unit test coverage reporting in CI, generating a branch-aware Cobertura XML report and uploading it to Codecov.
- Added support in the Figures & Tables Check for section/appendix-prefixed numbering schemes (e.g., `A.1`, `3.1`) as consistent formats.
- Added new eval dataset samples for the Figures & Tables Check to cover the updated numbering rules.
- Added a regression unit test ensuring per-run workflow state is read from `state_json` even when runs share a `langgraph_thread_id`.

### Changed
- Changed workflow run state reads to use the per-run `state_json` column while keeping dual-writes unchanged.
- Changed workflow run query APIs to support opt-in inclusion of state to avoid loading large payloads on hot paths.
- Changed the results header UI to render the revision switcher inside the analysis options menu and align its height with surrounding controls.
- Changed the results UI to make “Download DOCX” a permanent button next to the sharing badge and hide the overflow menu for read-only users.

### Fixed
- Fixed a History UI issue where re-runs sharing a `langgraph_thread_id` could show the same latest thread state by reading per-run state from `state_json`.
- Fixed a false positive in the Figures & Tables Check that incorrectly flagged appendix/section-prefixed numbering as mixed formats.


## [v0.5.40] - 2026-06-08

### Added
- Added a per-workflow `max_concurrency` override so individual workflows can cap concurrency independently of the global default.
- Set Reference Error Checker (`reference_validation_v2`) to use `max_concurrency = 20`.

### Changed
- Updated DOCX export so Word comments include the suggested action and long description when present, in addition to the existing title and short description.
- Bumped aiohttp from 3.13.4 to 3.14.0.
- Bumped starlette from 0.50.0 to 1.0.1.

### Fixed
- Fixed restarting a cancelled assessment so it re-runs a cancelled/failed Reference Extraction prerequisite instead of silently reverting to cancelled.


## [v0.5.39] - 2026-05-28

### Fixed
- Added a timeout to the Langfuse pricing fetch to prevent project loads from hanging indefinitely when the Langfuse API is unreachable.


## [v0.5.38] - 2026-05-25

### Changed
- Updated beta flags so Claim Reference Validation V2 is no longer marked beta and Recommendation Check is marked beta.
- Bumped flatted from 3.3.3 to 3.4.2 in /frontend.
- Bumped tar from 7.4.3 to 7.5.15 in /frontend.
- Bumped defu from 6.1.4 to 6.1.7 in /frontend.
- Bumped idna from 3.11 to 3.15.


## [v0.5.37] - 2026-05-18

### Added
- Added a new Recommendation Check workflow under Substantive Review to verify whether document recommendations are supported by findings in the same document.
- Added estimated USD cost display for each workflow run in the analyses tab, including a hover breakdown by bucket and model.
- Added an “LLM calls” row to the workflow-run cost tooltip showing total priced LLM calls and average cost per call when a run has more than one.
- Added self-healing for stuck workflow runs via workflow-level timeouts, bounded dependency waits, a heartbeat-driven reaper, and a FAILED status surfaced in the UI.
- Added a unified consent-gate framework for MCP workflows, including web-access consent via a new `approve_web_search` parameter on the `run_workflow` tool.
- Added new Inspect AI e2e eval suites for About This (GER), Advocacy & Tone, and Inference Validation.

### Changed
- Renamed the project from “AI Reviewer” to “Draft Detective” across user-facing labels, documentation, package names, and GitHub URLs.
- Refactored reference-validation to load its procedure from `skills/reference-validation/SKILL.md` at runtime and use `deepagents.create_deep_agent`.
- Refactored the MCP implementation by splitting `lib/api/mcp.py` into a namespace package of focused modules with no behavior changes.
- Updated AgentMessagesDialog message conversion to use `useExternalMessageConverter` instead of an inline `convertMessage` callback.
- Dual-wrote workflow state to a new `workflow_runs.state_json` JSONB column, mirrored out-of-band state mutations to keep it in sync, and shipped a one-shot backfill script.
- Bumped langchain-core from 1.2.31 to 1.3.3.
- Bumped urllib3 from 2.6.3 to 2.7.0.
- Bumped next from 15.5.15 to 15.5.18 in /frontend.
- Bumped langsmith from 0.7.31 to 0.8.0.
- Bumped authlib from 1.6.11 to 1.6.12.
- Bumped devalue from 5.4.2 to 5.8.1 in /frontend.
- Bumped mako from 1.3.11 to 1.3.12.
- Bumped python-multipart from 0.0.26 to 0.0.27.
- Bumped uuid from 13.0.0 to 14.0.0 in /frontend.

### Fixed
- Fixed workflow state serialization for several workflow types to tolerate raw dict items in addition to BaseMessage when writing `state_json`.

### Security
- Updated next to 15.5.18 in /frontend to include security fixes.
- Updated urllib3 to 2.7.0, which includes high-severity security issue fixes.
- Updated authlib to 1.6.12 to fix redirecting to an unvalidated `redirect_uri` on `InvalidScopeError` in OpenID grants.
- Updated mako to 1.3.12 to fix a Windows directory traversal bypass in TemplateLookup.
- Updated uuid to 14.0.0 in /frontend, which includes a security fix for out-of-bounds writes when an invalid offset is provided.

### Removed
- Removed the inline ~85-line reference-validation procedure from the agent system prompt in favor of loading it from the skill file at runtime.


## [v0.5.36] - 2026-05-18

### Added
- Added a new pypdfium2-based PDF converter and a dispatcher option to select `converter="pypdfium"`.
- Added the `pypdfium2>=5.6.0` dependency.

### Changed
- Routed supporting-document PDFs through pypdfium2 instead of markitdown based on file role (`FileRole.MAIN` vs `FileRole.SUPPORT`).
- Updated markdown conversion functions to accept a `role: FileRole` argument and choose the converter based on role and extension.
- Updated the document processing workflow to pass `FileRole.MAIN` for the main file and `FileRole.SUPPORT` for supporting files.
- Kept the main document on markitdown and continued routing non-PDF supporting files through markitdown.

### Fixed
- Fixed an out-of-memory issue when converting large supporting PDFs to markdown that was killing the production worker mid-batch on reference-heavy projects.
- Fixed PDFium concurrency-related `Failed to load page` errors by serializing PDFium calls.
- Fixed downstream substring matching issues caused by Unicode noncharacters emitted during PDF text extraction by stripping them.


## [v0.5.35] - 2026-05-08

### Fixed
- Made markdown conversion in the `document_processing` workflow resilient to per-file failures so supporting document conversion errors no longer abort the entire workflow.

### Changed
- Converted the main document first and kept it as the only conversion that can hard-fail the workflow.
- Reduced supporting-file conversion concurrency from 10 to 4 to relieve memory pressure during conversion.
- Persisted each file’s markdown to the DB immediately during conversion to allow resuming from already-converted files after worker restarts.
- Recorded supporting-file conversion failures as `WorkflowError` entries on `state.errors` including the file name and file ID for UI surfacing.

### Removed
- Removed the `_persist_markdown_artifacts` and `_convert_to_markdown_task` helpers from the markdown conversion node.


## [v0.5.34] - 2026-05-04

### Added
- Added `reference_validation_v2` with red/yellow/green severity tiers and refined field-match rules, defaulting the v2 agent to `gpt-5.5`.
- Added a dark mode option with a profile-dropdown toggle that follows OS preference by default and persists user overrides via `next-themes`.
- Added MCP support for human-approval workflows via an `approve_human_steps` argument to the `run_workflow` tool.
- Added Inspect AI evals (internal and e2e) for `claim_reference_validation_v2`, sharing a single dataset file.
- Added a canonical optional `suggested_action` (markdown) field to every issue emitted by analysis workflows and surfaced it in the issue card UI.
- Added tabbed MCP install instructions for Claude Code, Codex, and Opencode, plus a "How to use" section with sample prompts.

### Changed
- Made identifiers always optional in reference validation, broadened author acceptance to include institutional names, and accepted any published edition year for books/book chapters within existing tolerance.
- Upgraded most agents to `gpt-5.4`, bumped `SimpleDeepAgent` to `gpt-5.5`, switched `DocumentChunker` to `gpt-5.4-mini`, and removed unused legacy model entries from the registry.
- Made the `reference_downloader` workflow’s `references` input optional and defaulted it to all extracted references without a matched supporting file when omitted.
- Moved the "View on GitHub" link into a combined bottom-right version + GitHub badge and linked the version label to the changelog.
- Marked the Reproducibility Check workflow as beta so the UI shows the Beta badge and tooltip.
- Removed the user-facing list of available MCP tool names from the `/mcp` page.

### Fixed
- Fixed e2e eval solver timeouts so they are recorded as sample errors instead of crashing the eval, and allowed e2e evals to continue when up to 20% of samples fail.
- Fixed CI permissions by granting the `claude-review` workflow write access to pull requests and issues.

### Removed
- Removed the orphan `inference_validation` v1 enum value and its frontend icon mapping.
- Removed the legacy `tests/evals/llm/` eval test suite and its supporting backend instrumentation and frontend `/evals` viewer.


## [v0.5.33] - 2026-04-27

### Added
- Added 3 new eval cases to the reference validation dataset to improve coverage of real-world reference types.
- Added nullable `start_line` / `end_line` columns for issues and included `start_line` / `end_line` in `DocumentIssue` (including in the hash ID).
- Added a `find_line_range_by_chunks` helper to `lib/services/chunk_line_matcher.py`.
- Added a new `DocumentMarkdownRenderer` for rendering full markdown and highlighting blocks by `[start_line, end_line]` overlap.
- Added a new `lib/services/docx/paragraph_line_mapper.py` and new tests including `test_issue_persistence_resolve_location.py` and `test_paragraph_line_mapper.py`.
- Added a backend CI `typecheck` job that runs `uv run mypy .` on PRs.

### Changed
- Stopped auto-triggering chunk splitting on project creation and main-document replacement in the frontend.
- Migrated document rendering, issue location, and Word export from chunk indices to line ranges.
- Updated issue persistence to resolve and persist both line ranges and chunk indices for every issue.
- Updated project and issues APIs to expose `start_line` / `end_line` and to serve the main-document markdown for the explorer.
- Updated multiple workflows to emit line ranges where natively available and drop redundant in-workflow conversion to chunk indices.
- Migrated docx export to locate issues by paragraph-marker-derived line ranges and updated the MCP `export_project_docx` tool to the new generator.
- Dropped the docx export cache layer and collapsed docx generation to a single `generate_docx` that always regenerates with a unique UUID filename.
- Renamed `lib/workflows/simple_deep_agent/types.py` to `agent_types.py` and updated 5 import sites.
- Bumped `uuid` from 13.0.0 to 14.0.0 in `/frontend`.
- Bumped `lxml` from 6.0.2 to 6.1.0.
- Bumped `python-dotenv` from 1.2.1 to 1.2.2.
- Updated mypy configuration and dev dependencies, and ignored `.mypy_cache/` in `.gitignore`.

### Fixed
- Completed incremental mypy cleanup from 273 errors in 78 files to `Success: no issues found in 342 source files`.
- Switched required secret loading in `lib/config/env.py` from `os.getenv()` to `os.environ[...]` so it fails earlier with a clearer error.
- Fixed agents calling a non-existent `PromptValue.text` attribute by switching to `PromptValue.to_string()` in 6 agents.
- Fixed `ValidatedDocument` in `lib/agents/models.py` by replacing an impossible `Field(default_factory=DocumentMetadata)` and simplifying `__init__` branching.
- Fixed a `File` name collision in `lib/api/mcp.py` exposed by adding a type-annotated revision map.
- Split several SQLAlchemy `stmt` variables into named-per-query variables to avoid reassignment across different `Select[tuple[...]]` types.

### Security
- Updated `lxml` to 6.1.0, which fixes a possible external entity injection (XXE) vulnerability in `iterparse()` and `ETCompatXMLParser`.
- Updated `uuid` to 14.0.0, which fixes GHSA-w5hq-g745-h8pq involving out-of-bounds writes when an invalid offset is provided.

### Removed
- Removed the now-unused `useResultsCalculations` hook from the frontend.
- Removed the chunk-based `DocumentReconstructor` and deleted now-unused chunk-based frontend components and the docx export cache layer.
- Removed `lib/services/docx/chunk_mapper.py`.
- Deleted dead or broken backend code including `lib/workflows/chunk_iterator.py`, `lib/services/llm_text_splitter.py`, `lib/database_utils.py`, `lib/agents/reference_matcher.py`, `lib/agents/claim_needs_substantiation_checker.py` (and its eval + dataset), and `lib/agents/section_classifier.py`.


## [v0.5.32] - 2026-04-21

### Added
- Added a Claim Reference Validation V2 workflow that uses a single tool-equipped agent per document section to validate citations.
- Added caching for `HUMAN_APPROVAL` so projects with a prior approved run on any revision auto-complete subsequent runs.
- Added a Postgres-backed, Fernet-encrypted OAuth `client_storage` for MCP Google and Azure providers to support multi-pod deployments.
- Added a helper to detect whether a workflow run has completed on any revision.
- Added cleanup orchestration for project file deletion that also unlinks reference matches and clears related ReferenceDownloader fetch results.

### Changed
- Changed the workflow-type selector to honor the category ordering defined in `categories.py` regardless of experimental status.
- Changed the References tab fetch-results visibility rule to show whenever a fetch was attempted except for manual uploads.
- Changed assessment naming and descriptions to use plain language, including renaming the “Technical Compliance” category to “Editorial and Style Review” and renaming several assessments.
- Changed frontend user-facing terminology from “analysis/analyses” to “assessment/assessments” and from “experimental” to “beta,” and updated the homepage title and intro copy.
- Bumped `langsmith` from 0.6.6 to 0.7.31.
- Bumped `langchain-text-splitters` from 1.1.1 to 1.1.2.
- Bumped `langchain-openai` from 1.1.12 to 1.1.14.
- Bumped `mako` from 1.3.10 to 1.3.11.
- Bumped `authlib` from 1.6.9 to 1.6.11.

### Fixed
- Fixed ReferenceDownloader subset fetch runs wiping prior fetch results so previously stored outcomes are preserved.
- Fixed failed fetch-from-web outcomes being hidden in the References tab due to fetch-results visibility rules.
- Fixed stale ReferenceDownloader “Source Found” indicators after an auto-fetched file is manually removed.
- Fixed MCP re-auth hanging on repeat use in multi-pod deployments by persisting OAuth state in Postgres.
- Fixed doc explorer sidebar loading UI by replacing empty skeleton cards with a spinner and tooltip next to the issue count.

### Security
- Updated `authlib` to 1.6.11, including a fix for a CSRF vulnerability in the Starlette OAuth client when a cache is configured.
- Updated `mako` to 1.3.11, including a fix for a directory traversal bypass in `TemplateLookup` with double-slash URI prefixes.


## [v0.5.31] - 2026-04-17

### Added
- Added `MODEL_API_KEYS` env var (JSON dict) to assign a specific API key per model name, with per-model key fallback when no user-provided key exists.
- Added `get_model_api_key()` helper and 7 unit tests for per-model API key resolution.
- Added `.claude/launch.json` to configure backend and frontend dev server launch with auto port assignment.
- Added `.worktreeinclude` to specify env files copied into Claude worktrees.
- Added 17 new test cases to the reference validation eval dataset and introduced an optional `note` field for some cases.

### Changed
- Rewrote the reference validator agent’s system prompt as a clear six-step procedure with targeted rules for common failure modes.
- Updated `dev.py` to read `PORT` from an environment variable.
- Updated `.gitignore` to exclude Claude worktree/project artifacts and use `settings.local.json` instead of `settings.json`.
- Bumped default `RATE_LIMITER_CHECK_EVERY_N_SECONDS` from `0.2` to `0.25`.
- Bumped `python-multipart` from `0.0.22` to `0.0.26`.
- Experimental analysis types are now shown automatically for users who have opted into experimental features via profile settings.

### Fixed
- Capped DB pool pressure in the Postgres rate limiter by adding a per-`bucket_key` in-process `asyncio.Lock` around `PostgresRateLimiter._aconsume`.

### Removed
- Removed the "Show experimental" checkbox toggle from the analysis type selection UI.
- Removed the `AGENTS.md` symlink that pointed to `CLAUDE.md`.


## [v0.5.30] - 2026-04-15

### Added
- Added a `WorkflowCompletionError` and a `check_workflow_errors()` utility to surface workflow completion errors as sample errors in Inspect AI evals.
- Added tests covering Azure Entra ID upstream claims scenarios for MCP email/name resolution.
- Added tests to ensure `VectorStoreService` uses a shared SQLAlchemy async engine and that multiple instances share one engine.
- Added tests for the checkpointer pool behavior, including concurrency and reopen/close scenarios.

### Changed
- Updated LangChain ecosystem packages and Langfuse to newer versions.
- Bumped pytest from 9.0.2 to 9.0.3.
- Bumped pillow from 12.1.1 to 12.2.0.
- Updated `VectorStoreService` to reuse the shared SQLAlchemy `async_engine` and changed its constructor to take only `openai_api_key`.
- Changed the langgraph checkpointer to use a bounded module-level psycopg pool and added explicit SQLAlchemy engine pool caps (`pool_size=8`, `max_overflow=3`).
- Updated FastAPI lifespan shutdown to close the checkpointer pool.

### Fixed
- Fixed MCP auth crashes for Azure Entra ID users by falling back to `upstream_claims` for email/name resolution and validating email format.
- Fixed incorrect entries in the `reference_validation` eval dataset (including expected values) and corrected the internal eval dataset file path (`.jsonl` to `.json`).
- Fixed eval behavior so workflow completion errors (e.g., rate limits/timeouts) are recorded as errors instead of being scored as incorrect. 

### Security
- Updated dependencies including LangChain ecosystem packages and Langfuse for security-related upgrades.
- Updated pytest to 9.0.3, which includes a fix for use of an insecure temporary directory (CVE-2025-71176).


## [v0.5.29] - 2026-04-13

### Added
- Added a multi-worker-safe Postgres-backed token bucket rate limiter for LangChain and the Jina API, with tuning knobs exposed via environment variables.
- Added a new `rate_limiter_buckets` table and migration to support the Postgres-backed rate limiter.
- Added grep-friendly logging for failed chat-model and embedding calls including model, provider, endpoint, workflow stage, and workflow/project IDs, with a distinct `LLM_RATE_LIMIT` prefix for HTTP 429 errors.
- Added unit tests for the LLM error logger and an eval test case for reference validation of a non-existent URL.

### Changed
- Removed `revision` as a client-facing input parameter on workflow start endpoints so workflows always run against `project.current_revision`, while read endpoints that accept a revision remain unchanged.
- Reordered analysis categories to: Citation Check → Substantive Review → Technical Compliance → Language, with Research & Writing Assistant kept at the end.
- Updated the reference validator procedure to require fetching/verifying URLs before trusting them and to search for exact title/authors when a URL is dead.
- Replaced the Jina API limiter from `aiolimiter.AsyncLimiter` to the new `PostgresRateLimiter`.

### Fixed
- Fixed `POST /api/workflows/start` to override `config.revision` with `project.current_revision` so workflow context targets the correct revision.
- Fixed reference validator false negatives where non-existent URLs were marked valid based on URL pattern alone.

### Removed
- Removed the `aiolimiter` dependency.
- Removed `revision` from workflow config OpenAPI schema and generated frontend workflow config types.


## [v0.5.28] - 2026-04-10

### Added
- Stored LLM conversation messages for each reference validation in the workflow state.
- Added a reusable AgentMessagesDialog component to view agent messages in a dialog.
- Added a “Messages” button on completed reference validation results to open the agent messages dialog.
- Added the `MCP_CIMD_ENABLED` environment variable to control whether CIMD is enabled for MCP OAuth providers.

### Changed
- Made CIMD enablement for Google and Azure MCP auth providers configurable via `MCP_CIMD_ENABLED` (default `false`).
- Updated the `.env.template` to include a documented `MCP_CIMD_ENABLED` entry.
- Updated MCP auth unit tests to include `MCP_CIMD_ENABLED` in mock configs and added tests verifying `enable_cimd=True` is forwarded to Google and Azure providers.

### Fixed
- Fixed issues from old revisions not showing up in the UI when using the revision switcher.
- Removed unnecessary archival of issues during new revision creation.

### Security
- Bumped `next` from 15.5.14 to 15.5.15 in `/frontend`.


## [v0.5.27] - 2026-04-10

### Added
- Introduced a revision system that allows replacing the main document and re-running analyses while preserving and archiving prior results.
- Added API endpoints to create and list project revisions.
- Added an inline “Replace main document” dialog and related UI updates, including a revision badge on project cards.
- Added MCP tools `export_project_docx` and `list_projects`.
- Added MCP tools `list_project_files`, `remove_reference_file`, and `get_tus_upload_credentials`.

### Changed
- Moved reference review and human approval out of the new-project wizard into the project results experience (References tab), removing `step=3` URL support and always routing to the project after starting analysis.
- Updated workflow type selection UI to load types via `useWorkflowTypes`, render by category, and add a “Show experimental” control.
- Promoted the Figures & Tables Check, Document Structure, Advocacy & Tone, and About This (GER) workflows to stable by removing the experimental flag.
- Added exclusion logic so abbreviation/acronym tables in dedicated sections are not flagged by the figures & tables check.
- Added 6 new figures & tables check e2e eval cases.
- Added a regression eval case for reference validation and documented Inspect AI eval usage in AGENTS.md.
- Bumped dependencies: cryptography (46.0.4→46.0.6 and 46.0.6→46.0.7), langchain-core (1.2.19→1.2.22 and 1.2.22→1.2.28), lodash (4.17.21→4.18.1), next (15.5.9→15.5.14), pyjwt (2.10.1→2.12.0), pygments (2.19.2→2.20.0), pyasn1 (0.6.2→0.6.3), pillow (12.1.0→12.1.1), requests (2.32.5→2.33.0), deepdiff (8.6.1→8.6.2), and aiohttp (3.13.3→3.13.4).

### Fixed
- Sanitized C0/C1 control characters before sending text to the OpenAI API to prevent intermittent 400 errors in the Chunk Splitting workflow, and consolidated stripping logic into a shared utility.
- Reduced non-deterministic reference validator title suggestions by instructing the agent to prefer the on-page content headline over metadata titles.
- Suppressed the workflow progress toast while a run is waiting on human approval.
- Updated tests to include new MCP tool names and adjusted mocks and added tests for the revision system.

### Security
- Restricted Claude GitHub Actions workflows to run only for repo contributors with `OWNER`, `MEMBER`, or `COLLABORATOR` association.
- Updated cryptography to 46.0.7, including a security fix for non-contiguous buffers that could lead to buffer overflow (CVE-2026-39892).
- Updated cryptography to 46.0.6, including a security fix related to name constraints verification with wildcard DNS SANs (CVE-2026-34073).
- Updated pyasn1 to 0.6.3, including a nesting depth limit to prevent stack overflow from deeply nested structures (CVE-2026-30922).
- Updated requests to 2.33.0, including a security change for `requests.utils.extract_zipped_paths` (CVE-2026-25645).
- Updated deepdiff to 8.6.2 to address CVE-2025-58367.
- Updated next to 15.5.14, including a security fix to prevent request smuggling in rewrites (CVE-2026-29057).

### Removed
- Removed the experimental tag (`is_experimental`) from four workflows that were promoted to stable.
- Removed the wizard reference review step (`StepReferences`) and obsolete deep links to `step=3`.


## [v0.5.26] - 2026-04-07

### Added
- Added category grouping for workflow/analysis type selection in the UI and API.
- Added a new `lib/workflows/categories.py` as a single source of truth defining five workflow categories, their display order, and workflow membership.
- Added `WorkflowCategoryOrder` and `WorkflowTypesResponse` models, and updated `get_workflow_types_for_user` to return workflow descriptions with category slugs plus ordered category configuration.
- Added category headers, an inline “show experimental” toggle, and a live `(selected/total)` counter to the workflow type selector UI.

### Changed
- Changed the `/api/workflow-types` endpoint to return the new `WorkflowTypesResponse` shape.
- Changed workflow ordering to be controlled by `categories.py` instead of an `order` field in workflow manifests.
- Changed MCP server code and unit tests to reflect the new workflow types response structure.
- Changed frontend generated API types and the `use-workflow-types` hook to match and expose the new categories data.
- Changed multiple frontend components to pass a `categories` prop down to `WorkflowTypeSelector`.
- Changed `workflow-type-checkbox` styling with minor visual tweaks to icon/container sizing and description text.

### Removed
- Removed the `order: int` field from `WorkflowManifest`.
- Removed the `order` field from all individual workflow manifests.


## [v0.5.25] - 2026-04-03

Changed
- Merged dev to main (#448).


## [v0.5.24] - 2026-04-03

### Added
- Added an MCP (Model Context Protocol) server mounted at `/mcp` with OAuth authentication and tools to list workflow types, create projects, run workflows, and get project details.
- Added the ability for users to cancel running or pending workflow runs with cascade cancellation through dependent workflows, in-flight interruption, and live duration tracking in the UI.
- Added an About page that renders configurable markdown content fetched from the app config system.
- Added a new public `GET /api/app-configs/{key}` endpoint returning `{ value: string }`.
- Added support for users to store a personal OpenAI API key encrypted at rest for automatic use in analyses, including from MCP clients.
- Added new user API endpoints to manage the stored OpenAI API key (`PUT /api/users/me/api-key` and `DELETE /api/users/me/api-key`).
- Added a new `/account` settings page for saving, replacing, and removing the stored OpenAI API key.
- Added `has_openai_api_key` to `UserResponse`.
- Added per-key rate limiting to embedding calls in `VectorStoreService`.

### Changed
- Replaced per-request OpenAI API key entry in analysis forms, dialogs, and workflow triggers with account-level API key configuration used automatically by the server.
- Added a new analysis wizard step (`StepApiKeyConfig`) when `NEXT_PUBLIC_REQUIRE_OPENAI_API_KEY_CONFIG=true` to prompt users to save their OpenAI API key to their account.
- Renamed `NEXT_PUBLIC_HIDE_CUSTOM_OPENAI_API_KEY_INPUT` to `NEXT_PUBLIC_REQUIRE_OPENAI_API_KEY_CONFIG` and changed its semantics to require key setup as a wizard step.
- Simplified the preflight service by removing client-side API key validation.
- Updated workflow runner key resolution order to: per-request key, then user's stored key, then server environment variable.
- Updated the MCP `run_workflow` tool to require a stored API key.
- Refactored `@register_node` to accept only a name and removed the description argument from all workflow node registrations.
- Broadened workflow cancellation progress cleanup to clear incomplete progress entries across all runs for the same project and workflow type.
- Consolidated the top-level `api/` package under `lib/` to unify the codebase into a single package namespace, with corresponding updates to configuration, deployment references, and tests.
- Updated navigation by moving "Start new project" into a standalone button and adding an "About" nav link pointing to `/about`.
- Updated profile dropdown labels by adding a user-facing "Settings" link and renaming admin "Settings" to "App Settings".
- Updated MCP instructions text from "Draft Detective / AI Reviewer" to "Draft Detective AI Reviewer".

### Fixed
- Fixed workflow cancellation progress cleanup so stale `pending`/`in_progress` entries from prior runs are also resolved.

### Security
- Encrypted stored user OpenAI API keys at rest and ensured the key is never returned in API responses.

### Removed
- Removed OpenAI API key fields from frontend request payloads and from all analysis forms, dialogs, and workflow triggers.
- Removed inline `get_rate_limiter` and `hash_api_key` definitions from `lib/models/agent.py` in favor of a shared config module.
- Removed the standalone top-level `api/` package and removed `api` from the wheel build targets in `pyproject.toml`.


## [v0.5.23] - 2026-03-27

### Added
- Added an admin logs viewer in the UI with support for downloading application log files.
- Added admin-only API endpoints to list log file metadata and download log files.
- Added a timed rotating file logger that writes to a log file, rotates daily at midnight, and retains 90 days of history.
- Added a `MatchSource` enum to track how reference-to-file matches were created (`manual_upload`, `auto_matched`, `auto_fetched`).
- Added end-to-end Inspect AI evals for the `document_structure` and `figures_tables_check` workflows.
- Added end-to-end Inspect AI eval for the `reference_downloader` workflow and a new dataset covering diverse reference types.
- Added shared Pydantic mirror types for evals targeting `SimpleDeepAgent`-based workflows.
- Added full-text search to the admin feedback and users views, backed by PostgreSQL trigram indexes for efficient `ILIKE` queries.
- Added a searchable user combobox component and updated admin lists to use server-side search and pagination.
- Added a skills injection mechanism for deep agents and introduced a skills file defining the canonical issue output format.
- Added Rule 5 to the figures/tables check workflow to validate callout proximity to referenced figures/tables.
- Added a CI step to log in to Docker Hub during Trivy scans.

### Changed
- Replaced `ReferenceFileMatch.is_manual` with `ReferenceFileMatch.source` using the new `MatchSource` enum, including migration of legacy persisted state.
- Updated reference linking to require a `source` parameter and to pass appropriate `MatchSource` values for uploads, auto-fetching, and auto-matching.
- Regenerated frontend types and updated reference composition and UI to propagate and display match source badges.
- Updated queries to hide fetch results for manually uploaded files.
- Migrated the `reference_validation` eval dataset from JSONL to JSON and expanded it from 25 to 52 entries.
- Updated `reference_validation_e2e.py` to load from the new JSON dataset file.
- Upgraded `ReferenceFetcherAgent` and `ReferenceValidatorAgent` from `gpt_5_2_model` to `gpt_5_4_model`.
- Changed `ReferenceFetcherAgent.ainvoke` to return `(result, messages)` and updated call sites accordingly.
- Standardized issue output format across workflows via skills injection and made `system_prompt` optional for deep agents.
- Updated `IssueItem` to include an optional `long_description` field and passed it through to `DocumentIssue`.
- Removed per-workflow system prompts and output requirement sections from the `document_structure` and `figures_tables_check` manifests.
- Increased readonly thread max-width and updated user message rendering to use Markdown styling.
- Bumped `inspect-ai` from `0.3.191` to `0.3.200`.
- Added `cmdk@1.1.1` to the frontend.
- Removed the `project_id` filter from admin feedback retrieval and endpoints.
- Added `search`, `role`, `limit`, and `offset` parameters to user listing for server-side filtering and pagination.
- Scoped `/logs/` ignore in `.gitignore` to the repo root.

### Fixed
- Fixed a crash in `format_cited_references` when `citations` is `None` by returning a safe fallback string.

### Removed
- Deleted the legacy pytest-based `test_reference_fetcher.py` and its `reference_fetcher.yaml` dataset in favor of the new Inspect AI end-to-end eval.


## [v0.5.22] - 2026-03-20

### Added
- Added role-based access levels for project permissions with a unified `get_project_access` gate that returns an `AccessLevel`.
- Added a feedback visibility system and an admin feedback dashboard with filtering, pagination, and CSV export.
- Added two new deep-agent workflows (`document_structure` and `figures_tables_check`) and a reusable `SimpleDeepAgentManifest` base for single-node deep-agent workflows.
- Added a new frontend chat thread UI for deep-agent workflows powered by `@assistant-ui/react`.
- Added an end-to-end eval framework and reorganized evals into an `internal/e2e` structure.
- Added documentation guidance for uploading partial documents and removed the OpenAI mention from the web search tooltip.

### Changed
- Updated backend routers and `api/services/workflow_runner.py` to use `get_project_access` for project access checks.
- Updated the frontend project page to handle `403` and `404` errors with dedicated UI states and to disable write actions when access is read-only.
- Refactored `about_this_ger` to reuse shared types and helpers from the new `simple_deep_agent` module.
- Simplified `config_factory.py` by removing per-workflow branching in favor of a generic validation approach and ensuring `type` is included in common fields.
- Regenerated frontend generated API types/SDK to include feedback visibility and new admin feedback endpoints.

### Fixed
- Fixed markitdown conversion output to strip backslash-escaped underscores inside URLs while leaving non-URL escaped underscores unchanged.
- Fixed `_get_project_by_id` to handle invalid UUIDs gracefully.

### Removed
- Removed the original `inference_validation` v1 workflow and related backend and frontend code, including its registration, union types, and associated eval test and dataset.
- Removed `lib/services/authorization.py` after consolidating project access logic.


## [v0.5.21] - 2026-03-13

### Added
- Added the About This (GER) workflow for validating preface/introduction and author biography sections against GER publication rules.
- Added a runtime application config system that allows admins to override agent system prompts without code changes.
- Added a new `AppConfig` model and an Alembic migration creating the `app_configs` table with a unique index on `key`.
- Added a config service with `get_config`, `upsert_config`, `delete_config`, and `seed_all_defaults` to insert default values on startup without overwriting admin customizations.
- Added an admin-only Config API with CRUD endpoints (`GET`, `PUT /{key}`, `DELETE /{key}`) for managing configs, where delete resets to code defaults by re-seeding.
- Added a lifespan hook that seeds default configs on startup.
- Added new deep agents `AuthorsValidatorAgent` and `PrefaceValidatorAgent` that accept an optional `system_prompt_override`.
- Added a new admin Settings page with inline editing for config values and a reset-to-default action with a confirmation dialog.
- Added a GER results component with a tabbed Preface/Authors view showing issues or success states with markdown reports.

### Changed
- Updated navigation to include a settings link in the profile dropdown.
- Updated the workflow type checkbox with the new workflow icon.
- Regenerated generated API types to include new endpoints and schemas.

### Security
- Restricted config management to admin-only access via a `require_admin` dependency.


## [v0.5.20] - 2026-03-12

### Changed
- Merged dev to main (#416).


## [v0.5.19] - 2026-03-12

### Changed
- Renamed all TASP references to CAST and generalized program-specific identifiers to be less coupled to a single program name.
- Renamed workflow config keys `tasp_boilerplate` to `boilerplate` and `tasp_url` to `program_url`.
- Renamed `rule_3_tasp_statement` to `rule_3_program_statement` in workflow config, state models, and validation nodes.
- Renamed YAML keys `tasp_fellow_prompt` / `tasp_statement_prompt` to `fellow_prompt` / `program_statement_prompt`.
- Renamed `source_tasp` requirement to `source_boilerplate` across the preface checker agent, state, constants, and validation config.
- Updated `AuthorRuleType` enum values from `TASP_FELLOW`/`TASP_STATEMENT` to `PROGRAM_FELLOW`/`PROGRAM_STATEMENT`.
- Updated `PrefaceRequirementType` enum value from `SOURCE_TASP` to `SOURCE_BOILERPLATE`.
- Renamed prompt template `_paragraph_tasp_check_prompt` to `_paragraph_boilerplate_check_prompt` and updated CAST references in the prompt text.
- Updated internal variable names including `is_tasp_fellow` to `is_program_fellow` and `tasp_check_raw` to `fellow_check_raw`.
- Updated frontend rule and requirement config fields and labels from TASP to CAST, including `source_tasp` to `source_boilerplate`.
- Regenerated API types (`types.gen.ts`) to reflect renamed fields.


## [v0.5.18] - 2026-03-10

### Added
- Added an `init_embeddings()` factory function and an `EMBEDDING_MODEL_LARGE` constant to centralize OpenAI embedding initialization.
- Added a `SentenceTokenizerAgent` class (new module renamed from the previous LLM sentence tokenizer service) with its prompt and output schema co-located.

### Changed
- Refactored the document chunking pipeline to replace the `DocumentChunkerAgent` class and standalone LLM sentence tokenizer service with more composable abstractions.
- Converted `DocumentChunkerAgent` into a plain async function `chunk_document_nltk()` that accepts a `SentenceTokenizerAgent` dependency and moved the `FRAGMENT_DETECTION_METHOD` constant from the deleted service module.
- Updated chunk splitting workflow code to use `chunk_document_nltk()` and explicitly instantiate `SentenceTokenizerAgent`.
- Updated embedding initialization in `vector_store`, `reference_embedding_matcher`, and `fragment_detection` to use `init_embeddings()` instead of inline `OpenAIEmbeddings` construction.
- Upgraded `fragment_detection` to use `text-embedding-3-large` instead of `text-embedding-3-small`.

### Removed
- Removed duplicated local embedding model constants and direct `OpenAIEmbeddings` imports in modules now using `init_embeddings()`.
- Removed the `try/except ImportError` guard for embedding initialization in `fragment_detection`.
- Removed the now-unused `SecretStr` import from `vector_store`.


## [v0.5.17] - 2026-03-10

### Added
- Added a new “Reviewer 2” workflow that generates a structured peer review and a devil’s-advocate rebuttal for uploaded research documents.
- Added a new `Reviewer2Results` UI with tabbed peer review/rebuttal display and download options for DOCX and PDF.
- Added `gpt-5.4` to the LLM model registry.
- Added the `@mohtasham/md-to-docx` dependency for markdown-to-DOCX conversion.

### Changed
- Updated the workflow results renderer to route the new workflow type to the new results component.
- Improved the markdown component factory to accept React components (not just HTML tag names) to support shadcn `Table` components for markdown table rendering.
- Regenerated API types to include `Reviewer2Config`, `Reviewer2State`, and the new workflow run type.
- Regenerated API types so `project_id` fields are required across all workflow configs and removed `chunk_indices` from `ExtractedReference`.
- Updated documentation to reference “OpenAI, Anthropic, Google” instead of “OpenAI, Azure, Bedrock,” with minor markdown formatting fixes.

### Removed
- Removed Azure OpenAI as a supported LLM provider and simplified to OpenAI-only for OpenAI models.
- Removed Azure OpenAI environment variables from configuration and templates (`AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `OPENAI_API_VERSION`).
- Removed the legacy v1 reference text extraction pipeline and consolidated entirely on the v2 implementation.
- Removed v1 reference extraction code and related tests, and renamed remaining v2 tests to drop version suffixes.


## [v0.5.16] - 2026-03-04

### Added
- Added a dedicated `lib/services/project_zip.py` module for project ZIP creation with smart per-file compression and async thread offloading.
- Added a shared `lib/services/uuid_utils.py` utility module containing the `ensure_uuid` helper.
- Added `tests/unit/test_project_zip.py` with unit tests covering compression selection, archive building behaviors, and the async ZIP creation orchestrator.
- Added an `is_manual` boolean field to `ReferenceFileMatch` to distinguish manual matches from automatic ones.
- Added tests in `test_match_supporting_docs.py` to verify already-matched references are skipped and the matcher is not invoked when all references are matched.

### Changed
- Updated `lib/services/files.py` to remove ZIP creation code and accept an optional `roles` filter in `get_files_by_project_id` to push role filtering to the DB query.
- Updated `api/routers/projects.py` imports to use the new `project_zip` module.
- Updated `manifest.py` so `create_initial_state` loads and carries forward existing matches from a prior `REFERENCE_FILE_MATCHING` state.
- Updated `match_supporting_docs.py` to preserve existing matches by skipping already-matched references and appending new matches, tagging automatic matches as `is_manual=False`.
- Updated `references.py` so `add_file_to_reference` sets `is_manual=True` for user-created matches.
- Changed the `MAIN_FILE_CONVERTER` default from `"docling"` to `"markitdown"`.

### Removed
- Removed all docling-serve integration code, configuration, and infrastructure from the codebase.
- Deleted `lib/services/converters/docling.py` and `lib/services/converters/docling_zip_processor.py`.
- Removed the `elif converter == "docling"` branch from `lib/services/converters/base.py`.
- Removed `DOCLING_SERVE_API_URL` and `DOCLING_SERVE_API_KEY` fields and the `validate_docling_serve_api` validator from `lib/config/env.py`.
- Removed the `docling-serve` service from `docker-compose.yml` and deleted `k8s/docling.yaml`.
- Removed docling entries from `k8s/configmap.yaml` and `k8s/network-policy.yaml`, and removed docling environment variables from `.env.template`.
- Updated `docs/index.md`, `docs/railway-deployment.md`, and `k8s/README.md` to remove docling references, and cleaned up a comment in `.github/workflows/backend.yml`.


## [v0.5.15] - 2026-03-04

### Added
- Propagated `user_id` to Langfuse tracing context during workflow execution.

### Changed
- Made `project_id` a required field across the workflow system and updated related API response typing.
- Renamed ambiguous backend `types.py` modules for clarity and updated imports accordingly.
- Renamed the "About Authors" analysis type display name to "About the Authors" in both backend and frontend UI strings.
- Simplified frontend `ProjectsList` and `ProjectCard` components by removing tool-specific UI logic and unnecessary wrapper nesting.

### Fixed
- Fixed a runtime crash in the About the Authors workflow by syncing the default `workflow_config.yaml` rules with the `AuthorValidationResult` model.

### Removed
- Removed the standalone Tools section from the application and consolidated access around the project-based workflow.
- Removed `/tools` pages and supporting frontend modules related to tool definitions, URL-based project syncing, tool-specific workflow polling, and project type filtering.
- Removed the backend auto-project-creation workaround for Reference Downloader workflows that ran outside a project context.
- Removed the Reference Downloader link from the analysis form’s supporting documents section.


## [v0.5.14] - 2026-03-03

### Added
- Added an `include_passing` filter to DOCX export to exclude passing issues (severity=none) by default with an opt-in to include them.
- Added an `include_passing` query parameter (default `false`) to the `/api/projects/{project_id}/docx/download` endpoint.
- Added `get_deepagent_backend_files()` to the file artifacts service type, implementation, and mock for DeepAgent backend file formatting.
- Added `deepagents>=0.4.4` as a dependency.
- Added "MIT" and "ChatGPT" to the static ignored abbreviations list.

### Changed
- Updated DOCX export generation and caching behavior to propagate `include_passing`, include it in cache key generation, and disable caching on the download endpoint (`use_cache=False`).
- Renamed the `NONE` severity label in the DOCX manipulator from "📝 Note" / "NT" to "✅ Passing" / "PA".
- Updated frontend DOCX download flow to accept and forward `includePassing`, treat it as an active filter, and show a "Passing checks included" badge when active.
- Migrated the abbreviation checker agent from LangChain `create_agent` to `deepagents` `create_deep_agent`, removing tool dependencies and switching the response format to `AutoStrategy`.
- Rewrote the abbreviation checker system prompt to focus on cataloguing occurrences and added guidance for multi-abbreviation lines.
- Refined abbreviation checker evals by removing a helper, switching DeepDiff comparison to `ignore_order=True`, and updating dataset target answers for precise occurrence counts, line numbers, and consistent formatting.
- Suppressed Pydantic serialization warnings for stale workflow_type enum values in the DB.


## [v0.5.13] - 2026-03-03

### Added
- Added an agent-based abbreviation scan v2 workflow that uses an AI agent to read the full document with search/read tools and produce structured per-occurrence output.
- Added a new InspectAI eval for the abbreviation checker with a dataset and a custom structural similarity scorer.
- Added a "show passing" toggle to the document explorer and consolidated filter state into a single `DocumentExplorerFilter` interface.

### Changed
- Updated the abbreviation scan workflow to emit issues for all detected abbreviations, including `NONE`-severity informational issues for defined abbreviations.
- Marked the old abbreviation scan v1 workflow as internal and hidden from users.
- Improved `chunk_line_matcher` fuzzy matching to accept an `end_line` parameter to restrict search to overlapping chunks.
- Refactored `reference_validation` eval to use a reusable `structured_output_scorer`.
- Changed document explorer visible issue sorting to sort by chunk index and then by severity.

### Fixed
- Reduced abbreviation scan false positives by filtering Roman numerals, expanding non-issue abbreviations (including `NOTE`), and ignoring additional sections such as "About the Authors".
- Updated the abbreviation checker to support plural abbreviations, fix eval key matching, and reorder workflows.


## [v0.5.12] - 2026-02-23

### Added
- Added `LLMModel.from_inspectai_name()` and support for provider-less model names in the `model_name` property.
- Added new InspectAI evaluation utilities: `apply_inspectai_config_to_agent`, `get_runnable_config`, and `messages_from_langchain`.

### Changed
- Migrated five agents (`CitationSuggesterAgent`, `EvidenceWeighterAgent`, `LiteratureReviewAgent`, `LiveLiteratureReviewAgent`, `MethodologyComparisonAgent`) from `DirectOpenAIAgent` to `LangChainAgent` using the LangChain `create_agent` pattern.
- Refactored InspectAI reference validation evals to invoke the `ReferenceValidatorAgent` via a custom `@agent` instead of the `generate()` solver pipeline.
- Changed `ReferenceValidatorAgent.ainvoke` to return a tuple of `BibliographyItemValidation` and full message history, and moved the system prompt into the messages list.
- Updated the reference validation workflow node to handle the new `ainvoke` tuple return.
- Updated the reference validation dataset entries with revised targets.
- Upgraded the model for `LiteratureReviewAgent` and `MethodologyComparisonAgent` from `gpt_5_model` to `gpt_5_2_model` with reasoning config (`effort: low`).
- Regenerated frontend API types in `types.gen.ts` to reflect updated field descriptions.
- Bumped `inspect-ai` from 0.3.179 to 0.3.180.

### Fixed
- Renamed `EvidenceWeighterRecommendedAction.NO_CHANGE` to `NO_UPDATE_NEEDED` to match its value.
- Improved Pydantic field descriptions so enum-typed fields dynamically include possible values to improve structured output reliability.

### Removed
- Removed the `DirectOpenAIAgent` base class and its usage in the agent factory.
- Removed OpenAI helper utilities `wait_for_response` and `ensure_structured_output_response` from `lib/services/openai.py`.
- Removed inline test scripts (`if __name__ == "__main__"` blocks) from `citation_suggester.py`, `literature_review.py`, `live_literature_review.py`, and `methodology_comparator.py`.


## [v0.5.11] - 2026-02-20

### Added
- Introduced an LLM evaluation framework using Inspect AI to measure the reference validation agent’s accuracy.
- Added a new `evals_inspectai/` package with a reference validation eval task, a 22-sample labeled dataset, and usage documentation.
- Added a `get_model_name_for_inspectai()` helper to format model names for Inspect AI configuration.
- Added `inspect-ai` and `openai` dependencies, added a `[build-system]` with hatchling, and configured wheel packaging to include `evals_inspectai`.
- Added `logs/` to `.gitignore`.

### Changed
- Routed single-file reference uploads through the TUS upload path with `reference_id` passed as metadata and linked on TUS completion.
- Extracted the reference validator system prompt into a module-level `SYSTEM_PROMPT` constant and refined the prompt to ignore page ranges and clarify validation categories.
- Added `referenceId` support to `FileUploadDialog` and `UseUploadOptions`, and updated `ReferenceCard` to pass its reference ID to the upload dialog.
- When `referenceId` is set, updated `FileUploadDialog` to skip the batch workflow trigger on completion and invalidate the project query cache.
- Regenerated API types (`sdk.gen.ts`, `types.gen.ts`, `transformers.gen.ts`) to remove deleted endpoints.

### Fixed
- Fixed a bug where uploading a single file from a reference card incorrectly triggered the batch reference-matching workflow.

### Removed
- Removed the `POST /api/project/{project_id}/files` and `POST /api/project/{project_id}/file` REST upload endpoints so all file uploads go through TUS exclusively.


## [v0.5.10] - 2026-02-19

### Added
- Introduced persisted issues stored in the database, enabling users to mark issues as resolved/unresolved and improving retrieval performance.
- Added REST endpoints to get an issue and to resolve/unresolve issues.
- Added batch feedback fetching for a project and linked feedback directly to issues via a foreign key.
- Added a new Health Monitor dashboard on the Summary tab to provide an at-a-glance view of project health across workflow analyses.
- Added an optional `inaccessibility_reason` field to reference fetch results to explain why a source could not be downloaded.
- Added the same document explorer issue filters to the Word add-in, along with an issues counter and a jump-to-paragraph feature.
- Added a Zustand-based centralized store for document explorer filter and chunk selection state.
- Converted the claim verifier to an agentic tool-using architecture with parallel paragraph verification.

### Changed
- Improved reference validation by replacing binary valid/invalid with a tri-state `final_result` (`valid`, `found_with_inconsistencies`, `not_found`) and updated issue severity/title generation accordingly.
- Updated the reference validation UI to render and filter results using the new tri-state categories with distinct colors, icons, labels, and a "Not Found" filter badge.
- Removed the deprecated `chunk_index` field and consolidated chunk references to `chunk_indices` across the system.
- Updated evidence source matching to use `file_id` instead of `reference_file_name`.
- Updated the website with new features.
- Updated the summary page (RANDZ-420).
- Added the option to remove the chunk index on the "Jump to" feature.

### Fixed
- Fixed the resolved/unresolved issue filter so it correctly applies to both the document explorer view and the sidebar, with resolved issues hidden by default.

### Removed
- Removed all Docling document viewer support and the document render mode toggle, switching to markdown-only document rendering.
- Removed the separate URL redirect checking service and related parallel URL check logic from reference validation.
- Removed the `cited_url` field from reference validation results.
- Removed the deprecated `chunk_index` field from issue API responses and the database.


## [v0.5.9] - 2026-02-12

### Added
- Introduced a Microsoft Word add-in for AI Reviewer, including manifests, local development setup, and a new add-in page in the frontend.
- Implemented resumable file uploads using the TUS protocol via `tuspyserver` (backend) and `Uppy` (frontend), enabling progress tracking, retry, and resume for large files (up to 500MB).
- Added thumbs up/down feedback on document issues in the results view, including text feedback when marking an issue as unhelpful.
- Added a `key_sentence` field to claim reference validation results to show the exact sentence from the source text containing the claim.

### Changed
- Improved reference validation by surfacing detailed per-field validation results in document issues and enriching the "Invalid reference" issue with suggested corrections and reasoning.
- Changed reference validation chunk lookup to use reference ID instead of reference text.
- Set `show_invalid_references_as_issues` default to `True` so invalid references appear in the Document Explorer by default.
- Increased the rate limiter from 32 to 64 requests/sec and max bucket size from 100 to 200.
- Updated the "Jump to chunk" button to support issues that only have `chunk_indices` (no single `chunk_index`).
- Updated share/export dialog behavior and messaging for DOCX download paths.
- Regenerated API types to include the new `key_sentence` field and to remove types/functions related to supported agents.

### Fixed
- Fixed paragraph selection on the Word add-in on desktop when selecting a paragraph.
- Fixed a bug where chunk lookup failed for some references.
- Added DOCX generation support for content controls to keep issue/comment placement aligned and reduce paragraph mismatch issues during export.

### Removed
- Removed the unused agent registry system and associated backend and frontend code, including the `/api/supported-agents` endpoint.
- Removed reference extraction/validation state and the `findReferenceForChunk` helper from chunk view, and removed the inline reference validation section from the chunk detail view.
- Deleted the previous single-request upload orchestrator in favor of the Uppy-based TUS upload implementation.
- Removed the separate "URL redirect detected" issue in favor of a single enriched "Invalid reference" issue.
- Removed `onNavigateToReferences` prop threading that was no longer needed.


## [v0.5.8] - 2026-02-06

### Added
- Added support for a `long_description` field and a UUID `id` on document issues, and updated the Document Explorer with a unified issues sidebar while converting missing section warnings into standard issues.
- Added persistence of web search consent per project using localStorage so users aren’t repeatedly prompted.
- Added a contextual banner for project owners when viewing their own shared link, with an “Edit Project” shortcut.
- Added a new RAND user role for QA Screener access and added QA Screener workflow identification/visibility support.
- Added workflow type filtering in the Document Explorer and DOCX exporting, including a `workflow_types` query parameter for DOCX generation.
- Added an “About This (Preface)” validation workflow to the QA Screener suite, along with new/refactored shared UI components for displaying validation results.
- Added internal scrolling support to the reference review list component via an optional prop.
- Added a per-user `show_experimental_features` preference with a UI toggle and supporting API endpoint.

### Changed
- Hid the legacy Inference Validation V1 workflow from the workflow selection UI and renamed Inference Validation V2 to “Inference Validation.”
- Replaced LLM-generated line numbers in the Inference Validation V2 workflow with chunk indices derived from fuzzy matching, and updated related UI and generated API types accordingly.
- Refactored the Reference Validation workflow to use a fan-out pattern with real-time incremental status updates, introduced per-reference status tracking, and renamed the workflow to “Reference Error Checking.”
- Migrated the database layer from synchronous SQLAlchemy to async SQLAlchemy and updated services, routers, workflows, and tests accordingly.
- Centralized QA Screener workflow configuration into a YAML-based configuration file and updated related workflows/agents to load from it.
- Refined claim categorization and standardized how document summary and headings context are formatted and passed to agents, and removed skipping verification for non-central claims.
- Improved project creation and export UX by adding warning dialogs for unmatched references and active severity filters, and updated related tooltip/badge text.
- Allowed users to skip the analysis selection step in the project creation wizard and proceed directly to the project page.

### Fixed
- Fixed incorrect citation-to-reference matching in the citation detector when numbered footnote markers have missing footnote content, and updated UI display and tests for this scenario.
- Fixed an agent registry collision between footnote extraction and reference extraction by giving the footnote extraction node a unique name.
- Added “RAND” as a non-issue abbreviation when there’s no definition of it.

### Removed
- Reverted “Feature/randz-397-include-line-numbers-in-inference-validator-output.”


## [v0.5.7] - 2026-01-30

### Added
- Added workflow run history viewing and selection in the UI.
- Added a new `/api/project/{project_id}/workflow-runs` endpoint for fetching workflow runs by type.
- Added a `workflow_run_id` field to workflow errors to tag errors to a specific run.
- Added a `current_workflow_run_id` context variable to track the active workflow run.
- Added `getDisplayStatus()` and `hasCurrentRunErrors()` utilities.

### Changed
- Updated workflow error handling to tag errors with the originating workflow run ID and filter displayed errors to the current run.
- Refactored multiple workflow nodes to use a centralized `convert_exceptions_to_workflow_errors` function.
- Refactored the analyses tab and related UI to use new hooks and extracted components for workflow selection, sidebar, and results rendering.
- Updated the project card to use the new display status logic.
- Added support for a "failed" display status in the status indicator.
- Regenerated frontend API types for the new endpoint.
- Parallelized workflow run state fetching with `asyncio.gather`.

### Fixed
- Fixed an issue where errors from previous workflow runs were displayed after a new run completed successfully.


## [v0.5.6] - 2026-01-30

### Added
- Added an Abbreviation Scan workflow that detects abbreviations/acronyms missing in-text definitions and surfaces LOW-severity issues in the UI.
- Added severity filtering support to DOCX export so downloads can include only issues matching the currently selected severity filter.
- Added line number tracking to document chunks and enabled multi-chunk selection in the Document Explorer to improve reference-to-chunk matching and navigation.
- Added a new Advocacy & Tone analysis workflow (QA Screener) to detect problematic language such as legal/regulatory terms, advocacy language, and subjective tone.
- Added optional rich console logging with a configurable `LOG_RICH_HANDLER` setting and a new `rich` dependency.

### Changed
- Refactored workflow results UI to reduce duplication by extracting shared components and refactored About Authors rule metadata to be centralized in the backend.
- Added an `always_run` flag for idempotent workflows to bypass “already completed” skip logic when included as dependencies, and simplified related frontend workflow triggering.
- Migrated database queries across service modules from SQLAlchemy 1.x `query()` usage to SQLAlchemy 2.0 `select()` style.
- Removed “Possible invalid reference” issues from the Document Explorer and instead displayed reference validation results as metadata in the References tab, including cross-tab navigation support.
- chore: merge cursorrules to agents.md and improve prompt

### Fixed
- Fixed the Document Explorer severity filter so it applies to both the sidebar list and the main document reconstructor view.
- Improved Document Explorer scroll-to-chunk accuracy with a retry mechanism and removed redundant polling-based scroll logic from hash navigation.
- Added URL redirect detection to the reference validation workflow and generated a MEDIUM-severity issue when a cited URL redirects to a different final URL.

### Removed
- Removed the reference extraction progress bar that showed “Reference X of Y” during extraction.


## [v0.5.5] - 2026-01-28

### Added
- Extracted chunk splitting into a standalone `chunk_splitting` workflow and added `WorkflowRunType.CHUNK_SPLITTING`.
- Added rate limiting and retry logic for Jina API calls in the reference downloader workflow.
- Added an `AGENTS.md` file.
- Extracted document summarization into a separate `document_summarization` workflow and added `DOCUMENT_SUMMARIZATION` to `WorkflowRunType`.
- Added UX improvements for uploading and reference review, including parallel reference fetching and improved loading feedback.
- Added a new agentic reference extractor (v2) using tool-calling, plus new document search and line-range read tools.
- Added automatic batching for parallel workflow node progress tracking.
- Added support for deep-linking to wizard steps via a `?step=` URL parameter and added `initialStep` support in the wizard context.
- Added a human review step in the analysis wizard with a new human approval workflow and an API endpoint for approving workflow runs.
- Added batch upload for supporting documents with incremental processing capabilities.
- Added heading context propagation through chunking and claim extraction, and introduced file artifact caching (markdown/summary).
- Added reference validation results to the reference review card component.
- Added a reference file matching review screen (tab hidden) with supporting API endpoints and UI components.
- Added an admin-only user role management page with endpoints to list users and update roles.
- Added warning callouts when reference extraction completes without finding any references.
- Added a new project-level workflow progress endpoint (`GET /api/projects/{project_id}/workflow-progress`).

### Changed
- Refactored the `document_processing` workflow to remove chunk splitting responsibilities and updated dependent workflows to retrieve chunks via a helper.
- Updated the upload flow and results calculations to use the new chunk splitting workflow state and regenerated API types accordingly.
- Converted reference downloader file download and content reading utilities from sync wrappers to native async and improved error visibility.
- Simplified the analysis wizard UX, improved loading states, and moved supporting document uploads to Step 3 (reference review).
- Split the `reference_extraction` workflow into separate extraction and `reference_file_matching` workflows and updated frontend to compose references from both states.
- Replaced `reference_index` with UUID-based `reference_id` across reference downloader and file matching workflows and updated related frontend usage.
- Implemented a two-step wizard flow that starts document processing immediately after upload and refactored workflow orchestration to prevent race conditions when re-running workflows.
- Removed unneeded context statements from `{domain_context}` and `{audience_context}` inputs and added an `# Agent Inputs` section to the prompt.
- Refactored workflow progress tracking from per-workflow-run polling to a project-level API and updated the frontend progress toast hook accordingly.

### Fixed
- Improved recursion limit error handling for reference downloads by increasing the recursion limit and adding user-friendly frontend error messages.
- Updated claim reference validation and claim categorization to only process and flag central claims, skipping non-central claims.

### Security
- Added admin-only protection for user management endpoints via a `require_admin` dependency and frontend route guarding.

### Removed
- Removed the per-workflow-run progress endpoint (`/api/progress/workflow/{workflow_run_id}`) and the unused frontend `use-workflow-progress.ts` hook.


## [v0.5.3, v0.5.4] - 2026-01-16

### Added

- Added preflight validation to check OpenAI and Azure OpenAI API keys before starting document analysis, including a new `/api/preflight` endpoint and frontend integration to block uploads on invalid keys.
- Added user roles (`USER`, `ADMIN`) with a new `/api/users/me` endpoint and admin-only navigation for Evaluations and Tools.
- Added a new Footnote Extraction workflow and refactored Citation Detection to use extracted footnotes instead of the full document.
- Added real-time workflow progress tracking with database persistence, a new `GET /api/progress/workflow/{workflow_run_id}` endpoint, and a frontend progress toast UI.
- Added configurable display ordering for workflow types and explanatory tooltips for workflow badges.
- Added an environment-variable-controlled feature flag to show or hide experimental features and conditionally display the Document Publication Date field.
- Added parallel fetching with real-time streaming status updates and improved file lifecycle management in the Reference Downloader tool, including a new `SUPPORTING_CANDIDATE` file role.
  
### Changed

- Updated Literature Review and Citation Suggester analysis type descriptions to better clarify their purposes and relationship.
- Marked Citation Suggester and Literature Review workflows as experimental.
- Changed workflow type sorting from alphabetical to order-based and updated which workflows are considered experimental vs stable.
- Simplified DOCX export by removing the `docx_generation` workflow and replacing it with a direct service call, including updates to the DOCX download endpoint and related API types.
- Removed the deprecated `claim_substantiation` workflow and updated eval package generation and related API endpoints to use `project_id`.
- Improved changelog automation prompts to reduce AI hallucinations and added debugging output for collected PR data and prompts.
- Refactored the frontend to extract reusable workflow components from the analysis form.
  
### Fixed

- Fixed Pydantic enum serialization warnings for `WorkflowRunType` by coercing string values to the enum during model instantiation and handling serialization when values remain strings.
- Silenced ffmpeg warnings by installing only required `markitdown` extras instead of `markitdown[all]`, and added a `pyjwt` dependency.
- Prevented an intermittent NLTK startup race condition by pre-downloading `punkt_tab` data during Docker builds and in CI before running pytest.
- Fixed vector store document indexing by removing buggy metadata construction and adding batched embedding for large documents, with improved error handling for supporting document indexing.
- Fixed the Reference Extractor tool UX by removing the supporting documents option, adding an OpenAI API key input, tightening accepted file types, and fixing re-selecting the same file not triggering a change event.
- Made backend tests fail the workflow on failure.
  
### Removed

- Removed the `docx_generation` LangGraph workflow and the `DOCX_GENERATION` workflow type.
- Removed the deprecated `claim_substantiation` workflow and its associated LangGraph configuration.
- Removed audio/video conversion-related optional dependencies from the `markitdown[all]` installation.

## [v0.5.2] - 2026-01-13

### Added

- Introduced `FileArtifactsService` to centralize access to file artifacts across workflows.

### Changed

- Improved file type detection for document conversion using content-based MIME type detection.
- Added support for legacy `.doc` files by converting them to `.docx` before processing.

### Fixed

- Fixed claim detector footnote marker matching to use content instead of index for bibliography entries.

### Removed

- Removed `retrieved_passages` field from `ClaimSubstantiationResult` to reduce state size.

## [v0.5.1] - 2026-01-12

### Added

- Added read-only mode support to analyses tab.

### Changed

- Improved table column widths and text wrapping in references tab.

### Removed

- Removed unused 'type' column from files tab.

## [v0.5.0] - 2026-01-11

### Added

- Added HEAD method support to health check endpoint.

### Changed

- Refactored reference-to-supporting-document matching to use `file_id` instead of `file_name`.
- Optimized backend performance with non-blocking file I/O and configurable uvicorn workers.
- Updated DOCX markdown conversion to use simpler method while maintaining visualization.

## [v0.4.2] - 2026-01-07

### Fixed

- Resolved an issue with Posthog integration in the production environment, ensuring that user names and emails are now correctly captured for all sessions.

## [v0.4.1] - 2026-01-07

### Fixed

- Adjusted auto changelog updates.

## [v0.4.0] - 2026-01-07

### Added

- Introduced a new 'Analyses' page for enhanced document review visualization.
- Added tool runs as projects to maintain a history of tool executions and access results.
- Implemented a severity issues filter in the explorer tab for better issue management.
- Persisted project configuration options for consistent project settings.
- Introduced a new **Results Extraction** workflow for extracting and assessing research document results.
- Added Posthog integration to the front-end.

### Changed

- Refactored workflow architecture to extract citation detection and claim extraction into separate workflows, improving modularity.
- Improved reference extraction and downloader workflows for better performance and reliability.
- Enhanced claim categorizer agent to reduce false positives in the `needs_external_verification` field.
- Improved loading state management between upload completion and analysis start.
- Enabled multi-workflow execution with dependency management for streamlined operations.

### Fixed

- Corrected minor spelling errors in documentation.

### Removed

- Eliminated the unused 're-run analysis' flow from the UI to streamline user experience.

### Deprecated

- Deprecated claim substantiation workflow in favor of more modular, standalone workflows.

## [v0.3.37] - 2025-12-17

### Fixed

- Remove incorrect `package-lock.json` file (project uses `pnpm-lock.yaml`)

## [v0.3.36] - 2025-12-17

### Changed

- Version bump release

## [v0.3.35] - 2025-12-17

### Fixed

- Correctly check share link and ownership when fetching page images

## [v0.3.34] - 2025-12-17

### Fixed

- Update unsafe React and Next.js versions to secure releases

## [v0.3.33] - 2025-12-17

### Added

- Read-only mode to analysis options menu in shared pages

## [v0.3.32] - 2025-12-16

### Added

- Possibility to run workflows that don't require API keys
- Context support for shared workflow views

### Fixed

- Docling images now properly appear in shared context

## [v0.3.31] - 2025-12-15

### Fixed

- Adjust DOCX download behavior for non-public contexts

## [v0.3.30] - 2025-12-15

### Added

- Gzip middleware for improved response compression

## [v0.3.29] - 2025-12-12

### Changed

- Adjust chunk mapping system for Docling document processing

## [v0.3.28] - 2025-12-12

### Added

- Links to DOCX comments for easier navigation
- Summary parameter for `get_workflow_run_state_by_thread_id` endpoint
- DocxGeneration state management

### Changed

- Moved DOCX generation to a new dedicated workflow
