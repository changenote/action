"""Repeat generator contracts with a trusted structured-config CLI; see docs/development.md."""

import json

import generator_integration


class StructuredConfig(generator_integration.Generators):
    def configure(self, changelog, **settings):
        # Use the same fixtures and assertions as the legacy generator suite.
        generator = changelog["generator"]
        changelog["generator"] = (
            {"type": "script", "command": generator}
            if isinstance(generator, list) else {"type": generator}
        )
        if "source_repository" in changelog:
            changelog["source_repository_url"] = changelog.pop("source_repository")
        groups = [
            {"mode": mode, "packages": packages}
            for mode in ("fixed", "linked") for packages in settings.pop(mode, [])
        ]
        if groups:
            settings.setdefault("release", {})["version_groups"] = groups
        super().configure(changelog, **settings)

    def test_check_uses_explicit_since_and_structured_filters(self):
        f = self.f
        self.configure({"generator": "native"}, check={
            "base_ref": "unused",
            "file_patterns": {"include": ["src/**"], "exclude": ["src/generated/**"]},
        })
        f.env["INPUT_SINCE"] = f.git("rev-parse", "HEAD")
        (f.repo / "src/generated").mkdir(parents=True)
        (f.repo / "src/generated/data").write_text("generated")
        f.commit("excluded change")
        _, excluded = f.action("check")
        self.assertEqual(json.loads(excluded["check-report"])["changed_packages"], [])
        (f.repo / "src/main").write_text("source")
        f.commit("included change")
        result, included = f.action("check", ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(json.loads(included["check-report"])["uncovered_packages"], ["pkg"])

    def test_native_mirrors_and_linked_baseline_replay_after_config_change(self):
        f = self.f
        f.npm_project()
        (f.repo / "peer").mkdir()
        (f.repo / "peer/VERSION").write_text("2.4.9\n")
        self.configure(
            {"generator": "native"},
            packages={
                "pkg": {"path": ".", "version_file": "VERSION", "additional_version_files": ["package.json"]},
                "peer": {"path": "peer", "version_file": "VERSION"},
            },
            release={
                "version_groups": [{"mode": "linked", "packages": ["pkg", "peer"]}],
                "paused_packages": ["peer"],
            },
        )
        f.cli("add", "paused", "--minor", "peer", "-m", "Paused change")
        f.commit("paused note")
        release = f.release()
        body = f.state()["pulls"][0]["body"]
        self.assertIn("Linked version baseline: 2.4.9", body)
        self.assertIn("Fix behavior", body)
        self.assertNotIn("Paused change", body)
        self.assertTrue((f.repo / ".changenote/paused.md").exists())
        for path in ("package.json", "package-lock.json"):
            self.assertEqual(json.loads(f.git("show", f"{release}:{path}"))["version"], "2.4.10")
        config = json.loads(self.config.read_text())
        del config["packages"]["pkg"]["additional_version_files"]
        self.config.write_text(json.dumps(config))
        f.commit("remove mirror from current configuration")
        f.git("push", "origin", "main")
        _, inspected = f.action("inspect")
        self.assertEqual(inspected["release-commit"], release)
        for changed in ("true", "false"):
            _, published = f.action("publish")
            self.assertEqual(published["published"], changed)
        self.assertEqual(len(f.state()["releases"]), 1)
