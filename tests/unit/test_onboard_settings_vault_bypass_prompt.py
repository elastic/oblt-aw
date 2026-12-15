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

"""Prompt/docs contracts: onboard settings stacks stay Vault-bypass-only."""

from __future__ import annotations

import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent.parent
_PROMPT = (
    _ROOT / ".github" / "workflows" / "gh-aw-fragments" / "onboard-repository-prompt.md"
)
_REGISTERING = _ROOT / "docs" / "onboarding" / "registering-a-repository.md"

_FORBIDDEN_NEW_STACK_ATTRS = (
    "require_code_owner_reviews",
    "required_approving_review_count",
    "required_status_checks",
    "enforce_admins",
    "required_linear_history",
    "require_signed_commits",
    "dismiss_stale_reviews",
    "require_last_push_approval",
)


def _settings_prompt_section() -> str:
    text = _PROMPT.read_text(encoding="utf-8")
    start = text.index("### Settings (branch protection / Vault bypass) — Phase 2")
    end = text.index("### Consumer secrets — Phase 2")
    return text[start:end]


def _minimum_new_stack_hcl() -> str:
    text = _REGISTERING.read_text(encoding="utf-8")
    assert "Minimum new-stack `main.tf` shape" in text
    match = re.search(
        r"Minimum new-stack `main\.tf` shape.*?```hcl\n(.*?)```",
        text,
        flags=re.DOTALL,
    )
    assert match is not None, "missing minimum new-stack HCL fence in registering docs"
    return match.group(1)


def test_prompt_forbids_sibling_stack_copy() -> None:
    section = _settings_prompt_section()
    assert "**Never copy a sibling stack**" in section
    assert "do not clone another repo’s `main.tf`" in section
    assert "`[0-9].x`" in section
    assert "`staging`" in section
    assert "Do not add `copilot.tf`" in section


def test_prompt_existing_stack_appends_vault_on_every_review_bp() -> None:
    section = _settings_prompt_section()
    assert "**Stack already exists**" in section
    assert "**only** append the Vault app to `pull_request_bypassers`" in section
    assert (
        "**every** existing classic `github_branch_protection` that already has "
        "`required_pull_request_reviews`"
    ) in section
    assert "Touch nothing else" in section
    assert "no new BP resources/patterns" in section


def test_prompt_missing_stack_is_bypass_only_default_branch() -> None:
    section = _settings_prompt_section()
    assert "**Stack missing**" in section
    assert "has **only** `pull_request_bypassers`" in section
    assert "Do **not** set `require_code_owner_reviews`" in section
    assert "`required_approving_review_count`" in section


def test_registering_docs_minimum_hcl_only_permitted_attrs() -> None:
    hcl = _minimum_new_stack_hcl()
    assert 'resource "github_branch_protection" "main"' in hcl
    assert "pattern" in hcl
    assert "repository_id" in hcl
    assert "pull_request_bypassers" in hcl
    assert "data.github_app.elastic-vault-github-plugin-prod.node_id" in hcl
    for attr in _FORBIDDEN_NEW_STACK_ATTRS:
        assert attr not in hcl, f"forbidden attribute in minimum HCL: {attr}"
    # One resource only — no sibling patterns in the recipe.
    assert hcl.count('resource "github_branch_protection"') == 1
    assert 'resource "github_repository_ruleset"' not in hcl
