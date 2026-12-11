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

"""Tests for scripts/onboard_org_suffix.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))

MODULE_PATH = SCRIPTS / "onboard_org_suffix.py"
SPEC = importlib.util.spec_from_file_location("onboard_org_suffix", MODULE_PATH)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def test_docs_maps_to_docs_onboard() -> None:
    assert mod.onboard_org_suffix("docs") == "docs"
    assert mod.onboard_dispatch_type("docs") == "oblt-aw-onboard-docs"
    assert mod.onboard_framework_suffix("docs") == "obs"


def test_obs_and_security() -> None:
    assert mod.onboard_org_suffix("obs") == "obs"
    assert mod.onboard_dispatch_type("obs") == "oblt-aw-onboard-obs"
    assert mod.onboard_framework_suffix("obs") == "obs"
    assert mod.onboard_org_suffix("security") == "security"
    assert mod.onboard_dispatch_type("security") == "oblt-aw-onboard-security"
    assert mod.onboard_framework_suffix("security") == "security"


def test_unknown_org() -> None:
    assert mod.onboard_org_suffix("nope") is None
    assert mod.onboard_dispatch_type("nope") is None
    assert mod.onboard_framework_suffix("nope") is None
