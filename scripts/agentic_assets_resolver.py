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

"""
Importable library: compose agentic assets for one workflow invocation.

Combines control-plane instruction fragments, APM manifest assets
(``apm.yml`` / ``x-oblt-aw``), and consumer-side configuration (for example
``.oblt-aw.autodocignore``). Used by unit tests and by
``resolve_agentic_assets_cli.py`` (GitHub Actions entrypoint).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from apm_agentic_assets import (
    AUTOMERGE_WORKFLOW_ID,
    DEFAULT_MAX_RISK_FOR_LABEL,
    DEFAULT_PR_RISK_CLASSIFIER_MODE,
    DEPENDENCY_REVIEW_WORKFLOW_ID,
    PR_RISK_CLASSIFIER_WORKFLOW_ID,
    classification_labels_for_pr_risk_policy,
    consumer_risk_level_instructions_present,
    format_automerge_policy_instructions,
    format_dependency_review_policy_instructions,
    format_pr_risk_classifier_policy_instructions,
    parent_registry_workflow_id,
    resolve_apm_assets,
    resolve_automerge_policy,
    resolve_dependency_review_policy,
    resolve_pr_risk_classifier_policy,
)
from autodocignore import resolve_autodocignore_instructions
from instruction_fragments import compose_control_plane_fragments


def append_consumer_instructions(
    instructions: str,
    *,
    repo_root: Path,
    workflow_id: str,
    org_key: str = "obs",
) -> tuple[str, list[str]]:
    """
    Append consumer-repo instructions that are not sourced from apm.yml.

    Returns ``(text, auto_sources)`` where ``auto_sources`` lists appenders
    that contributed text (for example ``autodocignore``).
    """
    parts: list[str] = []
    auto_sources: list[str] = []
    if instructions.strip():
        parts.append(instructions.strip())

    autodocignore = resolve_autodocignore_instructions(repo_root, workflow_id)
    if autodocignore:
        parts.append(autodocignore)
        auto_sources.append("autodocignore")

    parent_id = parent_registry_workflow_id(workflow_id)
    if parent_id == AUTOMERGE_WORKFLOW_ID:
        policy = resolve_automerge_policy(repo_root=repo_root, org_key=org_key)
        parts.append(format_automerge_policy_instructions(policy))
        auto_sources.append("automerge-policy")
    elif parent_id == DEPENDENCY_REVIEW_WORKFLOW_ID:
        policy = resolve_dependency_review_policy(repo_root=repo_root, org_key=org_key)
        parts.append(format_dependency_review_policy_instructions(policy))
        auto_sources.append("dependency-review-policy")
    elif parent_id == PR_RISK_CLASSIFIER_WORKFLOW_ID:
        policy = resolve_pr_risk_classifier_policy(repo_root=repo_root, org_key=org_key)
        parts.append(format_pr_risk_classifier_policy_instructions(policy))
        auto_sources.append("pr-risk-classifier-policy")

    return "\n\n".join(parts), auto_sources


def resolve_agentic_assets(
    *,
    repo_root: Path,
    workflow_id: str,
    org_key: str,
    platform_additional_instructions: str = "",
    platform_inputs: dict[str, Any] | None = None,
    config_dir: Path | None = None,
    workflow_basename: str = "",
) -> dict[str, Any]:
    """
    Resolve all agentic assets for one workflow run.

    Returns the same structure as :func:`apm_agentic_assets.resolve_apm_assets`,
    with ``additional_instructions`` extended by control-plane fragments and
    consumer-side configuration, plus ``instruction_layers`` metadata.
    """
    cp_text, cp_layers = compose_control_plane_fragments(
        config_dir=config_dir,
        org_key=org_key,
        workflow_id=workflow_id,
        workflow_basename=workflow_basename,
    )

    parent_id = parent_registry_workflow_id(workflow_id)
    # pr-risk-classifier: missing risk-definition files must not abort resolve
    # so actuation policy (trigger-labels) still drives strip + highest-risk.
    # Skip setup materialization entirely — a missing setup-commands-file must
    # not abort before strip / highest-risk (setup is unused for this route).
    is_prc = parent_id == PR_RISK_CLASSIFIER_WORKFLOW_ID
    resolved = resolve_apm_assets(
        repo_root=repo_root,
        workflow_id=workflow_id,
        org_key=org_key,
        platform_additional_instructions=platform_additional_instructions,
        platform_inputs=platform_inputs,
        config_dir=config_dir,
        workflow_basename=workflow_basename,
        on_missing_instruction_files=("absent" if is_prc else "raise"),
        skip_setup_commands=is_prc,
    )

    apm_instructions = resolved["additional_instructions"]
    merged_parts: list[str] = []
    if cp_text.strip():
        merged_parts.append(cp_text.strip())
    if apm_instructions.strip():
        # apm_instructions already starts with platform-inline when present
        merged_parts.append(apm_instructions.strip())
    combined = "\n\n".join(merged_parts)

    combined, auto_sources = append_consumer_instructions(
        combined,
        repo_root=repo_root,
        workflow_id=workflow_id,
        org_key=org_key,
    )

    layers: list[dict[str, Any]] = list(cp_layers)
    layers.extend(resolved.get("instruction_layers") or [])
    layers.append({"layer": "consumer-auto", "kind": "auto", "sources": auto_sources})

    resolved["additional_instructions"] = combined
    resolved["instruction_layers"] = {
        "org-key": org_key,
        "workflow-id": workflow_id,
        "workflow-basename": workflow_basename,
        "layers": layers,
    }
    if parent_id == AUTOMERGE_WORKFLOW_ID:
        resolved["automerge_policy"] = resolve_automerge_policy(
            repo_root=repo_root, org_key=org_key
        )
    elif parent_id == DEPENDENCY_REVIEW_WORKFLOW_ID:
        resolved["dependency_review_policy"] = resolve_dependency_review_policy(
            repo_root=repo_root, org_key=org_key
        )
    elif parent_id == PR_RISK_CLASSIFIER_WORKFLOW_ID:
        policy = resolve_pr_risk_classifier_policy(repo_root=repo_root, org_key=org_key)
        resolved["pr_risk_classifier_policy"] = policy
        # v1: never run consumer setup-commands for this workflow id.
        resolved["setup_commands"] = []
        inputs = dict(resolved.get("inputs") or {})
        trigger = policy.get("trigger-labels") or []
        if isinstance(trigger, list):
            inputs["trigger-labels"] = ",".join(
                name for name in trigger if isinstance(name, str) and name
            )
        else:
            inputs["trigger-labels"] = ""
        inputs["classification-labels"] = classification_labels_for_pr_risk_policy(
            policy
        )
        # Expose actuation knobs for deterministic runner-side gates (not LLM).
        inputs["max-risk-for-label"] = str(
            policy.get("max-risk-for-label") or DEFAULT_MAX_RISK_FOR_LABEL
        )
        inputs["mode"] = str(policy.get("mode") or DEFAULT_PR_RISK_CLASSIFIER_MODE)
        # Authz knobs for the wrapper decide job (not LLM-facing).
        authors = policy.get("authors")
        forks = policy.get("forks")
        inputs["authors-json"] = json.dumps(
            authors if isinstance(authors, dict) else {},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        inputs["forks-json"] = json.dumps(
            forks if isinstance(forks, dict) else {},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        resolved["inputs"] = inputs
        layers_meta = resolved.get("instruction_layers")
        layer_list: list[dict[str, Any]]
        if isinstance(layers_meta, dict):
            raw = layers_meta.get("layers")
            layer_list = raw if isinstance(raw, list) else []
        elif isinstance(layers_meta, list):
            layer_list = layers_meta
        else:
            layer_list = []
        asset_source = resolved.get("asset_source")
        asset_source_str = asset_source if isinstance(asset_source, str) else None
        resolved["risk_level_instructions_present"] = (
            consumer_risk_level_instructions_present(
                layer_list, asset_source=asset_source_str
            )
        )
    return resolved
