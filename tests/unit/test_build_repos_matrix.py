"""
Unit tests for scripts/build_repos_matrix.py

Tests ``common.parse_repositories``, ``common.write_outputs``, and
``build_repos_matrix.main`` without touching the file-system beyond ``tmp_path``.
"""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

# Make ``scripts/`` (for ``common``) and ``scripts/obs/`` importable without installation.
_root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_root / "scripts"))

import build_repos_matrix as brm
from common import (
    parse_active_repository_entries,
    parse_repositories,
)

# ── parse_repositories (common) ───────────────────────────────────────────────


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
        with pytest.raises(SystemExit, match="active-repositories.json must be"):
            parse_repositories(content)

    def test_repositories_not_a_list_raises(self) -> None:
        content = json.dumps({"repositories": "elastic/foo"})
        with pytest.raises(SystemExit, match=r"`repositories` must be a list"):
            parse_repositories(content)

    def test_object_entry_with_token_policy(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    "elastic/foo",
                    {
                        "repository": "elastic/bar",
                        "pin-class": "production",
                        "workflow-token-policy": "token-policy-abc123def456",
                        "ai-assets-token-policy": "token-policy-fedcba987654",
                    },
                ]
            }
        )
        entries = parse_active_repository_entries(content)
        assert [
            (
                e.repository,
                e.workflow_token_policy,
                e.ai_assets_token_policy,
                e.pin_class,
            )
            for e in entries
        ] == [
            (
                "elastic/bar",
                "token-policy-abc123def456",
                "token-policy-fedcba987654",
                "production",
            ),
            ("elastic/foo", "", "", "production"),
        ]
        assert entries[0].pr_actions_detective_workflows == ()
        assert entries[1].pr_actions_detective_workflows == ()

    def test_object_entry_with_pr_actions_detective_workflows(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    {
                        "repository": "elastic/bar",
                        "pin-class": "production",
                        "workflow-token-policy": "",
                        "ai-assets-token-policy": "",
                        "pr-actions-detective-workflows": [" CI ", "Build"],
                    }
                ]
            }
        )
        entries = parse_active_repository_entries(content)
        # Trimmed, de-duplicated, and sorted (distribution contract).
        assert entries[0].pr_actions_detective_workflows == ("Build", "CI")

    def test_pr_actions_detective_workflows_order_equivalent_not_conflict(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "pr-actions-detective-workflows": ["CI", "Build", "CI"],
                    },
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "pr-actions-detective-workflows": ["Build", "CI"],
                    },
                ]
            }
        )
        entries = parse_active_repository_entries(content)
        assert len(entries) == 1
        assert entries[0].pr_actions_detective_workflows == ("Build", "CI")

    def test_invalid_pr_actions_detective_workflows_raises(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    {
                        "repository": "elastic/bar",
                        "pin-class": "production",
                        "pr-actions-detective-workflows": "CI",
                    }
                ]
            }
        )
        with pytest.raises(SystemExit, match="pr-actions-detective-workflows"):
            parse_active_repository_entries(content)

    def test_duplicate_repo_conflicting_detective_workflows_raises(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "pr-actions-detective-workflows": ["CI"],
                    },
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "pr-actions-detective-workflows": ["Build"],
                    },
                ]
            }
        )
        with pytest.raises(
            SystemExit, match="conflicting pr-actions-detective-workflows"
        ):
            parse_active_repository_entries(content)

    def test_duplicate_repo_conflicting_policy_raises(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "workflow-token-policy": "token-policy-aaaaaaaaaaaa",
                    },
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "workflow-token-policy": "token-policy-bbbbbbbbbbbb",
                    },
                ]
            }
        )
        with pytest.raises(SystemExit, match="conflicting workflow-token-policy"):
            parse_active_repository_entries(content)

    def test_resource_slug_policy_rejected(self) -> None:
        content = json.dumps(
            {
                "repositories": [
                    {
                        "repository": "elastic/foo",
                        "pin-class": "production",
                        "workflow-token-policy": (
                            "token-policy-android-agent-demo-oblt-aw"
                        ),
                        "ai-assets-token-policy": "",
                    }
                ]
            }
        )
        with pytest.raises(
            SystemExit,
            match=r"Invalid workflow-token-policy.*spec\.implementation\.metadata\.name",
        ):
            parse_active_repository_entries(content)


# ── write_outputs ──────────────────────────────────────────────────────────────


