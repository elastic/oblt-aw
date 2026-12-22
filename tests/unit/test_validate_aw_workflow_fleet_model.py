"""Tests for scripts/validate_aw_workflow_fleet_model.py."""

from __future__ import annotations

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import validate_aw_workflow_fleet_model as validator


def _write_obs_defaults(path: pathlib.Path, model: str = "gpt-5.3-codex") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "---\n"
        "constants:\n"
        f"  model: &fleet-model {model}\n"
        "model: *fleet-model\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )


def test_read_fleet_model_from_constants(tmp_path: pathlib.Path) -> None:
    defaults = tmp_path / "obs-defaults.md"
    _write_obs_defaults(defaults, "gpt-test")
    assert validator.read_fleet_model(defaults) == "gpt-test"


def test_rejects_conflicting_top_level_model_with_constants(
    tmp_path: pathlib.Path,
) -> None:
    """constants.model must not coexist with a divergent top-level model literal."""
    defaults = tmp_path / "obs-defaults.md"
    defaults.write_text(
        "---\n"
        "constants:\n"
        "  model: &fleet-model gpt-5.3-codex\n"
        "model: different-model\n"
        "---\n\nbody\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"different-model.*\*fleet-model"):
        validator.read_fleet_model(defaults)


def test_rejects_missing_top_level_model_with_constants(
    tmp_path: pathlib.Path,
) -> None:
    defaults = tmp_path / "obs-defaults.md"
    defaults.write_text(
        "---\nconstants:\n  model: &fleet-model gpt-5.3-codex\n---\n\nbody\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"missing.*\*fleet-model"):
        validator.read_fleet_model(defaults)


def test_accepts_fleet_model_alias(tmp_path: pathlib.Path) -> None:
    workflows = tmp_path / "workflows"
    defaults = workflows / "gh-aw-fragments" / "obs-defaults.md"
    _write_obs_defaults(defaults)
    agent = workflows / "gh-aw-example.md"
    agent.write_text(
        "---\n"
        "on:\n"
        "  workflow_call:\n"
        "    inputs:\n"
        "      model:\n"
        "        type: string\n"
        "        default: *fleet-model\n"
        "---\n",
        encoding="utf-8",
    )
    route = workflows / "obs-aw-example.yml"
    route.write_text(
        "jobs:\n"
        "  call:\n"
        "    with:\n"
        "      model: ${{ fromJSON(needs.x.outputs.resolved-inputs-json).model "
        "|| 'gpt-5.3-codex' }}\n",
        encoding="utf-8",
    )
    fleet, errors = validator.validate_repo(workflows, defaults)
    assert fleet == "gpt-5.3-codex"
    assert errors == []


def test_rejects_literal_input_default(tmp_path: pathlib.Path) -> None:
    workflows = tmp_path / "workflows"
    defaults = workflows / "gh-aw-fragments" / "obs-defaults.md"
    _write_obs_defaults(defaults)
    agent = workflows / "gh-aw-example.md"
    agent.write_text(
        "---\n"
        "on:\n"
        "  workflow_call:\n"
        "    inputs:\n"
        "      model:\n"
        "        type: string\n"
        '        default: "gpt-5.3-codex"\n'
        "---\n",
        encoding="utf-8",
    )
    _, errors = validator.validate_repo(workflows, defaults)
    assert any("*fleet-model" in err for err in errors)


def test_rejects_literal_default_with_trailing_comment(tmp_path: pathlib.Path) -> None:
    workflows = tmp_path / "workflows"
    defaults = workflows / "gh-aw-fragments" / "obs-defaults.md"
    _write_obs_defaults(defaults)
    agent = workflows / "gh-aw-example.md"
    agent.write_text(
        "---\n"
        "on:\n"
        "  workflow_call:\n"
        "    inputs:\n"
        "      model:\n"
        "        type: string\n"
        '        default: "old-model" # previous fleet default\n'
        "---\n",
        encoding="utf-8",
    )
    _, errors = validator.validate_repo(workflows, defaults)
    assert any("old-model" in err for err in errors)


def test_rejects_quoted_fleet_model_alias(tmp_path: pathlib.Path) -> None:
    workflows = tmp_path / "workflows"
    defaults = workflows / "gh-aw-fragments" / "obs-defaults.md"
    _write_obs_defaults(defaults)
    agent = workflows / "gh-aw-example.md"
    agent.write_text(
        "---\n"
        "on:\n"
        "  workflow_call:\n"
        "    inputs:\n"
        "      model:\n"
        "        type: string\n"
        "        default: '*fleet-model'\n"
        "---\n",
        encoding="utf-8",
    )
    _, errors = validator.validate_repo(workflows, defaults)
    assert any("quoted" in err for err in errors)


def test_rejects_wrapper_fallback_drift(tmp_path: pathlib.Path) -> None:
    workflows = tmp_path / "workflows"
    defaults = workflows / "gh-aw-fragments" / "obs-defaults.md"
    _write_obs_defaults(defaults)
    route = workflows / "obs-aw-example.yml"
    route.write_text(
        "model: ${{ fromJSON(needs.x.outputs.resolved-inputs-json).model "
        "|| 'wrong-model' }}\n",
        encoding="utf-8",
    )
    _, errors = validator.validate_repo(workflows, defaults)
    assert any("wrong-model" in err for err in errors)


def test_rejects_multiline_wrapper_fallback_drift(tmp_path: pathlib.Path) -> None:
    workflows = tmp_path / "workflows"
    defaults = workflows / "gh-aw-fragments" / "obs-defaults.md"
    _write_obs_defaults(defaults)
    route = workflows / "obs-aw-example.yml"
    route.write_text(
        "jobs:\n"
        "  call:\n"
        "    with:\n"
        "      model: >-\n"
        "        ${{ fromJSON(needs.x.outputs.resolved-inputs-json).model\n"
        "        || 'wrong-model' }}\n",
        encoding="utf-8",
    )
    _, errors = validator.validate_repo(workflows, defaults)
    assert any("wrong-model" in err for err in errors)


def test_repo_sources_pass() -> None:
    """In-repo agents and route wrappers must match obs-defaults fleet model."""
    repo = pathlib.Path(__file__).resolve().parents[2]
    workflows = repo / ".github" / "workflows"
    defaults = workflows / "gh-aw-fragments" / "obs-defaults.md"
    _, errors = validator.validate_repo(workflows, defaults)
    assert errors == []
