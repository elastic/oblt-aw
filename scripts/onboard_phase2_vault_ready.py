#!/usr/bin/env python3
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

"""Poll until the onboard TokenPolicy mint succeeds for a probe repository.

Phase 2 needs the onboard agent selector live in Vault, not only present in
catalog-info git. Merge does not guarantee vault-realizer pickup.

With ``--remint``, each attempt mints a fresh GitHub App token via the same
OIDC → Vault path as ``elastic/oblt-actions/github/create-token`` (curl only;
no Vault CLI). Without ``--remint``, probes ``GH_TOKEN`` / ``--token`` only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

_DEFAULT_VAULT_ADDR = "https://vault-ci-prod.elastic.dev"
_DEFAULT_ATTEMPTS = 30
_DEFAULT_SLEEP_SECONDS = 60


class VaultMintError(RuntimeError):
    """Vault OIDC login or github/token read failed."""


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req_headers = {"Accept": "application/json", **(headers or {})}
    if data is not None:
        req_headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} for {url}: {detail}") from exc
    if not raw.strip():
        return {}
    parsed: object = json.loads(raw)
    if not isinstance(parsed, dict):
        raise TypeError(f"Expected JSON object from {url}")
    return parsed


def fetch_actions_oidc_jwt(
    *,
    request_url: str,
    request_token: str,
    audience: str = "vault",
) -> str:
    """Return a GitHub Actions OIDC JWT for Vault login."""
    sep = "&" if "?" in request_url else "?"
    url = f"{request_url}{sep}{urllib.parse.urlencode({'audience': audience})}"
    payload = _http_json(
        url,
        headers={"Authorization": f"Bearer {request_token}"},
        timeout=15.0,
    )
    value = payload.get("value")
    if not isinstance(value, str) or not value:
        raise VaultMintError("OIDC JWT missing from Actions token endpoint")
    return value


def mint_github_token_via_vault(
    *,
    token_policy: str,
    oidc_jwt: str,
    vault_addr: str = _DEFAULT_VAULT_ADDR,
) -> str:
    """Mint a GitHub App installation token for *token_policy* via Vault."""
    policy = token_policy.strip()
    if not policy:
        raise VaultMintError("token_policy is empty")
    base = vault_addr.rstrip("/")
    login = _http_json(
        f"{base}/v1/auth/github-oidc/login",
        method="POST",
        body={"jwt": oidc_jwt, "role": policy},
        timeout=15.0,
    )
    auth = login.get("auth")
    if not isinstance(auth, dict):
        raise VaultMintError(f"Vault login missing auth: {login.get('errors')!r}")
    vault_token = auth.get("client_token")
    if not isinstance(vault_token, str) or not vault_token:
        raise VaultMintError(
            f"Vault login missing client_token: {login.get('errors')!r}"
        )
    secret = _http_json(
        f"{base}/v1/github/token/{urllib.parse.quote(policy, safe='')}",
        headers={"X-Vault-Token": vault_token},
        timeout=15.0,
    )
    data = secret.get("data")
    if not isinstance(data, dict):
        raise VaultMintError("Vault github/token response missing data")
    token = data.get("token")
    if not isinstance(token, str) or not token:
        raise VaultMintError("Vault github/token response missing token")
    return token


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "oblt-aw-onboard-phase2-vault-ready",
    }


def installation_has_repository(token: str, repository: str) -> bool:
    """Return True when *repository* is in the installation's accessible repos.

    Public ``GET /repos/{owner}/{repo}`` can succeed even when the App
    installation excludes that repo. Paginate
    ``GET /installation/repositories`` instead.
    """
    repo = repository.strip()
    if not token or not repo:
        return False
    target = repo.lower()
    page = 1
    while True:
        url = (
            f"https://api.github.com/installation/repositories?per_page=100&page={page}"
        )
        request = urllib.request.Request(
            url, headers=_github_headers(token), method="GET"
        )
        try:
            with urllib.request.urlopen(request, timeout=30.0) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403, 404}:
                return False
            raise
        except urllib.error.URLError:
            return False
        if not raw.strip():
            return False
        payload: object = json.loads(raw)
        if not isinstance(payload, dict):
            return False
        repos = payload.get("repositories")
        if not isinstance(repos, list):
            return False
        for item in repos:
            if not isinstance(item, dict):
                continue
            full_name = item.get("full_name")
            if isinstance(full_name, str) and full_name.lower() == target:
                return True
        total = payload.get("total_count")
        if isinstance(total, int) and page * 100 >= total:
            return False
        if len(repos) < 100:
            return False
        page += 1


def consumer_accessible(token: str, repository: str) -> bool:
    """Return True when the installation token includes *repository*."""
    return installation_has_repository(token, repository)


def resolve_token(
    *,
    remint: bool,
    token_policy: str,
    static_token: str,
    vault_addr: str,
    oidc_request_url: str,
    oidc_request_token: str,
    mint: Callable[..., str] = mint_github_token_via_vault,
    oidc: Callable[..., str] = fetch_actions_oidc_jwt,
) -> str:
    """Return a token for probing (remint via Vault or use static)."""
    if remint:
        jwt = oidc(
            request_url=oidc_request_url,
            request_token=oidc_request_token,
        )
        return mint(
            token_policy=token_policy,
            oidc_jwt=jwt,
            vault_addr=vault_addr,
        )
    if not static_token:
        raise VaultMintError("GH_TOKEN / --token required when not reminting")
    return static_token


def wait_until_ready(
    *,
    repository: str,
    attempts: int,
    sleep_seconds: float,
    remint: bool,
    token_policy: str,
    static_token: str,
    vault_addr: str,
    oidc_request_url: str,
    oidc_request_token: str,
    sleeper: Callable[[float], None] | None = None,
    resolve: Callable[..., str] | None = None,
    probe: Callable[[str, str], bool] | None = None,
) -> str | None:
    """Return a working token when the consumer is accessible, else None."""
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    sleep_fn = time.sleep if sleeper is None else sleeper
    resolve_fn = resolve_token if resolve is None else resolve
    probe_fn = consumer_accessible if probe is None else probe
    last_error = ""
    for index in range(1, attempts + 1):
        try:
            token = resolve_fn(
                remint=remint,
                token_policy=token_policy,
                static_token=static_token,
                vault_addr=vault_addr,
                oidc_request_url=oidc_request_url,
                oidc_request_token=oidc_request_token,
            )
        except (VaultMintError, RuntimeError, OSError, ValueError) as exc:
            last_error = str(exc)
            print(
                f"Vault mint failed on attempt {index}/{attempts}: {exc}",
                file=sys.stderr,
            )
            token = ""
        if token and probe_fn(token, repository):
            print(
                f"Vault-ready: token can access {repository} "
                f"(attempt {index}/{attempts})",
                file=sys.stderr,
            )
            return token
        print(
            f"Consumer {repository} not accessible yet (attempt {index}/{attempts})",
            file=sys.stderr,
        )
        if index < attempts:
            sleep_fn(sleep_seconds)
    if last_error:
        print(f"Last mint error: {last_error}", file=sys.stderr)
    return None


def _emit_github_output(token: str) -> None:
    """Mask and publish the working token for later host steps."""
    print(f"::add-mask::{token}")
    output_path = os.environ.get("GITHUB_OUTPUT")
    line = f"token={token}\n"
    if output_path:
        with open(output_path, "a", encoding="utf-8") as handle:
            handle.write(line)
    else:
        sys.stdout.write(line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Exit 0 when a minted (or provided) token can read the consumer "
            "repository — evidence the onboard TokenPolicy selector is live."
        )
    )
    parser.add_argument(
        "--repository",
        required=True,
        help="Consumer repository in owner/name form",
    )
    parser.add_argument(
        "--attempts",
        type=int,
        default=_DEFAULT_ATTEMPTS,
        help=f"Probe attempts (default {_DEFAULT_ATTEMPTS})",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=float(_DEFAULT_SLEEP_SECONDS),
        help=f"Sleep between attempts (default {_DEFAULT_SLEEP_SECONDS})",
    )
    parser.add_argument(
        "--remint",
        action="store_true",
        help="Mint a fresh token via Actions OIDC + Vault on each attempt",
    )
    parser.add_argument(
        "--token-policy",
        default="",
        help="Vault role / token-policy id (required with --remint)",
    )
    parser.add_argument(
        "--token",
        default="",
        help="Static token when not reminting (default: GH_TOKEN env)",
    )
    parser.add_argument(
        "--vault-addr",
        default=os.environ.get("VAULT_ADDR", _DEFAULT_VAULT_ADDR),
        help=f"Vault address (default {_DEFAULT_VAULT_ADDR})",
    )
    args = parser.parse_args(argv)
    static = (args.token or os.environ.get("GH_TOKEN") or "").strip()
    policy = (args.token_policy or os.environ.get("TOKEN_POLICY") or "").strip()
    if args.remint and not policy:
        print(
            "--token-policy (or TOKEN_POLICY) required with --remint", file=sys.stderr
        )
        return 2
    token = wait_until_ready(
        repository=args.repository.strip(),
        attempts=args.attempts,
        sleep_seconds=args.sleep_seconds,
        remint=args.remint,
        token_policy=policy,
        static_token=static,
        vault_addr=args.vault_addr.strip(),
        oidc_request_url=os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL", ""),
        oidc_request_token=os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", ""),
    )
    if token is None:
        return 1
    _emit_github_output(token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
