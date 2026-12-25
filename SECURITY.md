# Security

## Report a problem in Cassandra

Please do not open a public issue for a security problem. On GitHub, open this repository's **Security** tab and choose
**Report a vulnerability**. Only the maintainer sees the report.

Say which version (`git rev-parse HEAD`), which command or page, and what an attacker gains. A small contract that shows
it helps most. This is a one-person project without a promised response time. Only the newest version on `main` gets fixes.

Worth reporting:
- A contract, report or project folder that makes Cassandra run code, read files outside the project, or write anywhere.
- A web page that can start audits or read reports through the local server on `127.0.0.1:8765`.
- Text inside a contract that hides a finding, or marks code as checked when no agent quoted it.
- A way to make a signed-in AI tool do more than answer.

Already known, no report needed:
- Contract code is sent to the AI provider you choose.
- The tools work on a copy of the project but are not cut off from the network.
- An agent can quote a real line and still misunderstand it.

## Found a bug in someone else's contract?

Tell that project privately, by its own rules. Do not post it here. Check it yourself first: some findings are wrong.
