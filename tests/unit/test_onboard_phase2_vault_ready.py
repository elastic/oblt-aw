# Copyright 2026-2027 Elasticsearch B.V.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

"""Tests for scripts/onboard_phase2_vault_ready.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "scripts"
    / "onboard_phase2_vault_ready.py"
)
SPEC = importlib.util.spec_from_file_location("onboard_phase2_vault_ready", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def test_wait_remints_until_probe_succeeds() -> None:
    sleeps: list[float] = []
    mints = {"n": 0}

    def fake_resolve(**_kwargs: object) -> str:
        mints["n"] += 1
        return f"token-{mints['n']}"

    def fake_probe(token: str, repository: str) -> bool:
        assert repository == "elastic/example-repo"
        return token == "token-3"

    result = mod.wait_until_ready(
        repository="elastic/example-repo",
        attempts=5,
        sleep_seconds=0.01,
        remint=True,
        token_policy="token-policy-test",
        static_token="",
        vault_addr="https://vault.example",
        oidc_request_url="https://oidc.example",
        oidc_request_token="req",
        sleeper=sleeps.append,
        resolve=fake_resolve,
        probe=fake_probe,
    )
    assert result == "token-3"
    assert mints["n"] == 3
    assert sleeps == [0.01, 0.01]


def test_wait_returns_none_when_never_accessible() -> None:
    result = mod.wait_until_ready(
        repository="elastic/example-repo",
        attempts=2,
        sleep_seconds=0.0,
        remint=False,
        token_policy="",
        static_token="static",
        vault_addr="",
        oidc_request_url="",
        oidc_request_token="",
        sleeper=lambda _s: None,
        resolve=lambda **_k: "static",
        probe=lambda _t, _r: False,
    )
    assert result is None


def test_cli_probe_only_success(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GH_TOKEN", "static-token")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out.txt"))
    monkeypatch.setattr(mod, "consumer_accessible", lambda _t, _r: True)
    assert (
        mod.main(
            [
                "--repository",
                "elastic/example-repo",
                "--attempts",
                "1",
                "--sleep-seconds",
                "0",
            ]
        )
        == 0
    )
    out = (tmp_path / "out.txt").read_text(encoding="utf-8")
    assert "token=static-token" in out
    captured = capsys.readouterr()
    assert "::add-mask::static-token" in captured.out


def test_cli_remint_requires_policy() -> None:
    assert (
        mod.main(
            [
                "--repository",
                "elastic/example-repo",
                "--remint",
                "--attempts",
                "1",
            ]
        )
        == 2
    )
