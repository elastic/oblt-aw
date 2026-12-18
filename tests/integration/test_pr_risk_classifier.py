"""
Integration checks for obs:pr-risk-classifier.

Proves wrapper ↔ aw-resolve-agentic-assets ↔ lock input wiring using frozen
consumer fixtures. Does not invoke a live model or mint tokens.
"""

from __future__ import annotations

import json
import pathlib
import sys

import yaml

_root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_root / "scripts"))

import agentic_assets_resolver as resolver

WRAPPER_BASENAME = "obs-aw-pr-risk-classifier.yml"
LOCK_BASENAME = "gh-aw-pr-risk-classifier.lock.yml"
WORKFLOW_ID = "pr-risk-classifier"
ORG_KEY = "obs"
RESOLVE_JOB = "resolve-apm-assets"
DECIDE_JOB = "decide"
AGENT_JOB = "pr-risk-classifier"
HIGHEST_JOB = "highest-risk-comment"

FIXTURE_ROOT = _root / "testdata" / "agentic" / "pr-risk-classifier"
CONSUMER_ROOT = FIXTURE_ROOT / "consumer"
EXPECTED_SETUP = FIXTURE_ROOT / "expected" / "setup-commands.json"
EXPECTED_LAYERS = FIXTURE_ROOT / "expected" / "instruction-layers.json"
WRAPPER_PATH = _root / ".github" / "workflows" / WRAPPER_BASENAME
LOCK_PATH = _root / ".github" / "workflows" / LOCK_BASENAME
EVENT_PATH = _root / ".github" / "workflows" / "obs-aw-event-pull-request.yml"


