# Status, 2026-12-23

Start here when you pick the project up. Requirements: [PRD.md](PRD.md). Design: [DESIGN.md](DESIGN.md).

**Works:** audits from the command line or the local page, quote checks, visible gaps, benchmark, search, sandboxed tools.
**Measured:** README, "Measured results". Raw files in `results/`.

## Next, in order
1. Fair test of the new judge: done, README "Measured results". It shows no clear advantage over Slither once
   Slither's low-severity alerts are hidden. `dev`, `fresh` and `holdout` are all used now: the next change needs new cases.
2. The website still shows the older scores. `web/src/data/results.json` has the new ones; showing them, and
   showing notes apart from bugs, are front-end changes that wait for the owner.
3. Exploit writing is postponed until after v1. `exploit.py` has the checker; nothing calls it yet.
4. Claim checker (`python -m cassandra_audit.claims`) and judge order test: done. Fine-tuning scripts are in `finetune/` and need the owner's Kaggle sign-in.
5. Demo video, then release.

## Needs the owner
- Decide when the private GitHub repository goes public. The licence is MIT.
- Sign in to Kaggle for fine-tuning (planned, on their laptop).
- Anything that costs money.

## Good to know
- A full audit uses about 90,000 input tokens of the Codex plan. Never use an Astra model.
- `--resume` needs the same commit, so do not commit during a benchmark run.
- `.swarm/` holds agent prompts and logs and is not in git.
