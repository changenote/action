"""Read-only managed-merge routing shared by Actions and the Release workflow."""

import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

BATCH = ".changenote/releases.json"
MARKER = "<!-- changenote-release-pr -->"


def command(*args):
    return subprocess.check_output(args, text=True).strip()


def eligible_note(path):
    """Match the CLI's top-level note reader without decoding filename bytes."""
    parts = path.split(b"/")
    return (
        len(parts) == 2
        and parts[0] == b".changenote"
        and parts[1].endswith(b".md")
        and not parts[1].startswith(b".")
        and parts[1].lower()
        not in (b"readme.md", b"agents.md", b"claude.md", b"gemini.md")
    )


def version_sources_changed(commit, parent):
    config = json.loads(command("git", "show", parent + ":.changenote/config.json"))
    files = []
    for package in config["packages"].values():
        if "additional_version_files" in package and "version_outputs" in package:
            raise ValueError("Use only one additional version file setting per package")
        outputs = package.get("additional_version_files", package.get("version_outputs", []))
        if not isinstance(outputs, list):
            raise ValueError("Additional version files must be an array")
        for source in (package["version_file"], *outputs):
            if not isinstance(source, str) or not source:
                raise ValueError("Version sources must be relative file paths")
            path = PurePosixPath(package["path"], source)
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise ValueError("Version sources must be relative file paths")
            files.append(str(path))
    if not files:
        raise ValueError("Release configuration has no version sources")
    return bool(subprocess.check_output([
        "git", "--literal-pathspecs", "diff", "--name-only", "-z",
        parent, commit, "--", *files,
    ]))


def release_candidate(commit, parent):
    deleted = subprocess.check_output(
        ["git", "diff", "--no-renames", "--diff-filter=D", "--name-only", "-z",
         parent, commit, "--", ".changenote"]
    )
    consumed = any(eligible_note(path) for path in deleted.split(b"\0"))
    changed_batch = bool(command(
        "git", "diff", "--name-only", parent, commit, "--", BATCH
    ))
    if not consumed and not changed_batch:
        return None
    if not changed_batch and not version_sources_changed(commit, parent):
        return None
    entry = command("git", "ls-tree", commit, "--", BATCH).split()
    if not entry:
        if not consumed:
            raise ValueError("Release batch was removed without consumed notes")
        return {"release": commit, "parent": parent, "file_free": True}
    if entry[0] != "100644":
        raise ValueError("Release batch must be a regular file")
    batch = json.loads(command("git", "show", commit + ":" + BATCH))
    if (
        not isinstance(batch, list)
        or not batch
        or not all(isinstance(item, dict) for item in batch)
    ):
        raise ValueError("Release batch must be a non-empty object array")
    return {"release": commit, "parent": parent, "file_free": False}


def route(event_name, event, repository, ref, base="main"):
    result = {"manage-pr": "false", "publish": "false", "release-commit": ""}
    if ref != f"refs/heads/{base}":
        return result
    if event_name == "workflow_dispatch":
        operation = event.get("inputs", {}).get("operation", "manage-pr")
        if operation == "manage-pr":
            result["manage-pr"] = "true"
        elif operation == "retry-publication":
            result["publish"] = "true"
        else:
            raise ValueError("Unknown manual operation")
        return result
    if event_name != "push":
        raise ValueError("Unsupported event")
    if event.get("forced") is not False or event.get("deleted") is not False:
        raise ValueError("Forced or deleted pushes cannot authorize publication")
    before, after = event["before"], event["after"]
    for sha in (before, after):
        if not re.fullmatch(r"[0-9a-f]{40}", sha) or sha == "0" * 40:
            raise ValueError("Push requires two existing commit SHAs")
        command("git", "cat-file", "-e", sha + "^{commit}")
    # Require the previous branch tip on the first-parent chain, not just ancestry.
    history = command("git", "rev-list", "--first-parent", after).splitlines()
    if before not in history:
        raise ValueError("Previous tip is not on the first-parent history")
    result["manage-pr"] = "true"
    release = ""
    for commit in history[: history.index(before)]:
        parents = command("git", "rev-list", "--parents", "-n", "1", commit).split()
        if len(parents) < 2:
            raise ValueError("Release candidates require a parent")
        if release_candidate(commit, parents[1]) is not None:
            release = commit
            break
    if not release:
        return result
    pages = json.loads(
        command(
            "gh",
            "api",
            "--paginate",
            "--slurp",
            f"repos/{repository}/commits/{release}/pulls?per_page=100",
        )
    )
    if (
        not isinstance(pages, list)
        or not pages
        or not all(isinstance(page, list) for page in pages)
    ):
        raise ValueError("Invalid pull request API response")
    pulls = [pull for page in pages for pull in page]
    matches = [
        pull
        for pull in pulls
        if (
            pull.get("state") == "closed"
            and pull.get("merged_at")
            and pull.get("merge_commit_sha") == release
            and pull.get("base", {}).get("ref") == base
            and pull.get("base", {}).get("repo", {}).get("full_name") == repository
            and pull.get("head", {}).get("ref")
            in (f"changenote-release/{base}", f"narumi/chore/changenote-release-{base}")
            and (pull.get("head", {}).get("repo") or {}).get("full_name") == repository
            and (pull.get("body") or "").startswith(MARKER)
        )
    ]
    if len(matches) != 1:
        raise ValueError("New batch requires exactly one merged managed Release PR")
    result.update({"publish": "true", "release-commit": release})
    return result


def check_preview(expected, actual, ready):
    if ready != "true":
        raise ValueError("Publication preview is not ready")
    if expected and expected != actual:
        raise ValueError("Release batch changed after routing; use an explicit retry")


def main():
    if sys.argv[1:] and sys.argv[1] == "check-preview":
        check_preview(
            os.environ["EXPECTED_RELEASE_COMMIT"],
            os.environ["PREVIEW_RELEASE_COMMIT"],
            os.environ["PREVIEW_READY"],
        )
        return
    repository = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Invalid repository")
    event_name = os.environ["GITHUB_EVENT_NAME"]
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    base = "main"
    if sys.argv[1:] == ["managed-merge"]:
        base = os.environ["INPUT_BASE_BRANCH"]
        # The root Action never authorizes commands through manual inputs.
        if event_name == "workflow_dispatch":
            event = {"inputs": {"operation": "manage-pr"}}
    elif sys.argv[1:]:
        raise ValueError("Unknown routing operation")
    result = route(event_name, event, repository, os.environ["GITHUB_REF"], base)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        for key, value in result.items():
            output.write(f"{key}={value}\n")


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
        TypeError,
        subprocess.CalledProcessError,
    ) as error:
        sys.exit(f"Release routing failed: {error}")