class TestWriteOutputs:
    def test_writes_key_value_pairs(
        self, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

        brm.write_outputs({"repos": "[]", "has_repos": "false", "repos_count": "0"})

        content = output_file.read_text()
        assert "repos=[]\n" in content
        assert "has_repos=false\n" in content
        assert "repos_count=0\n" in content

    def test_raises_when_env_not_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
        with pytest.raises(SystemExit, match="GITHUB_OUTPUT is not set"):
            brm.write_outputs({"key": "value"})


# ── main() integration ────────────────────────────────────────────────────────


class TestMain:
    def test_no_active_repositories_writes_empty_outputs(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """When no org ``config/<org-key>/`` trees exist, main writes empty outputs."""
        import importlib.util

        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
        # Load script from tmp_path so it resolves repo root to tmp_path
        (tmp_path / "scripts").mkdir(parents=True)
        script_src = pathlib.Path(brm.__file__).read_text()
        (tmp_path / "scripts" / "build_repos_matrix.py").write_text(script_src)
        spec = importlib.util.spec_from_file_location(
            "brm_test",
            tmp_path / "scripts" / "build_repos_matrix.py",
        )
        assert spec and spec.loader
        brm_test = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brm_test)

        rc = brm_test.main([])
        assert rc == 0
        content = output_file.read_text()
        assert "repos=[]" in content
        assert "has_repos=false" in content
        assert "repos_count=0" in content

    def test_with_active_repositories_builds_matrix(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        """When an org tree has ``active-repositories.json``, main builds matrix and writes outputs."""
        import importlib.util

        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
        (tmp_path / "scripts").mkdir(parents=True)
        script_src = pathlib.Path(brm.__file__).read_text()
        (tmp_path / "scripts" / "build_repos_matrix.py").write_text(script_src)
        config = {"repositories": ["elastic/foo", "elastic/bar"]}
        (tmp_path / "config").mkdir()
        (tmp_path / "config" / "obs").mkdir()
        (tmp_path / "config" / "obs" / "workflow-registry.json").write_text(
            json.dumps({"workflows": []})
        )
        (tmp_path / "config" / "obs" / "active-repositories.json").write_text(
            json.dumps(config)
        )

        spec = importlib.util.spec_from_file_location(
            "brm_test",
            tmp_path / "scripts" / "build_repos_matrix.py",
        )
        assert spec and spec.loader
        brm_test = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brm_test)

        rc = brm_test.main([])
        assert rc == 0
        content = output_file.read_text()
        assert "has_repos=true" in content
        assert "repos_count=2" in content
        repos_line = next(
            line for line in content.splitlines() if line.startswith("repos=")
        )
        matrix = json.loads(repos_line.split("=", 1)[1])
        assert len(matrix) == 2
        repos = {m["repository"] for m in matrix}
        assert repos == {"elastic/foo", "elastic/bar"}
        assert all(m["workflow-token-policy"] == "" for m in matrix)

    def test_matrix_includes_configured_token_policy(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        import importlib.util

        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
        (tmp_path / "scripts").mkdir(parents=True)
        script_src = pathlib.Path(brm.__file__).read_text()
        (tmp_path / "scripts" / "build_repos_matrix.py").write_text(script_src)
        (tmp_path / "scripts" / "common.py").write_text(
            pathlib.Path(__file__)
            .resolve()
            .parents[2]
            .joinpath("scripts", "common.py")
            .read_text()
        )
        (tmp_path / "config" / "obs").mkdir(parents=True)
        (tmp_path / "config" / "obs" / "workflow-registry.json").write_text(
            json.dumps({"workflows": []})
        )
        (tmp_path / "config" / "obs" / "active-repositories.json").write_text(
            json.dumps(
                {
                    "repositories": [
                        {
                            "repository": "elastic/foo",
                            "pin-class": "production",
                            "workflow-token-policy": "token-policy-cccccccccccc",
                            "ai-assets-token-policy": "",
                        }
                    ]
                }
            )
        )

        spec = importlib.util.spec_from_file_location(
            "brm_test",
            tmp_path / "scripts" / "build_repos_matrix.py",
        )
        assert spec and spec.loader
        brm_test = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brm_test)

        assert brm_test.main([]) == 0
        repos_line = next(
            line
            for line in output_file.read_text().splitlines()
            if line.startswith("repos=")
        )
        matrix = json.loads(repos_line.split("=", 1)[1])
        assert matrix == [
            {
                "repository": "elastic/foo",
                "workflow-token-policy": "token-policy-cccccccccccc",
            }
        ]


class TestOrgKeyFilter:
    def test_org_key_limits_matrix_and_folds_docs_alias(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        import importlib.util

        output_file = tmp_path / "github_output"
        output_file.touch()
        monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))
        (tmp_path / "scripts").mkdir(parents=True)
        root = pathlib.Path(__file__).resolve().parents[2]
        (tmp_path / "scripts" / "build_repos_matrix.py").write_text(
            (root / "scripts" / "build_repos_matrix.py").read_text()
        )
        (tmp_path / "scripts" / "common.py").write_text(
            (root / "scripts" / "common.py").read_text()
        )
        for org, repos in (
            ("obs", ["elastic/obs-repo"]),
            ("docs", ["elastic/docs-repo"]),
            ("security", ["elastic/sec-repo"]),
        ):
            org_dir = tmp_path / "config" / org
            org_dir.mkdir(parents=True)
            (org_dir / "workflow-registry.json").write_text(
                json.dumps({"workflows": []})
            )
            (org_dir / "active-repositories.json").write_text(
                json.dumps({"repositories": repos})
            )

        spec = importlib.util.spec_from_file_location(
            "brm_test",
            tmp_path / "scripts" / "build_repos_matrix.py",
        )
        assert spec and spec.loader
        brm_test = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(brm_test)

        assert brm_test.main(["--org-key", "obs"]) == 0
        repos_line = next(
            line
            for line in output_file.read_text().splitlines()
            if line.startswith("repos=")
        )
        matrix = json.loads(repos_line.split("=", 1)[1])
        assert {m["repository"] for m in matrix} == {
            "elastic/docs-repo",
            "elastic/obs-repo",
        }
