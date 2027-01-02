# Run Cassandra on pull requests

Save this as `.github/workflows/cassandra.yml`. Set the `CASSANDRA_API_URL` and
`CASSANDRA_MODEL` repository variables and the `CASSANDRA_API_KEY` repository
secret. Use the base URL of an OpenAI-style API and a model available at that URL.
Change `contract` to a path in your checkout and enable GitHub code scanning for
the SARIF upload.

```yaml
name: Cassandra audit
on: pull_request
permissions:
  contents: read
  security-events: write
jobs:
  audit:
    if: github.event.pull_request.head.repo.full_name == github.repository
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          persist-credentials: false
      - uses: 25Pradnyesh/Cassandra@v1.1.0
        id: audit
        with:
          contract: contracts/Treasury.sol
          api-url: ${{ vars.CASSANDRA_API_URL }}
          api-key: ${{ secrets.CASSANDRA_API_KEY }}
          model: ${{ vars.CASSANDRA_MODEL }}
          fail-on: high
      - uses: github/codeql-action/upload-sarif@v4
        if: ${{ !cancelled() && steps.audit.outputs.sarif != '' }}
        with:
          sarif_file: ${{ steps.audit.outputs.sarif }}
```

If the contract imports libraries, add them before the audit: `submodules: recursive` under the checkout step's `with` for
Foundry submodules, or a step that runs `npm ci --ignore-scripts` for npm packages. Imports that are missing are listed in the
report, and Slither cannot compile without them.

Use `pull_request` because `pull_request_target` can expose secrets and a write
token when a workflow checks out untrusted pull request code. Pull requests
from forks get no secrets, so this workflow skips them. Pull requests from Dependabot get none either and fail,
unless you add the key to the Dependabot secrets too.

The action receives your API key. For the strictest setup replace `v1.1.0` with the ID of its commit: a tag can be moved, a commit cannot.

Every run also installs Cassandra again. In our trial that and the audit's own tools took two minutes, without the model's time.

With a hosted API, each audit sends the contract to the model provider and costs tokens.
In version 1.1.0 a small contract used up to 90,000 input tokens, measured with the Codex program. An API call carries less, but that was not measured.

## A whole folder (after version 1.1.0)

`contract` can also be a folder. On a pull request only the contracts it changed are audited. That needs the history, so set
`fetch-depth: 0` on `actions/checkout`. `changed-only: false` audits every contract. If more than `max-files` (5) are left,
nothing is audited and the job fails, so that a large pull request does not cost money by surprise. When at least two files
are audited, Cassandra also reviews their interactions and shows the results under **Contracts together**. Cross-contract
findings appear in SARIF at the file and line where Cassandra found them.

The job summary shows findings by severity and what Cassandra did not check.
Omit `fail-on` to report findings without failing the job because of their severity.

On 30 December 2026 the published `v1.0.0` ran on a pull request with a stand-in for the API, and GitHub accepted the SARIF upload.
The same trial passed on 31 December with the code of `v1.1.0`, before its release.

## Run with a local model

Start `ollama serve` on your computer, pull a local model such as `ollama pull qwen2.5-coder:7b`, and run `cassandra audit`
with `CASSANDRA_API_URL=http://127.0.0.1:11434/v1`, `CASSANDRA_API_KEY=local`, and `CASSANDRA_MODEL=qwen2.5-coder:7b`
in your environment so your private code stays on your computer.
Start the server with `OLLAMA_CONTEXT_LENGTH=24576` or more, and raise `CASSANDRA_TIMEOUT`, because a longer prompt than the
server's limit is cut without a warning and a model without a graphics card is slow.

Do not trust a small model's result. The manual `real-audit.yml` workflow runs this setup against the public Treasury example, a
contract that is vulnerable on purpose. On [2 January 2027](https://github.com/25Pradnyesh/Cassandra/actions/runs/53266245505) `qwen2.5-coder:7b` on Linux took under 25 minutes. It found the
planted reentrancy, and also reported several bugs that are not there. `qwen2.5-coder:3b` on macOS took about an hour and reported nothing. In both reports most
functions are listed as not checked, because the models' quotes did not match the code.
