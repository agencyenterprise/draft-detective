# Eval Scores Report

Current Inspect AI eval numbers across every eval in `evals_inspectai/e2e/`.

- **Last updated:** 2026-12-17
- **Model:** `gpt-6.1-terra` on every agent
- **Total:** 28 evals · 591 runnable samples · run at epochs=3

> [!NOTE]
> All evals are **end-to-end**: they trigger the real workflow through the API,
> so the backend must be running (`uv run dev.py`). Scorer numbers are
> **accuracy** (mean over samples, `0.00`–`1.00`).
>
> Run an eval with:
> `uv run inspect eval evals_inspectai/e2e/<eval>/<eval>_e2e.py --epochs=<n>`
>
> The raw Inspect `.eval` log for each recorded run is copied under
> [`docs/evals/`](./evals/). The **Log** column opens it in the
> [hosted log viewer](https://agencyenterprise.github.io/draft-detective/evals-viewer/),
> which is rebuilt from `docs/evals/` on every push to `main`. To browse them
> locally instead, run `uv run inspect view --log-dir docs/evals`.
>
> The table below is generated from those logs; don't edit its numbers by hand.
> To record new runs, pass their logs to the generator, which copies each one
> into `docs/evals/`, points its eval's row at it, deletes the log it replaces,
> and recomputes every row, the mean and the totals:
> `uv run python -m evals_inspectai.scores_table --record <run.eval> ...`
> Run it with no arguments to regenerate from the current logs, or with
> `--check` to confirm the table matches them. A new eval needs its row added by
> hand first (number and name); the script fills in the rest.

## Results

Each eval defines its own scorers. The **Scorers** column gives how many are
deterministic and how many are model-graded, with the spread of their accuracies;
a metric no sample produced (a decoy kind the dataset lacks) is left out.
Per-scorer numbers are in the linked log, and what each scorer checks is in its
docstring under `evals_inspectai/`. **Overall avg** is the unweighted mean of the
eval's per-scorer accuracies: a rough headline, since scorers measure different
things. Model-graded scores use `openai/gpt-6-luna` as the grader. Its grades were
given on 2026-12-17 to the runs' recorded outputs, without running the workflows
again, so a row's **Date** is when its workflow ran.

| # | Eval | Samples | Epochs | Scorers | Overall avg | Date | Log |
|---|------|--------:|-------:|---------|:-----------:|------|-----|
| 1 | `abbreviation_checker` | 36 | 3 | 22 deterministic all 1.000 | **1.000** | 2026-12-16 | [`…_icD6t233r543JGLqmwoyUa.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-16T20-10-52-00-00_abbreviation-checker-e2e_icD6t233r543JGLqmwoyUa.eval) |
| 2 | `abbreviation_checker_report` | 10 | 3 | 20 deterministic 0.960–1.000 | **0.997** | 2026-12-16 | [`…_ZckCDt35af5v4bL7ssYB32.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-16T20-10-54-00-00_abbreviation-checker-report-e2e_ZckCDt35af5v4bL7ssYB32.eval) |
| 3 | `about_this_ger` | 24 | 3 | 14 deterministic 0.921–1.000 · 2 judged 0.300–0.758 | **0.929** | 2026-12-10 | [`…_3zWsHPPereDat7cAy6gLJg.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-11-24-00-00_about-this-ger-e2e_3zWsHPPereDat7cAy6gLJg.eval) |
| 4 | `advocacy_tone_v2` | 27 | 3 | 20 deterministic all 1.000 · 2 judged 0.229–1.000 | **0.965** | 2026-12-10 | [`…_E65zVi8DRAPWPGZkmnNpvT.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-57-33-00-00_advocacy-tone-v2-e2e_E65zVi8DRAPWPGZkmnNpvT.eval) |
| 5 | `claim_reference_validation_v2` | 22 | 3 | 16 deterministic 0.833–1.000 · 2 judged 0.947–0.996 | **0.984** | 2026-12-10 | [`…_mBoY4BmGPpfXuJ6nwwHC3R.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-21-39-00-00_claim-reference-validation-v2-e2e_mBoY4BmGPpfXuJ6nwwHC3R.eval) |
| 6 | `document_structure` | 19 | 3 | 7 deterministic all 1.000 · 2 judged 0.551–1.000 | **0.950** | 2026-12-10 | [`…_BLGmqtBHtGSzokPC3YtAzQ.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-25-50-00-00_document-structure-e2e_BLGmqtBHtGSzokPC3YtAzQ.eval) |
| 7 | `figures_tables_check` | 33 | 3 | 20 deterministic all 1.000 · 2 judged 0.888–0.985 | **0.994** | 2026-12-10 | [`…_eo5L2MzijVggTVKTFsWz7k.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-26-00-00-00_figures-tables-check-e2e_eo5L2MzijVggTVKTFsWz7k.eval) |
| 8 | `inference_validation_v2` | 32 | 3 | 18 deterministic 0.500–1.000 · 2 judged 0.962–0.966 | **0.959** | 2026-12-10 | [`…_LPUqMj88UhTCZL6jAxY2f5.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-29-10-00-00_inference-validation-v2-e2e_LPUqMj88UhTCZL6jAxY2f5.eval) |
| 9 | `literature_review_v2` | 12 | 3 | 13 deterministic 0.933–1.000 · 2 judged 0.875–0.944 | **0.979** | 2026-12-10 | [`…_fggPvmndXjwufY4DAPFvgU.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T21-00-22-00-00_literature-review-v2-e2e_fggPvmndXjwufY4DAPFvgU.eval) |
| 11 | `methodological_alignment` | 10 | 3 | 7 deterministic all 1.000 · 3 judged 0.778–0.944 | **0.966** | 2026-12-10 | [`…_mXfZpFJhiWFpGqG43UPAHP.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T21-00-22-00-00_methodological-alignment-e2e_mXfZpFJhiWFpGqG43UPAHP.eval) |
| 12 | `recommendation_check` | 15 | 3 | 18 deterministic 0.954–1.000 · 3 judged 0.944–1.000 | **0.995** | 2026-12-10 | [`…_4bCjhPHdGYHtnNqLkSDSGv.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-31-22-00-00_recommendation-check-e2e_4bCjhPHdGYHtnNqLkSDSGv.eval) |
| 13 | `reference_downloader` | 35 | 3 | 7 deterministic 0.926–1.000 | **0.988** | 2026-12-10 | [`…_3ayyc2L7R8eDrUhifJDbPF.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-31-57-00-00_reference-downloader-e2e_3ayyc2L7R8eDrUhifJDbPF.eval) |
| 14 | `reference_text_extractor` | 16 | 3 | 7 deterministic 0.935–1.000 | **0.975** | 2026-12-10 | [`…_SRjtVMxtJdqaAPgYD7Fvy5.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-32-33-00-00_reference-text-extractor-e2e_SRjtVMxtJdqaAPgYD7Fvy5.eval) |
| 15 | `reference_validation_v2` | 80 | 3 | 17 deterministic 0.833–1.000 · 1 judged 0.831 | **0.964** | 2026-12-10 | [`…_Uxzu2rCHaaGm5UC8tkjp8M.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-11-24-00-00_reference-validation-v2-e2e_Uxzu2rCHaaGm5UC8tkjp8M.eval) |
| 16 | `results_extraction` | 11 | 3 | 12 deterministic 0.863–1.000 · 2 judged 0.697–0.939 | **0.959** | 2026-12-17 | [`…_kfL9eqRiCzwVgokfoPddQi.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-17T12-47-36-00-00_results-extraction-e2e_kfL9eqRiCzwVgokfoPddQi.eval) |
| 17 | `reviewer_2` | 12 | 3 | 4 deterministic all 1.000 · 6 judged 0.903–1.000 | **0.976** | 2026-12-10 | [`…_T8vHtJWsjTEKcQVotW65E3.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-36-27-00-00_reviewer-2-e2e_T8vHtJWsjTEKcQVotW65E3.eval) |
| 18 | `reviewer_coverage_report` | 7 | 3 | 11 deterministic 0.905–1.000 · 4 judged 0.667–0.976 · 1 identification 1.000 | **0.940** | 2026-12-16 | [`…_P2ehyQkge5YDw4BR6zasaF.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-16T20-38-06-00-00_reviewer-coverage-report-e2e_P2ehyQkge5YDw4BR6zasaF.eval) |
| 19 | `revision_planning_summary` | 6 | 3 | 6 deterministic all 1.000 · 4 judged 0.667–1.000 · 1 identification 1.000 | **0.937** | 2026-12-16 | [`…_cJgJHEDMryCmS9pRBtQJfA.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-16T20-38-06-00-00_revision-planning-summary-e2e_cJgJHEDMryCmS9pRBtQJfA.eval) |
| 20 | `active_voice` | 26 | 3 | 25 deterministic 0.875–1.000 · 3 judged 0.925–1.000 | **0.979** | 2026-12-10 | [`…_76VY77MZhJ4t9AUJ5PmJp4.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-57-44-00-00_active-voice-e2e_76VY77MZhJ4t9AUJ5PmJp4.eval) |
| 21 | `concision_precision` | 18 | 3 | 26 deterministic 0.667–1.000 · 2 judged 0.955–0.995 | **0.966** | 2026-12-10 | [`…_hQ78aJ7NkKSut9pJv3DHTQ.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T19-40-05-00-00_concision-precision-e2e_hQ78aJ7NkKSut9pJv3DHTQ.eval) |
| 22 | `writing_consistency` | 21 | 3 | 30 deterministic 0.500–1.000 · 1 judged 1.000 | **0.983** | 2026-12-10 | [`…_m4ujjgDm7BGiQk8usx8cy8.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T21-00-22-00-00_writing-consistency-e2e_m4ujjgDm7BGiQk8usx8cy8.eval) |
| 23 | `narrative_synthesis` | 15 | 3 | 21 deterministic 0.939–1.000 · 2 judged 0.833–0.922 | **0.986** | 2026-12-10 | [`…_XvWf7ponns4Nc8Tiww3B8M.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-30-51-00-00_narrative-synthesis-e2e_XvWf7ponns4Nc8Tiww3B8M.eval) |
| 24 | `headers_skimmability` | 16 | 3 | 18 deterministic 0.857–1.000 · 2 judged 0.975–0.988 | **0.981** | 2026-12-10 | [`…_kMJgC3Z2sqEr3CaJcfA4NC.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-27-18-00-00_headers-skimmability-e2e_kMJgC3Z2sqEr3CaJcfA4NC.eval) |
| 25 | `audience_fit` | 16 | 3 | 20 deterministic all 1.000 · 5 judged 0.996–1.000 | **1.000** | 2026-12-10 | [`…_HdGFoqesCDdkuejwhM2Tts.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-17-02-00-00_audience-fit-e2e_HdGFoqesCDdkuejwhM2Tts.eval) |
| 26 | `reviewer_response_memos` | 6 | 3 | 8 deterministic all 1.000 · 4 judged 0.583–0.917 · 1 identification 1.000 | **0.927** | 2026-12-10 | [`…_bKKx3iC7Wo8A5FURr3xrEM.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-39-09-00-00_reviewer-response-memos-e2e_bKKx3iC7Wo8A5FURr3xrEM.eval) |
| 27 | `citation_consistency` | 11 | 3 | 20 deterministic 0.926–1.000 | **0.993** | 2026-12-10 | [`…_hTwT4D9QsEMxASG3pjou9k.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T18-17-24-00-00_citation-consistency-e2e_hTwT4D9QsEMxASG3pjou9k.eval) |
| 28 | `sentence_structure` | 12 | 3 | 22 deterministic all 1.000 · 2 judged 0.988–1.000 | **0.999** | 2026-12-10 | [`…_PNbUhuPX7QHBCYhqkbwQau.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T19-03-27-00-00_sentence-structure-e2e_PNbUhuPX7QHBCYhqkbwQau.eval) |
| 29 | `structural_checks_ger` | 43 | 3 | 10 deterministic 0.978–1.000 · 5 judged 0.907–1.000 | **0.987** | 2026-12-10 | [`…_BVrvSXVNR7oquPDXgFWE6M.eval`](https://agencyenterprise.github.io/draft-detective/evals-viewer/#/tasks/2026-12-10T21-00-22-00-00_structural-checks-ger-e2e_BVrvSXVNR7oquPDXgFWE6M.eval) |
| | **Mean across all evals** | | | | **0.973** | | |
