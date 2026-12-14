"""
Unit tests for scripts/build_target_operations.py

These tests exercise the pure-logic functions (parse_repositories,
parse_bool, write_outputs) in isolation, without touching the network,
the file-system (beyond tmp files created by tmp_path), or git.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

# Make the scripts/ package importable without installation.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import build_target_operations as bto
import client_workflow_pin as cwp
from common import (
    PIN_CLASS_DEVELOPMENT,
    PIN_CLASS_PRODUCTION,
    parse_historical_repository_names,
    parse_historical_repository_pin_classes,
    parse_repositories,
)

UNINITIALIZED_RELEASE_POINTERS = {
    "schema_version": 1,
    "major": 0,
    "tags": {"current": "v0", "next": "next", "previous": "previous"},
    "pointers": {
        "current": {"sha": "", "semver": "", "updated_at": ""},
        "next": {"sha": "", "semver": "", "updated_at": ""},
        "previous": {"sha": "", "semver": "", "updated_at": ""},
    },
}

# ── parse_repositories ────────────────────────────────────────────────────────


class TestParseRepositories:
    def test_list_of_strings(self) -> None:
        content = json.dumps(["elastic/foo", "elastic/bar"])
        result = parse_repositories(content)
        assert result == ["elastic/bar", "elastic/foo"]  # sorted

    def test_object_with_repositories_key(self) -> None:
        content = json.dumps({"repositories": ["elastic/zoo", "elastic/abc"]})
        result = parse_repositories(content)
        assert result == ["elastic/abc", "elastic/zoo"]

    def test_deduplication(self) -> None:
        content = json.dumps(["elastic/dup", "elastic/dup", "elastic/other"])
        result = parse_repositories(content)
        assert result == ["elastic/dup", "elastic/other"]

    def test_whitespace_trimmed(self) -> None:
        content = json.dumps(["  elastic/trimmed  "])
        result = parse_repositories(content)
        assert result == ["elastic/trimmed"]

    def test_empty_repositories_key(self) -> None:
        content = json.dumps({"repositories": []})
        result = parse_repositories(content)
        assert result == []

    def test_empty_list(self) -> None:
        result = parse_repositories(json.dumps([]))
        assert result == []

    def test_empty_string_returns_empty(self) -> None:
        result = parse_repositories("")
        assert result == []

    def test_invalid_entry_raises(self) -> None:
        content = json.dumps(["not-a-valid-repo"])
        with pytest.raises(SystemExit, match="Invalid repository entry"):
            parse_repositories(content)

    def test_non_string_entry_raises(self) -> None:
        content = json.dumps([123])
        with pytest.raises(SystemExit, match="Invalid repository entry"):
            parse_repositories(content)

    def test_invalid_top_level_type_raises(self) -> None:
        content = json.dumps("a string, not a list or dict")
        with pytest.raises(SystemExit):
            parse_repositories(content)

    def test_repositories_not_a_list_raises(self) -> None:
        content = json.dumps({"repositories": "elastic/foo"})
        with pytest.raises(SystemExit, match="`repositories` must be a list"):
            parse_repositories(content)

    def test_object_without_pin_class_raises(self) -> None:
        content = json.dumps({"repositories": [{"repository": "elastic/foo"}]})
        with pytest.raises(SystemExit, match="pin-class"):
            parse_repositories(content)

    def test_historical_names_accept_objects_without_pin_class(self) -> None:
        content = json.dumps({"repositories": [{"repository": "elastic/foo"}]})
        assert parse_historical_repository_names(content) == ["elastic/foo"]

    def test_historical_pin_classes_default_and_parse(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    "elastic/legacy",
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "workflow-token-policy": "",
                        "ai-assets-token-policy": "",
                    },
                    {
                        "repository": "elastic/bar",
                        "workflow-token-policy": "",
                        "ai-assets-token-policy": "",
                    },
                ]
            }
        )
        assert parse_historical_repository_pin_classes(content) == {
            "elastic/bar": PIN_CLASS_DEVELOPMENT,
            "elastic/foo": PIN_CLASS_PRODUCTION,
            "elastic/legacy": PIN_CLASS_PRODUCTION,
        }


class TestCleanupTemplateRef:
    def test_legacy_string_historical_class_uses_production_inventory(
        self,
    ) -> None:
        """String entries historically map to production for cleanup refs."""
        content = json.dumps({"repositories": ["elastic/legacy"]})
        classes = parse_historical_repository_pin_classes(content)
        assert classes["elastic/legacy"] == PIN_CLASS_PRODUCTION
        pin_sha = "a" * 40
        ref, require = bto.cleanup_template_ref(
            classes["elastic/legacy"],
            previous_production_template_ref=pin_sha,
            base_ref="base",
        )
        assert ref == pin_sha
        assert require is True

    def test_production_uses_previous_pin_sha(self) -> None:
        ref, require = bto.cleanup_template_ref(
            PIN_CLASS_PRODUCTION,
            previous_production_template_ref="a" * 40,
            base_ref="base",
        )
        assert ref == "a" * 40
        assert require is True

    def test_development_uses_base_ref_tip(self) -> None:
        ref, require = bto.cleanup_template_ref(
            PIN_CLASS_DEVELOPMENT,
            previous_production_template_ref="a" * 40,
            base_ref="base",
        )
        assert ref == "base"
        assert require is False

    def test_production_without_pin_sha_falls_back_to_base(self) -> None:
        ref, require = bto.cleanup_template_ref(
            PIN_CLASS_PRODUCTION,
            previous_production_template_ref="",
            base_ref="base",
        )
        assert ref == "base"
        assert require is False


class TestProductionInstallGate:
    def test_classify_distribute_change_kinds(self) -> None:
        kinds = bto.classify_distribute_change_kinds(
            [
                "config/release-pointers.json",
                "config/obs/active-repositories.json",
                ".github/remote-workflow-template/obs/.github/workflows/a.yml",
                "scripts/build_target_operations.py",
                "config/obs/workflow-registry.json",
            ]
        )
        assert kinds == frozenset(
            {
                "active_repositories",
                "other_config",
                "pointers",
                "scripts",
                "templates",
            }
        )

    def test_production_install_allowed_skips_template_only(self) -> None:
        allowed, reason = bto.production_install_allowed(
            force=False,
            changed_paths=[
                ".github/remote-workflow-template/obs/.github/workflows/a.yml"
            ],
            pin_sha="a" * 40,
        )
        assert allowed is False
        assert "gated until promote" in reason

    def test_production_install_allowed_for_pointers(self) -> None:
        allowed, reason = bto.production_install_allowed(
            force=False,
            changed_paths=["config/release-pointers.json"],
            pin_sha="a" * 40,
        )
        assert allowed is True
        assert "pointers" in reason or "active-repositories" in reason

    def test_production_install_skips_when_tag_mismatches_pointer(self) -> None:
        allowed, reason = bto.production_install_allowed(
            force=True,
            changed_paths=["config/obs/active-repositories.json"],
            pin_sha="a" * 40,
            moving_tag_matches_pointer=False,
            moving_tag_mismatch_detail=(
                "remote v0 is "
                + "b" * 40
                + ", pointers.current is "
                + "a" * 40
                + "; skip production installs until the moving tag matches"
            ),
        )
        assert allowed is False
        assert "until the moving tag matches" in reason


class TestHasRelevantGitChanges:
    def test_detects_non_empty_git_diff(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def fake_run(
            cmd: list[str], **kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            assert cmd[:4] == ["git", "diff", "--name-only", "base-sha"]
            assert "scripts/client_workflow_pin.py" in cmd
            assert "scripts/common.py" in cmd
            return subprocess.CompletedProcess(
                cmd, 0, ".github/remote-workflow-template/obs/x.yml\n"
            )

        monkeypatch.setattr(bto.subprocess, "run", fake_run)
        assert bto.has_relevant_git_changes("base-sha") is True

    def test_empty_git_diff_returns_false(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fake_run(
            cmd: list[str], **kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(cmd, 0, "")

        monkeypatch.setattr(bto.subprocess, "run", fake_run)
        assert bto.has_relevant_git_changes("base-sha") is False

    def test_invalid_base_ref_returns_false(self) -> None:
        assert bto.has_relevant_git_changes("") is False
        assert bto.has_relevant_git_changes(bto.ZERO_SHA) is False


class TestShouldRunDistribution:
    def test_force_overrides_zero_counts(self) -> None:
        assert bto.should_run_distribution(0, True, "") is True

    def test_changed_files_count_triggers_run(self) -> None:
        assert bto.should_run_distribution(3, False, "") is True

    def test_git_fallback_when_changed_files_zero(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(bto, "has_relevant_git_changes", lambda _: True)
        assert bto.should_run_distribution(0, False, "abc123") is True

    def test_skips_when_no_signals(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(bto, "has_relevant_git_changes", lambda _: False)
        assert bto.should_run_distribution(0, False, "abc123") is False


class TestParseBool:
    @pytest.mark.parametrize("value", ["true", "True", "TRUE", "1", "yes", "on"])
    def test_truthy_values(self, value: str) -> None:
        assert bto.parse_bool(value) is True

    @pytest.mark.parametrize("value", ["false", "False", "FALSE", "0", "no", "off", ""])
    def test_falsy_values(self, value: str) -> None:
        assert bto.parse_bool(value) is False

    def test_whitespace_stripped(self) -> None:
        assert bto.parse_bool("  true  ") is True


class TestApplyPrActionsDetectiveTriggerGate:
    def test_keeps_trigger_when_allowlist_non_empty(self) -> None:
        files = [
            {"src": "a", "dst": ".github/workflows/trigger-obs-aw-pull-request.yml"},
            {
                "src": "b",
                "dst": ".github/workflows/trigger-obs-aw-workflow-run.yml",
            },
        ]
        out_files, out_remove = bto.apply_pr_actions_detective_trigger_gate(
            files, [], ["CI"]
        )
        assert out_files == files
        assert out_remove == []

    def test_omits_trigger_and_requests_removal_when_empty(self) -> None:
        files = [
            {"src": "a", "dst": ".github/workflows/trigger-obs-aw-pull-request.yml"},
            {
                "src": "b",
                "dst": ".github/workflows/trigger-obs-aw-workflow-run.yml",
            },
        ]
        out_files, out_remove = bto.apply_pr_actions_detective_trigger_gate(
            files, ["legacy.yml"], ()
        )
        assert [f["dst"] for f in out_files] == [
            ".github/workflows/trigger-obs-aw-pull-request.yml"
        ]
        assert out_remove == [
            ".github/workflows/trigger-obs-aw-workflow-run.yml",
            "legacy.yml",
        ]


# ── write_outputs ─────────────────────────────────────────────────────────────


class TestWriteOutputs:
    def test_writes_key_value_pairs(
        self, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

        bto.write_outputs({"targets": "[]", "has_targets": "false"})

        content = output_file.read_text()
        assert "targets=[]\n" in content
        assert "has_targets=false\n" in content

    def test_raises_when_env_not_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
        with pytest.raises(SystemExit, match="GITHUB_OUTPUT is not set"):
            bto.write_outputs({"key": "value"})


# ── main() integration ────────────────────────────────────────────────────────


class TestMain:
    def _setup_env(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: pathlib.Path,
        *,
        changed_files_count: int = 1,
        force: str = "false",
        base_ref: str = "",
        repos: list[str] | list[object] | None = None,
        pin_classes: dict[str, str] | None = None,
    ) -> pathlib.Path:
        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
        monkeypatch.setenv("CHANGED_FILES_COUNT", str(changed_files_count))
        monkeypatch.setenv("FORCE_DISTRIBUTION", force)
        monkeypatch.setenv("BASE_REF", base_ref)
        monkeypatch.chdir(tmp_path)

        names = repos or ["elastic/foo", "elastic/bar"]
        if names and isinstance(names[0], dict) or pin_classes is None:
            config = {"repositories": names}
        else:
            config = {
                "repositories": [
                    {
                        "repository": name,
                        "pin-class": pin_classes[str(name)],
                        "workflow-token-policy": "",
                        "ai-assets-token-policy": "",
                    }
                    for name in names
                ]
            }
        (tmp_path / "config").mkdir(exist_ok=True)
        (tmp_path / "config" / "obs").mkdir(exist_ok=True)
        (tmp_path / "config" / "obs" / "workflow-registry.json").write_text(
            json.dumps({"workflows": []})
        )
        (tmp_path / "config" / "obs" / "active-repositories.json").write_text(
            json.dumps(config)
        )
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(UNINITIALIZED_RELEASE_POINTERS),
            encoding="utf-8",
        )
        tmpl = (
            tmp_path
            / ".github"
            / "remote-workflow-template"
            / "obs"
            / ".github"
            / "workflows"
        )
        tmpl.mkdir(parents=True, exist_ok=True)
        (tmpl / "trigger-obs-aw-pull-request.yml").write_text("name: client\n")
        return output_file

    def test_install_includes_trigger_when_allowlist_configured(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            repos=[
                {
                    "repository": "elastic/foo",
                    "pin-class": "production",
                    "workflow-token-policy": "",
                    "ai-assets-token-policy": "",
                    "pr-actions-detective-workflows": ["CI", "Build"],
                }
            ],
        )
        tmpl = (
            tmp_path
            / ".github"
            / "remote-workflow-template"
            / "obs"
            / ".github"
            / "workflows"
        )
        (tmpl / "trigger-obs-aw-workflow-run.yml").write_text(
            'workflows: ["__OBLT_AW_PR_ACTIONS_DETECTIVE_WORKFLOWS__"]\n'
        )

        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        install = next(t for t in targets if t["repository"] == "elastic/foo")
        dsts = {f["dst"] for f in install["files"]}
        assert ".github/workflows/trigger-obs-aw-workflow-run.yml" in dsts
        assert install["pr-actions-detective-workflows"] == ["Build", "CI"]
        assert (
            ".github/workflows/trigger-obs-aw-workflow-run.yml"
            not in install["remove_files"]
        )

    def test_no_changes_skips_work(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        output_file = self._setup_env(monkeypatch, tmp_path, changed_files_count=0)
        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        assert "has_targets=false" in content

    def test_with_changes_builds_targets(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        output_file = self._setup_env(monkeypatch, tmp_path, changed_files_count=2)
        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        assert "has_targets=true" in content
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        repos = {t["repository"] for t in targets}
        assert repos == {"elastic/foo", "elastic/bar"}
        ops = {t["operation"] for t in targets}
        assert ops == {"install"}
        for t in targets:
            assert t["operation"] == "install"
            assert "files" in t
            assert isinstance(t["files"], list)
            assert len(t["files"]) >= 1
            dsts = {f["dst"] for f in t["files"]}
            assert ".github/workflows/trigger-obs-aw-pull-request.yml" in dsts
            assert ".github/workflows/trigger-obs-aw-workflow-run.yml" not in dsts
            assert "remove_files" in t
            # Empty allowlist: omit install and request removal of any prior copy.
            assert t["remove_files"] == [
                ".github/workflows/trigger-obs-aw-workflow-run.yml"
            ]
            assert t["pr-actions-detective-workflows"] == []
            assert t["pin-class"] == "production"
            assert t["control-plane-pin"] == "main"

    def test_includes_control_plane_self_repository(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Control-plane repo is a pilot consumer when listed in active-repositories."""
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            repos=["elastic/oblt-aw", "elastic/foo"],
            pin_classes={
                "elastic/foo": "production",
                "elastic/oblt-aw": "development",
            },
        )
        monkeypatch.setenv("GITHUB_REPOSITORY", "elastic/oblt-aw")
        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        repos = {t["repository"] for t in targets}
        assert repos == {"elastic/foo", "elastic/oblt-aw"}
        pins = {
            t["repository"]: (t["pin-class"], t["control-plane-pin"]) for t in targets
        }
        assert pins["elastic/oblt-aw"] == ("development", "main")
        assert pins["elastic/foo"] == ("production", "main")

    def test_production_pin_uses_moving_tag_when_current_sha_set(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            repos=["elastic/foo", "elastic/oblt-aw"],
            pin_classes={
                "elastic/foo": "production",
                "elastic/oblt-aw": "development",
            },
        )
        pin_sha = "a" * 40
        monkeypatch.setattr(
            cwp, "remote_tag_commit_sha", lambda tag, remote="origin": pin_sha
        )
        pointers = json.loads(
            (tmp_path / "config" / "release-pointers.json").read_text(encoding="utf-8")
        )
        pointers["pointers"]["current"]["sha"] = pin_sha
        pointers["pointers"]["current"]["semver"] = "v0.0.0"
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(pointers), encoding="utf-8"
        )
        monkeypatch.setattr(bto, "require_resolvable_git_ref", lambda *a, **k: None)
        monkeypatch.setattr(
            bto,
            "list_org_template_files_at_ref",
            lambda org_key, ref: [
                {
                    "src": (
                        ".github/remote-workflow-template/obs/"
                        ".github/workflows/trigger-obs-aw-pull-request.yml"
                    ),
                    "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                }
            ],
        )
        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        pins = {t["repository"]: t["control-plane-pin"] for t in targets}
        assert pins["elastic/foo"] == "v0"
        assert pins["elastic/oblt-aw"] == "main"
        by_repo = {t["repository"]: t for t in targets}
        assert by_repo["elastic/foo"]["template-ref"] == pin_sha
        assert by_repo["elastic/oblt-aw"]["template-ref"] == ""

    def test_template_only_change_skips_production_when_pin_set(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            base_ref="base-sha",
            repos=["elastic/foo", "elastic/oblt-aw"],
            pin_classes={
                "elastic/foo": "production",
                "elastic/oblt-aw": "development",
            },
        )
        pin_sha = "b" * 40
        monkeypatch.setattr(
            cwp, "remote_tag_commit_sha", lambda tag, remote="origin": pin_sha
        )
        pointers = json.loads(
            (tmp_path / "config" / "release-pointers.json").read_text(encoding="utf-8")
        )
        pointers["pointers"]["current"]["sha"] = pin_sha
        pointers["pointers"]["current"]["semver"] = "v0.1.0"
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(pointers), encoding="utf-8"
        )
        monkeypatch.setattr(
            bto,
            "list_changed_distribute_paths",
            lambda _: [
                ".github/remote-workflow-template/obs/.github/workflows/trigger-obs-aw-pull-request.yml"
            ],
        )
        monkeypatch.setattr(bto, "require_resolvable_git_ref", lambda *a, **k: None)
        monkeypatch.setattr(
            bto,
            "list_org_template_files_at_ref",
            lambda org_key, ref: [
                {
                    "src": (
                        ".github/remote-workflow-template/obs/"
                        ".github/workflows/trigger-obs-aw-pull-request.yml"
                    ),
                    "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                }
            ],
        )
        monkeypatch.setattr(bto, "read_previous_repo_org_assignments", lambda _: {})
        monkeypatch.setattr(bto, "read_pointer_sha_at_ref", lambda *a, **k: pin_sha)

        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        assert "skipped_production_count=1" in content
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        repos = {t["repository"] for t in targets}
        assert repos == {"elastic/oblt-aw"}
        assert all(t["pin-class"] == "development" for t in targets)

    def test_pointers_change_allows_production_pin_templates(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            base_ref="base-sha",
            repos=["elastic/foo", "elastic/oblt-aw"],
            pin_classes={
                "elastic/foo": "production",
                "elastic/oblt-aw": "development",
            },
        )
        pin_sha = "c" * 40
        monkeypatch.setattr(
            cwp, "remote_tag_commit_sha", lambda tag, remote="origin": pin_sha
        )
        pointers = json.loads(
            (tmp_path / "config" / "release-pointers.json").read_text(encoding="utf-8")
        )
        pointers["pointers"]["current"]["sha"] = pin_sha
        pointers["pointers"]["current"]["semver"] = "v0.2.0"
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(pointers), encoding="utf-8"
        )
        monkeypatch.setattr(
            bto,
            "list_changed_distribute_paths",
            lambda _: ["config/release-pointers.json"],
        )
        monkeypatch.setattr(bto, "require_resolvable_git_ref", lambda *a, **k: None)

        def fake_list_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
            assert ref == pin_sha
            return [
                {
                    "src": (
                        ".github/remote-workflow-template/obs/"
                        ".github/workflows/trigger-obs-aw-pull-request.yml"
                    ),
                    "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                }
            ]

        monkeypatch.setattr(bto, "list_org_template_files_at_ref", fake_list_at_ref)
        monkeypatch.setattr(bto, "read_previous_repo_org_assignments", lambda _: {})
        monkeypatch.setattr(bto, "read_pointer_sha_at_ref", lambda *a, **k: "d" * 40)

        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        assert "skipped_production_count=0" in content
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        by_repo = {t["repository"]: t for t in targets}
        assert by_repo["elastic/foo"]["template-ref"] == pin_sha
        assert by_repo["elastic/foo"]["control-plane-pin"] == "v0"
        assert by_repo["elastic/oblt-aw"]["template-ref"] == ""

    def test_force_distribution(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        output_file = self._setup_env(
            monkeypatch, tmp_path, changed_files_count=0, force="true"
        )
        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        assert "has_targets=true" in content

    def test_removed_repositories_added_as_remove_ops(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """When BASE_REF resolves to a previous list with extra repos, those appear as 'remove'."""
        output_file = self._setup_env(
            monkeypatch, tmp_path, changed_files_count=1, repos=["elastic/bar"]
        )

        # Patch read_previous_repo_org_assignments to simulate a previous state with an extra repo.
        monkeypatch.setattr(
            bto,
            "read_previous_repo_org_assignments",
            lambda _: {"elastic/bar": ["obs"], "elastic/gone": ["obs"]},
        )

        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        targets_raw = next(
            line.split("=", 1)[1]
            for line in content.splitlines()
            if line.startswith("targets=")
        )
        targets = json.loads(targets_raw)

        ops_by_repo = {t["repository"]: t["operation"] for t in targets}
        assert ops_by_repo["elastic/bar"] == "install"
        assert ops_by_repo["elastic/gone"] == "remove"
        for t in targets:
            assert "files" in t
            assert isinstance(t["files"], list)
            if t["operation"] == "install":
                assert "remove_files" in t
                assert isinstance(t["remove_files"], list)

    def test_zero_changed_files_with_git_template_diff_builds_targets(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Renames-only pushes: changed-files count 0 but git diff still distributes."""
        output_file = self._setup_env(
            monkeypatch, tmp_path, changed_files_count=0, base_ref="deadbeef"
        )
        monkeypatch.setattr(bto, "has_relevant_git_changes", lambda _: True)
        monkeypatch.setattr(
            bto,
            "read_previous_repo_org_assignments",
            lambda _: {"elastic/foo": ["obs"]},
        )

        def fake_list_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
            assert org_key == "obs"
            assert ref == "deadbeef"
            return [
                {
                    "src": ".github/remote-workflow-template/obs/.github/workflows/trg-oblt-aw-automerge.yml",
                    "dst": ".github/workflows/trg-oblt-aw-automerge.yml",
                },
            ]

        monkeypatch.setattr(bto, "list_org_template_files_at_ref", fake_list_at_ref)

        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        assert "has_targets=true" in content
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        install = next(t for t in targets if t["repository"] == "elastic/foo")
        assert ".github/workflows/trg-oblt-aw-automerge.yml" in install["remove_files"]
        dsts = {f["dst"] for f in install["files"]}
        assert ".github/workflows/trigger-obs-aw-pull-request.yml" in dsts

    def test_install_includes_remove_files_for_dropped_templates(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """remove_files includes template dst paths dropped since BASE_REF."""
        output_file = self._setup_env(
            monkeypatch, tmp_path, changed_files_count=1, repos=["elastic/foo"]
        )

        monkeypatch.setattr(
            bto,
            "read_previous_repo_org_assignments",
            lambda _: {"elastic/foo": ["obs"]},
        )

        def fake_list_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
            assert org_key == "obs"
            assert ref == "deadbeef"
            return [
                {
                    "src": ".github/remote-workflow-template/obs/.github/workflows/oblt-aw.yml",
                    "dst": ".github/workflows/oblt-aw.yml",
                },
                {
                    "src": ".github/remote-workflow-template/obs/.github/workflows/trigger-obs-aw-pull-request.yml",
                    "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                },
            ]

        monkeypatch.setattr(bto, "list_org_template_files_at_ref", fake_list_at_ref)
        monkeypatch.setenv("BASE_REF", "deadbeef")

        rc = bto.main()
        assert rc == 0
        content = output_file.read_text()
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        install = next(t for t in targets if t["repository"] == "elastic/foo")
        assert install["operation"] == "install"
        assert ".github/workflows/oblt-aw.yml" in install["remove_files"]
        dsts = {f["dst"] for f in install["files"]}
        assert ".github/workflows/trigger-obs-aw-pull-request.yml" in dsts

    def test_org_key_filters_install_and_remove_targets(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """ORG_KEY scopes installs/removes; docs aliases into obs; security stays separate."""
        output_file = self._setup_env(
            monkeypatch, tmp_path, changed_files_count=1, repos=["elastic/obs-only"]
        )
        # Add docs + security org trees and templates.
        for org, repo in (
            ("docs", "elastic/docs-only"),
            ("security", "elastic/sec-only"),
        ):
            org_dir = tmp_path / "config" / org
            org_dir.mkdir(parents=True, exist_ok=True)
            (org_dir / "workflow-registry.json").write_text(
                json.dumps({"workflows": []})
            )
            (org_dir / "active-repositories.json").write_text(
                json.dumps(
                    {
                        "repositories": [
                            {
                                "repository": repo,
                                "pin-class": "production",
                                "workflow-token-policy": "",
                                "ai-assets-token-policy": "",
                            }
                        ]
                    }
                )
            )
            tmpl = (
                tmp_path
                / ".github"
                / "remote-workflow-template"
                / org
                / ".github"
                / "workflows"
            )
            tmpl.mkdir(parents=True, exist_ok=True)
            (tmpl / f"trigger-{org}-aw-pull-request.yml").write_text("name: client\n")

        monkeypatch.setattr(
            bto,
            "read_previous_repo_org_assignments",
            lambda _: {
                "elastic/obs-only": ["obs"],
                "elastic/docs-only": ["docs"],
                "elastic/sec-only": ["security"],
                "elastic/gone-obs": ["obs"],
                "elastic/gone-sec": ["security"],
            },
        )

        def fake_list_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
            return [
                {
                    "src": f".github/remote-workflow-template/{org_key}/.github/workflows/old.yml",
                    "dst": f".github/workflows/old-{org_key}.yml",
                }
            ]

        monkeypatch.setattr(bto, "list_org_template_files_at_ref", fake_list_at_ref)
        monkeypatch.setenv("ORG_KEY", "obs")
        assert bto.main() == 0
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in output_file.read_text().splitlines()
                if line.startswith("targets=")
            )
        )
        by_repo = {t["repository"]: t for t in targets}
        assert set(by_repo) == {
            "elastic/docs-only",
            "elastic/gone-obs",
            "elastic/obs-only",
        }
        assert by_repo["elastic/obs-only"]["operation"] == "install"
        assert by_repo["elastic/docs-only"]["operation"] == "install"
        assert by_repo["elastic/gone-obs"]["operation"] == "remove"
        assert "elastic/sec-only" not in by_repo
        assert "elastic/gone-sec" not in by_repo

        output_file.write_text("")
        monkeypatch.setenv("ORG_KEY", "security")
        assert bto.main() == 0
        targets_sec = json.loads(
            next(
                line.split("=", 1)[1]
                for line in output_file.read_text().splitlines()
                if line.startswith("targets=")
            )
        )
        by_repo_sec = {t["repository"]: t for t in targets_sec}
        assert set(by_repo_sec) == {"elastic/gone-sec", "elastic/sec-only"}
        assert by_repo_sec["elastic/sec-only"]["operation"] == "install"
        assert by_repo_sec["elastic/gone-sec"]["operation"] == "remove"

    def test_org_key_still_rejects_cross_org_destination_conflicts(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Complete org membership is validated before ORG_KEY filtering."""
        self._setup_env(
            monkeypatch, tmp_path, changed_files_count=1, repos=["elastic/shared"]
        )
        sec = tmp_path / "config" / "security"
        sec.mkdir(parents=True, exist_ok=True)
        (sec / "workflow-registry.json").write_text(json.dumps({"workflows": []}))
        (sec / "active-repositories.json").write_text(
            json.dumps(
                {
                    "repositories": [
                        {
                            "repository": "elastic/shared",
                            "pin-class": "production",
                            "workflow-token-policy": "",
                            "ai-assets-token-policy": "",
                        }
                    ]
                }
            )
        )
        # Same destination from two orgs with different sources → conflict.
        for org in ("obs", "security"):
            tmpl = (
                tmp_path
                / ".github"
                / "remote-workflow-template"
                / org
                / ".github"
                / "workflows"
            )
            tmpl.mkdir(parents=True, exist_ok=True)
            (tmpl / "shared.yml").write_text(f"name: {org}\n")

        monkeypatch.setattr(
            bto,
            "list_org_template_files",
            lambda org_key: [
                {
                    "src": f".github/remote-workflow-template/{org_key}/.github/workflows/shared.yml",
                    "dst": ".github/workflows/shared.yml",
                }
            ],
        )
        monkeypatch.setenv("ORG_KEY", "obs")
        with pytest.raises(SystemExit, match="Conflicting distribute destination"):
            bto.main()

    def test_org_key_clears_detective_allowlist_without_trigger(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Security entrypoint must not carry an obs detective allowlist."""
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            repos=[
                {
                    "repository": "elastic/shared",
                    "pin-class": "production",
                    "workflow-token-policy": "",
                    "ai-assets-token-policy": "",
                    "pr-actions-detective-workflows": ["CI"],
                }
            ],
        )
        (tmp_path / "config" / "obs" / "active-repositories.json").write_text(
            json.dumps(
                {
                    "repositories": [
                        {
                            "repository": "elastic/shared",
                            "pin-class": "production",
                            "workflow-token-policy": "",
                            "ai-assets-token-policy": "",
                            "pr-actions-detective-workflows": ["CI"],
                        }
                    ]
                }
            )
        )
        sec = tmp_path / "config" / "security"
        sec.mkdir(parents=True, exist_ok=True)
        (sec / "workflow-registry.json").write_text(json.dumps({"workflows": []}))
        (sec / "active-repositories.json").write_text(
            json.dumps(
                {
                    "repositories": [
                        {
                            "repository": "elastic/shared",
                            "pin-class": "production",
                            "workflow-token-policy": "",
                            "ai-assets-token-policy": "",
                        }
                    ]
                }
            )
        )
        obs_tmpl = (
            tmp_path
            / ".github"
            / "remote-workflow-template"
            / "obs"
            / ".github"
            / "workflows"
        )
        (obs_tmpl / "trigger-obs-aw-workflow-run.yml").write_text(
            'workflows: ["__OBLT_AW_PR_ACTIONS_DETECTIVE_WORKFLOWS__"]\n'
        )
        sec_tmpl = (
            tmp_path
            / ".github"
            / "remote-workflow-template"
            / "security"
            / ".github"
            / "workflows"
        )
        sec_tmpl.mkdir(parents=True, exist_ok=True)
        (sec_tmpl / "trigger-security-aw-pull-request.yml").write_text(
            "name: security\n"
        )

        monkeypatch.setenv("ORG_KEY", "security")
        assert bto.main() == 0
        targets_sec = json.loads(
            next(
                line.split("=", 1)[1]
                for line in output_file.read_text().splitlines()
                if line.startswith("targets=")
            )
        )
        install_sec = next(
            t for t in targets_sec if t["repository"] == "elastic/shared"
        )
        assert install_sec["pr-actions-detective-workflows"] == []
        assert ".github/workflows/trigger-obs-aw-workflow-run.yml" not in {
            f["dst"] for f in install_sec["files"]
        }

        output_file.write_text("")
        monkeypatch.setenv("ORG_KEY", "obs")
        assert bto.main() == 0
        targets_obs = json.loads(
            next(
                line.split("=", 1)[1]
                for line in output_file.read_text().splitlines()
                if line.startswith("targets=")
            )
        )
        install_obs = next(
            t for t in targets_obs if t["repository"] == "elastic/shared"
        )
        assert install_obs["pr-actions-detective-workflows"] == ["CI"]
        assert ".github/workflows/trigger-obs-aw-workflow-run.yml" in {
            f["dst"] for f in install_obs["files"]
        }

    def test_org_key_fails_when_obs_allowlist_missing_trigger(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Obs-scoped install must not clear a configured allowlist when the trigger is gone."""
        self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            repos=[
                {
                    "repository": "elastic/foo",
                    "pin-class": "production",
                    "workflow-token-policy": "",
                    "ai-assets-token-policy": "",
                    "pr-actions-detective-workflows": ["CI"],
                }
            ],
        )
        # Default _setup_env templates omit trigger-obs-aw-workflow-run.yml.
        monkeypatch.setenv("ORG_KEY", "obs")
        with pytest.raises(
            SystemExit,
            match="pr-actions-detective-workflows is non-empty but .* missing",
        ):
            bto.main()

    def test_pin_class_transition_cleans_previous_tip_inventory(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Dev→prod after unpromoted rename must remove tip filenames."""
        pin_sha = "d" * 40
        monkeypatch.setattr(
            cwp, "remote_tag_commit_sha", lambda tag, remote="origin": pin_sha
        )
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            base_ref="base-sha",
            repos=["elastic/foo"],
            pin_classes={"elastic/foo": "production"},
        )
        pointers = json.loads(
            (tmp_path / "config" / "release-pointers.json").read_text(encoding="utf-8")
        )
        pointers["pointers"]["current"]["sha"] = pin_sha
        pointers["pointers"]["current"]["semver"] = "v0.3.0"
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(pointers), encoding="utf-8"
        )
        monkeypatch.setattr(
            bto,
            "list_changed_distribute_paths",
            lambda _: ["config/obs/active-repositories.json"],
        )
        monkeypatch.setattr(bto, "require_resolvable_git_ref", lambda *a, **k: None)
        monkeypatch.setattr(
            bto,
            "read_previous_repo_org_assignments",
            lambda _: {"elastic/foo": ["obs"]},
        )
        monkeypatch.setattr(
            bto,
            "read_previous_repo_pin_classes",
            lambda _: {"elastic/foo": PIN_CLASS_DEVELOPMENT},
        )
        monkeypatch.setattr(bto, "read_pointer_sha_at_ref", lambda *a, **k: pin_sha)

        def fake_list_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
            assert org_key == "obs"
            if ref == "base-sha":
                return [
                    {
                        "src": (
                            ".github/remote-workflow-template/obs/"
                            ".github/workflows/trigger-obs-aw-renamed.yml"
                        ),
                        "dst": ".github/workflows/trigger-obs-aw-renamed.yml",
                    }
                ]
            if ref == pin_sha:
                return [
                    {
                        "src": (
                            ".github/remote-workflow-template/obs/"
                            ".github/workflows/trigger-obs-aw-pull-request.yml"
                        ),
                        "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                    }
                ]
            raise AssertionError(f"unexpected ref {ref!r}")

        monkeypatch.setattr(bto, "list_org_template_files_at_ref", fake_list_at_ref)

        assert bto.main() == 0
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in output_file.read_text().splitlines()
                if line.startswith("targets=")
            )
        )
        install = next(t for t in targets if t["repository"] == "elastic/foo")
        assert install["operation"] == "install"
        assert ".github/workflows/trigger-obs-aw-renamed.yml" in install["remove_files"]
        assert {f["dst"] for f in install["files"]} == {
            ".github/workflows/trigger-obs-aw-pull-request.yml"
        }

    def test_deregistration_uses_previous_production_inventory(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Remove ops for former production repos walk the pin SHA inventory."""
        pin_sha = "e" * 40
        monkeypatch.setattr(
            cwp, "remote_tag_commit_sha", lambda tag, remote="origin": pin_sha
        )
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            base_ref="base-sha",
            repos=["elastic/kept"],
            pin_classes={"elastic/kept": "development"},
        )
        pointers = json.loads(
            (tmp_path / "config" / "release-pointers.json").read_text(encoding="utf-8")
        )
        pointers["pointers"]["current"]["sha"] = pin_sha
        pointers["pointers"]["current"]["semver"] = "v0.4.0"
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(pointers), encoding="utf-8"
        )
        monkeypatch.setattr(
            bto,
            "list_changed_distribute_paths",
            lambda _: ["config/obs/active-repositories.json"],
        )
        monkeypatch.setattr(bto, "require_resolvable_git_ref", lambda *a, **k: None)
        monkeypatch.setattr(
            bto,
            "read_previous_repo_org_assignments",
            lambda _: {
                "elastic/kept": ["obs"],
                "elastic/gone": ["obs"],
            },
        )
        monkeypatch.setattr(
            bto,
            "read_previous_repo_pin_classes",
            lambda _: {
                "elastic/kept": PIN_CLASS_DEVELOPMENT,
                "elastic/gone": PIN_CLASS_PRODUCTION,
            },
        )
        monkeypatch.setattr(bto, "read_pointer_sha_at_ref", lambda *a, **k: pin_sha)

        def fake_list_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
            assert org_key == "obs"
            if ref == "base-sha":
                return [
                    {
                        "src": (
                            ".github/remote-workflow-template/obs/"
                            ".github/workflows/trigger-obs-aw-renamed.yml"
                        ),
                        "dst": ".github/workflows/trigger-obs-aw-renamed.yml",
                    }
                ]
            if ref == pin_sha:
                return [
                    {
                        "src": (
                            ".github/remote-workflow-template/obs/"
                            ".github/workflows/trigger-obs-aw-pull-request.yml"
                        ),
                        "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                    }
                ]
            raise AssertionError(f"unexpected ref {ref!r}")

        monkeypatch.setattr(bto, "list_org_template_files_at_ref", fake_list_at_ref)

        assert bto.main() == 0
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in output_file.read_text().splitlines()
                if line.startswith("targets=")
            )
        )
        by_repo = {t["repository"]: t for t in targets}
        assert by_repo["elastic/gone"]["operation"] == "remove"
        assert by_repo["elastic/gone"]["pin-class"] == "production"
        assert by_repo["elastic/gone"]["control-plane-pin"] == ""
        assert by_repo["elastic/gone"]["template-ref"] == pin_sha
        assert {f["dst"] for f in by_repo["elastic/gone"]["files"]} == {
            ".github/workflows/trigger-obs-aw-pull-request.yml"
        }

    def test_production_remove_during_tag_mismatch_allows_development_install(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Mismatch must not SystemExit remove prep or block development installs."""
        pin_sha = "f" * 40
        mismatched_tag_sha = "a" * 40
        monkeypatch.setattr(
            cwp,
            "remote_tag_commit_sha",
            lambda tag, remote="origin": mismatched_tag_sha,
        )
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=1,
            base_ref="base-sha",
            repos=["elastic/kept", "elastic/oblt-aw"],
            pin_classes={
                "elastic/kept": "development",
                "elastic/oblt-aw": "development",
            },
        )
        pointers = json.loads(
            (tmp_path / "config" / "release-pointers.json").read_text(encoding="utf-8")
        )
        pointers["pointers"]["current"]["sha"] = pin_sha
        pointers["pointers"]["current"]["semver"] = "v0.5.0"
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(pointers), encoding="utf-8"
        )
        monkeypatch.setattr(
            bto,
            "list_changed_distribute_paths",
            lambda _: ["config/obs/active-repositories.json"],
        )
        monkeypatch.setattr(bto, "require_resolvable_git_ref", lambda *a, **k: None)
        monkeypatch.setattr(
            bto,
            "read_previous_repo_org_assignments",
            lambda _: {
                "elastic/kept": ["obs"],
                "elastic/oblt-aw": ["obs"],
                "elastic/gone": ["obs"],
            },
        )
        monkeypatch.setattr(
            bto,
            "read_previous_repo_pin_classes",
            lambda _: {
                "elastic/kept": PIN_CLASS_DEVELOPMENT,
                "elastic/oblt-aw": PIN_CLASS_DEVELOPMENT,
                "elastic/gone": PIN_CLASS_PRODUCTION,
            },
        )
        monkeypatch.setattr(bto, "read_pointer_sha_at_ref", lambda *a, **k: pin_sha)

        def fake_list_at_ref(org_key: str, ref: str) -> list[dict[str, str]]:
            assert org_key == "obs"
            if ref in {"base-sha", pin_sha}:
                return [
                    {
                        "src": (
                            ".github/remote-workflow-template/obs/"
                            ".github/workflows/trigger-obs-aw-pull-request.yml"
                        ),
                        "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                    }
                ]
            raise AssertionError(f"unexpected ref {ref!r}")

        monkeypatch.setattr(bto, "list_org_template_files_at_ref", fake_list_at_ref)

        assert bto.main() == 0
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in output_file.read_text().splitlines()
                if line.startswith("targets=")
            )
        )
        by_repo = {t["repository"]: t for t in targets}
        assert by_repo["elastic/gone"]["operation"] == "remove"
        assert by_repo["elastic/gone"]["control-plane-pin"] == ""
        assert by_repo["elastic/kept"]["operation"] == "install"
        assert by_repo["elastic/kept"]["control-plane-pin"] == "main"
        assert by_repo["elastic/oblt-aw"]["operation"] == "install"

    def test_active_production_skipped_during_tag_mismatch_with_force(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """Mixed active prod+dev under mismatch+force must skip prod, keep dev."""
        pin_sha = "f" * 40
        mismatched_tag_sha = "a" * 40
        monkeypatch.setattr(
            cwp,
            "remote_tag_commit_sha",
            lambda tag, remote="origin": mismatched_tag_sha,
        )
        output_file = self._setup_env(
            monkeypatch,
            tmp_path,
            changed_files_count=0,
            force="true",
            base_ref="base-sha",
            repos=["elastic/prod", "elastic/oblt-aw"],
            pin_classes={
                "elastic/prod": "production",
                "elastic/oblt-aw": "development",
            },
        )
        pointers = json.loads(
            (tmp_path / "config" / "release-pointers.json").read_text(encoding="utf-8")
        )
        pointers["pointers"]["current"]["sha"] = pin_sha
        pointers["pointers"]["current"]["semver"] = "v0.5.0"
        (tmp_path / "config" / "release-pointers.json").write_text(
            json.dumps(pointers), encoding="utf-8"
        )
        monkeypatch.setattr(
            bto,
            "list_changed_distribute_paths",
            lambda _: ["config/obs/active-repositories.json"],
        )
        monkeypatch.setattr(bto, "require_resolvable_git_ref", lambda *a, **k: None)
        monkeypatch.setattr(bto, "read_previous_repo_org_assignments", lambda _: {})
        monkeypatch.setattr(bto, "read_pointer_sha_at_ref", lambda *a, **k: pin_sha)
        monkeypatch.setattr(
            bto,
            "list_org_template_files_at_ref",
            lambda org_key, ref: [
                {
                    "src": (
                        ".github/remote-workflow-template/obs/"
                        ".github/workflows/trigger-obs-aw-pull-request.yml"
                    ),
                    "dst": ".github/workflows/trigger-obs-aw-pull-request.yml",
                }
            ],
        )

        assert bto.main() == 0
        content = output_file.read_text()
        assert "skipped_production_count=1" in content
        skipped = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("skipped_production=")
            )
        )
        assert len(skipped) == 1
        assert skipped[0]["repository"] == "elastic/prod"
        assert "until the moving tag matches" in skipped[0]["reason"]
        targets = json.loads(
            next(
                line.split("=", 1)[1]
                for line in content.splitlines()
                if line.startswith("targets=")
            )
        )
        by_repo = {t["repository"]: t for t in targets}
        assert set(by_repo) == {"elastic/oblt-aw"}
        assert by_repo["elastic/oblt-aw"]["operation"] == "install"
        assert by_repo["elastic/oblt-aw"]["control-plane-pin"] == "main"
