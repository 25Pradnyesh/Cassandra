# Status, 2026-12-23

Start here when you pick the project up. Requirements: [PRD.md](PRD.md). Design: [DESIGN.md](DESIGN.md).

**Works:** audits from the command line or the local page, quote checks, visible gaps, benchmark, search, sandboxed tools.
**Measured:** README, "Measured results". Raw files in `results/`.

## Next, in order
1. Run the fair test of the new judge: `python -m cassandra_audit.evals --auditor cassandra --split holdout`.
   The judge now sorts findings into bug, note and wrong, and must rule on every Slither alert (commit `269de55`).
   Judge-only reruns on saved findings, **tuning data, not a result**: dev 14 of 17 found and 0 of 4 clean flagged;
   fresh 7 of 8 and 2 of 8. One small prompt change came after that. `fresh` is tuning data from now on.
2. Then refresh the tables in README, PRD, evals README and the site (`scripts/site_results.py`).
3. Decide on exploit writing (PRD question 5). `exploit.py` has the checker; nothing calls it yet.
4. Judge order test (V6). Fine-tuning needs the owner's Kaggle or Colab sign-in.
5. Demo video, then release.

## Needs the owner
- Decide when the private GitHub repository goes public, and pick a licence first.
- Sign in to Kaggle or Colab for fine-tuning.
- Anything that costs money.

## Good to know
- A full audit uses about 90,000 input tokens of the Codex plan. Never use an Astra model.
- `--resume` needs the same commit, so do not commit during a benchmark run.
- `.swarm/` holds agent prompts and logs and is not in git.
