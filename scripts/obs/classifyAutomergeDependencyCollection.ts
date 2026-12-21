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

const path = require('node:path');
const fs = require('node:fs');

const { pathMatchesAnyGlob } = require('./lib/matchPathGlob.ts');
const {
  assertSupportedPathGlob,
  filesMatchAllFilesPathPolicy,
} = require('./automergePolicy.ts');

const GATE_COMMENT_MARKER = '<!-- obs-aw-automerge:dependency-collection-gate -->';
/** @deprecated Prefer ``enabledAutomergeCollectionIds`` with an explicit consuming org. */
const AUTOMERGE_PARENT_COMPOUND_ID = 'obs:automerge';
const DEFAULT_AUTOMERGE_ORG_KEY = 'obs';
/** Catch-all collection; never preferred over a more specific match. */
const GENERIC_COLLECTION_ID = 'all-files';
const AUTOMERGE_SERVICES_GUIDE_URL =
  'https://codex.elastic.dev/r/oblt-aw/user-guide/automerge-services';
const OPT_IN_OPT_OUT_GUIDE_URL =
  'https://codex.elastic.dev/r/oblt-aw/user-guide/opt-in-opt-out';

/** @typedef {object} ContentDenyRule
 * @property {string} id
 * @property {{ 'action-ref'?: string[] }} match
 * @property {string} reason
 * @property {string} [until] Documentary only; the gate does not auto-expire rules.
 */

/** @typedef {object} DependencyCollection
 * @property {string} id
 * @property {string} [description]
 * @property {string[]} file-glob
 * @property {boolean} [suspended] Fleet-wide suspend; blocks even when dashboard-enabled.
 * @property {string} [suspend-reason] Operator-facing reason for a fleet suspend.
 * @property {ContentDenyRule[]} [content-deny-rules] Per-collection content deny overlay.
 */

/** @typedef {object} CollectionsConfig
 * @property {number} version
 * @property {string} policy
 * @property {DependencyCollection[]} collections
 */

/** @typedef {object} ClassificationOutcomeAllowed
 * @property {'allowed'} status
 * @property {string} collectionId
 */

/** @typedef {object} ClassificationOutcomeDisabled
 * @property {'disabled'} status
 * @property {string} collectionId
 */

/** @typedef {object} ClassificationOutcomeUnclassified
 * @property {'unclassified'} status
 * @property {null} collectionId
 */

/** @typedef {object} ClassificationOutcomeAmbiguous
 * @property {'ambiguous'} status
 * @property {string[]} collectionIds
 */

/** @typedef {object} ClassificationOutcomePathsIneligible
 * @property {'paths-ineligible'} status
 * @property {string} collectionId
 */

/** @typedef {object} ClassificationOutcomeSuspended
 * @property {'suspended'} status
 * @property {string} collectionId
 * @property {string} [suspendReason]
 */

/** @typedef {object} ClassificationOutcomeContentDenied
 * @property {'content-denied'} status
 * @property {string} collectionId
 * @property {string} ruleId
 * @property {string} reason
 * @property {string} [actionRef]
 * @property {string} [detail]
 */

/** @typedef {ClassificationOutcomeAllowed|ClassificationOutcomeDisabled|ClassificationOutcomeUnclassified|ClassificationOutcomeAmbiguous|ClassificationOutcomePathsIneligible|ClassificationOutcomeSuspended|ClassificationOutcomeContentDenied} ClassificationOutcome
 */

const CONFIG_PATH = path.join(
  __dirname,
  '..',
  '..',
  'config',
  'obs',
  'automerge-dependency-collections.json'
);

/**
 * Fail-closed validation for the collections catalogue (including fleet overlay).
 * @param {unknown} raw
 * @returns {CollectionsConfig}
 */
