"""Run separately with a trusted generator-capable CLI; see docs/development.md."""

import json
import shlex
import unittest

import test_actions
from test_inspect import snapshot
from test_source_links import REPOSITORY


class Generators(unittest.TestCase):
    def setUp(self):
        self.f = f = test_actions.Actions("test_no_batch")
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.git("config", "gc.auto", "0")
        f.git("config", "maintenance.auto", "false")
        f.env.update(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_REF="refs/heads/main",
                     INPUT_GITHUB_TOKEN="management-token", GITHUB_TOKEN="workflow-token",
                     REGISTRY_TOKEN="registry-secret", INPUT_ALLOW_CHANGELOG_SCRIPT="false")
        self.config = f.repo / ".changenote/config.json"
        self.changelog = f.repo / "CHANGELOG.md"
        self.calls = f.top / "generator-calls"
        self.runtime = f.bin / "test-runtime"
        self.script = f.repo / "scripts/changelog.sh"

    def configure(self, changelog, **settings):
        f = self.f
        config = json.loads(self.config.read_text())
        config.update(changelog=changelog, **settings)
        self.config.write_text(json.dumps(config))
        f.commit("configure generator")
        f.git("push", "origin", "main")

    def custom(self, *, enabled=True, group=None):
        f = self.f
        guide = (test_actions.SOURCE / "docs/github-actions.md").read_text()
        example = guide.split("## Changelog generators\n", 1)[1].split("```bash\n", 1)[1].split("```", 1)[0]
        self.script.parent.mkdir()
        self.script.write_text(example)
        self.runtime.write_text(
            '#!/usr/bin/env bash\nset -eu\n'
            f'echo call >> {shlex.quote(str(self.calls))}\n'
            'for key in GH_TOKEN GITHUB_TOKEN INPUT_GITHUB_TOKEN REGISTRY_TOKEN GITHUB_OUTPUT INPUT_PUBLISH_SCRIPT; do\n'
            '  [[ ! -v $key ]] || exit 91\n'
            'done\n'
            '[[ -f .changenote/fix.md ]]\nexec bash "$@"\n'
        )
        self.runtime.chmod(0o755)
        settings = {}
        if group:
            (f.repo / "b").mkdir()
            (f.repo / "b/VERSION").write_text("2.0.0\n")
            packages = json.loads(self.config.read_text())["packages"]
            packages["b"] = {"path": "b", "version_file": "VERSION"}
            settings = {group: [["pkg", "b"]], "packages": packages}
        self.configure({"generator": [str(self.runtime), "scripts/changelog.sh"], "enabled": enabled}, **settings)

    def test_one_trusted_command_per_batch_and_no_implicit_permission(self):
        f = self.f
        self.custom(group="fixed")
        f.action()
        f.note("Fix output")
        preview = f.cli("status", "--include-note-sections")
        self.assertIn("Fix output", preview)
        self.assertNotIn("Highlights", preview)
        before = snapshot(f.remote)
        for action in ("release", "version"):
            result, _ = f.action(action, ok=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("allow-changelog-script", result.stderr)
        f.env.update(INPUT_ALLOW_CHANGELOG_SCRIPT="true", GITHUB_EVENT_NAME="pull_request")
        for action in ("release", "version"):
            result, _ = f.action(action, ok=False)
            self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.calls.exists())
        self.assertEqual(snapshot(f.remote), before)
        self.assertEqual(f.state()["pulls"], [])
        f.env.update(GITHUB_EVENT_NAME="workflow_dispatch", INPUT_PUBLISH_SCRIPT="exit 99")
        _, out = f.action("release")
        self.assertEqual(out["pr-operation"], "created")
        self.assertEqual(self.calls.read_text(), "call\n")
        body = f.state()["pulls"][0]["body"]
        self.assertTrue(body.startswith("<!-- changenote-release-pr -->"))
        self.assertIn("### Highlights\n\nFix output", body)
        self.assertIn("Released with the fixed group.", body)
        self.assertNotIn("Patch Changes", body)
        f.git("fetch", "origin", test_actions.BRANCH)
        self.assertEqual(set(f.git("diff", "--name-only", "HEAD", "FETCH_HEAD").splitlines()), {
            "VERSION", "CHANGELOG.md", "b/VERSION", "b/CHANGELOG.md", ".changenote/fix.md",
        })
        f.git("merge", "--squash", "FETCH_HEAD")
        f.commit("multi-package release")
        f.git("push", "origin", "main")
        self.runtime.unlink()
        f.action("inspect")
        f.action("publish")
        self.assertEqual({r["body"] for r in f.state()["releases"]}, {
            "Released with the fixed group.\n", "### Highlights\n\nFix output\n",
        })
        self.assertEqual(self.calls.read_text(), "call\n")

    def test_post_merge_hooks_and_retry_do_not_require_generator_permission(self):
        f = self.f
        self.custom()
        f.env["INPUT_ALLOW_CHANGELOG_SCRIPT"] = "true"
        sha = f.release()
        self.runtime.unlink()
        pulls = f.state()["pulls"]
        pulls[0]["base"]["repo"] = {"full_name": "test/repo"}
        pulls[0]["merge_commit_sha"] = sha
        f.set_state(commit_pulls={sha: [pulls]})
        event = f.top / "event.json"
        event.write_text(json.dumps({"before": f.git("rev-parse", "HEAD^"), "after": sha,
                                     "forced": False, "deleted": False}))
        hooks = f.top / "hooks"
        f.env.update(GITHUB_EVENT_NAME="push", GITHUB_EVENT_PATH=str(event), GITHUB_SHA=sha,
                     INPUT_ALLOW_CHANGELOG_SCRIPT="false", INPUT_PUSH_GIT_TAGS="true",
                     INPUT_CREATE_GITHUB_RELEASES="true", HOOK_CALLS=str(hooks),
                     INPUT_PUBLISH_SCRIPT='echo publish >> "$HOOK_CALLS"',
                     INPUT_RELEASE_SCRIPT='echo release >> "$HOOK_CALLS"')
        for changed in ("true", "false"):
            _, outputs = f.action("release")
            self.assertEqual(outputs["release-commit"], sha)
            self.assertEqual(outputs["published"], changed)
        self.assertEqual(hooks.read_text().splitlines(), ["publish", "release"] * 2)
        self.assertEqual(self.calls.read_text(), "call\n")
        self.assertEqual(len(f.state()["releases"]), 1)

    def test_linked_hints_large_body_and_failed_update(self):
        f = self.f
        self.custom(group="linked")
        f.env["INPUT_ALLOW_CHANGELOG_SCRIPT"] = "true"
        f.note()
        f.action()
        body = f.state()["pulls"][0]["body"]
        self.assertIn("Linked version baseline: 2.0.0", body)
        self.assertIn("### Highlights", body)
        self.script.write_text("jq -n '{releases: [{package: \"pkg\", body: (\"a\" * 61000)}]}'\n")
        f.commit("large body")
        f.git("push", "origin", "main")
        _, updated = f.action()
        self.assertEqual(updated["pr-operation"], "updated")
        body = f.state()["pulls"][0]["body"]
        self.assertTrue(body.startswith("<!-- changenote-release-pr -->"))
        self.assertIn("exceed the PR body limit", body)
        self.script.write_text("exit 1\n")
        f.commit("failed generator")
        f.git("push", "origin", "main")
        before = snapshot(f.remote)
        result, _ = f.action(ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(snapshot(f.remote), before)
        self.assertEqual(f.state()["pulls"][0]["body"], body)
        self.assertEqual(self.calls.read_text().splitlines(), ["call"] * 3)

    def test_disabled_output_never_executes_the_command(self):
        f = self.f
        self.custom(enabled=False)
        f.env["INPUT_ALLOW_CHANGELOG_SCRIPT"] = "true"
        f.release()
        self.assertIn("Fix behavior", f.state()["pulls"][0]["body"])
        self.assertFalse(self.changelog.exists())
        result, _ = f.action("inspect", ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("disabled", result.stderr)
        self.assertFalse(self.calls.exists())

    def generate_credits(self, base):
        f = self.f
        self.configure({"generator": "github", "source_repository": REPOSITORY})
        f.action()
        f.note("Fix output")
        source = f.git("rev-parse", "HEAD")
        f.git("switch", "-c", base)
        f.git("push", "origin", base)
        f.env.update(INPUT_BASE_BRANCH=base, GITHUB_REF="refs/heads/" + base)
        self.assertNotIn("@alice", f.cli("status", "--include-note-sections"))
        self.assertNotIn("attribution_requests", f.state())
        end = {"hasNextPage": False}
        pull = {"number": 42, "merged": True, "baseRefName": base, "repository": {"nameWithOwner": "test/repo"}}
        commit = {"oid": source, "parents": {"totalCount": 1}, "authors": {
            "nodes": [{"user": {"login": "alice"}}], "pageInfo": end,
        }}
        f.set_state(attribution_responses=[
            {"data": {"repository": {"defaultBranchRef": {"name": "main"}, "c0": {
                "associatedPullRequests": {"nodes": [pull], "pageInfo": end},
            }}}},
            {"data": {"repository": {"p0": {"commits": {"nodes": [{"commit": commit}], "pageInfo": end}}}}},
        ])
        f.action()
        first, second = f.state()["attribution_requests"]
        self.assertEqual(first["variables"], {"owner": "test", "name": "repo"})
        self.assertIn(source, first["query"])
        self.assertIn("pullRequest(number: 42)", second["query"])
        return "[#42](https://github.com/test/repo/pull/42) by [@alice](https://github.com/alice)"

    def test_reviewed_body_replays_without_runtime_or_credits_on_all_merge_paths(self):
        for mode in ("merge", "squash", "rebase"):
            with self.subTest(mode=mode):
                if mode != "merge":
                    self.doCleanups()
                    self.setUp()
                f = self.f
                self.changelog.write_text("# History\n\n## 1.0.0\n\nPrevious.\n")
                if mode == "squash":
                    base = "main"
                    self.custom()
                    f.env["INPUT_ALLOW_CHANGELOG_SCRIPT"] = "true"
                    f.note("Fix output")
                    f.action()
                    expected = "### Highlights\n\nFix output"
                    self.runtime.unlink()
                else:
                    base = "release/1.x"
                    expected = self.generate_credits(base)
                self.assertIn(expected, f.state()["pulls"][0]["body"])
                f.git("fetch", "origin", "changenote-release/" + base)
                head = f.git("rev-parse", "FETCH_HEAD")
                f.cli("add", "later", "--minor", "pkg", "-m", "Future only")
                f.commit("newer pending note")
                if mode == "rebase":
                    f.git("cherry-pick", "--no-commit", head)
                else:
                    f.git("merge", "--no-commit", "--no-ff" if mode == "merge" else "--squash", head)
                text = self.changelog.read_text()
                self.assertIn(expected, text)
                self.changelog.write_text(text.replace("Fix output", "Reviewed text"))
                release = f.commit("release with reviewed entry")
                reviewed = f.cli("release-notes", "--package", "pkg", "--version", "1.0.1") + "\n"
                self.assertIn("Reviewed text", reviewed)
                self.assertNotIn("Future only", reviewed)
                self.assertTrue((f.repo / ".changenote/later.md").exists())
                self.script.unlink(missing_ok=True)
                self.changelog.write_text("Later edit\n")
                self.configure({"generator": "native"})
                f.git("push", "origin", base)
                remote = snapshot(f.remote)
                _, inspected = f.action("inspect")
                self.assertEqual(inspected["release-commit"], release)
                self.assertEqual(snapshot(f.remote), remote)
                f.env["INPUT_EXPECTED_RELEASE_COMMIT"] = release
                for changed in ("true", "false"):
                    _, published = f.action("publish")
                    self.assertEqual(published["published"], changed)
                    self.assertEqual([r["body"] for r in f.state()["releases"]], [reviewed])
                self.assertEqual(len(f.state().get("attribution_requests", [])), 0 if mode == "squash" else 2)
                if mode == "squash":
                    self.assertEqual(self.calls.read_text(), "call\n")

    def test_history_or_unrelated_edits_fail_before_publication(self):
        f = self.f
        self.changelog.write_text("# History\n\n## 1.0.0\n\nPrevious.\n")
        self.custom()
        f.env["INPUT_ALLOW_CHANGELOG_SCRIPT"] = "true"
        release = f.release()
        text = self.changelog.read_text()
        for edit in ("Previous.", "## 1.0.1", "unrelated", "mode"):
            with self.subTest(edit=edit):
                f.git("reset", "--hard", release)
                if edit == "unrelated":
                    (f.repo / "unrelated").write_text("not generated")
                elif edit == "mode":
                    self.changelog.chmod(0o755)
                else:
                    self.assertIn(edit, text)
                    self.changelog.write_text(text.replace(edit, "Changed"))
                f.git("add", "--", ".")
                f.git("commit", "--amend", "--no-edit")
                f.git("push", "--force", "origin", "main")
                remote = snapshot(f.remote)
                for operation in ("inspect", "publish"):
                    result, _ = f.action(operation, ok=False)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("generated release tree", result.stderr)
                    self.assertEqual(snapshot(f.remote), remote)
                    self.assertEqual(f.state()["releases"], [])
                self.assertEqual(self.calls.read_text(), "call\n")
