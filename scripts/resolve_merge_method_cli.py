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
Resolve Automerge REST ``merge_method`` from live PR fields + policy JSON.

Environment:
  AUTOMERGE_POLICY_JSON  Normalized consumer policy JSON (required)
  BASE_BRANCH            PR base ref
  HEAD_BRANCH            PR head ref
  PR_TITLE               PR title
  PR_AUTHOR              PR author login (REST form)
  LABEL_NAMES_JSON       JSON array of label names on the PR

Prints one of ``squash``, ``merge``, ``rebase`` to stdout (no trailing noise).
"""

from __future__ import annotations

import json
import os
import sys

from apm_agentic_assets import resolve_merge_method


def main() -> int:
    raw = os.environ.get("AUTOMERGE_POLICY_JSON", "").strip()
    if not raw:
        print("AUTOMERGE_POLICY_JSON is required", file=sys.stderr)
        return 1
    try:
        policy = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"invalid AUTOMERGE_POLICY_JSON: {exc}", file=sys.stderr)
        return 1
    if not isinstance(policy, dict):
        print("AUTOMERGE_POLICY_JSON must be a JSON object", file=sys.stderr)
        return 1

    labels_raw = os.environ.get("LABEL_NAMES_JSON", "[]").strip() or "[]"
    try:
        labels = json.loads(labels_raw)
    except json.JSONDecodeError as exc:
        print(f"invalid LABEL_NAMES_JSON: {exc}", file=sys.stderr)
        return 1
    if not isinstance(labels, list):
        print("LABEL_NAMES_JSON must be a JSON array", file=sys.stderr)
        return 1
    label_names = [str(item) for item in labels if isinstance(item, str)]

    method = resolve_merge_method(
        policy,
        base_branch=os.environ.get("BASE_BRANCH", ""),
        head_branch=os.environ.get("HEAD_BRANCH", ""),
        title=os.environ.get("PR_TITLE", ""),
        author_login=os.environ.get("PR_AUTHOR", ""),
        label_names=label_names,
    )
    print(method)
    return 0


if __name__ == "__main__":
    sys.exit(main())