function validateCollectionsConfig(raw) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error('collections config must be a JSON object');
  }
  /** @type {Record<string, unknown>} */
  const config = /** @type {Record<string, unknown>} */ (raw);
  if (typeof config.version !== 'number' || !Number.isFinite(config.version)) {
    throw new Error('collections config.version must be a number');
  }
  if (typeof config.policy !== 'string' || !config.policy.trim()) {
    throw new Error('collections config.policy must be a non-empty string');
  }
  if (!Array.isArray(config.collections) || config.collections.length === 0) {
    throw new Error('collections config.collections must be a non-empty array');
  }
  if (config['content-deny-rules'] !== undefined) {
    throw new Error(
      'top-level content-deny-rules is not supported; put content-deny-rules on each collection'
    );
  }

  /** @type {Set<string>} */
  const collectionIds = new Set();
  /** @type {Set<string>} */
  const ruleIds = new Set();
  for (const entry of config.collections) {
    if (!entry || typeof entry !== 'object' || Array.isArray(entry)) {
      throw new Error('each collection entry must be an object');
    }
    /** @type {Record<string, unknown>} */
    const collection = /** @type {Record<string, unknown>} */ (entry);
    if (typeof collection.id !== 'string' || !collection.id.trim()) {
      throw new Error('each collection must have a non-empty string id');
    }
    if (collectionIds.has(collection.id)) {
      throw new Error(`duplicate collection id '${collection.id}'`);
    }
    collectionIds.add(collection.id);
    if (!Array.isArray(collection['file-glob'])) {
      throw new Error(
        `collection '${collection.id}' file-glob must be an array`
      );
    }
    if (
      !collection['file-glob'].every(
        (g) => typeof g === 'string' && g.trim()
      )
    ) {
      throw new Error(
        `collection '${collection.id}' file-glob entries must be non-empty strings`
      );
    }
    if (
      collection.suspended !== undefined &&
      typeof collection.suspended !== 'boolean'
    ) {
      throw new Error(
        `collection '${collection.id}' suspended must be a boolean when set`
      );
    }
    if (
      collection['suspend-reason'] !== undefined &&
      (typeof collection['suspend-reason'] !== 'string' ||
        !String(collection['suspend-reason']).trim())
    ) {
      throw new Error(
        `collection '${collection.id}' suspend-reason must be a non-empty string when set`
      );
    }
    if (collection.suspended === true && !collection['suspend-reason']) {
      throw new Error(
        `collection '${collection.id}' suspended requires suspend-reason`
      );
    }
    if (collection['content-deny-rules'] !== undefined) {
      if (collection.id === GENERIC_COLLECTION_ID) {
        throw new Error(
          `collection '${GENERIC_COLLECTION_ID}' must not set content-deny-rules; put them on specific collections`
        );
      }
      if (!Array.isArray(collection['content-deny-rules'])) {
        throw new Error(
          `collection '${collection.id}' content-deny-rules must be an array when set`
        );
      }
      for (const ruleEntry of collection['content-deny-rules']) {
        if (
          !ruleEntry ||
          typeof ruleEntry !== 'object' ||
          Array.isArray(ruleEntry)
        ) {
          throw new Error(
            `collection '${collection.id}' content-deny-rules entries must be objects`
          );
        }
        /** @type {Record<string, unknown>} */
        const rule = /** @type {Record<string, unknown>} */ (ruleEntry);
        if (typeof rule.id !== 'string' || !rule.id.trim()) {
          throw new Error(
            `collection '${collection.id}' content-deny rule id must be a non-empty string`
          );
        }
        if (ruleIds.has(rule.id)) {
          throw new Error(`duplicate content-deny rule id '${rule.id}'`);
        }
        ruleIds.add(rule.id);
        if (rule.collections !== undefined) {
          throw new Error(
            `content-deny rule '${rule.id}' must not set collections; scope is the parent collection '${collection.id}'`
          );
        }
        if (
          !rule.match ||
          typeof rule.match !== 'object' ||
          Array.isArray(rule.match)
        ) {
          throw new Error(
            `content-deny rule '${rule.id}' match must be an object`
          );
        }
        /** @type {Record<string, unknown>} */
        const match = /** @type {Record<string, unknown>} */ (rule.match);
        const actionRef = match['action-ref'];
        if (!Array.isArray(actionRef) || actionRef.length === 0) {
          throw new Error(
            `content-deny rule '${rule.id}' match.action-ref must be a non-empty array`
          );
        }
        for (const pattern of actionRef) {
          if (typeof pattern !== 'string' || !pattern.trim()) {
            throw new Error(
              `content-deny rule '${rule.id}' match.action-ref entries must be non-empty strings`
            );
          }
          if (pattern !== pattern.trim()) {
            throw new Error(
              `content-deny rule '${rule.id}' match.action-ref entries must not have leading or trailing whitespace`
            );
          }
          assertSupportedPathGlob(
            pattern,
            `content-deny rule '${rule.id}' match.action-ref`
          );
        }
        if (typeof rule.reason !== 'string' || !rule.reason.trim()) {
          throw new Error(
            `content-deny rule '${rule.id}' reason must be a non-empty string`
          );
        }
        if (
          rule.until !== undefined &&
          (typeof rule.until !== 'string' || !rule.until.trim())
        ) {
          throw new Error(
            `content-deny rule '${rule.id}' until must be a non-empty string when set`
          );
        }
      }
    }
  }

  return /** @type {CollectionsConfig} */ (config);
}

