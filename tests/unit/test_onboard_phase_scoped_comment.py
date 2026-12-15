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

"""Prompt regressions: Phase 1 issue comments must not list Phase 2 checklist rows."""

from __future__ import annotations

from pathlib import Path

_PROMPT = (
    Path(__file__).resolve().parent.parent.parent
    / ".github"
    / "workflows"
    / "gh-aw-fragments"
    / "onboard-repository-prompt.md"
)


def test_issue_comment_forbids_mixing_phase2_rows_under_phase1_checklist() -> None:
    text = _PROMPT.read_text(encoding="utf-8")
    assert "### Issue comment" in text
    assert "Phase-scoped checklist (mandatory — do not mix phases)" in text
    assert "Never put Phase 2 rows under a Phase 1 heading" in text
    assert "registration, settings, secrets, CODEOWNERS, Renovate — any form" in text
    assert "Do **not** enumerate Phase 2 PR rows in the Phase 1 checklist" in text
    assert "### Phase 1 checklist" in text
    assert "**Catalog PR opened:**" in text
    # Full inventory dump under Phase 1 must stay forbidden.
    phase1_section = text.split("### Issue comment", 1)[1]
    assert "Forbidden in that checklist" in phase1_section


def test_issue_comment_requires_consistent_phase_skeleton() -> None:
    text = _PROMPT.read_text(encoding="utf-8")
    assert "Mandatory comment skeleton (same shape for Phase 1 and Phase 2)" in text
    assert "Do **not** post freeform prose-only updates" in text
    assert "**Parsed inputs**" in text
    assert "### Phase 1 checklist" in text
    assert "### Phase 2 checklist" in text
    assert "### Next steps" in text
    assert "**Registration PR opened:**" in text
    assert "**Settings PR opened:**" in text
    assert "**Secrets PR opened:**" in text
    assert "**CODEOWNERS PR opened:**" in text
    assert "Phase 2 comment shape (required structure)" in text
    assert "Phase 1 comment shape (required structure)" in text


def test_issue_comment_requires_sticky_phase_upsert() -> None:
    text = _PROMPT.read_text(encoding="utf-8")
    assert "Sticky Phase 1 / Phase 2 comment (mandatory — upsert, do not stack)" in text
    assert ".onboard-phase-comment-id" in text
    assert "comment_id" in text
    assert "Never** post a second `## Onboarding update (Phase N)`" in text


_HOST = (
    Path(__file__).resolve().parent.parent.parent
    / ".github"
    / "workflows"
    / "gh-aw-fragments"
    / "onboard-repository-host.md"
)


def test_host_wires_phase_comment_allows_list() -> None:
    text = _HOST.read_text(encoding="utf-8")
    assert "Resolve sticky phase update comment" in text
    assert "id: phase-comment" in text
    assert "onboard_phase_comment.py" in text
    assert "allows-comment-ids:" in text
    assert "steps.phase-comment.outputs.allows_comment_ids" in text
    assert 'target: "*"' in text