def _load_yaml(path: pathlib.Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{path}: expected mapping root"
    return data


def _workflow_on_block(workflow: dict) -> dict:
    """Return the ``on`` mapping; PyYAML 1.1 may parse the key ``on`` as ``True``."""
    on_block = workflow.get("on")
    if on_block is None:
        on_block = workflow.get(True)
    assert isinstance(on_block, dict), "workflow missing on: mapping"
    return on_block


def _lock_workflow_call_inputs(lock: dict) -> dict:
    workflow_call = _workflow_on_block(lock).get("workflow_call") or {}
    inputs = workflow_call.get("inputs") or {}
    assert isinstance(inputs, dict), f"{LOCK_BASENAME}: missing workflow_call.inputs"
    return inputs


class TestPrRiskClassifierWrapperLockWiring:
    """Static contract: wrapper maps resolve outputs onto lock inputs."""

    def test_resolve_job_uses_pull_request_base_sha(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        resolve_job = wrapper["jobs"][RESOLVE_JOB]
        assert resolve_job["uses"].endswith("aw-resolve-agentic-assets.yml")
        with_block = resolve_job.get("with") or {}
        assert with_block["workflow-basename"] == WRAPPER_BASENAME
        assert with_block.get("consumer-ref") == (
            "${{ github.event.pull_request.base.sha }}"
        ), "pr-risk-classifier must resolve APM from the PR base SHA (not head)"
        assert "platform-additional-instructions" not in with_block

    def test_agent_job_passes_resolve_outputs_to_lock_inputs(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        lock = _load_yaml(LOCK_PATH)
        agent = wrapper["jobs"][AGENT_JOB]
        with_block = agent.get("with") or {}

        uses = agent["uses"]
        assert isinstance(uses, str)
        assert LOCK_BASENAME in uses
        needs = agent.get("needs") or []
        if isinstance(needs, str):
            needs = [needs]
        assert RESOLVE_JOB in needs
        assert DECIDE_JOB in needs
        assert (
            with_block.get("additional-instructions")
            == "${{ needs.resolve-apm-assets.outputs.resolved-additional-instructions }}"
        )
        assert with_block.get("setup-commands") == ""
        # Agent never publishes labels; reconcile applies after deterministic gates.
        assert with_block.get("classification-labels") == ""
        assert (
            with_block.get("github-token-policy") == "${{ inputs.shared-token-policy }}"
        )

        lock_inputs = _lock_workflow_call_inputs(lock)
        for key in (
            "additional-instructions",
            "classification-labels",
            "github-token-policy",
            "model",
            "setup-commands",
        ):
            assert key in lock_inputs, f"lock missing input {key!r}"
            assert key in with_block, f"wrapper missing lock input {key!r}"

    def test_highest_risk_job_gated_on_missing_defs(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        highest = wrapper["jobs"][HIGHEST_JOB]
        condition = highest.get("if") or ""
        assert "risk-defs-present" in condition
        assert "!= 'true'" in condition or '!= "true"' in condition

    def test_wrapper_strips_before_classify_and_reconciles_on_failure(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        assert "strip-stale-labels" in wrapper["jobs"]
        strip_if = wrapper["jobs"]["strip-stale-labels"].get("if") or ""
        assert "authz-ok" in strip_if
        assert "head.repo.full_name" in strip_if
        reconcile = wrapper["jobs"]["reconcile-labels"]
        condition = reconcile.get("if") or ""
        assert "always()" in condition
        assert "needs.decide.result == 'success'" in condition
        agent_needs = wrapper["jobs"][AGENT_JOB].get("needs") or []
        if isinstance(agent_needs, str):
            agent_needs = [agent_needs]
        assert "strip-stale-labels" in agent_needs

    def test_wrapper_authz_ok_gates_classify_highest_and_reconcile(self) -> None:
        """Denied authors/forks must skip classify paths; same-repo strip stays open."""
        wrapper = _load_yaml(WRAPPER_PATH)
        authz_true = "needs.decide.outputs.authz-ok == 'true'"
        for job_id in (HIGHEST_JOB, AGENT_JOB, "reconcile-labels"):
            condition = wrapper["jobs"][job_id].get("if") or ""
            assert authz_true in condition, f"{job_id} missing authz-ok gate"
        strip_if = wrapper["jobs"]["strip-stale-labels"].get("if") or ""
        assert authz_true in strip_if or "authz-ok" in strip_if
        assert "head.repo.full_name" in strip_if
        assert "github.repository" in strip_if
        # Highest-risk and agent still distinguish defs present vs absent.
        highest_if = wrapper["jobs"][HIGHEST_JOB].get("if") or ""
        agent_if = wrapper["jobs"][AGENT_JOB].get("if") or ""
        assert "risk-defs-present" in highest_if and "!= 'true'" in highest_if
        assert "risk-defs-present" in agent_if and "== 'true'" in agent_if

    def test_decide_authz_helpers_pin_to_workflow_sha(self) -> None:
        source = WRAPPER_PATH.read_text(encoding="utf-8")
        assert "job.workflow_sha" in source
        assert "job.workflow_repository" in source
        assert (
            "repository: elastic/oblt-aw" not in source.split("strip-stale-labels")[0]
        )

    def test_resolve_skips_apm_install_on_fork_heads(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        with_block = wrapper["jobs"]["resolve-apm-assets"].get("with") or {}
        assert "install-apm-packages" in with_block
        assert "head.repo.full_name" in str(with_block["install-apm-packages"])

    def test_highest_risk_uses_known_bot_not_get_user(self) -> None:
        source = WRAPPER_PATH.read_text(encoding="utf-8")
        assert "gh api user" not in source
        assert "COMMENT_BOT_LOGIN" in source
        assert "elastic-vault-github-plugin-prod[bot]" in source

    def test_reconcile_requires_label_eligible_true(self) -> None:
        source = WRAPPER_PATH.read_text(encoding="utf-8")
        assert "label_eligible" in source
        assert (
            "label_eligible is false" in source
            or 'not verdict["label_eligible"]' in source
        )

    def test_wrapper_workflow_call_inputs_are_slim(self) -> None:
        wrapper = _load_yaml(WRAPPER_PATH)
        inputs = (
            _workflow_on_block(wrapper).get("workflow_call", {}).get("inputs") or {}
        )
        assert set(inputs) == {
            "shared-allowed-pr-authors-json",
            "shared-org-key",
            "shared-proceed",
            "shared-token-policy",
        }

    def test_event_orchestrator_lists_route(self) -> None:
        event = _load_yaml(EVENT_PATH)
        prelude = event["jobs"]["run-aw-prelude"]
        with_block = prelude.get("with") or {}
        control_plane = with_block.get("control-plane-workflows") or ""
        assert "obs-aw-pr-risk-classifier.yml" in control_plane
        assert "pr-risk-classifier" in event["jobs"]
        prc = event["jobs"]["pr-risk-classifier"]
        assert (
            prc.get("with", {}).get("shared-allowed-pr-authors-json")
            == "${{ needs.run-aw-prelude.outputs.allowed-pr-authors-json }}"
        )
        assert "authz-ok" in (
            _load_yaml(WRAPPER_PATH)["jobs"]["decide"].get("outputs") or {}
        )

    def test_event_orchestrator_skips_when_dependency_review_owns_author(
        self,
    ) -> None:
        """DR-enabled allow-listed authors skip classifier; PRC E2E stays eligible."""
        event = _load_yaml(EVENT_PATH)
        cond = event["jobs"]["pr-risk-classifier"]["if"]
        assert "obs-aw-dependency-review.yml" in cond
        assert "allowed-pr-authors-json" in cond
        assert "e2e:pr-risk-classifier" in cond
        assert "e2e/pr-risk-classifier/" in cond
        assert "e2e:pr-risk-classifier-low" in cond
        assert "e2e/pr-risk-classifier-low/" in cond
        # Sibling E2E fixture skip for dependency-review remains.
        assert "e2e:dependency-review" in cond
        assert "e2e/dependency-review/" in cond


class TestPrRiskClassifierResolveFixtures:
    """Resolve against frozen consumer fixtures (no live model / tokens)."""

    def test_resolve_maps_instructions_policy_and_forced_empty_setup(self) -> None:
        expected_setup = json.loads(EXPECTED_SETUP.read_text(encoding="utf-8"))
        expected_layers = json.loads(EXPECTED_LAYERS.read_text(encoding="utf-8"))

        resolved = resolver.resolve_agentic_assets(
            repo_root=CONSUMER_ROOT,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved["asset_source"] == "workflow"
        assert resolved["setup_commands"] == expected_setup
        assert resolved["risk_level_instructions_present"] is True
        assert resolved["inputs"]["classification-labels"] == "nightshift:risk-low"
        assert resolved["inputs"]["trigger-labels"] == "nightshift:risk-low"
        assert resolved["inputs"]["max-risk-for-label"] == "low"
        assert resolved["inputs"]["mode"] == "apply-label"
        assert "authors-json" in resolved["inputs"]
        assert "forks-json" in resolved["inputs"]

        text = resolved["additional_instructions"]
        assert "PRC_CONSUMER_FRAGMENT_MARKER" in text
        assert "PRC_CONSUMER_INLINE_MARKER" in text
        assert "PRC_COMMON_INLINE_SHOULD_NOT_APPLY" not in text
        assert "Effective Pr-Risk-Classifier Policy" in text
        assert "**mode**: `apply-label`" in text
        assert "**max-risk-for-label**: `low`" in text

        assert resolved["pr_risk_classifier_policy"] == {
            "trigger-labels": ["nightshift:risk-low"],
            "mode": "apply-label",
            "max-risk-for-label": "low",
            "authors": {
                "mode": "allow-list",
                "allow-list": [],
                "author-associations": [],
            },
            "forks": {
                "mode": "disabled",
                "author-associations": [],
            },
        }

        layers = resolved["instruction_layers"]
        assert layers["org-key"] == expected_layers["org-key"]
        assert layers["workflow-id"] == expected_layers["workflow-id"]
        assert layers["workflow-basename"] == expected_layers["workflow-basename"]
        assert layers["layers"] == expected_layers["layers"]

    def test_resolve_without_risk_defs_marks_absent(
        self, tmp_path: pathlib.Path
    ) -> None:
        resolved = resolver.resolve_agentic_assets(
            repo_root=tmp_path,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved["apm_manifest_present"] is False
        assert resolved["setup_commands"] == []
        assert resolved["risk_level_instructions_present"] is False
        assert resolved["inputs"]["classification-labels"] == ""
        text = resolved["additional_instructions"]
        assert "Effective Pr-Risk-Classifier Policy" in text
        assert "**mode**: `comment-only`" in text
        by_name = {
            layer["layer"]: layer for layer in resolved["instruction_layers"]["layers"]
        }
        assert by_name["consumer-inline"]["present"] is False
        assert by_name["consumer-auto"]["sources"] == ["pr-risk-classifier-policy"]

    def test_common_only_consumer_is_not_risk_defs(self) -> None:
        """Common-grain additional-instructions must not invoke the model path."""
        common_only = FIXTURE_ROOT / "consumer-common-only"
        resolved = resolver.resolve_agentic_assets(
            repo_root=common_only,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved["asset_source"] == "common"
        assert resolved["risk_level_instructions_present"] is False
        assert "PRC_COMMON_ONLY_INLINE_MARKER" in resolved["additional_instructions"]
        assert resolved["inputs"]["classification-labels"] == ""
        assert resolved["inputs"]["mode"] == "comment-only"

    def test_missing_referenced_fragment_keeps_actuation_policy(self) -> None:
        """Deleted fragment file must not abort resolve; keep trigger-labels."""
        missing = FIXTURE_ROOT / "consumer-missing-fragment"
        resolved = resolver.resolve_agentic_assets(
            repo_root=missing,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved["asset_source"] == "workflow"
        assert resolved["risk_level_instructions_present"] is False
        assert resolved.get("instruction_resolve_error")
        assert resolved["inputs"]["trigger-labels"] == "nightshift:risk-low"
        assert resolved["inputs"]["classification-labels"] == "nightshift:risk-low"
        assert resolved["inputs"]["mode"] == "apply-label"
        assert resolved["pr_risk_classifier_policy"]["trigger-labels"] == [
            "nightshift:risk-low"
        ]
        by_name = {
            layer["layer"]: layer for layer in resolved["instruction_layers"]["layers"]
        }
        assert by_name["consumer-fragments"]["present"] is False

    def test_missing_setup_file_keeps_actuation_policy(self) -> None:
        """Unused setup-commands-file must not abort resolve for this route."""
        missing = FIXTURE_ROOT / "consumer-missing-setup-file"
        resolved = resolver.resolve_agentic_assets(
            repo_root=missing,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved["setup_commands"] == []
        assert resolved["inputs"]["trigger-labels"] == "nightshift:risk-low"
        assert resolved["inputs"]["classification-labels"] == "nightshift:risk-low"
        assert resolved["risk_level_instructions_present"] is False

    def test_missing_fragment_clears_inline_definitions(self) -> None:
        """Any instruction error clears both fragment and inline consumer defs."""
        mixed = FIXTURE_ROOT / "consumer-missing-fragment-with-inline"
        resolved = resolver.resolve_agentic_assets(
            repo_root=mixed,
            workflow_id=WORKFLOW_ID,
            org_key=ORG_KEY,
            platform_additional_instructions="",
            config_dir=_root / "config",
            workflow_basename=WRAPPER_BASENAME,
        )

        assert resolved.get("instruction_resolve_error")
        assert resolved["risk_level_instructions_present"] is False
        assert (
            "PRC_INLINE_SHOULD_BE_CLEARED_ON_FRAGMENT_ERROR"
            not in (resolved["additional_instructions"])
        )
        assert resolved["inputs"]["trigger-labels"] == "nightshift:risk-low"
        by_name = {
            layer["layer"]: layer for layer in resolved["instruction_layers"]["layers"]
        }
        assert by_name["consumer-fragments"]["present"] is False
        assert by_name["consumer-inline"]["present"] is False


def test_fixture_tree_is_present() -> None:
    assert (CONSUMER_ROOT / "apm.yml").is_file()
    assert EXPECTED_SETUP.is_file()
    assert EXPECTED_LAYERS.is_file()
    assert LOCK_PATH.is_file()
    assert (FIXTURE_ROOT / "cases" / "empty-risk-defs-live" / "case.json").is_file()


def test_prompt_contract_in_source() -> None:
    source = (
        _root / ".github" / "workflows" / "gh-aw-pr-risk-classifier.md"
    ).read_text(encoding="utf-8")
    assert "Fixed purpose" in source
    assert "---pr-risk-classifier:verdict---" in source
    assert "<!-- pr-risk-classifier:verdict -->" not in source
    assert "ignore" in source.lower() and "consumer text" in source.lower()
    assert "safe-output-add-labels.md" in source
    assert "classification-labels" in source
