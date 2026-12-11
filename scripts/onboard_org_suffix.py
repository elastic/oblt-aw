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

"""Map registration org-keys to onboard lock / TokenPolicy suffixes."""

from __future__ import annotations

# Registration org-key → onboard lock suffix (1:1 with gh-aw-onboard-repository-<suffix>).
_ORG_SUFFIX: dict[str, str] = {
    "docs": "docs",
    "obs": "obs",
    "security": "security",
}

# Sync / distribute / settings still map docs→obs until -docs entrypoints exist.
_FRAMEWORK_SUFFIX: dict[str, str] = {
    "docs": "obs",
    "obs": "obs",
    "security": "security",
}


def onboard_org_suffix(org_key: str) -> str | None:
    """Return ``docs``, ``obs``, or ``security`` for *org_key*, or None if unknown."""
    return _ORG_SUFFIX.get(org_key.strip())


def onboard_framework_suffix(org_key: str) -> str | None:
    """Return sync/distribute/settings policy suffix for *org_key*, or None."""
    return _FRAMEWORK_SUFFIX.get(org_key.strip())


def onboard_dispatch_type(org_key: str) -> str | None:
    """Return ``oblt-aw-onboard-<suffix>`` for *org_key*, or None if unknown."""
    suffix = onboard_org_suffix(org_key)
    if not suffix:
        return None
    return f"oblt-aw-onboard-{suffix}"
