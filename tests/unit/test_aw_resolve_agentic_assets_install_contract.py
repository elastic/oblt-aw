"""Workflow-contract: resolve reusable must not restore caller-scoped pip cache."""

from __future__ import annotations

import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "aw-resolve-agentic-assets.yml"


def _resolve_job() -> dict:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{WORKFLOW}: expected mapping root"
    jobs = data.get("jobs")
    assert isinstance(jobs, dict), f"{WORKFLOW}: missing jobs"
    resolve = jobs.get("resolve-agentic-assets")
    assert isinstance(resolve, dict), f"{WORKFLOW}: missing jobs.resolve-agentic-assets"
    return resolve


def _steps_by_name(job: dict) -> dict[str, dict]:
    steps = job.get("steps") or []
    named: dict[str, dict] = {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        name = step.get("name")
        if isinstance(name, str) and name:
            named[name] = step
    return named


def test_resolve_setup_python_does_not_enable_pip_cache() -> None:
    steps = _steps_by_name(_resolve_job())
    setup = steps.get("Setup Python")
    assert setup is not None, "missing Setup Python step"
    assert setup.get("uses", "").startswith("actions/setup-python@")
    with_block = setup.get("with") or {}
    assert "cache" not in with_block
    assert "cache-dependency-path" not in with_block


def test_resolve_install_uses_no_cache_dir_and_source_only_wheels() -> None:
    steps = _steps_by_name(_resolve_job())
    install = steps.get("Install Python dependencies for resolver")
    assert install is not None, "missing Install Python dependencies for resolver step"
    run = install.get("run") or ""
    assert "--no-cache-dir" in run
    assert "--no-binary=:all:" in run
    assert "_oblt-aw/requirements-runtime.txt" in run