function loadCollectionsConfig(configPath = CONFIG_PATH) {
  const parsed = JSON.parse(fs.readFileSync(configPath, 'utf8'));
  return validateCollectionsConfig(parsed);
}

function parseEnabledWorkflowsJson(raw) {
  if (!raw || typeof raw !== 'string' || !raw.trim()) {
    return [];
  }
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed)
      ? parsed.filter((item) => typeof item === 'string')
      : [];
  } catch {
    return [];
  }
}

/**
 * Collect enabled automerge collection ids for the consuming org's parent.
 * Omitted or blank ``orgKey`` defaults to ``obs`` so released ``@v0`` jobs that
 * load tip scripts from ``main`` keep the previous Obs-only scope.
 * Tip callers pass the consuming org (``shared-org-key``).
 * @param {string[]} enabledWorkflows
 * @param {string} [orgKey] Consuming org key.
 * @returns {string[]}
 */
function enabledAutomergeCollectionIds(enabledWorkflows, orgKey) {
  const scopedOrg =
    typeof orgKey === 'string' && orgKey.trim()
      ? orgKey.trim()
      : DEFAULT_AUTOMERGE_ORG_KEY;
  const parentId = `${scopedOrg}:automerge`;
  if (!enabledWorkflows.includes(parentId)) {
    return [];
  }
  const prefix = `${scopedOrg}:automerge:`;
  return [
    ...new Set(
      enabledWorkflows
        .filter((id) => id.startsWith(prefix))
        .map((id) => id.slice(prefix.length))
    ),
  ];
}

function collectionMatchesAllFiles(collection, files) {
  if (files.length === 0) {
    return false;
  }
  const globs = collection['file-glob'] || [];
  return files.every((file) => pathMatchesAnyGlob(file, globs));
}

/**
 * When several collections cover every changed file, drop any whose file-glob
 * set is a strict superset of another matched collection. That keeps go-only
 * PRs on go-dependencies when update-beats (NOTICE + go + beats) also matches.
 * @param {DependencyCollection[]} matched
 * @returns {DependencyCollection[]}
 */
function preferNonSupersetCollections(matched) {
  return matched.filter((candidate) => {
    const candidateGlobs = new Set(candidate['file-glob'] || []);
    return !matched.some((other) => {
      if (other.id === candidate.id) {
        return false;
      }
      const otherGlobs = other['file-glob'] || [];
      if (otherGlobs.length === 0 || otherGlobs.length >= candidateGlobs.size) {
        return false;
      }
      const otherIsSubset = otherGlobs.every((g) => candidateGlobs.has(g));
      const sameSize = otherGlobs.length === candidateGlobs.size;
      return otherIsSubset && !sameSize;
    });
  });
}

/**
 * When both the generic catch-all and at least one specific collection match,
 * keep only the specific matches so existing collections are not skipped as
 * ambiguous after ``all-files`` is enabled.
 * @param {DependencyCollection[]} matched
 * @returns {DependencyCollection[]}
 */
function preferSpecificOverGeneric(matched) {
  const specific = matched.filter((c) => c.id !== GENERIC_COLLECTION_ID);
  return specific.length > 0 ? specific : matched;
}

