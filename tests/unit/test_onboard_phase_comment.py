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

"""Unit tests for sticky onboard Phase 1 / Phase 2 comment lookup."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from onboard_phase_comment import (
    find_phase_update_comment_id,
    phase_from_onboarding_heading,
    write_outputs,
)

_PUBLISHER = "elastic-vault-github-plugin-prod[bot]"


def _comment(
    comment_id: int,
    body: str,
    *,
    bot: bool = True,
    login: str | None = None,
) -> dict[str, object]:
    if login is None:
        login = _PUBLISHER if bot else "human"
    return {
        "id": comment_id,
        "body": body,
        "user": {
            "login": login,
            "type": "Bot" if bot else "User",
        },
    }


def test_phase_from_onboarding_heading_accepts_atx_levels() -> None:
    assert phase_from_onboarding_heading("## Onboarding update (Phase 1)\n\nx") == 1
    assert phase_from_onboarding_heading("# Onboarding update (Phase 2)") == 2
    assert phase_from_onboarding_heading("### Onboarding update (Phase 1)") == 1


def test_phase_from_onboarding_heading_allows_leading_blank_lines() -> None:
    assert (
        phase_from_onboarding_heading("\n\n## Onboarding update (Phase 2)\nbody") == 2
    )


def test_phase_from_onboarding_heading_rejects_other_comments() -> None:
    assert phase_from_onboarding_heading("Phase 1 catalog-info PR is open") is None
    assert phase_from_onboarding_heading("## Onboarding update") is None
    assert phase_from_onboarding_heading("") is None


def test_phase_from_onboarding_heading_rejects_mid_body_quote() -> None:
    body = "Note for later:\n\n```md\n## Onboarding update (Phase 1)\n```\n"
    assert phase_from_onboarding_heading(body) is None


def test_find_phase_update_comment_id_empty() -> None:
    assert find_phase_update_comment_id([], 1) is None
    assert (
        find_phase_update_comment_id(
            [_comment(1, "## Unrelated\n")],
            1,
        )
        is None
    )


def test_find_phase_update_comment_id_picks_latest_matching_phase() -> None:
    comments = [
        _comment(10, "## Onboarding update (Phase 1)\nfirst"),
        _comment(11, "## Onboarding update (Phase 2)\nother"),
        _comment(12, "## Onboarding update (Phase 1)\nsecond"),
    ]
    assert find_phase_update_comment_id(comments, 1) == 12
    assert find_phase_update_comment_id(comments, 2) == 11


def test_find_phase_update_comment_id_ignores_other_bots() -> None:
    comments = [
        _comment(
            40,
            "## Onboarding update (Phase 1)\nother-bot",
            login="some-other[bot]",
        ),
        _comment(41, "## Onboarding update (Phase 1)\nowned"),
    ]
    assert find_phase_update_comment_id(comments, 1) == 41


def test_find_phase_update_comment_id_ignores_unrelated_bot_only() -> None:
    comments = [
        _comment(
            50,
            "## Onboarding update (Phase 2)\nreport",
            login="github-actions[bot]",
        ),
    ]
    assert find_phase_update_comment_id(comments, 2) is None


def test_find_phase_update_comment_id_prefers_publisher_over_human() -> None:
    comments = [
        _comment(20, "## Onboarding update (Phase 2)\nhuman", bot=False),
        _comment(21, "## Onboarding update (Phase 2)\nbot", bot=True),
        _comment(22, "## Onboarding update (Phase 2)\nhuman-later", bot=False),
    ]
    assert find_phase_update_comment_id(comments, 2) == 21


def test_find_phase_update_comment_id_ignores_human_only_matches() -> None:
    """Do not allowlist a human quote of the Phase heading for upsert."""
    comments = [
        _comment(30, "## Onboarding update (Phase 1)\na", bot=False),
        _comment(31, "## Onboarding update (Phase 1)\nb", bot=False),
    ]
    assert find_phase_update_comment_id(comments, 1) is None


def test_write_outputs_writes_file_and_github_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "github_output"
    out.write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    write_outputs(42, github_output=out)
    assert (tmp_path / ".onboard-phase-comment-id").read_text(
        encoding="utf-8"
    ) == "42\n"
    text = out.read_text(encoding="utf-8")
    assert "allows_comment_ids=42\n" in text
    assert "comment_id=42\n" in text


def test_write_outputs_clears_file_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    marker = tmp_path / ".onboard-phase-comment-id"
    marker.write_text("99\n", encoding="utf-8")
    out = tmp_path / "github_output"
    write_outputs(None, github_output=out)
    assert not marker.exists()
    assert "allows_comment_ids=\n" in out.read_text(encoding="utf-8")
