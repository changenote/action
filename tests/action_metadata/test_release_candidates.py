"""Exercise read-only release discovery in standalone temporary repositories."""

import contextlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/action/publication.sh"
BATCH = ".changenote/releases.json"
spec = importlib.util.spec_from_file_location("candidate_routing", ROOT / "scripts/action/route-release.py")
routing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(routing)


class ReleaseCandidates(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = dict(os.environ, GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                        GIT_AUTHOR_EMAIL="fixture@example.invalid", GIT_COMMITTER_EMAIL="fixture@example.invalid",
                        GIT_OPTIONAL_LOCKS="0")
        self.git("init", "-q", "-b", "main")
        (self.root / ".changenote").mkdir()
        (self.root / "VERSION").write_text("1.0.0\n")
        (self.root / ".changenote/config.json").write_text(json.dumps({
            "packages": {"pkg": {"path": ".", "version_file": "VERSION"}},
        }))

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.env, text=True).strip()

    def commit(self):
        self.git("add", "--", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def select(self, ok=True):
        before = (self.git("show-ref"), self.git("status", "--porcelain"))
        result = subprocess.run(
            ["bash", "-c", """source "$1"
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
base_sha=$2
find_publication_batch
jq -n --arg release "$release" --arg parent "$parent" --argjson file_free "$file_free" '{release: $release, parent: $parent, file_free: $file_free}'
""", "select-release", str(SCRIPT), self.git("rev-parse", "HEAD")],
            cwd=self.root, env=self.env, text=True, capture_output=True,
        )
        self.assertEqual((self.git("show-ref"), self.git("status", "--porcelain")), before)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        return result.stderr

    def release(self):
        note = self.root / ".changenote/fix.md"
        note.write_text("---\npkg: patch\n---\nFix\n")
        parent = self.commit()
        note.unlink()
        (self.root / "VERSION").write_text("1.0.1\n")
        return parent

    def test_file_free_release_and_later_unrelated_commit(self):
        parent = self.release()
        release = self.commit()
        (self.root / "later").write_text("unrelated")
        self.commit()
        self.assertEqual(self.select(), {"release": release, "parent": parent, "file_free": True})

    def test_note_only_retractions_and_renames_preserve_the_release(self):
        for saved in (False, True):
            if saved:
                self.doCleanups()
                self.setUp()
            parent = self.release()
            if saved:
                (self.root / BATCH).write_text('[{"package":"pkg"}]')
            release = self.commit()
            for change in ("remove", "rename", "paused"):
                with self.subTest(saved=saved, change=change):
                    note = self.root / ".changenote/pending.md"
                    note.write_text("---\npkg: patch\n---\nLater fix\n")
                    if change == "paused":
                        config = self.root / ".changenote/config.json"
                        value = json.loads(config.read_text())
                        value["ignore"] = ["pkg"]
                        config.write_text(json.dumps(value))
                    maintenance_parent = self.commit()
                    if change == "rename":
                        note.rename(note.with_name("renamed.md"))
                    else:
                        note.unlink()
                    maintenance = self.commit()
                    self.assertEqual(self.select(), {
                        "release": release, "parent": parent, "file_free": not saved,
                    })
                    with contextlib.chdir(self.root):
                        self.assertIsNone(routing.release_candidate(maintenance, maintenance_parent))
                        self.assertEqual(routing.release_candidate(release, parent), {
                            "release": release, "parent": parent, "file_free": not saved,
                        })

    def mirror_change(self, **settings):
        config = self.root / ".changenote/config.json"
        config.write_text(json.dumps({"packages": {"pkg": {
            "path": ".", "version_file": "VERSION", **settings,
        }}}))
        (self.root / "mirror").mkdir()
        (self.root / "mirror/VERSION").write_text("1.0.0\n")
        note = self.root / ".changenote/fix.md"
        note.write_text("---\npkg: patch\n---\nFix\n")
        parent = self.commit()
        note.unlink()
        (self.root / "mirror/VERSION").write_text("9.0.0\n")
        return self.commit(), parent

    def test_additional_version_source_change_is_a_candidate(self):
        release, parent = self.mirror_change(version_outputs=["mirror/VERSION"])
        expected = {"release": release, "parent": parent, "file_free": True}
        self.assertEqual(self.select(), expected)
        with contextlib.chdir(self.root):
            self.assertEqual(routing.release_candidate(release, parent), expected)

    def test_structured_mirror_change_uses_the_parent_configuration(self):
        release, parent = self.mirror_change(additional_version_files=["mirror/VERSION"])
        (self.root / ".changenote/config.json").write_text("{}")
        self.commit()
        expected = {"release": release, "parent": parent, "file_free": True}
        self.assertEqual(self.select(), expected)
        with contextlib.chdir(self.root):
            self.assertEqual(routing.release_candidate(release, parent), expected)

    def test_conflicting_mirror_settings_fail_both_selectors(self):
        release, parent = self.mirror_change(additional_version_files=[], version_outputs=[])
        self.assertIn("Use only one additional version file setting", self.select(ok=False))
        with contextlib.chdir(self.root), self.assertRaisesRegex(ValueError, "Use only one"):
            routing.release_candidate(release, parent)

    def test_invalid_mirror_list_fails_both_selectors(self):
        release, parent = self.mirror_change(additional_version_files="mirror/VERSION")
        self.assertIn("Additional version files must be an array", self.select(ok=False))
        with contextlib.chdir(self.root), self.assertRaisesRegex(ValueError, "must be an array"):
            routing.release_candidate(release, parent)

    def test_empty_mirror_cannot_select_a_package_directory(self):
        release, parent = self.mirror_change(path="mirror", additional_version_files=[""])
        self.assertIn("relative file paths", self.select(ok=False))
        with contextlib.chdir(self.root), self.assertRaisesRegex(ValueError, "relative file paths"):
            routing.release_candidate(release, parent)

    def test_historical_batch_and_migration_deletion(self):
        parent = self.release()
        (self.root / BATCH).write_text(json.dumps([{"package": "pkg"}]))
        release = self.commit()
        self.assertEqual(self.select(), {"release": release, "parent": parent, "file_free": False})
        parent = self.release()
        (self.root / BATCH).unlink()
        release = self.commit()
        self.assertEqual(self.select(), {"release": release, "parent": parent, "file_free": True})

    def test_version_edits_and_ignored_markdown_are_not_candidates(self):
        names = ["README.md", "aGeNtS.md", "CLAUDE.md", "GEMINI.md", ".hidden.md", "nested/note.md"]
        for name in names:
            path = self.root / ".changenote" / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("ignored")
        self.commit()
        for name in names:
            (self.root / ".changenote" / name).unlink()
        (self.root / "VERSION").write_text("2.0.0\n")
        self.commit()
        self.assertEqual(self.select()["release"], "")

    def test_invalid_newest_batch_is_not_skipped(self):
        self.release()
        self.commit()
        (self.root / BATCH).write_text("[]")
        self.commit()
        self.assertIn("non-empty object array", self.select(ok=False))

    def test_batch_removal_without_consumed_notes_is_rejected(self):
        self.release()
        (self.root / BATCH).write_text('[{"package":"pkg"}]')
        self.commit()
        (self.root / BATCH).unlink()
        self.commit()
        self.assertIn("removed without consumed notes", self.select(ok=False))

    def test_root_batch_and_symlink_batch_are_rejected(self):
        (self.root / BATCH).write_text('[{"package":"pkg"}]')
        self.commit()
        self.assertIn("root commit", self.select(ok=False))
        (self.root / BATCH).unlink()
        (self.root / BATCH).symlink_to("../VERSION")
        self.commit()
        self.assertIn("regular file", self.select(ok=False))

    @unittest.skipUnless(os.name == "posix", "requires byte filenames")
    def test_non_utf8_consumed_note_path_is_not_decoded(self):
        name = os.fsdecode(b"fix-\xff.md")
        path = self.root / ".changenote" / name
        path.write_text("note")
        parent = self.commit()
        path.unlink()
        (self.root / "VERSION").write_text("1.0.1\n")
        release = self.commit()
        self.assertEqual(self.select(), {"release": release, "parent": parent, "file_free": True})
