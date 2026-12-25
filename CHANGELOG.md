## 0.6.0

### Minor Changes

- Support structured changenote settings for additional version files, linked groups, and changelog generators while keeping existing configurations compatible.

## 0.5.0

### Minor Changes

- Show GitHub credits or custom changelog text in Release PRs with a compatible CLI.
  Set `allow-changelog-script` to `true` only for a trusted generator.
  Publication verifies the reviewed version entries without running the generator again.

## 0.4.0

### Minor Changes

- Support file-free CLI releases by deriving release identity from consumed notes and verifying the complete release tree.
  Keep historical metadata-only publication, completed note-bearing batch inspection, exact-commit guards, and retries.
  Upgrade this Action before enabling the file-free CLI.
  Replace `.changenote/releases.json` readers with verified `release-commit` and `releases` outputs.
  Create local tags from the verified plan after complete preflight.
  Release discovery does not run project package managers.
  Later note-only retractions and renames do not replace the verified release.

## 0.3.0

### Minor Changes

- Generate Release PRs from `changenote-release/<base-branch>`. Update branch rules and head-branch filters, and finish or close existing Release PRs before upgrading. Managed-merge routing still accepts the previous branch name for existing PRs and older pinned Actions.

## 0.2.0

### Minor Changes

- Breaking Action API: remove root `operation` and manage Release PRs by default. Previous `auto` callers must remove `operation` and explicitly enable both `push-git-tags` and `create-github-releases`. Previous `hooks` callers retain scripts and must set `prepare: 'false'` to keep caller-owned project preparation. Add tags-only publication, ordered registry and GitHub publication steps, stable selected-batch identity outputs, and `pr-draft` controls on root and `/manage-pr`. The CLI selected by `version` remains independent. See `docs/migration.md` for migration and recovery.

## 0.1.0

### Minor Changes

- Add complete root operations and reusable setup, preparation, PR management, and batch selection Actions.
  Reuse a trusted same-job CLI path without another installation.
  Fix publication environment scope and recheck the remote batch before writes.
  Selection now returns completed batches; gate automatic GitHub work with publication-needed.
  The root keeps its hooks default; select auto explicitly for built-in publication.

- Use seven Action entry points with separate CLI setup, environment preparation, PR checks, PR management, inspection, and GitHub publication.
  Replace select and preview with inspect; remove the release entry point and root's single-operation modes without aliases.
  Use root hooks or auto for complete workflows, and use standalone Actions for individual operations and publication retries.
  Replace the select preparation scope with inspect and remove the retry input.
  Keep the hooks default, exact-commit publication guards, historical batch verification, and managed-merge script policy.

## 0.0.1

### Patch Changes

- Publish the root, release, check, preview, and publish GitHub Actions from the dedicated action repository.
  All five Actions use uv to install a prebuilt changenote wheel from PyPI through the new `version` input, which defaults to `latest`.
  Exact CLI versions require a `v` prefix, such as `v0.9.2`; the repository no longer pins CLI source.
  Separate CLI installation steps are no longer required.

