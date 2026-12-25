# Action repository migration

The Action implementation belongs to `changenote/action`.
The Rust CLI and its crates.io and PyPI publication belong to `changenote/changenote`.
The repositories have independent versions and commit SHAs.
The Action `version` input selects a published CLI, not the Action release.

## Structured CLI settings

Existing configurations still work. The Action does not rewrite `.changenote/config.json`.

1. Pin a reviewed commit from [Action v0.6.0](https://github.com/changenote/action/releases/tag/v0.6.0) or later and use [CLI v0.18.0](https://github.com/changenote/changenote/releases/tag/v0.18.0) or later in every job **before** migrating. For example, set `version: 'v0.18.0'` to select that CLI.
2. Follow the [CLI migration table](https://github.com/changenote/changenote/blob/main/docs/configuration.md#migrate-to-structured-settings). Use one name per setting. Move all fixed and linked groups together.
3. Compare `changenote status` and PR check results before and after the change. Review the Release PR for the expected linked baseline, version files, lockfiles, and changelog entries.

`check.base_ref` does not change the Action's `base-branch` or override the required `since` input for `/check`.
The CLI applies file filters and paused packages. A script generator still requires [explicit permission](github-actions.md#changelog-generators).

For rollback, restore the old settings before downgrading tools. Keep a compatible Action and CLI for inspection and retries of existing releases: replay reads the release parent's configuration, not today's settings.

## File-free release identity

New CLI releases do not save `.changenote/releases.json`. Historical metadata-only batches remain supported. Note-bearing historical batches require complete existing publication.

1. Merge and review this Action support before enabling the file-free CLI in production.
2. Pin each operation to the same reviewed compatible Action SHA and exact CLI version. For a trusted source-built CLI in the same job, pass `cli-path` explicitly; changing `PATH` alone does not override installation.
3. Replace file readers with the verified `release-commit` and `releases` outputs. Update registry/build helpers to check both the selected SHA and package metadata. A shallow build checkout does not need release-parent history when those verified outputs are supplied.
4. Commit the deletion of the old batch file with the other generated outputs on the first nonempty version run.

Use complete history for local `tag`. Missing tags are not release-membership evidence.

The release owner must activate reviewed pins only after local checks and both supported-writer CI runs pass. Consumer maintainers, including `changenote/example`, must update their own scripts and pins separately. Account setup, branch rules, native builds, and real publication retries remain owner-operated checks in an explicitly authorized disposable repository. Local mocks do not prove those paths and do not authorize package publication or release workflow dispatch.

After a file-free release is committed, retain compatible new tooling to inspect and retry that exact SHA. Old tooling alone cannot recover a release without its batch file. Do not invent a batch, rewrite release commits, move tags, or replace existing release text. For a partial publication, retry only the missing operations after inspection.

## Release PR branch names

New Release PRs use `changenote-release/<base-branch>` instead of `narumi/chore/changenote-release-<base-branch>`.
Use this name for both root and `/manage-pr`.

1. Update branch rules and workflow head-branch filters to allow the new name.
2. Before upgrading, merge and finish publication for the existing Release PR, or close it without merging.
   - Do not rely on the Action to rename or clean up old branches and PRs.
3. Update repository-owned managed-merge routing to recognize the new head name when updating Action pins.
   - The Action and CLI repository routers accept both names so existing managed merges and older pinned Actions remain valid.

## Root release controls

This is a breaking Action API change under the pre-1.0 minor-release policy.
Remove `operation` from root calls. There is no replacement mode selector.
GitHub may only warn about undeclared `with` inputs; do not expect a hard failure for `operation`.

1. Previous `operation: hooks` callers: remove `operation` and retain the scripts.
   - Set `prepare: 'false'` to retain caller-owned preparation. The old mode skipped preparation regardless of the input default.
2. Previous `operation: auto` callers: remove `operation` and set both `push-git-tags: 'true'` and `create-github-releases: 'true'`.
3. No-input callers: PR-only writes remain the default. Set `prepare: 'false'` for caller-owned preparation.

Adding either script restricts publication to a new managed merge in the triggering push. Do not rely on later pushes for catch-up.
Selected built-in work runs between `publish-script` and `release-script`. Keep both controls false when a script owns tags or Releases.

Do not use `publication-needed` as a registry check or a script-execution gate.
See [examples and draft PR behavior](github-actions.md#small-root-examples).

Use standalone `/publish` only for full publication. Manual root invocations remain PR-only.
For script-only or tags-only recovery, re-run the original eligible root invocation with the same inputs.
Scripts repeat on retries, including completed GitHub work; make them safe for partial and completed uploads.

Changes to external consumer pins and inputs require separate authorization and must ship together.

## Composable Action interfaces

| Previous interface | Replacement |
| --- | --- |
| `changenote/action/release` | Root with explicit `push-git-tags: 'true'` and `create-github-releases: 'true'` |
| `changenote/action/select` or `changenote/action/preview` | `changenote/action/inspect` |
| Root `operation: manage-pr` | `changenote/action/manage-pr` |
| Root `operation: select` | `changenote/action/inspect` |
| Root `operation: publish` | `changenote/action/publish` |
| Root `operation: retry-publication` | Inspect, then publish with the inspected commit |
| Root `retry` input | Remove it; inspection always includes completed batches |
| Root `expected-release-commit` input | Pass the guard to standalone `publish` |
| Preparation scope `select` | Preparation scope `inspect` |
| Preparation scope `retry-publication` | Use `inspect`, then inspect and publish explicitly |

Do not pass a manual workflow menu choice directly into root.
Use standalone Actions for manual PR work and publication retries, as the [composed workflow](https://github.com/changenote/example/blob/main/examples/actions/composed.yml) does.

When replacing a root operation, use `/prepare` first or retain caller-owned preparation.
Keep the same tool versions for preparation and the standalone operation. For Rust, set `RUSTUP_TOOLCHAIN` in the caller when it must override a checked-in toolchain file.
See [environment preparation](github-actions-reference.md#environment-preparation) for scopes and commit guards.

Gate automatic GitHub work with `publication-needed`, not a nonempty `release-commit`.
Keep manual downstream retries explicit. GitHub completion does not describe registry or artifact completion.
After CI, supply `expected-release-commit` to lock the publication target.

## CLI version selection

Use `latest` or an exact stable PyPI CLI version with a required `v` prefix.
Use the same exact compatible CLI and project tool versions across PR generation, inspection, and publication.
Do not transfer executable paths between jobs.
See [CLI compatibility](development.md#published-cli-compatibility).

## Production cutover

Existing full-SHA pins keep executing their historical code.
Migrate the workflow and Action SHA together.

1. Have a maintainer review and make the new Action revision available before downstream cutover.
2. Obtain the actual reviewed full Action SHA. Do not invent a SHA or use an old CLI repository SHA.
3. Update downstream Action paths, preparation scopes, operation calls, and contract tests together.
4. Preserve the external-CI commit guard, permission boundaries, concurrency, and manual retry policy.
5. Test hosted behavior in an authorized disposable repository before production adoption.

Documentation SHA placeholders are templates, not production pins.
Creating a branch or PR does not authorize package publication, version tags, a production Release run, or registry uploads.

## Verification and hosted handoff

Local Git and mocked GitHub tests do not establish hosted release readiness.
Current local verification evidence belongs in the implementation PR; historical CI results are not evidence for a changed revision.

| Responsible role | Prerequisite and action | Expected result and unverified behavior | Restriction |
| --- | --- | --- | --- |
| Repository maintainer | After separate authorization, use a disposable repository and reviewed Action SHA to exercise push, manual PR management, and exact-commit publication retries. | Confirm event delivery, wheel/tool installation, dependency caches, token scopes, branch rules, merge association, script order, and partial-publication recovery. | No production release is authorized by local completion. |
| Repository maintainer | Configure an approved App token if Release PR CI must run. | Confirm PR workflow delivery and permission boundaries, which local mocks cannot prove. | Do not grant extra token scopes without review. |
| CLI and example maintainers | After the new SHA is available and reviewed, update their workflows and contract tests together. | Confirm the seven-entry API and CI-selected commit guards work with the selected CLI. | Keep current production pins until coordinated migration is ready. |
| Registry/project owner | Review artifacts and obtain specific upload authorization before testing registry publication. | Confirm credentials, OIDC, registry ownership, and deployment approvals. | Dummy-command tests authorize no upload. Never send secrets through chat. |

## Rollback and recovery

Disable affected workflows and cancel active runs separately before unsafe automation continues.
Before rollout, record the previous reviewed full Action SHA, root mode, preparation setup, and inputs.
Restore that SHA and its matching workflow, including historical paths and `operation`; remove inputs the old Action does not support.
If the old interface cannot represent registry-script plus built-in publication, disable automation and recover explicitly. Never omit a publication step silently.
Code rollback does not undo remote tags, GitHub Releases, or registry uploads.

Inspect remote publication state before retrying a partial failure.
Do not edit saved release batches, move existing tags, or replace published artifacts.
Complete the latest batch before merging another Release PR.
Use a new release to correct a faulty published version.
