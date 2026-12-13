# Check PR notes with GitHub Actions

Use `changenote/action/check@<full-action-commit-sha>` for read-only contributor PR checks.
The CLI defaults to PR-level coverage; the Action defaults to package coverage. See [CLI checks and file patterns](https://github.com/changenote/changenote/blob/main/docs/checks.md) for coverage rules and exemptions.

## CLI-only CI example

A workflow can run the CLI directly without the check Action.
Replace the placeholder with a reviewed compatible full CLI revision from `changenote/changenote`.
Exempt PRs must use an explicit repository review policy; this job does not infer exemptions.

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@v7
    with:
      fetch-depth: 0
      persist-credentials: false
  - uses: dtolnay/rust-toolchain@stable
  - name: Install changenote
    run: cargo install --git https://github.com/changenote/changenote --rev <full-cli-commit-sha> --locked
  - name: Check notes
    env:
      BASE_BRANCH: ${{ github.base_ref }}
    run: changenote check --since "refs/remotes/origin/$BASE_BRANCH"
```

Use these steps in a `pull_request` job. The checkout must contain `refs/remotes/origin/<base branch>` and a clean tree.

## GitHub Action report

Use the check Action after checkout.
When `/setup` already ran in the same job, pass its trusted `cli-path` to reuse that installation.
Replace the Action placeholder with a reviewed full SHA.
`version` defaults to `latest`, the latest stable PyPI CLI; use an exact version with the required `v` prefix for repeatable checks.

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@v7
    with:
      fetch-depth: 0
      persist-credentials: false
  - uses: changenote/action/check@<full-action-commit-sha>
    with:
      since: refs/remotes/origin/${{ github.base_ref }}
      coverage: package
```

Run this job on `pull_request`, not a privileged event that executes contributor code.
The Action requires Linux, Bash, Git, `jq`, a clean repository root, and sufficient local history.
CLI installation needs network access to uv distribution servers and PyPI, and a compatible wheel.
Do not install the CLI from the PR revision. Checkout needs only read permission.

Use `coverage: pr` for PR-level coverage. Only set `skip-release: 'true'` with a `reason` approved under your repository's review policy.

See the [check Action inputs](../check/README.md#configuration) and [report outputs](../check/README.md#outputs), including which failures return reports.
Do not use the pending release plan as a publication-readiness check.

Hosted fork events and repository branch rules remain unverified for this Action.
A maintainer must configure and test those settings in an authorized disposable repository before relying on the hosted workflow.
No hosted test, tag creation, or publication is authorized by the local checks.
