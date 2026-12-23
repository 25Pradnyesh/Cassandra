# Status, 2026-12-23

Start here when you pick the project up. Requirements: [PRD.md](PRD.md). Design: [DESIGN.md](DESIGN.md).

**Works:** audits from the command line or the local page, quote checks, visible gaps, benchmark, search, sandboxed tools.
**Measured:** README, "Measured results". Raw files in `results/`.

## Next, in order
1. Cut false alarms: 6 of 8 new clean contracts were flagged (PRD V8a). Tune on `dev`, then test on contracts nobody tuned on.
2. Do not lose Slither's correct alerts: Cassandra missed 4 dev bugs that Slither had reported.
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