/**
 * Preserve existing infrastructure coverage when new mobile globs also match.
 * All entries here already cover every changed file; enabled toggles must not
 * change which collection owns the PR.
 * @param {DependencyCollection[]} matched
 * @returns {DependencyCollection[]}
 */
function preferInfrastructureOverMobileCollections(matched) {
  const hasInfrastructure = matched.some((c) =>
    ['vm-images', 'github-actions'].includes(c.id)
  );
  return hasInfrastructure
    ? matched.filter((c) => !['gradle', 'swiftpm', 'cocoapods'].includes(c.id))
    : matched;
}

/**
 * @param {string[]} files Current PR filenames (collection matching).
 * @param {DependencyCollection[]} collections
 * @param {string[]} enabledCollectionIds
 * @param {{ allow?: string[], deny?: string[] }} [allFilesPathPolicy]
 *   Optional ``all-files`` path allow/deny from consumer automerge policy.
 * @param {string[]} [pathPolicyFiles]
 *   Paths checked against ``allFilesPathPolicy`` (defaults to ``files``).
 *   Callers should include rename ``previous_filename`` values here only.
 * @returns {ClassificationOutcome}
 */
function classifyChangedFiles(
  files,
  collections,
  enabledCollectionIds,
  allFilesPathPolicy,
  pathPolicyFiles
) {
  const changed = [
    ...new Set(files.filter((f) => typeof f === 'string' && f)),
  ];
  const enabledSet = new Set(enabledCollectionIds);
  if (changed.length === 0) {
    return { status: 'unclassified', collectionId: null };
  }

  const matched = preferInfrastructureOverMobileCollections(
    preferSpecificOverGeneric(
      preferNonSupersetCollections(
        collections.filter((c) => collectionMatchesAllFiles(c, changed))
      )
    )
  );

  if (matched.length === 0) {
    return { status: 'unclassified', collectionId: null };
  }
  if (matched.length > 1) {
    return {
      status: 'ambiguous',
      collectionIds: matched.map((c) => c.id),
    };
  }

  const collection = matched[0];
  if (enabledSet.has(collection.id)) {
    const pathCheckFiles =
      pathPolicyFiles === undefined
        ? changed
        : [
            ...new Set(
              pathPolicyFiles.filter((f) => typeof f === 'string' && f)
            ),
          ];
    if (
      collection.id === GENERIC_COLLECTION_ID &&
      !filesMatchAllFilesPathPolicy(pathCheckFiles, allFilesPathPolicy)
    ) {
      return {
        status: 'paths-ineligible',
        collectionId: collection.id,
      };
    }
    if (collection.suspended === true) {
      const suspendReason =
        typeof collection['suspend-reason'] === 'string'
          ? collection['suspend-reason'].trim()
          : '';
      return {
        status: 'suspended',
        collectionId: collection.id,
        ...(suspendReason ? { suspendReason } : {}),
      };
    }
    return { status: 'allowed', collectionId: collection.id };
  }
  return { status: 'disabled', collectionId: collection.id };
}

