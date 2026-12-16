// Copyright 2026-2027 Elasticsearch B.V.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing,
// software distributed under the License is distributed on an
// "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
// KIND, either express or implied.  See the License for the
// specific language governing permissions and limitations
// under the License.

/**
 * Thin re-export for unit tests. Runtime Automerge gates must import these
 * helpers from ``classifyAutomergeDependencyCollection.ts`` so released ``@v0``
 * sparse checkouts (which do not list this file) keep working with tip scripts.
 */
const {
  extractActionRefsFromPatch,
  evaluateContentDeny,
  applyFleetOverlays,
  normalizeActionRefForMatch,
} = require('./classifyAutomergeDependencyCollection.ts');

module.exports = {
  extractActionRefsFromPatch,
  evaluateContentDeny,
  applyFleetOverlays,
  normalizeActionRefForMatch,
};
