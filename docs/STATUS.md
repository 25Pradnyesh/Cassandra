# Status, 2026-12-25

Start here when you pick the project up. Requirements: [PRD.md](PRD.md). Design: [DESIGN.md](DESIGN.md).

**Works:** audits from the command line or the local page, quote checks, visible gaps, benchmark, search, sandboxed tools.
**Measured:** README, "Measured results". Raw files in `results/`.

**Money logic agent (`accounting`):** measured on 24 December on `data/logic`: 8 of 10 bugs by the scoring rule, 7 of 10 after
reading each hit, 4 of 10 clean twins flagged. The other three planted bugs were filed as notes. The set is now used up.

**Engine review, 24 December:** the whole backend was read by Claude and by Gemini. Fixed: crafted contracts could hang the parsers,
the planner's notes reached the agents unfenced, two findings could vanish before the judge, and an odd log line or character could
lose a paid answer. The parsers give the same output on all 353 local contracts. **The published scores were measured before
this change**, and it touches the agents' prompt, so measure again on new cases before you claim they still hold.

**Online:** the website, with saved reports only, is at https://cassandra-audit.vercel.app. To update it: `npm run build` in
`web/`, then in `web/dist` `vercel link --yes --project cassandra-audit` and `vercel deploy --prod --yes`.

**Real audited contracts:** inside their projects, with imports, 28 of 35 bugs confirmed by human auditors were found (95% CI 0.64-0.90).
Gemini audited the 21 shorter files, Codex the 7 longest. After the official fix 2 were reported again, and in both the code still has the
flaw. The first run, each file alone, found 22 of 35 (0.46-0.77). The intervals overlap, and more than the imports changed. The 125 other
findings on fixed files were not read. Details in the [evals README](../src/cassandra_audit/evals/README.md).

## Next, in order
1. Fair test of the new judge: done, README "Measured results". It shows no clear advantage over Slither once
   Slither's low-severity alerts are hidden. `holdout2` (2 January, newest prompt) says the same: 27 of 36 bugs, Slither 30, or 26 without low severity. All sets are used now: the next change needs new cases.
2. The website was rebuilt on 24 December from the owner's two references: blue engravings, see [DESIGN.md](DESIGN.md).
   Its two sample audits were made again on 24 December with six agents, after the engine review. In the run where
   nothing is broken, the judge called the predictable lottery draw a note, not a bug.
3. Exploit writing is postponed until after v1. Nothing called the checker (`exploit.py`), so it was removed; commit `85565d1` still has it. A review
   showed that it can confirm a bug that is not there and that tests can reach the network. Fix both before connecting it.
   The Foundry tool (`_forge`) also needs: path checks after remapping, compiler choice from the needed files only, and a clear
   error for a malformed `foundry.toml`.
4. Claim checker (`python -m cassandra_audit.claims`) and judge order test: done. Fine-tuning: done on 24 December.
   The small model went from 7 to 30 right out of 52, but always answering "no bug" gets 37, so Cassandra does not use it.
   See [finetune/](../finetune/README.md).
5. Everything still to do before and after version 1: [TASKS.md](TASKS.md).

## Needs the owner
- The "Owner" list in [TASKS.md](TASKS.md). The licence is MIT.
- Anything that costs money.

## Good to know
- A full audit uses about 35,000 input tokens of the Codex plan. Never use an Astra model.
- `--resume` needs the same commit, so do not commit during a benchmark run.
- `.swarm/` holds agent prompts and logs and is not in git.
