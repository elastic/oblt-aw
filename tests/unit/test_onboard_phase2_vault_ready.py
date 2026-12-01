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
import json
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


def test_installation_has_repository_paginates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages: list[object] = [
        {
            "total_count": 101,
            "repositories": [{"full_name": f"elastic/other-{i}"} for i in range(100)],
        },
        {
            "total_count": 101,
            "repositories": [{"full_name": "elastic/example-repo"}],
        },
    ]
    calls = {"n": 0}

    class _Resp:
        def __enter__(self) -> object:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self) -> bytes:
            idx = calls["n"] - 1
            return json.dumps(pages[idx]).encode("utf-8")

    def fake_urlopen(request: object, timeout: float = 0) -> _Resp:
        del timeout
        calls["n"] += 1
        assert "installation/repositories" in str(getattr(request, "full_url", request))
        return _Resp()

    monkeypatch.setattr(mod.urllib.request, "urlopen", fake_urlopen)
    assert mod.installation_has_repository("tok", "elastic/example-repo") is True
    assert calls["n"] == 2


def test_installation_has_repository_excludes_public_metadata_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Resp:
        def __enter__(self) -> object:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self) -> bytes:
            return b'{"repositories":[{"full_name":"elastic/other"}]}'

    monkeypatch.setattr(
        mod.urllib.request,
        "urlopen",
        lambda *_a, **_k: _Resp(),
    )
    assert (
        mod.installation_has_repository("tok", "elastic/public-but-excluded") is False
    )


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


def test_wait_remints_through_real_resolver_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Successful --remint path must mint via OIDC+Vault, not reuse GH_TOKEN."""
    policy = "token-policy-onboard-test"
    vault = "https://vault.example"
    oidc_url = "https://oidc.example/token"
    seen: list[tuple[str, str, object]] = []

    def fake_http(
        url: str,
        *,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        body: dict[str, object] | None = None,
        timeout: float = 30.0,
    ) -> dict[str, object]:
        del timeout
        headers = headers or {}
        seen.append((method, url, body))
        if url.startswith(oidc_url):
            assert "audience=vault" in url
            assert headers.get("Authorization") == "Bearer req-token"
            return {"value": "oidc-jwt"}
        if url == f"{vault}/v1/auth/github-oidc/login":
            assert method == "POST"
            assert body == {"jwt": "oidc-jwt", "role": policy}
            return {"auth": {"client_token": "vault-client"}}
        if url == f"{vault}/v1/github/token/{policy}":
            assert headers.get("X-Vault-Token") == "vault-client"
            return {"data": {"token": "fresh-minted-token"}}
        raise AssertionError(f"unexpected URL {url}")

    monkeypatch.setattr(mod, "_http_json", fake_http)

    def fake_probe(token: str, repository: str) -> bool:
        assert repository == "elastic/example-repo"
        # Stale GH_TOKEN must not be probed as the working credential.
        assert token != "stale-gh-token"
        return token == "fresh-minted-token"

    result = mod.wait_until_ready(
        repository="elastic/example-repo",
        attempts=1,
        sleep_seconds=0.0,
        remint=True,
        token_policy=policy,
        static_token="stale-gh-token",
        vault_addr=vault,
        oidc_request_url=oidc_url,
        oidc_request_token="req-token",
        sleeper=lambda _s: None,
        resolve=None,
        probe=fake_probe,
    )
    assert result == "fresh-minted-token"
    assert len(seen) == 3
    assert seen[0][1].startswith(oidc_url)
    assert seen[1][1].endswith("/auth/github-oidc/login")
    assert seen[2][1].endswith(f"/github/token/{policy}")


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
