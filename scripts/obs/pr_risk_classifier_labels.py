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

"""Deterministic label reconcile helpers for obs:pr-risk-classifier.

Used by unit tests and kept in lockstep with the inline Python in
``.github/workflows/obs-aw-pr-risk-classifier.yml`` (reconcile-labels job).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

# Sanitizer-stable delimiters (survive GH-AW add_comment HTML-comment stripping).
VERDICT_START = "---pr-risk-classifier:verdict---"
VERDICT_END = "---/pr-risk-classifier:verdict---"
# Legacy HTML markers (bot-direct comments; also survive inside ``` fences).
VERDICT_START_HTML = "<!-- pr-risk-classifier:verdict -->"
VERDICT_END_HTML = "<!-- /pr-risk-classifier:verdict -->"
HIGHEST_DEFAULT_MARKER = "<!-- obs-aw-pr-risk-classifier:highest-default -->"
RISK_RANK = {"low": 0, "medium": 1, "high": 2}
DEFAULT_VAULT_BOT = "elastic-vault-github-plugin-prod[bot]"
DEFAULT_ACTIONS_BOT = "github-actions[bot]"
DEFAULT_TRUSTED_COMMENT_ACTORS = frozenset(
    {DEFAULT_VAULT_BOT.lower(), DEFAULT_ACTIONS_BOT.lower()}
)

_HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
_FENCE_RE = re.compile(r"(```+|~~~+)[^\n]*\n[\s\S]*?\n\1")

ReconcileAction = Literal["noop", "strip", "apply"]


@dataclass(frozen=True)
class ParsedVerdict:
    """Structured fields from a single bounded verdict block."""

    risk: str
    label_eligible: bool


@dataclass(frozen=True)
class ReconcileDecision:
    """What the runner should do with allowlisted Automerge trigger labels."""

    action: ReconcileAction
    target: str | None
    reason: str


def comment_bot_login(*, vault_token_present: bool) -> str:
    """Bot login for upsert selection without calling ``GET /user``.

    Vault / App installation tokens cannot call the authenticated-user endpoint.
    """
    return DEFAULT_VAULT_BOT if vault_token_present else DEFAULT_ACTIONS_BOT


def simulate_add_comment_sanitizer(body: str) -> str:
    """
    Approximate GH-AW ``removeXmlComments`` outside fenced code regions.

    HTML comments outside ``` / ~~~ fences are stripped; content inside fences
    is preserved. Used to prove publication → reconciliation round-trips.
    """
    if not isinstance(body, str) or not body:
        return ""
    preserved: list[str] = []
    pieces: list[str] = []
    last = 0
    for match in _FENCE_RE.finditer(body):
        outside = body[last : match.start()]
        pieces.append(_HTML_COMMENT_RE.sub("", outside))
        token = f"\0FENCE{len(preserved)}\0"
        preserved.append(match.group(0))
        pieces.append(token)
        last = match.end()
    pieces.append(_HTML_COMMENT_RE.sub("", body[last:]))
    rebuilt = "".join(pieces)
    for index, fence in enumerate(preserved):
        rebuilt = rebuilt.replace(f"\0FENCE{index}\0", fence)
    return rebuilt


def _iter_complete_blocks(body: str, start: str, end: str) -> list[str]:
    """Return every complete start/end delimited inner block (non-overlapping)."""
    blocks: list[str] = []
    pos = 0
    while True:
        begin = body.find(start, pos)
        if begin < 0:
            break
        finish = body.find(end, begin + len(start))
        if finish < 0:
            break
        blocks.append(body[begin + len(start) : finish])
        pos = finish + len(end)
    return blocks


def parse_verdict_block(body: str) -> ParsedVerdict | None:
    """
    Parse one bounded ``pr-risk-classifier:verdict`` block.

    Accepts sanitizer-stable ``---…---`` delimiters or legacy HTML markers.
    Requires exactly one complete block across both delimiter formats, and
    exactly one ``risk`` and one ``label_eligible`` line inside that block.
    Duplicate or conflicting fields/blocks are rejected (no first-match win).
    Returns ``None`` when the block is missing, incomplete, or ambiguous.
    """
    if not isinstance(body, str):
        return None
    dash_blocks = _iter_complete_blocks(body, VERDICT_START, VERDICT_END)
    html_blocks = _iter_complete_blocks(body, VERDICT_START_HTML, VERDICT_END_HTML)
    if len(dash_blocks) + len(html_blocks) != 1:
        return None
    block = dash_blocks[0] if dash_blocks else html_blocks[0]
    # Capture each key's full line value (not first token only), so annotated
    # trails like ``risk: high # note`` count as an occurrence and fail closed.
    risks = re.findall(r"(?im)^risk:\s*(.+)\s*$", block)
    eligibles = re.findall(r"(?im)^label_eligible:\s*(.+)\s*$", block)
    if len(risks) != 1 or len(eligibles) != 1:
        return None
    risk = risks[0].strip().lower()
    eligible = eligibles[0].strip().lower()
    if risk not in RISK_RANK or eligible not in ("true", "false"):
        return None
    return ParsedVerdict(
        risk=risk,
        label_eligible=eligible == "true",
    )


def select_trusted_agent_verdict(
    comments: list[dict[str, Any]],
    *,
    trusted_actors: set[str] | frozenset[str],
) -> ParsedVerdict | None:
    """
    Newest trusted-bot agent verdict, ignoring highest-default short-circuit.

    Comments without a complete bounded verdict are skipped.
    """
    trusted = {a.strip().lower() for a in trusted_actors if a and a.strip()}
    for comment in reversed(comments):
        if not isinstance(comment, dict):
            continue
        body = comment.get("body")
        if not isinstance(body, str):
            continue
        if HIGHEST_DEFAULT_MARKER in body:
            continue
        user = comment.get("user")
        login = ""
        if isinstance(user, dict):
            raw = user.get("login")
            if isinstance(raw, str):
                login = raw.strip().lower()
        if trusted and login not in trusted:
            continue
        parsed = parse_verdict_block(body)
        if parsed is not None:
            return parsed
    return None


def decide_label_reconcile(
    *,
    allow: list[str],
    risk_defs_present: bool,
    classification_labels: str,
    mode: str,
    max_risk_for_label: str,
    agent_result: str,
    highest_result: str,
    draft: bool,
    comments: list[dict[str, Any]],
    trusted_actors: set[str] | frozenset[str] = DEFAULT_TRUSTED_COMMENT_ACTORS,
) -> ReconcileDecision:
    """
    Decide strip / apply / noop for allowlisted trigger labels.

    Apply only when mode is apply-label, the agent succeeded, the PR is not a
    draft, a trusted agent verdict has ``label_eligible: true``, and risk is at
    or below the APM ceiling.
    """
    allow_clean = [x for x in allow if isinstance(x, str) and x.strip()]
    if not allow_clean:
        return ReconcileDecision("noop", None, "no trigger-labels configured")

    class_labels = (classification_labels or "").strip()
    mode_norm = (mode or "comment-only").strip().lower()
    ceiling = (max_risk_for_label or "low").strip().lower()
    agent = (agent_result or "").strip().lower()
    highest = (highest_result or "").strip().lower()

    force_strip = (
        (not risk_defs_present)
        or (not class_labels)
        or mode_norm != "apply-label"
        or (risk_defs_present and agent != "success")
        or ((not risk_defs_present) and highest != "success")
    )
    if force_strip:
        return ReconcileDecision(
            "strip",
            None,
            (
                "force strip "
                f"(risk_defs={risk_defs_present} class_labels={bool(class_labels)} "
                f"mode={mode_norm!r} agent={agent!r} highest={highest!r})"
            ),
        )

    if draft:
        return ReconcileDecision("strip", None, "PR is draft")

    verdict = select_trusted_agent_verdict(comments, trusted_actors=trusted_actors)
    if verdict is None:
        return ReconcileDecision("strip", None, "no trusted complete agent verdict")
    if not verdict.label_eligible:
        return ReconcileDecision(
            "strip",
            None,
            f"label_eligible is false (risk={verdict.risk!r})",
        )
    if verdict.risk not in RISK_RANK or ceiling not in RISK_RANK:
        return ReconcileDecision(
            "strip",
            None,
            f"invalid risk/ceiling ({verdict.risk!r}/{ceiling!r})",
        )
    if RISK_RANK[verdict.risk] > RISK_RANK[ceiling]:
        return ReconcileDecision(
            "strip",
            None,
            f"risk {verdict.risk!r} above ceiling {ceiling!r}",
        )

    target = class_labels.split(",")[0].strip()
    if not target or target not in allow_clean:
        return ReconcileDecision("strip", None, f"target {target!r} not in allowlist")
    return ReconcileDecision(
        "apply",
        target,
        f"eligible apply (risk={verdict.risk})",
    )
