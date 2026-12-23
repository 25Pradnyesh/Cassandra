# Status, 2026-12-24

Start here when you pick the project up. Requirements: [PRD.md](PRD.md). Design: [DESIGN.md](DESIGN.md).

**Works:** audits from the command line or the local page, quote checks, visible gaps, benchmark, search, sandboxed tools.
**Measured:** README, "Measured results". Raw files in `results/`.

**Money logic agent (`accounting`):** measured on 24 December on `data/logic`: 8 of 10 bugs by the scoring rule, 7 of 10 after
reading each hit, 4 of 10 clean twins flagged. The other three planted bugs were filed as notes. The set is now used up.

**Online:** the website, with saved reports only, is at https://cassandra-audit.vercel.app. To update it: `npm run build` in
`web/`, then in `web/dist` `vercel link --yes --project cassandra-audit` and `vercel deploy --prod --yes`.

## Next, in order
1. Fair test of the new judge: done, README "Measured results". It shows no clear advantage over Slither once
   Slither's low-severity alerts are hidden. `dev`, `fresh`, `holdout` and `logic` are all used now: the next change needs new cases.
2. The website still shows the older scores. `web/src/data/results.json` has the new ones; showing them, and
   showing notes apart from bugs, are front-end changes. All are approved, on hold until the owner sends design
   resources. The page also needs the name of the new class (`BUG_CLASSES` in `web/src/lib/matrix.ts`).
3. Exploit writing is postponed until after v1. `exploit.py` has the checker; nothing calls it yet. A review
   showed that it can confirm a bug that is not there and that tests can reach the network. Fix both before connecting it.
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