function buildGateCommentBody(outcome, changedFiles, enabledCollectionIds) {
  const enabledList =
    enabledCollectionIds.length > 0
      ? enabledCollectionIds.map((id) => `\`${id}\``).join(', ')
      : '_(none enabled on the Control Plane Dashboard)_';
  const fileSample = changedFiles.slice(0, 20);
  const fileLines = fileSample.map((f) => `- \`${f}\``).join('\n');
  const fileSuffix =
    changedFiles.length > fileSample.length
      ? `\n- _…and ${changedFiles.length - fileSample.length} more_`
      : '';

  let reason = '';
  let nextStep =
    `To allow automerge for this kind of update, enable the matching collection under Automerge on the Control Plane Dashboard (the \`oblt-aw/dashboard\` issue). See [Automerge dependency collections](${AUTOMERGE_SERVICES_GUIDE_URL}) for what each collection covers.`;
  let showDashboardOptInOut = true;
  if (outcome.status === 'disabled') {
    reason = `Automerge skipped this pull request because the **\`${outcome.collectionId}\`** collection is not enabled for this repository.`;
  } else if (outcome.status === 'unclassified') {
    reason =
      'Automerge skipped this pull request because the changed files do not match any configured dependency collection.';
    nextStep =
      'If this update should be automerged, ask a maintainer to add or adjust a collection, or merge the pull request manually.';
  } else if (outcome.status === 'ambiguous') {
    reason = `Automerge skipped this pull request because the changed files matched more than one collection: ${outcome.collectionIds.map((id) => `\`${id}\``).join(', ')}.`;
    nextStep =
      'Narrow the change to a single dependency type, or ask a maintainer to merge the pull request manually.';
  } else if (outcome.status === 'paths-ineligible') {
    reason =
      'Automerge skipped this pull request because one or more changed files are outside the consumer `all-files` path policy (`workflows.automerge.policy.paths`). Every changed file must match `paths.allow` (when set) and none may match `paths.deny`.';
    nextStep =
      'Adjust the pull request to only touch allowed paths, update `paths` in consumer `apm.yml`, or merge the pull request manually.';
  } else if (outcome.status === 'suspended') {
    const suspendReason =
      typeof outcome.suspendReason === 'string' && outcome.suspendReason
        ? outcome.suspendReason
        : 'fleet suspend (no reason recorded)';
    reason =
      `Automerge skipped this pull request because the **\`${outcome.collectionId}\`** collection is fleet-suspended in \`config/obs/automerge-dependency-collections.json\`` +
      ` (${suspendReason}). Dashboard checkboxes do not override a fleet suspend.`;
    nextStep =
      'Ask a framework maintainer to clear `suspended` / `suspend-reason` on that collection when the hold ends, or merge the pull request manually.';
    showDashboardOptInOut = false;
  } else if (outcome.status === 'content-denied') {
    const actionPart =
      typeof outcome.actionRef === 'string' && outcome.actionRef
        ? ` (matched action ref \`${outcome.actionRef}\`)`
        : '';
    const detailPart =
      typeof outcome.detail === 'string' && outcome.detail
        ? ` ${outcome.detail}`
        : '';
    reason =
      `Automerge skipped this pull request because fleet content-deny rule **\`${outcome.ruleId}\`** matched collection **\`${outcome.collectionId}\`**${actionPart}.` +
      ` Reason: ${outcome.reason}.${detailPart}`;
    nextStep =
      'Ask a framework maintainer to remove or adjust the matching `content-deny-rules` entry in `config/obs/automerge-dependency-collections.json` when the hold ends, or merge the pull request manually.';
    showDashboardOptInOut = false;
  }

  /** @type {string[]} */
  const lines = [
    GATE_COMMENT_MARKER,
    '',
    '### Automerge skipped',
    '',
    reason,
    '',
    nextStep,
    '',
  ];
  if (showDashboardOptInOut) {
    lines.push(
      `See [Opt in or opt out](${OPT_IN_OPT_OUT_GUIDE_URL}) for how to enable or disable Automerge collections on the Control Plane Dashboard.`,
      ''
    );
  }
  lines.push(
    `Collections currently enabled for automerge: ${enabledList}`,
    '',
    'Changed files considered:',
    fileLines || '- _(none)_',
    fileSuffix
  );
  return lines.join('\n');
}

/**
 * Lowercase owner/repository for matching; keep nested action path segments.
 * @param {string} ref
 * @returns {string}
 */
function normalizeActionRefForMatch(ref) {
  const parts = String(ref).split('/');
  if (parts.length < 2) {
    return String(ref).toLowerCase();
  }
  return [parts[0].toLowerCase(), parts[1].toLowerCase(), ...parts.slice(2)].join(
    '/'
  );
}

/**
 * @param {string} actionRef
 * @param {string[]} patterns
 * @returns {boolean}
 */
function actionRefMatchesAnyGlob(actionRef, patterns) {
  const normalizedRef = normalizeActionRefForMatch(actionRef);
  const normalizedPatterns = patterns.map((p) => normalizeActionRefForMatch(p));
  return pathMatchesAnyGlob(normalizedRef, normalizedPatterns);
}

/**
 * Decode common YAML double-quoted escapes that appear in ``uses`` scalars.
 * @param {string} value
 * @returns {string}
 */
