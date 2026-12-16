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
 * Fleet content-deny evaluation for Automerge dependency collections.
 * Scans PR file patches for ``uses:`` action refs and matches them against
 * glob patterns from ``content-deny-rules`` in the collections catalogue.
 */
const { pathMatchesAnyGlob } = require('./lib/matchPathGlob.ts');

/** @typedef {object} ContentDenyRule
 * @property {string} id
 * @property {string[]} collections
 * @property {{ 'action-ref'?: string[] }} match
 * @property {string} reason
 * @property {string} [until] Documentary expiry hint; not enforced by the gate.
 */

/** @typedef {object} PullRequestFileForContent
 * @property {string} filename
 * @property {string} [previous_filename]
 * @property {string} [patch]
 * @property {string} [status]
 */

/** @typedef {object} ContentDenyHit
 * @property {string} ruleId
 * @property {string} reason
 * @property {string} actionRef
 */

/** @typedef {object} ContentDenyUnavailable
 * @property {'unavailable'} status
 * @property {string} filename
 * @property {string} detail
 */

/** @typedef {object} ContentDenyClear
 * @property {'clear'} status
 */

/** @typedef {object} ContentDenyMatched
 * @property {'denied'} status
 * @property {ContentDenyHit} hit
 */

/** @typedef {ContentDenyClear|ContentDenyMatched|ContentDenyUnavailable} ContentDenyResult
 */

/**
 * Extract remote GitHub Action refs (owner/name[...]) from a unified diff patch.
 * Local paths (``./`` / ``../``) and ``docker://`` refs are ignored.
 * @param {string} patch
 * @returns {string[]}
 */
function extractActionRefsFromPatch(patch) {
  if (typeof patch !== 'string' || !patch) {
    return [];
  }
  /** @type {string[]} */
  const refs = [];
  for (const line of patch.split('\n')) {
    // Match added/context lines that declare uses:; ignore pure deletions.
    if (line.startsWith('-') && !line.startsWith('---')) {
      continue;
    }
    const body = line.startsWith('+') ? line.slice(1) : line;
    const match = body.match(
      /^\s*(?:-\s+)?uses:\s*['"]?([^'"\s#]+)/i
    );
    if (!match) {
      continue;
    }
    const raw = match[1].trim();
    if (
      !raw ||
      raw.startsWith('./') ||
      raw.startsWith('../') ||
      raw.startsWith('docker://')
    ) {
      continue;
    }
    // Strip @ref / pin suffix: owner/name[/path]@v1 → owner/name[/path]
    const withoutRef = raw.split('@')[0];
    if (!withoutRef.includes('/')) {
      continue;
    }
    refs.push(withoutRef);
  }
  return [...new Set(refs)];
}

/**
 * Rules that apply to the given collection id.
 * @param {ContentDenyRule[]} rules
 * @param {string} collectionId
 * @returns {ContentDenyRule[]}
 */
function rulesForCollection(rules, collectionId) {
  if (!Array.isArray(rules) || !collectionId) {
    return [];
  }
  return rules.filter(
    (rule) =>
      Array.isArray(rule.collections) &&
      rule.collections.includes(collectionId)
  );
}

/**
 * Evaluate content deny rules against PR file patches.
 * Fail closed when a rule applies and a changed file has no usable patch.
 * @param {PullRequestFileForContent[]} files
 * @param {ContentDenyRule[]} rules
 * @param {string} collectionId
 * @returns {ContentDenyResult}
 */
function evaluateContentDeny(files, rules, collectionId) {
  const applicable = rulesForCollection(rules, collectionId);
  if (applicable.length === 0) {
    return { status: 'clear' };
  }

  for (const file of files) {
    const filename =
      typeof file.filename === 'string' ? file.filename : '';
    if (!filename) {
      continue;
    }
    const status = typeof file.status === 'string' ? file.status : '';
    // Removed files have no post-image content to scan; skip them.
    if (status === 'removed') {
      continue;
    }
    if (typeof file.patch !== 'string' || !file.patch) {
      return {
        status: 'unavailable',
        filename,
        detail:
          'patch missing for content-deny evaluation (binary, truncated, or omitted by GitHub)',
      };
    }
  }

  for (const file of files) {
    const status = typeof file.status === 'string' ? file.status : '';
    if (status === 'removed') {
      continue;
    }
    const patch = typeof file.patch === 'string' ? file.patch : '';
    const actionRefs = extractActionRefsFromPatch(patch);
    for (const rule of applicable) {
      const patterns = rule.match?.['action-ref'] || [];
      if (!Array.isArray(patterns) || patterns.length === 0) {
        continue;
      }
      for (const actionRef of actionRefs) {
        if (pathMatchesAnyGlob(actionRef, patterns)) {
          return {
            status: 'denied',
            hit: {
              ruleId: rule.id,
              reason: rule.reason,
              actionRef,
            },
          };
        }
      }
    }
  }

  return { status: 'clear' };
}

module.exports = {
  extractActionRefsFromPatch,
  rulesForCollection,
  evaluateContentDeny,
};
