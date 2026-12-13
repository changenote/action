# Action change notes

This directory manages the `action` package, not the changenote CLI.

Add a note for changes to Action behavior, inputs, outputs, or CLI installation.
Documentation-only and test-only changes with no release effect need no note.
Do not create empty notes.

From the repository root, with the trusted CLI installed:

```sh
changenote add fix-release --package action --bump patch --message "Fix release behavior"
changenote status
```

Use `patch` for compatible fixes and `minor` for compatible features.
Until version `1.0.0`, use `minor` for breaking changes and describe the required migration.

Commit the note with the implementation.
Do not run `changenote version`, `changenote tag`, or the Release workflow without explicit authorization.

The Action and CLI have independent versions.
See [Action releases](../docs/development.md#action-releases) for permissions, publication, and recovery.