function decodeYamlQuotedScalarEscapes(value) {
  return String(value).replace(
    /\\u([0-9a-fA-F]{4})|\\U([0-9a-fA-F]{8})|\\x([0-9a-fA-F]{2})|\\(.)/g,
    (match, u4, u8, x2, ch) => {
      if (u4) {
        return String.fromCharCode(Number.parseInt(u4, 16));
      }
      if (u8) {
        return String.fromCodePoint(Number.parseInt(u8, 16));
      }
      if (x2) {
        return String.fromCharCode(Number.parseInt(x2, 16));
      }
      if (ch === 'n') {
        return '\n';
      }
      if (ch === 't') {
        return '\t';
      }
      if (ch === '"' || ch === "'" || ch === '\\' || ch === '/') {
        return ch;
      }
      return match;
    }
  );
}

/**
 * @param {string[]} refs
 * @param {string} detail
 * @returns {{ refs: string[], unparseable: { detail: string } }}
 */
function unparseableUses(refs, detail) {
  return {
    refs: [...new Set(refs)],
    unparseable: { detail },
  };
}

/**
 * True when a patch line looks like a bare action-ref scalar (continuation
 * under folded ``uses:`` / anchors), not a ``uses:`` or anchor declaration.
 * @param {string} body
 * @returns {boolean}
 */
