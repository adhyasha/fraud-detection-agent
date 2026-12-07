# Project Status & Decision Log

Last updated: 3 December 2026. Read this first when resuming work in a new session.

## Where we are
- **Phase 1 (Discovery & Scoping): complete.** Charter, PRD and Fraud Scenario Catalogue are in `docs/` (.md, .docx, .pdf).
- **Phase 2 (Synthetic data): complete and approved.** The generator is built and tested at full size (seed 42, ~42 s).
- **Phase 3 (Wave 1 detection engine): complete.** 6 sub-agents + collusion linker (36 rules), schema mapping, scoring, orchestrator, `run.py`, 50 pytest tests, first evaluation against the answer key.
- **Phase 4 (review of first list): complete.** E0288 kept on the watchlist; 48 calendar hours kept.
- **Phase 5 (Reporting & dashboard): complete, approved by Sharmila.** Excel workbook, Word/PDF assessment (exec summary + analyst appendix), self-contained interactive dashboard.
- **Phase 6 (Showcase): prepared locally, not yet published.** README, MIT licence, `.gitignore` (data/, CLAUDE.md, .claude/ left out), project page `portfolio/` (built by `python -m fraud_agent.reports.portfolio`, styled like sharmila-adhya.com), GitHub Actions for tests and Pages, `docs/06_Publishing_Guide.md`. Git and GitHub CLI are not installed yet; Sharmila publishes (her sign-in). 56 pytest tests.
- **Site card added (3 Dec 2026, on Sharmila's OK):** new "Fraud Detection Agent" section at the top of the Portfolio group on the sharmila-adhya.com artifact (version 1796313697-5e8b), plus an "AI project" link in the Portfolio nav. Private until she republishes the site. It says "link coming soon": add the GitHub Pages link once the repo is published.
- **Repo published (3 Dec 2026):** https://github.com/adhyasha/fraud-detection-agent (public, 72 files, commits use the GitHub no-reply address). Tests workflow passes on GitHub. Pages enabled; live at https://adhyasha.github.io/fraud-detection-agent/ (dashboard at `dashboard.html`). Site card now links to the live page and the repo (artifact version 1796320525-cdac); Sharmila republishes sharmila-adhya.com to make it public.
- **sharmila-adhya.com updated (3 Dec 2026, Netlify production deploy 6b11bba2c90e7e7ecf16d3b3):** "Agentic AI project" section (id `aiproject`) in the Portfolio group, with menu entry, scroll/heading-sweep/active-state like the other tabs, GitHub profile link in footer, contact card and structured data, card figures count up. The site re-renders from its JS template, so changes live in the template code, not the static HTML. Same edits on the site artifact (version 1796323724-cbdb). The Netlify site is linked to a Netlify-hosted Git repo; a future build from that repo would publish the repo's content instead.
- **Project page:** interactive bar chart (tooltips, linked cards, table view) and count-up figures.
- **Case memory added (7 Dec 2026, on Sharmila's OK):** `fraud_agent/core/memory.py`. Local SQLite history of runs, entities and findings (stable finding keys); reviewer decisions from `outputs/memory/decisions.csv` (append-only audit trail); flags labelled New / Repeat / Rising / Returned / Reopened / Review due / Held back; per-rule false-positive feedback (suggestions only, no automatic retuning). Shown in a new Case memory dashboard tab, three workbook sheets and a report subsection. Settings under `memory:` in thresholds.yaml; `--no-memory` turns it off. `outputs/memory/` (the demo's memory database and empty decisions file) is committed on Sharmila's request (7 Dec 2026); synthetic IDs only, no names. 63 pytest tests.
- **Next:** Wave 2 plug-ins.

## Phase 5 deliverables (`outputs/reports/`, rebuilt by `run.py` and by the evaluation step)
| File | For | Contents |
|---|---|---|
| `Fraud_Risk_Workbook.xlsx` | Analysts | Summary, Employees to Review, Risk Register, Findings, Scenario Summary, Controls, Rule Catalogue, Model Validation (+ by rule), Employee Scores |
| `Fraud_Risk_Assessment.docx` / `.pdf` / `.md` | Executives, audit | 1 Exec summary, 2 Scope & approach, 3 Employees to Review, 4 Typology, 5 External, 6 Preventive measures, 7 Model validation (OSFI E-23), 8 Limitations; Appendix A case detail, B rule catalogue (22 pages) |
| `Fraud_Dashboard.html` | Showcase, managers | One offline file (Plotly embedded): Overview, Employees to Review (case drill-down), Fraud typologies, External cases, Preventive measures, Model validation, About; filters; light/dark; table view for every chart |

Indicative amounts count each transaction or loan once, even when several rules flag it (internal $14.05M, external $19.13M; previously $17.77M / $19.69M with double counting). Validation is shown only when `evaluation_summary.findings_run_at` matches the current run.
Preview the dashboard: `python -m http.server 8765 --directory outputs/reports` and open http://localhost:8765/Fraud_Dashboard.html (or just double-click the file).

## Phase 3 results (synthetic data, seed 42, first run)
| Measure | Result |
|---|---|
| Record-level recall (1,942 planted records) | 99.6% |
| Finding precision (findings backed by planted records) | 99.3% |
| Employees to Review (High + Critical) | 20, all 20 planted insiders; 0 false positives |
| Other employees flagged | 1 Medium (E0288: loan officer with high default rate, driven by external synthetic-identity loans, so likely duped, not complicit) |
| Customers flagged | 279 (260 of 263 planted external cases; 3 look-alikes for analyst triage) |
| Run time | about 7 s end-to-end, plus about 6 s for pytest |

Known misses (by design, kept at catalogue thresholds): a scam wire sent on Monday after a Friday payee add (outside 48 h); 1 insider profile view 14 days + hours before the takeover; 1 credit pull near a real loan application; 2 synthetic-identity applicants whose only shared attribute was with a same-surname member.
**Caveat:** these figures are on synthetic data planted from the same catalogue the rules were written from. They prove the pipeline works end to end, not real-world accuracy. Expect lower precision on real data, and plan threshold tuning with the first line.

## How to run
```
python run.py                                  # detection -> outputs/*.csv/json, then outputs/reports/ (--no-reports to skip)
python -m fraud_agent.evaluation.evaluate      # separate step; only code that reads data/ground_truth/ -> outputs/evaluation_*; rebuilds reports with validation
python -m fraud_agent.reports.build            # rebuild reports only
python -m pytest -q                            # 56 tests: schema, loader safety, one test per rule, scoring, reports
```
To plug in another dataset: copy `fraud_agent/config/schema_map.yaml`, map its columns (and codes via `value_maps`), and run `python run.py --data-dir <folder> --config-dir <folder>`. Rules whose tables are missing are skipped, not failed.

## Decisions (with dates)
| Date | Decision |
|---|---|
| 2026-12-03 | Synthetic data only; fictional "Aurora Maple Bank" |
| 2026-12-03 | Python + standalone HTML dashboard; GitHub repo + Pages + portfolio folder for sharmila-adhya.com |
| 2026-12-03 | Detection = explainable rules + Isolation Forest anomaly score |
| 2026-12-03 | Standards: OSFI E-21/B-13/E-23, FINTRAC/PCMLTFA, Three Lines, COSO, ACFE |
| 2026-12-03 | Mid-size bank, **Ontario only** (40 branches, ~500 staff, ~10k customers, ~190k transactions) |
| 2026-12-03 | 7 internal categories (Sharmila's taxonomy) + 3 external = **10 sub-agents**, built in **2 waves** |
| 2026-12-03 | Category 6 items 6-9 and Category 7 (Cyber & Digital Channel) proposed by Claude, approved; bid rigging dropped |
| 2026-12-03 | Collusion indicator included (insider-assisted account takeover rings) |
| 2026-12-03 | Fraud mix kept: 20 of 500 employees (4%), ~0.7% of transactions (~$4.9M) |
| 2026-12-03 | Project moved to a short local path (the original path was 221 characters, over the Excel/Windows limits). Data regenerated there. **Work continues in the new folder only**; the old copy is stale |

| 2026-12-03 | Phase 3 thresholds = catalogue defaults (dormant 12+ months, funds out within 7 days; structuring 3+ deposits of $9,000-$9,999 in 21 days; new payee, then ≥$3,000 within 48 h; collusion look-back 14 days). All in `fraud_agent/config/thresholds.yaml` |
| 2026-12-03 | Risk score = 70% rules + 30% Isolation Forest anomaly (role-peer normalised); the anomaly score alone can never exceed Low |
| 2026-12-03 | Tiers: Low <40, Medium 40-64, High 65-84, Critical 85+. Employees to Review = all High + Critical |
| 2026-12-03 | First review list accepted. E0288 stays on the Medium watchlist, framed as "possibly duped by an external ring" |
| 2026-12-03 | Time windows stay in calendar hours (48 h); the weekend edge case is documented as a known limitation |
| 2026-12-03 | Phase 5 report = executive summary + analyst appendix; people shown by **ID + role only** (names masked everywhere) |
| 2026-12-03 | Portfolio branding on every page: "Fraud Detection Agent: Aurora Maple Bank (fictional)", "Portfolio project by Sharmila Adhya", synthetic-data notice |
| 2026-12-03 | Model validation gets its own tab/section, always with the "same catalogue" caveat |
| 2026-12-03 | Phase 5 approved. Phase 6 defaults (questions unanswered, recommended options taken): public repo with code + docs + reports, no synthetic data; MIT licence; no software installed and nothing published without Sharmila's OK |
| 2026-12-07 | Case memory: SQLite + decisions CSV (no new dependencies); a False positive / Cleared case is held back until its review date (default 180 days) unless new evidence appears; rules are never retuned automatically |

## How to regenerate the data
```
pip install -r requirements.txt
python -m fraud_agent.data_gen.generate            # writes data/ and outputs/Data_Review.xlsx
```

## Code so far
- `fraud_agent/data_gen/baseline.py`: normal bank activity, with deliberate legitimate edge cases (overrides, reversals, travel, large cash)
- `fraud_agent/data_gen/scenarios.py`: Wave 1 planted scenarios + answer key (`data/ground_truth/fraud_labels.csv`, never read by the agent)
- `fraud_agent/data_gen/generate.py`: CLI, data dictionary, review workbook
- `fraud_agent/reports/md_export.py`: Markdown to Word/PDF for the docs
- `fraud_agent/config/schema_map.yaml`, `thresholds.yaml`: dataset mapping; thresholds, scoring, tiers and agent list (Wave 2 plugs in here)
- `fraud_agent/core/`: `schema.py` (standard schema + validation), `loader.py` (mapping; refuses ground_truth), `links.py`/`derive.py` (household links, implied income, first-seen devices), `scoring.py` (features, Isolation Forest, 0-100 score, tiers), `catalog.py`
- `fraud_agent/agents/`: `base_agent.py` (`run(data) -> findings`; per-rule isolation and skip logic), `int1_account.py`, `int2_loan.py`, `int5_insider.py`, `ext1_payments.py`, `ext2_aml.py`, `ext3_identity.py`, `collusion.py`
- `fraud_agent/orchestrator.py`, `run.py`: one-command run; `fraud_agent/evaluation/evaluate.py`: precision/recall vs answer key
- `fraud_agent/reports/`: `common.py` (inputs, KPIs, de-duplicated amounts, palette), `controls.py` (preventive/detective controls per scenario + references), `catalogue.py`, `excel.py`, `charts.py` (PNG for Word/PDF), `narrative.py` (report text), `md_export.py`, `dashboard.py`, `build.py`
- `tests/`: Bank fixture builder + one test per rule (a meta-test fails if a rule has no test)

## Working agreement
Sharmila wants questions at every step. Each phase ends with a check-in on approach, requirements, scope, advantages, limitations and phases.
