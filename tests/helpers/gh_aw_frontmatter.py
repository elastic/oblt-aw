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

"""Load in-repo gh-aw Markdown frontmatter with fleet-model anchors resolved."""

from __future__ import annotations

import pathlib
import sys
from typing import Any

import yaml

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_SCRIPTS = _ROOT / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import validate_aw_workflow_fleet_model as _fleet

_OBS_DEFAULTS = _ROOT / ".github" / "workflows" / "gh-aw-fragments" / "obs-defaults.md"
FLEET_MODEL_ALIAS = "*fleet-model"


def fleet_model_id(obs_defaults: pathlib.Path | None = None) -> str:
    """Return the fleet model id from obs-defaults."""
    return _fleet.read_fleet_model(obs_defaults or _OBS_DEFAULTS)


def load_markdown_frontmatter(
    md_text: str,
    *,
    obs_defaults: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Parse Markdown YAML frontmatter, resolving ``*fleet-model`` from obs-defaults.

    Agent sources keep ``default: *fleet-model`` as a compile-time alias. Plain
    ``yaml.safe_load`` of that fragment alone raises ``ComposerError`` because
    the anchor lives in the imported ``obs-defaults`` document.
    """
    parts = md_text.split("---", 2)
    if len(parts) < 3:
        raise AssertionError("workflow markdown missing YAML frontmatter")
    fleet = fleet_model_id(obs_defaults)
    # Define the anchor before the agent frontmatter so PyYAML can resolve it.
    prefixed = f"_fleet_anchor: &fleet-model {fleet}\n{parts[1]}"
    data = yaml.safe_load(prefixed)
    if not isinstance(data, dict):
        raise TypeError("frontmatter must be a mapping")
    data.pop("_fleet_anchor", None)
    return data
