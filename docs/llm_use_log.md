# LLM use log

Record all LLM assistance and human verification. Dates use America/New_York.
Pending items are not completed verification.

| Date | Member | LLM purpose | Files involved | Human verification |
| --- | --- | --- | --- | --- |
| Before or on 2026-11-30; exact date pending confirmation | B / Shenghuan; attribution pending confirmation | Proposal analysis assistance reported in the bootstrap request; original discussion, model identity, and detailed scope are not available in this repository | Proposal artifact/path pending confirmation; no proposal file added in this bootstrap | Pending: confirm original analysis, date, member attribution, model/tool details, and accepted decisions |
| 2026-11-30 | B / Shenghuan (bootstrap requester context; confirm attribution) | Codex assistance initializing the repository skeleton, documenting roles and interfaces, and creating a synthetic fixture | `README.md`, `docs/team_workflow.md`, `docs/data_contract.md`, `AGENTS.md`, `.gitignore`, `.env.example`, `docs/llm_use_log.md`, `freight/__init__.py`, `freight/ml/__init__.py`, `tests/fixtures/faf_mode_flows_sample.csv` | Pending member review of documentation and commit. Automated branch/root, whitespace, README-link, fixture, and ignore-rule checks are recorded in the bootstrap completion message; they do not constitute human review. Official headers, units, and codes remain unverified. |
| 2026-11-30 | B / Shenghuan (identity and ML role confirmed by user) | Codex assistance implementing round-one dominant-mode aggregation, exclusion audit records, undirected state-pair keys, partition overlap validation, and synthetic unittest cases | `freight/ml/__init__.py`, `freight/ml/labels.py`, `freight/ml/grouping.py`, `tests/test_ml_labels.py`, `docs/llm_use_log.md` | Automated verification: confirmed repository root and clean `feat/ml-modeling` branch before changes; `py -3.11 -m unittest discover -s tests -p "test_ml_*.py" -v` passed all 20 tests outside the sandbox after the sandbox launcher failed. Existing Python 3.10.7 also passed all 20 tests. `git diff --check` passed. No dependencies installed. Human code review remains pending; official Other and Unknown codes still await A's source inspection. |

Each member must extend this log during implementation and reconcile pending
attribution and proposal assistance before submission. Include all LLM use in the
final contribution and disclosure statement.
