# Repository instructions for AI contributors

Before editing, read `docs/team_workflow.md` and `docs/data_contract.md`. Identify
the current member/role and branch, and limit changes to that role's work. The
authorized bootstrap on `chore/project-bootstrap` covers shared documentation,
package markers, and the synthetic fixture. Subsequent implementation belongs on
the assigned feature branches; coordinate shared interface changes.

Preserve the 2022 domestic interstate FAF scope, separate CFS statistics, string
FIPS/SCTG2 codes, and undirected-state-pair split boundaries. Inspect source headers
and units before implementing mappings. Do not present synthetic data as real
observations or pending implementation as completed work.

Keep secrets, raw data, generated artifacts, caches, and image archives out of Git.
Update `docs/llm_use_log.md` for LLM-assisted work. Distinguish automated checks from
human verification and report checks and remaining implementation. Use each
member's own account for feature-branch commits and another member's PR review.
Do not push unless the user authorizes it.
