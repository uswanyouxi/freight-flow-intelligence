# LLM use log

Record all LLM assistance and human verification. Dates use America/New_York.
Pending items are not completed verification.

| Date | Member | LLM purpose | Files involved | Human verification |
| --- | --- | --- | --- | --- |
| Before or on 2026-11-30; exact date pending confirmation | B / Shenghuan; attribution pending confirmation | Proposal analysis assistance reported in the bootstrap request; original discussion, model identity, and detailed scope are not available in this repository | Proposal artifact/path pending confirmation; no proposal file added in this bootstrap | Pending: confirm original analysis, date, member attribution, model/tool details, and accepted decisions |
| 2026-11-30 | B / Shenghuan (bootstrap requester context; confirm attribution) | Codex assistance initializing the repository skeleton, documenting roles and interfaces, and creating a synthetic fixture | `README.md`, `docs/team_workflow.md`, `docs/data_contract.md`, `AGENTS.md`, `.gitignore`, `.env.example`, `docs/llm_use_log.md`, `freight/__init__.py`, `freight/ml/__init__.py`, `tests/fixtures/faf_mode_flows_sample.csv` | Pending member review of documentation and commit. Automated branch/root, whitespace, README-link, fixture, and ignore-rule checks are recorded in the bootstrap completion message; they do not constitute human review. Official headers, units, and codes remain unverified. |
| 2026-11-30 | B / Shenghuan (identity and ML role confirmed by user) | Codex assistance implementing round-one dominant-mode aggregation, exclusion audit records, undirected state-pair keys, partition overlap validation, and synthetic unittest cases | `freight/ml/__init__.py`, `freight/ml/labels.py`, `freight/ml/grouping.py`, `tests/test_ml_labels.py`, `docs/llm_use_log.md` | Automated verification: confirmed repository root and clean `feat/ml-modeling` branch before changes; `py -3.11 -m unittest discover -s tests -p "test_ml_*.py" -v` passed all 20 tests outside the sandbox after the sandbox launcher failed. Existing Python 3.10.7 also passed all 20 tests. `git diff --check` passed. No dependencies installed. Human code review remains pending; official Other and Unknown codes still await A's source inspection. |
| 2026-11-30 | B / Shenghuan | Codex assistance implementing seeded undirected-state-pair train/holdout splitting, synthetic split tests, checking installed dependencies, and drafting output fields for B/C review | `freight/ml/splitting.py`, `tests/test_ml_splitting.py`, `docs/ml_training.md`, `docs/llm_use_log.md` | Automated: confirmed expected repository root and clean `feat/ml-training` branch; all 30 old/new ML unittest tests passed with Python 3.10.7 and with `py -3.11` (3.11.9, outside sandbox). `git diff --check` passed. Python 3.11 imports PyArrow 26.0.0 and pandas 3.0.6 but lacks scikit-learn; Python 3.10 lacks scikit-learn and checked Parquet readers. No dependency installation or dependency-file edits. Training entry point and output production deferred due to missing scikit-learn. Human code/schema review and official mode-code verification remain pending. |
| 2026-11-30 | B / Shenghuan | Codex assistance fixing the decimal holdout-count boundary, implementing the PyArrow majority-class baseline CLI, adding synthetic tests/generator, and running an actual synthetic Parquet smoke test | `freight/ml/splitting.py`, `freight/ml/train.py`, `tests/test_ml_splitting.py`, `tests/test_ml_train.py`, `tests/make_synthetic_faf_parquet.py`, `docs/llm_use_log.md`; generated inputs/results remain ignored under `artifacts/` | Automated: all 44 unittest tests passed on Python 3.11.9, including 50 pairs at 0.14 yielding 7 holdout pairs, schema/type failures, and training-only majority selection. Shenghuan also reports independently running all 44 tests successfully in PowerShell. Actual CLI run with PyArrow 26.0.0 produced three readable artifacts, all marked `data_kind=synthetic`; 4 training pairs / 24 labels, 1 holdout pair / 6 labels; accuracy 0.6666666666666666, macro F1 0.4. All generated files are ignored by Git. Output schema remains a draft pending B/C confirmation; formal mode codes await A. No scikit-learn installed and no dependency files changed. Human code/schema review remains pending. |

Each member must extend this log during implementation and reconcile pending
attribution and proposal assistance before submission. Include all LLM use in the
final contribution and disclosure statement.

## Synthetic baseline verification (2026-11-30)

Checked both `--help` outputs before using the supported arguments. Commands run
from the repository root with the existing Python 3.11.9 interpreter:

```powershell
py -3.11 tests/make_synthetic_faf_parquet.py --help
py -3.11 -m freight.ml.train --help
py -3.11 tests/make_synthetic_faf_parquet.py --output artifacts/synthetic/faf_mode_flows.parquet
py -3.11 -m freight.ml.train --input artifacts/synthetic/faf_mode_flows.parquet --output-dir artifacts/ml-synthetic --seed 17 --holdout-fraction 0.2 --data-kind synthetic --other-unknown-mode-codes TEST_UNKNOWN
```

`TEST_UNKNOWN` is a synthetic test code, not an official FAF mapping. The run read
66 rows, retained 30 labels, and excluded one group for each of the three reasons.
The majority class fitted on training labels was `01`. Opened and parsed
`artifacts/ml-synthetic/metrics.json`, `artifacts/ml-synthetic/confusion_matrix.csv`
(4 rows), and `artifacts/ml-synthetic/holdout_predictions.csv` (6 rows), checked
the synthetic marker in the JSON and every CSV row, and confirmed 4 training pairs
and 1 holdout pair. The output schema status is `pending_b_c_confirmation`.
These scores validate synthetic plumbing only, not real freight performance.
Verified that the generated Parquet and all three outputs are ignored by Git.
