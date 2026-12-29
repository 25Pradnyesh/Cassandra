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
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: 25Pradnyesh/cassandra@main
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

Use `pull_request` because `pull_request_target` can expose secrets and a write
token when a workflow checks out untrusted pull request code. Pull requests
from forks get no secrets, so this workflow skips them. Pull requests from Dependabot get none either and fail,
unless you add the key to the Dependabot secrets too.

The action receives your API key, so replace `main` with the ID of a commit you trust. `main` can change at any time.

Every run also installs Cassandra again. In our trial that and the audit's own tools took two minutes, without the model's time.

Every audit run sends the contract to the model provider and costs tokens.
A small contract uses about 90,000 input tokens.

The job summary shows findings by severity and what Cassandra did not check.
Omit `fail-on` to report findings without failing the job because of their severity.

Other repositories can use this action once the Cassandra repository is public.
On 29 December 2026 the action ran on GitHub with a stand-in for the API, on a push. Not tried yet:
a real API, a pull request, and the SARIF upload.