function looksLikeBareActionRefLine(body) {
  if (/(?:^|[\s,{[])(?:["']uses["']|uses)\s*:/i.test(body)) {
    return false;
  }
  if (/&[\w.-]+\s+/.test(body)) {
    return false;
  }
  const trimmed = body.trim().replace(/^-\s+/, '');
  const quoted = trimmed.match(/^(['"])([^'"\n]*)\1\s*(?:#.*)?$/);
  let raw = (quoted ? quoted[2] : trimmed.replace(/\s*(?:#.*)?$/, '')).trim();
  if (quoted) {
    raw = decodeYamlQuotedScalarEscapes(raw).trim();
  }
  if (
    !raw ||
    raw.startsWith('./') ||
    raw.startsWith('../') ||
    raw.startsWith('docker://') ||
    raw.startsWith('*')
  ) {
    return false;
  }
  return raw.split('@')[0].includes('/');
}

/**
 * Extract remote GitHub Action refs from a unified diff patch.
 * Deny candidates come from added lines (``+``, excluding ``+++``) only.
 * Context folded/unsupported ``uses`` or anchors fail closed only when a
 * ``+`` continuation line (bare action ref) is present, so version-only
 * folded bumps are blocked without rejecting unrelated nearby bumps.
 * Escapes anywhere in quoted mapping keys are rejected. Added whole-step
 * or job-mapping aliases (``- *name``, ``key: *name``) fail closed. Local
 * paths and ``docker://`` refs are ignored.
 * @param {string} patch
 * @returns {{ refs: string[], unparseable: null | { detail: string } }}
 */
function extractActionRefsFromPatch(patch) {
  if (typeof patch !== 'string' || !patch) {
    return { refs: [], unparseable: null };
  }
  const lines = patch.split('\n');
  let hasContinuation = false;
  for (const line of lines) {
    if (!line.startsWith('+') || line.startsWith('+++')) {
      continue;
    }
    if (looksLikeBareActionRefLine(line.slice(1))) {
      hasContinuation = true;
      break;
    }
  }
  /** @type {string[]} */
  const refs = [];
  const anchorRe =
    /&[\w.-]+\s+(?:(['"])([^'"\n]*)\1|(\S+))/g;
  for (const line of lines) {
    const isAdded = line.startsWith('+') && !line.startsWith('+++');
    const isContext = line.startsWith(' ');
    if (!isAdded && !isContext) {
      continue;
    }
    const body = line.slice(1);
    const failClosedOnContext = isContext && hasContinuation;
    // Whole-step (- *name) or job-mapping (key: *name) aliases cannot be
    // resolved from the patch alone.
    if (
      isAdded &&
      /^\s*(?:-\s*|[\w.-]+\s*:\s*)\*[\w.-]+\s*(?:#.*)?$/.test(body)
    ) {
      return unparseableUses(
        refs,
        `unsupported uses form: ${body.trim().slice(0, 120)}`
      );
    }
    const simple = body.match(
      /^\s*(?:-\s+)?uses:\s*(?:(['"])([^'"\n]*)\1|([^'"\s#{|>][^'"\s#]*))\s*(?:#.*)?$/i
    );
    if (simple) {
      const quoted = Boolean(simple[1]);
      let raw = (quoted ? simple[2] : simple[3] || '').trim();
      if (quoted) {
        raw = decodeYamlQuotedScalarEscapes(raw).trim();
      }
      if (raw.startsWith('*')) {
        // Unchanged context aliases must not block unrelated bumps.
        if (!isAdded) {
          continue;
        }
        return unparseableUses(
          refs,
          `unsupported uses form: ${body.trim().slice(0, 120)}`
        );
      }
      // Context: parseable uses stay non-deny; only added lines are candidates.
      if (!isAdded) {
        continue;
      }
      if (
        !raw ||
        raw.startsWith('./') ||
        raw.startsWith('../') ||
        raw.startsWith('docker://')
      ) {
        continue;
      }
      const withoutRef = raw.split('@')[0];
      if (!withoutRef.includes('/')) {
        continue;
      }
      refs.push(withoutRef);
      continue;
    }
    // Escaped quoted mapping keys (escape anywhere in the key).
    if (
      /["'][^"']*(?:\\u[0-9a-fA-F]{4}|\\U[0-9a-fA-F]{8}|\\x[0-9a-fA-F]{2})[^"']*["']\s*:/.test(
        body
      )
    ) {
      if (isAdded || failClosedOnContext) {
        return unparseableUses(
          refs,
          `unsupported uses form: ${body.trim().slice(0, 120)}`
        );
      }
      continue;
    }
    // Likely a uses: declaration we do not understand (flow, folded, nested,
    // "uses":). Context only when paired with a changed continuation.
    if (/(?:^|[\s,{[])(?:["']uses["']|uses)\s*:/i.test(body)) {
      if (isAdded || failClosedOnContext) {
        return unparseableUses(
          refs,
          `unsupported uses form: ${body.trim().slice(0, 120)}`
        );
      }
      continue;
    }
    if (isContext) {
      if (!failClosedOnContext) {
        continue;
      }
      // Folded/unsupported anchors in context with a value continuation.
      for (const anchor of body.matchAll(anchorRe)) {
        const quoted = Boolean(anchor[1]);
        let raw = (quoted ? anchor[2] : anchor[3] || '').trim();
        if (quoted) {
          raw = decodeYamlQuotedScalarEscapes(raw).trim();
        }
        if (
          raw.startsWith('*') ||
          raw === '>-' ||
          raw === '|-' ||
          raw === '|' ||
          raw === '>'
        ) {
          return unparseableUses(
            refs,
            `unsupported uses form: ${body.trim().slice(0, 120)}`
          );
        }
      }
      continue;
    }
    // YAML anchors that carry owner/repo[@ref] (alias may live outside the hunk).
    // Inspect every anchor on the line — a flow mapping can define several.
    // Names may start with a digit and may include '.' (e.g. &1, &terraform.action).
    for (const anchor of body.matchAll(anchorRe)) {
      const quoted = Boolean(anchor[1]);
      let raw = (quoted ? anchor[2] : anchor[3] || '').trim();
      if (quoted) {
        raw = decodeYamlQuotedScalarEscapes(raw).trim();
      }
      if (
        raw.startsWith('*') ||
        raw === '>-' ||
        raw === '|-' ||
        raw === '|' ||
        raw === '>'
      ) {
        return unparseableUses(
          refs,
          `unsupported uses form: ${body.trim().slice(0, 120)}`
        );
      }
      if (
        !raw ||
        raw.startsWith('./') ||
        raw.startsWith('../') ||
        raw.startsWith('docker://')
      ) {
        continue;
      }
      const withoutRef = raw.split('@')[0];
      if (withoutRef.includes('/')) {
        refs.push(withoutRef);
      }
    }
  }
  return { refs: [...new Set(refs)], unparseable: null };
}

/**
 * Evaluate content deny rules for one matched collection against PR patches.
 * Fail closed when a rule applies and a changed file has no usable patch, or
 * when a ``uses`` line cannot be parsed.
 * @param {{ filename: string, previous_filename?: string, patch?: string, status?: string }[]} files
 * @param {{ id: string, match?: { 'action-ref'?: string[] }, reason: string }[]} rules
 * @returns {{ status: 'clear' } | { status: 'denied', hit: { ruleId: string, reason: string, actionRef: string } } | { status: 'unavailable', filename: string, detail: string }}
 */
function evaluateContentDeny(files, rules) {
  const applicable = Array.isArray(rules) ? rules : [];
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
    const filename =
      typeof file.filename === 'string' ? file.filename : '';
    const patch = typeof file.patch === 'string' ? file.patch : '';
    const { refs: actionRefs, unparseable } = extractActionRefsFromPatch(patch);
    if (unparseable) {
      return {
        status: 'unavailable',
        filename: filename || '(unknown)',
        detail: unparseable.detail,
      };
    }
    for (const rule of applicable) {
      const patterns = rule.match?.['action-ref'] || [];
      if (!Array.isArray(patterns) || patterns.length === 0) {
        continue;
      }
      for (const actionRef of actionRefs) {
        if (actionRefMatchesAnyGlob(actionRef, patterns)) {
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

/**
 * Apply fleet suspend / content-deny using path subsets, so an ``all-files``
 * classification cannot bypass overlays when a more specific collection also
 * covers some of the changed paths.
 * @param {{ filename: string, previous_filename?: string, patch?: string, status?: string }[]} listedFiles
 * @param {DependencyCollection[]} collections
 * @returns {ClassificationOutcomeSuspended|ClassificationOutcomeContentDenied|null}
 */
function applyFleetOverlays(listedFiles, collections) {
  if (!Array.isArray(collections) || !Array.isArray(listedFiles)) {
    return null;
  }
  for (const collection of collections) {
    if (!collection || collection.id === GENERIC_COLLECTION_ID) {
      continue;
    }
    const globs = collection['file-glob'] || [];
    const matchingFiles = listedFiles.filter(
      (file) =>
        typeof file.filename === 'string' &&
        file.filename &&
        pathMatchesAnyGlob(file.filename, globs)
    );
    if (matchingFiles.length === 0) {
      continue;
    }
    if (collection.suspended === true) {
      const suspendReason =
        typeof collection['suspend-reason'] === 'string'
          ? collection['suspend-reason'].trim()
          : '';
      return {
        status: 'suspended',
        collectionId: collection.id,
        ...(suspendReason ? { suspendReason } : {}),
      };
    }
    const rules = Array.isArray(collection['content-deny-rules'])
      ? collection['content-deny-rules']
      : [];
    if (rules.length === 0) {
      continue;
    }
    const contentResult = evaluateContentDeny(matchingFiles, rules);
    if (contentResult.status === 'denied') {
      return {
        status: 'content-denied',
        collectionId: collection.id,
        ruleId: contentResult.hit.ruleId,
        reason: contentResult.hit.reason,
        actionRef: contentResult.hit.actionRef,
      };
    }
    if (contentResult.status === 'unavailable') {
      return {
        status: 'content-denied',
        collectionId: collection.id,
        ruleId: '(content-unavailable)',
        reason:
          'fleet content-deny rules apply but changed-file content could not be evaluated',
        detail: `${contentResult.filename}: ${contentResult.detail}`,
      };
    }
  }
  return null;
}

module.exports = {
  GATE_COMMENT_MARKER,
  AUTOMERGE_PARENT_COMPOUND_ID,
  GENERIC_COLLECTION_ID,
  loadCollectionsConfig,
  validateCollectionsConfig,
  parseEnabledWorkflowsJson,
  enabledAutomergeCollectionIds,
  classifyChangedFiles,
  preferSpecificOverGeneric,
  buildGateCommentBody,
  extractActionRefsFromPatch,
  evaluateContentDeny,
  applyFleetOverlays,
  normalizeActionRefForMatch,
};
