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

"""Reusable agents must publish separately attributable daily AIC artifacts."""

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


@pytest.mark.parametrize("name", ["gh-aw-autoapprove", "gh-aw-pr-risk-classifier"])
def test_reusable_agent_artifacts_use_activation_check_run_prefix(name: str) -> None:
    workflow = yaml.safe_load((WORKFLOWS / f"{name}.lock.yml").read_text())
    jobs = workflow["jobs"]
    activation = jobs["activation"]
    prefix_step = next(
        s for s in activation["steps"] if s.get("id") == "artifact-prefix"
    )
    assert (
        prefix_step["env"]["GH_AW_ACTIVATION_CHECK_RUN_ID"] == "${{ job.check_run_id }}"
    )
    assert "compute_artifact_prefix.sh" in prefix_step["run"]
    assert (
        activation["outputs"]["artifact_prefix"]
        == "${{ steps.artifact-prefix.outputs.prefix }}"
    )

    activation_upload = next(
        s for s in activation["steps"] if s.get("name") == "Upload activation artifact"
    )
    assert (
        activation_upload["with"]["name"]
        == "${{ steps.artifact-prefix.outputs.prefix }}activation"
    )
    agent_upload = next(
        s for s in jobs["agent"]["steps"] if s.get("name") == "Upload agent artifacts"
    )
    assert (
        agent_upload["with"]["name"]
        == "${{ needs.activation.outputs.artifact_prefix }}agent"
    )
    usage_upload = next(
        s
        for s in jobs["conclusion"]["steps"]
        if s.get("name") == "Upload usage artifact"
    )
    assert (
        usage_upload["with"]["name"]
        == "${{ needs.activation.outputs.artifact_prefix }}usage"
    )
