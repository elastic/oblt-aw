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
 * Consumer automerge policy from ``x-oblt-aw.<org>.workflows.automerge.policy``.
 *
 * Defaults: merge-ready only, forks disabled, authors allow-list (control-plane
 * bots only unless the repo adds names), no path restriction for ``all-files``
 * (empty allow/deny means unrestricted), no weekday restriction (empty
 * ``allowedDaysOfWeek`` means all UTC days), no required external approvals,
 * wait-for-enabled-automerge off, and label-actor provenance always on with
 * Vault-only trust until the consumer lists extras under ``label-actors.allow``.
 *
 * Path globs support only ``*`` and ``**`` (same as collection file-glob).
 */

const MERGE_READY_LABEL = 'oblt-aw/ai/merge-ready';

/** Top-level policy keys (kebab + camel) accepted by normalize. */
const KNOWN_POLICY_KEYS = new Set([
  'allowed-days-of-week',
  'allowedDaysOfWeek',
  'authors',
  'forks',
  'label-actors',
  'labelActors',
  'merge-method',
  'mergeMethod',
  'paths',
  'required-approvals',
  'requiredApprovals',
  'trigger-labels',
  'triggerLabels',
  'wait-for-enabled-automerge',
  'waitForEnabledAutomerge',
]);

const KNOWN_PATH_KEYS = new Set(['allow', 'deny']);
const KNOWN_REQUIRED_APPROVALS_KEYS = new Set(['codeowners', 'logins']);
const KNOWN_CODEOWNERS_KEYS = new Set(['paths', 'require']);

const KNOWN_MERGE_METHOD_KEYS = new Set(['default', 'rules']);

const KNOWN_MERGE_METHOD_WHEN_KEYS = new Set([
  'authors',
  'base-branch',
  'baseBranch',
  'head-branch',
  'headBranch',
  'title',
  'trigger-labels',
  'triggerLabels',
]);

/** @typedef {'merge' | 'rebase' | 'squash'} AutomergeMergeMethod */

const ALLOWED_MERGE_METHODS = new Set(['merge', 'rebase', 'squash']);

/** Unsupported in path globs (matcher only implements ``*`` / ``**``). */
const UNSUPPORTED_GLOB_CHARS = /[?[\]]/;

/**
 * Always present in ``label-actors.allow`` (default and when the consumer sets
 * the key). Matches the Vault app that applies merge-ready when using
 * shared-token-policy.
 */
const DEFAULT_TRUSTED_LABEL_ACTOR = 'elastic-vault-github-plugin-prod[bot]';

/** UTC weekday names indexed by ``Date#getUTCDay()`` (0 = Sunday). */
const UTC_WEEKDAY_NAMES = [
  'sunday',
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
];
const ALLOWED_WEEKDAY_SET = new Set(UTC_WEEKDAY_NAMES);

/** @typedef {'disabled' | 'author-association'} ForksMode */
/** @typedef {'allow-list' | 'author-association'} AuthorsMode */

/** @typedef {object} AutomergePathPolicy
 * @property {string[]} allow Empty means every path is allowed (deny still applies).
 * @property {string[]} deny Empty means nothing is denied. Deny wins over allow.
 */

/** @typedef {object} AutomergeMergeMethodWhen
 * @property {string} [baseBranch]
 * @property {string} [headBranch]
 * @property {string} [title]
 * @property {string[]} [triggerLabels]
 * @property {string[]} [authors]
 */

/** @typedef {object} AutomergeMergeMethodRule
 * @property {AutomergeMergeMethodWhen} when
 * @property {AutomergeMergeMethod} method
 */

/** @typedef {object} AutomergeMergeMethodPolicy
 * @property {AutomergeMergeMethod} default
 * @property {AutomergeMergeMethodRule[]} rules
 */

/** @typedef {object} AutomergeCodeownersPolicy
 * @property {boolean} require When true, skip Vault bypass for matching PRs.
 * @property {string[]} paths Empty with require true means every file on the PR.
 */

/** @typedef {object} AutomergeRequiredApprovals
 * @property {string[]} logins Empty means no extra login gates.
 * @property {AutomergeCodeownersPolicy} codeowners
 */

/** @typedef {object} AutomergePolicy
 * @property {string[]} triggerLabels
 * @property {{ mode: ForksMode, authorAssociations: string[] }} forks
 * @property {{ mode: AuthorsMode, allowList: string[], authorAssociations: string[] }} authors
 * @property {string[]} allowedDaysOfWeek Empty means unrestricted (all UTC weekdays).
 * @property {AutomergePathPolicy} paths Applies only to the ``all-files`` collection.
 * @property {AutomergeRequiredApprovals} requiredApprovals
 * @property {{ allow: string[] }} labelActors
 * @property {AutomergeMergeMethodPolicy} mergeMethod
 * @property {boolean} waitForEnabledAutomerge When true, merge waits until GitHub auto-merge is enabled on the PR.
 */

/**
 * @returns {AutomergePolicy}
 */
function defaultAutomergePolicy() {
  return {
    triggerLabels: [MERGE_READY_LABEL],
    forks: {
      mode: 'disabled',
      authorAssociations: [],
    },
    authors: {
      mode: 'allow-list',
      allowList: [],
      authorAssociations: [],
    },
    paths: {
      allow: [],
      deny: [],
    },
    requiredApprovals: {
      logins: [],
      codeowners: {
        require: false,
        paths: [],
      },
    },
    labelActors: {
      allow: [DEFAULT_TRUSTED_LABEL_ACTOR],
    },
    allowedDaysOfWeek: [],
    mergeMethod: {
      default: 'squash',
      rules: [],
    },
    waitForEnabledAutomerge: false,
  };
}

/**
 * Normalize a top-level boolean policy key. Omitted ⇒ defaultFalse.
 * Present but non-boolean fails closed.
 * @param {unknown} value
 * @param {string} fieldName
 * @param {boolean} present
 * @param {boolean} defaultFalse
 * @returns {boolean}
 */
function asPolicyBoolean(value, fieldName, present, defaultFalse) {
  if (!present) {
    return defaultFalse;
  }
  if (typeof value !== 'boolean') {
    throw new Error(`${fieldName} must be a boolean`);
  }
  return value;
}

/**
 * @param {unknown} value
 * @returns {string[]}
 */
function asStringList(value) {
  if (!Array.isArray(value)) {
    return [];
  }
  return [
    ...new Set(
      value
        .filter((item) => typeof item === 'string')
        .map((item) => item.trim())
        .filter(Boolean)
    ),
  ];
}

/**
 * @param {string} pattern
 * @param {string} fieldName
 */
function assertSupportedPathGlob(pattern, fieldName) {
  if (UNSUPPORTED_GLOB_CHARS.test(pattern)) {
    throw new Error(
      `${fieldName} pattern '${pattern}' uses unsupported glob syntax ` +
        '(only * and ** are supported)'
    );
  }
}

/**
 * Normalize path glob lists. Omitted / empty ⇒ unrestricted for that list.
 * Present but non-array, blank entries, unsupported syntax, or non-strings
 * fail closed. ``fieldName`` is the full dotted key for error messages.
 * @param {unknown} value
 * @param {string} fieldName
 * @param {boolean} present
 * @returns {string[]}
 */
function asPathGlobList(value, fieldName, present) {
  if (!present) {
    return [];
  }
  if (!Array.isArray(value)) {
    throw new Error(
      `${fieldName} must be an array of glob strings, or omitted / []`
    );
  }
  /** @type {string[]} */
  const out = [];
  const seen = new Set();
  for (const item of value) {
    if (typeof item !== 'string') {
      throw new Error(
        `${fieldName} entries must be strings; got ${typeof item}`
      );
    }
    if (item !== item.trim()) {
      throw new Error(
        `${fieldName} entries must not have leading or trailing whitespace`
      );
    }
    if (!item) {
      throw new Error(
        `${fieldName} entries must be non-empty glob strings`
      );
    }
    assertSupportedPathGlob(item, fieldName);
    if (seen.has(item)) {
      continue;
    }
    seen.add(item);
    out.push(item);
  }
  return out;
}

/**
 * Normalize weekday allow-list. Omitted / empty ⇒ unrestricted.
 * Any non-array value, or any entry that is not a known weekday name, fails closed.
 * @param {unknown} value
 * @param {boolean} present
 * @returns {string[]}
 */
function asAllowedDaysOfWeek(value, present) {
  if (!present) {
    return [];
  }
  if (!Array.isArray(value)) {
    throw new Error(
      'allowed-days-of-week must be an array of weekday names (monday … sunday), or omitted / [] for all days'
    );
  }
  if (value.length === 0) {
    return [];
  }
  const seen = new Set();
  /** @type {string[]} */
  const out = [];
  for (const item of value) {
    if (typeof item !== 'string') {
      throw new Error(
        `allowed-days-of-week entries must be strings; got ${typeof item}`
      );
    }
    const day = item.trim().toLowerCase();
    if (!ALLOWED_WEEKDAY_SET.has(day)) {
      throw new Error(
        `allowed-days-of-week contains unknown weekday '${item.trim()}'; (expected monday … sunday)`
      );
    }
    if (seen.has(day)) {
      continue;
    }
    seen.add(day);
    out.push(day);
  }
  return out;
}

/**
 * @param {unknown} raw
 * @param {boolean} present
 * @returns {AutomergePathPolicy}
 */
function asPathPolicy(raw, present) {
  if (!present) {
    return { allow: [], deny: [] };
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error(
      'paths must be a mapping with optional allow/deny glob arrays'
    );
  }
  /** @type {Record<string, unknown>} */
  const obj = /** @type {Record<string, unknown>} */ (raw);
  const unknown = Object.keys(obj)
    .filter((key) => !KNOWN_PATH_KEYS.has(key))
    .sort((a, b) => a.localeCompare(b));
  if (unknown.length > 0) {
    throw new Error(
      `paths contains unknown key(s): ${unknown.join(', ')} (expected allow, deny)`
    );
  }
  const allowPresent = Object.prototype.hasOwnProperty.call(obj, 'allow');
  const denyPresent = Object.prototype.hasOwnProperty.call(obj, 'deny');
  return {
    allow: asPathGlobList(obj.allow, 'paths.allow', allowPresent),
    deny: asPathGlobList(obj.deny, 'paths.deny', denyPresent),
  };
}

/**
 * @param {unknown} value
 * @param {boolean} present
 * @returns {string[]}
 */
function asRequiredApprovalLogins(value, present) {
  if (!present) {
    return [];
  }
  if (!Array.isArray(value)) {
    throw new Error(
      'required-approvals.logins must be an array of login strings, or omitted / []'
    );
  }
  /** @type {string[]} */
  const out = [];
  const seen = new Set();
  for (const item of value) {
    if (typeof item !== 'string') {
      throw new Error(
        `required-approvals.logins entries must be strings; got ${typeof item}`
      );
    }
    if (item !== item.trim()) {
      throw new Error(
        'required-approvals.logins entries must not have leading or trailing whitespace'
      );
    }
    if (!item) {
      throw new Error(
        'required-approvals.logins entries must be non-empty login strings'
      );
    }
    const normalized = normalizeActorLogin(item);
    if (!normalized) {
      throw new Error(
        'required-approvals.logins entries must not be blank after app/ normalization'
      );
    }
    if (seen.has(normalized)) {
      continue;
    }
    seen.add(normalized);
    out.push(normalized);
  }
  return out;
}

/**
 * @param {unknown} raw
 * @param {boolean} present
 * @returns {AutomergeCodeownersPolicy}
 */
function asCodeownersPolicy(raw, present) {
  if (!present) {
    return { require: false, paths: [] };
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error(
      'required-approvals.codeowners must be a mapping with optional require / paths'
    );
  }
  /** @type {Record<string, unknown>} */
  const obj = /** @type {Record<string, unknown>} */ (raw);
  const unknown = Object.keys(obj)
    .filter((key) => !KNOWN_CODEOWNERS_KEYS.has(key))
    .sort((a, b) => a.localeCompare(b));
  if (unknown.length > 0) {
    throw new Error(
      `required-approvals.codeowners contains unknown key(s): ${unknown.join(', ')} ` +
        '(expected paths, require)'
    );
  }
  let require = false;
  if (Object.prototype.hasOwnProperty.call(obj, 'require')) {
    if (typeof obj.require !== 'boolean') {
      throw new Error(
        'required-approvals.codeowners.require must be a boolean'
      );
    }
    require = obj.require;
  }
  const pathsPresent = Object.prototype.hasOwnProperty.call(obj, 'paths');
  return {
    require,
    paths: asPathGlobList(
      obj.paths,
      'required-approvals.codeowners.paths',
      pathsPresent
    ),
  };
}

/**
 * @param {unknown} raw
 * @param {boolean} present
 * @returns {AutomergeRequiredApprovals}
 */
function asRequiredApprovals(raw, present) {
  if (!present) {
    return { logins: [], codeowners: { require: false, paths: [] } };
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error(
      'required-approvals must be a mapping with optional logins / codeowners'
    );
  }
  /** @type {Record<string, unknown>} */
  const obj = /** @type {Record<string, unknown>} */ (raw);
  const unknown = Object.keys(obj)
    .filter((key) => !KNOWN_REQUIRED_APPROVALS_KEYS.has(key))
    .sort((a, b) => a.localeCompare(b));
  if (unknown.length > 0) {
    throw new Error(
      `required-approvals contains unknown key(s): ${unknown.join(', ')} ` +
        '(expected codeowners, logins)'
    );
  }
  const loginsPresent = Object.prototype.hasOwnProperty.call(obj, 'logins');
  const codeownersPresent = Object.prototype.hasOwnProperty.call(
    obj,
    'codeowners'
  );
  return {
    logins: asRequiredApprovalLogins(obj.logins, loginsPresent),
    codeowners: asCodeownersPolicy(obj.codeowners, codeownersPresent),
  };
}

/**
 * @param {Record<string, unknown>} obj
 * @returns {string[]}
 */
function unknownPolicyKeys(obj) {
  return Object.keys(obj)
    .filter((key) => !KNOWN_POLICY_KEYS.has(key))
    .sort((a, b) => a.localeCompare(b));
}

/**
 * @param {unknown} value
 * @param {string} fieldName
 * @returns {AutomergeMergeMethod}
 */
function asMergeMethodValue(value, fieldName) {
  if (typeof value !== 'string') {
    throw new TypeError(
      `${fieldName} must be one of merge, rebase, squash; got ${typeof value}`
    );
  }
  const method = value.trim();
  if (!ALLOWED_MERGE_METHODS.has(method)) {
    throw new Error(
      `${fieldName} must be one of merge, rebase, squash; got ${value.trim()}`
    );
  }
  return /** @type {AutomergeMergeMethod} */ (method);
}

/**
 * @param {unknown} pattern
 * @param {string} fieldName
 * @returns {string}
 */
/**
 * Python ``re`` accepts some constructs that JavaScript ``RegExp`` treats
 * differently (e.g. ``\\A`` / ``\\Z``). Runtime matching is JavaScript — reject
 * known incompatible forms so Python normalize and JS evaluate agree.
 * @param {string} pattern
 * @param {string} fieldName
 */
function assertJsCompatibleRegex(pattern, fieldName) {
  const incompatible =
    /(?<!\\)(?:\\\\)*\\[AZz]|\(\?P<|\(\?#|\(\?\(/.test(pattern);
  if (incompatible) {
    throw new Error(
      `${fieldName} must use a JavaScript RegExp-compatible subset ` +
        `(rejecting \\A/\\Z/\\z, (?P<…>), (?#…), and (?(…)); got ${JSON.stringify(pattern)})`
    );
  }
}

function asCompilableRegex(pattern, fieldName) {
  if (typeof pattern !== 'string') {
    throw new TypeError(`${fieldName} must be a string`);
  }
  if (pattern !== pattern.trim() || !pattern) {
    throw new Error(
      `${fieldName} must be a non-empty regex without leading/trailing whitespace`
    );
  }
  try {
    // Validate only; matching happens later with the same pattern string.
    void new RegExp(pattern);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    throw new Error(`${fieldName} is not a valid regex: ${message}`);
  }
  assertJsCompatibleRegex(pattern, fieldName);
  return pattern;
}

/**
 * @param {unknown} raw
 * @param {string} fieldName
 * @returns {string[]}
 */
function asNonEmptyStringList(raw, fieldName) {
  if (!Array.isArray(raw) || raw.length === 0) {
    throw new Error(`${fieldName} must be a non-empty array of strings`);
  }
  const seen = new Set();
  /** @type {string[]} */
  const out = [];
  for (const item of raw) {
    if (typeof item !== 'string') {
      throw new TypeError(
        `${fieldName} entries must be strings; got ${typeof item}`
      );
    }
    if (item !== item.trim() || !item) {
      throw new Error(
        `${fieldName} entries must be non-empty without leading/trailing whitespace`
      );
    }
    if (seen.has(item)) {
      continue;
    }
    seen.add(item);
    out.push(item);
  }
  return out;
}

/**
 * @param {unknown} raw
 * @param {number} ruleIndex
 * @returns {AutomergeMergeMethodWhen}
 */
function asMergeMethodWhen(raw, ruleIndex) {
  const field = `merge-method.rules[${ruleIndex}].when`;
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new TypeError(`${field} must be a mapping with at least one matcher`);
  }
  /** @type {Record<string, unknown>} */
  const obj = /** @type {Record<string, unknown>} */ (raw);
  const unknown = Object.keys(obj)
    .filter((key) => !KNOWN_MERGE_METHOD_WHEN_KEYS.has(key))
    .sort((a, b) => a.localeCompare(b));
  if (unknown.length > 0) {
    throw new Error(
      `${field} contains unknown key(s): ${unknown.join(', ')} ` +
        '(expected authors, base-branch, head-branch, title, trigger-labels)'
    );
  }
  if (Object.keys(obj).length === 0) {
    throw new Error(`${field} must include at least one matcher`);
  }

  /** @type {AutomergeMergeMethodWhen} */
  const when = {};
  if (
    Object.prototype.hasOwnProperty.call(obj, 'base-branch') ||
    Object.prototype.hasOwnProperty.call(obj, 'baseBranch')
  ) {
    when.baseBranch = asCompilableRegex(
      obj['base-branch'] ?? obj.baseBranch,
      `${field}.base-branch`
    );
  }
  if (
    Object.prototype.hasOwnProperty.call(obj, 'head-branch') ||
    Object.prototype.hasOwnProperty.call(obj, 'headBranch')
  ) {
    when.headBranch = asCompilableRegex(
      obj['head-branch'] ?? obj.headBranch,
      `${field}.head-branch`
    );
  }
  if (Object.prototype.hasOwnProperty.call(obj, 'title')) {
    when.title = asCompilableRegex(obj.title, `${field}.title`);
  }
  if (Object.prototype.hasOwnProperty.call(obj, 'authors')) {
    when.authors = asNonEmptyStringList(obj.authors, `${field}.authors`);
  }
  if (
    Object.prototype.hasOwnProperty.call(obj, 'trigger-labels') ||
    Object.prototype.hasOwnProperty.call(obj, 'triggerLabels')
  ) {
    when.triggerLabels = asNonEmptyStringList(
      obj['trigger-labels'] ?? obj.triggerLabels,
      `${field}.trigger-labels`
    );
  }
  return when;
}

/**
 * @param {unknown} raw
 * @returns {AutomergeMergeMethodRule[]}
 */
function asMergeMethodRules(raw) {
  if (!Array.isArray(raw)) {
    throw new TypeError('merge-method.rules must be an array, or omitted / []');
  }
  return raw.map((item, index) => {
    const field = `merge-method.rules[${index}]`;
    if (!item || typeof item !== 'object' || Array.isArray(item)) {
      throw new TypeError(`${field} must be a mapping with when and method`);
    }
    /** @type {Record<string, unknown>} */
    const obj = /** @type {Record<string, unknown>} */ (item);
    const unknown = Object.keys(obj)
      .filter((key) => key !== 'method' && key !== 'when')
      .sort((a, b) => a.localeCompare(b));
    if (unknown.length > 0) {
      throw new Error(
        `${field} contains unknown key(s): ${unknown.join(', ')} (expected method, when)`
      );
    }
    if (
      !Object.prototype.hasOwnProperty.call(obj, 'when') ||
      !Object.prototype.hasOwnProperty.call(obj, 'method')
    ) {
      throw new Error(`${field} requires both when and method`);
    }
    return {
      when: asMergeMethodWhen(obj.when, index),
      method: asMergeMethodValue(obj.method, `${field}.method`),
    };
  });
}

/**
 * @param {unknown} raw
 * @param {boolean} present
 * @returns {AutomergeMergeMethodPolicy}
 */
function asMergeMethodPolicy(raw, present) {
  if (!present) {
    return { default: 'squash', rules: [] };
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new TypeError(
      'merge-method must be a mapping with optional default and rules'
    );
  }
  /** @type {Record<string, unknown>} */
  const obj = /** @type {Record<string, unknown>} */ (raw);
  const unknown = Object.keys(obj)
    .filter((key) => !KNOWN_MERGE_METHOD_KEYS.has(key))
    .sort((a, b) => a.localeCompare(b));
  if (unknown.length > 0) {
    throw new Error(
      `merge-method contains unknown key(s): ${unknown.join(', ')} (expected default, rules)`
    );
  }
  /** @type {AutomergeMergeMethod} */
  let defaultMethod = 'squash';
  if (Object.prototype.hasOwnProperty.call(obj, 'default')) {
    defaultMethod = asMergeMethodValue(obj.default, 'merge-method.default');
  }
  const rules = Object.prototype.hasOwnProperty.call(obj, 'rules')
    ? asMergeMethodRules(obj.rules)
    : [];
  return { default: defaultMethod, rules };
}

/**
 * Map GraphQL ``app/<slug>`` actor logins to the REST ``<slug>[bot]`` form.
 * @param {unknown} login
 * @returns {string}
 */
function normalizeActorLogin(login) {
  const raw = String(login || '').trim();
  if (!raw) {
    return '';
  }
  const appMatch = /^app\/([^/]+)$/i.exec(raw);
  if (appMatch) {
    return `${appMatch[1]}[bot]`;
  }
  return raw;
}

/**
 * Normalize a raw policy mapping (kebab-case from apm.yml or camelCase JSON).
 * Always includes ``oblt-aw/ai/merge-ready`` in trigger labels.
 * Always includes ``elastic-vault-github-plugin-prod[bot]`` in
 * ``label-actors.allow`` (Vault-only when the consumer omits the key or lists
 * an empty allow list; extras are unioned when present).
 * Invalid ``paths`` or ``merge-method`` values throw (callers must fail closed).
 * @param {unknown} raw
 * @returns {AutomergePolicy}
 */
function normalizeAutomergePolicy(raw) {
  const base = defaultAutomergePolicy();
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return base;
  }
  /** @type {Record<string, unknown>} */
  const obj = /** @type {Record<string, unknown>} */ (raw);

  const unknown = unknownPolicyKeys(obj);
  if (unknown.length > 0) {
    console.warn(
      `automerge policy: ignoring unknown key(s): ${unknown.join(', ')}`
    );
  }

  const triggerRaw = obj['trigger-labels'] ?? obj.triggerLabels;
  const extraLabels = asStringList(triggerRaw);
  const triggerLabels = [
    ...new Set([MERGE_READY_LABEL, ...extraLabels]),
  ];

  const forksRaw = obj.forks;
  /** @type {ForksMode} */
  let forksMode = 'disabled';
  let forksAssociations = [];
  if (forksRaw && typeof forksRaw === 'object' && !Array.isArray(forksRaw)) {
    /** @type {Record<string, unknown>} */
    const forks = /** @type {Record<string, unknown>} */ (forksRaw);
    const mode = forks.mode;
    if (mode === 'author-association' || mode === 'disabled') {
      forksMode = mode;
    }
    forksAssociations = asStringList(
      forks['author-associations'] ?? forks.authorAssociations
    );
  }

  const authorsRaw = obj.authors;
  /** @type {AuthorsMode} */
  let authorsMode = 'allow-list';
  let authorsAllowList = [];
  let authorsAssociations = [];
  if (authorsRaw && typeof authorsRaw === 'object' && !Array.isArray(authorsRaw)) {
    /** @type {Record<string, unknown>} */
    const authors = /** @type {Record<string, unknown>} */ (authorsRaw);
    const mode = authors.mode;
    if (mode === 'author-association' || mode === 'allow-list') {
      authorsMode = mode;
    }
    authorsAllowList = asStringList(authors['allow-list'] ?? authors.allowList);
    authorsAssociations = asStringList(
      authors['author-associations'] ?? authors.authorAssociations
    );
  }

  const pathsPresent = Object.prototype.hasOwnProperty.call(obj, 'paths');
  const paths = asPathPolicy(obj.paths, pathsPresent);

  const requiredApprovalsPresent =
    Object.prototype.hasOwnProperty.call(obj, 'required-approvals') ||
    Object.prototype.hasOwnProperty.call(obj, 'requiredApprovals');
  const requiredApprovals = asRequiredApprovals(
    obj['required-approvals'] ?? obj.requiredApprovals,
    requiredApprovalsPresent
  );

  let labelActorExtras = [];
  const hasLabelActors =
    Object.prototype.hasOwnProperty.call(obj, 'label-actors') ||
    Object.prototype.hasOwnProperty.call(obj, 'labelActors');
  if (hasLabelActors) {
    const labelActorsRaw = obj['label-actors'] ?? obj.labelActors;
    if (
      labelActorsRaw &&
      typeof labelActorsRaw === 'object' &&
      !Array.isArray(labelActorsRaw)
    ) {
      /** @type {Record<string, unknown>} */
      const labelActors = /** @type {Record<string, unknown>} */ (labelActorsRaw);
      labelActorExtras = asStringList(labelActors.allow);
    }
  }
  const labelActorsAllow = [
    ...new Set([DEFAULT_TRUSTED_LABEL_ACTOR, ...labelActorExtras]),
  ];

  const daysPresent =
    Object.prototype.hasOwnProperty.call(obj, 'allowed-days-of-week') ||
    Object.prototype.hasOwnProperty.call(obj, 'allowedDaysOfWeek');
  const allowedDaysOfWeek = asAllowedDaysOfWeek(
    obj['allowed-days-of-week'] ?? obj.allowedDaysOfWeek,
    daysPresent
  );

  const mergeMethodPresent =
    Object.prototype.hasOwnProperty.call(obj, 'merge-method') ||
    Object.prototype.hasOwnProperty.call(obj, 'mergeMethod');
  const mergeMethod = asMergeMethodPolicy(
    obj['merge-method'] ?? obj.mergeMethod,
    mergeMethodPresent
  );

  const waitPresent =
    Object.prototype.hasOwnProperty.call(obj, 'wait-for-enabled-automerge') ||
    Object.prototype.hasOwnProperty.call(obj, 'waitForEnabledAutomerge');
  const waitForEnabledAutomerge = asPolicyBoolean(
    obj['wait-for-enabled-automerge'] ?? obj.waitForEnabledAutomerge,
    'wait-for-enabled-automerge',
    waitPresent,
    false
  );

  return {
    triggerLabels,
    forks: {
      mode: forksMode,
      authorAssociations: forksAssociations,
    },
    authors: {
      mode: authorsMode,
      allowList: authorsAllowList,
      authorAssociations: authorsAssociations,
    },
    paths,
    requiredApprovals,
    labelActors: {
      allow: labelActorsAllow,
    },
    allowedDaysOfWeek,
    mergeMethod,
    waitForEnabledAutomerge,
  };
}

/**
 * Parse policy JSON. Empty input ⇒ defaults. Invalid JSON or invalid
 * ``paths`` or ``allowed-days-of-week`` values throw (callers must fail closed).
 * @param {string} rawJson
 * @returns {AutomergePolicy}
 */
function parseAutomergePolicyJson(rawJson) {
  if (!rawJson || typeof rawJson !== 'string' || !rawJson.trim()) {
    return defaultAutomergePolicy();
  }
  return normalizeAutomergePolicy(JSON.parse(rawJson));
}

/**
 * @param {AutomergePolicy} policy
 * @param {string[]} labelNames
 * @returns {boolean}
 */
function hasTriggerLabel(policy, labelNames) {
  const labels = new Set(labelNames);
  return policy.triggerLabels.some((name) => labels.has(name));
}

/**
 * Non-empty ``labelActors.allow`` enables the provenance gate.
 * Defaults always include Vault, so the gate is on unless policy is malformed.
 * @param {AutomergePolicy} policy
 * @returns {boolean}
 */
function isLabelActorGateEnabled(policy) {
  return (policy.labelActors?.allow || []).length > 0;
}

/**
 * @param {AutomergePolicy} policy
 * @param {string} login
 * @returns {boolean}
 */
function isLabelActorAllowed(policy, login) {
  const normalized = normalizeActorLogin(login);
  if (!normalized) {
    return false;
  }
  return new Set(policy.labelActors?.allow || []).has(normalized);
}

/**
 * When the gate is off, any present trigger label is enough. When on, at least
 * one currently present effective trigger label must have a trusted latest
 * applier (map value from timeline; null means last event was unlabeled).
 * @param {AutomergePolicy} policy
 * @param {string[]} presentLabelNames
 * @param {Map<string, string|null>|Record<string, string|null|undefined>} latestAppliers
 * @returns {boolean}
 */
function hasTrustedTriggerLabel(policy, presentLabelNames, latestAppliers) {
  if (!hasTriggerLabel(policy, presentLabelNames)) {
    return false;
  }
  if (!isLabelActorGateEnabled(policy)) {
    return true;
  }
  const present = new Set(presentLabelNames);
  const getApplier =
    latestAppliers instanceof Map
      ? (name) => latestAppliers.get(name)
      : (name) => latestAppliers[name];

  return policy.triggerLabels.some((name) => {
    if (!present.has(name)) {
      return false;
    }
    const actor = getApplier(name);
    if (actor == null || actor === '') {
      return false;
    }
    return isLabelActorAllowed(policy, actor);
  });
}

/**
 * Match a reported association, or verified org membership when the gate
 * allows MEMBER (without rewriting the reported association).
 * @param {Set<string>} allowedUpper
 * @param {string} authorAssociation
 * @param {boolean} [verifiedOrgMember]
 * @returns {boolean}
 */
function associationSatisfiesGate(
  allowedUpper,
  authorAssociation,
  verifiedOrgMember
) {
  const assoc = String(authorAssociation || '').toUpperCase();
  if (allowedUpper.has(assoc)) {
    return true;
  }
  return Boolean(verifiedOrgMember) && allowedUpper.has('MEMBER');
}

/**
 * Control-plane bots are always allowed. Repo allow-list and/or author
 * association gates apply on top depending on mode.
 * @param {AutomergePolicy} policy
 * @param {{
 *   normalizedLogin: string,
 *   authorAssociation: string,
 *   isControlPlaneBot: boolean,
 *   verifiedOrgMember?: boolean,
 * }} args
 * @returns {boolean}
 */
function isAuthorAllowedByPolicy(policy, args) {
  if (args.isControlPlaneBot) {
    return true;
  }
  if (policy.authors.mode === 'author-association') {
    const allowed = new Set(
      policy.authors.authorAssociations.map((item) => item.toUpperCase())
    );
    return associationSatisfiesGate(
      allowed,
      args.authorAssociation,
      args.verifiedOrgMember
    );
  }
  const extras = new Set(policy.authors.allowList);
  return extras.has(args.normalizedLogin);
}

/**
 * @param {AutomergePolicy} policy
 * @param {{
 *   headFull: string,
 *   baseFull: string,
 *   authorAssociation: string,
 *   verifiedOrgMember?: boolean,
 * }} args
 * @returns {boolean}
 */
function isForkAllowedByPolicy(policy, args) {
  if (args.headFull && args.baseFull && args.headFull === args.baseFull) {
    return true;
  }
  if (policy.forks.mode === 'disabled') {
    return false;
  }
  const allowed = new Set(
    policy.forks.authorAssociations.map((item) => item.toUpperCase())
  );
  return associationSatisfiesGate(
    allowed,
    args.authorAssociation,
    args.verifiedOrgMember
  );
}

/** JS line terminators that can split a path segment and bypass globs. */
const PATH_LINE_TERMINATORS = /[\n\r\u2028\u2029]/;

/**
 * GitHub paths are forward-slash and unpadded. Reject ambiguous names when
 * path restrictions are active so trim/`\`/newline rewrites cannot widen matches.
 * @param {string} filePath
 * @returns {boolean}
 */
function isSafeRepoPathForPolicy(filePath) {
  if (typeof filePath !== 'string' || !filePath) {
    return false;
  }
  if (filePath !== filePath.trim()) {
    return false;
  }
  if (filePath.includes('\\')) {
    return false;
  }
  if (PATH_LINE_TERMINATORS.test(filePath)) {
    return false;
  }
  return true;
}

/**
 * Whether every path is eligible under ``all-files`` path policy.
 * Empty allow ⇒ all paths allowed; empty deny ⇒ nothing denied; deny wins.
 * Loads the glob matcher lazily so verify callers that only need labels/authors
 * do not require ``lib/matchPathGlob.ts`` in sparse checkout.
 * @param {string[]} files
 * @param {AutomergePathPolicy} [paths]
 * @returns {boolean}
 */
function filesMatchAllFilesPathPolicy(files, paths) {
  const changed = [...new Set(files.filter((f) => typeof f === 'string' && f))];
  if (changed.length === 0) {
    return false;
  }
  const allow = paths?.allow || [];
  const deny = paths?.deny || [];
  const restricted = allow.length > 0 || deny.length > 0;
  if (restricted && changed.some((file) => !isSafeRepoPathForPolicy(file))) {
    return false;
  }
  if (!restricted) {
    return true;
  }
  // Lazy require: verify sparse checkout may omit the matcher until path checks run.
  const { pathMatchesAnyGlob } = require('./lib/matchPathGlob.ts');
  return changed.every((file) => {
    if (deny.length > 0 && pathMatchesAnyGlob(file, deny)) {
      return false;
    }
    if (allow.length > 0 && !pathMatchesAnyGlob(file, allow)) {
      return false;
    }
    return true;
  });
}

/**
 * True when ``required-approvals.codeowners.require`` applies to these files.
 * ``require: false`` ⇒ false. ``require: true`` with empty paths ⇒ true for any
 * non-empty change set. Non-empty paths match with ``*`` / ``**`` globs; unsafe
 * path names with globs configured ⇒ true (fail closed into no Vault bypass).
 * @param {string[]} files
 * @param {AutomergeCodeownersPolicy} [codeowners]
 * @returns {boolean}
 */
function requiresCodeownersEnforcement(files, codeowners) {
  if (!codeowners || codeowners.require !== true) {
    return false;
  }
  const changed = [...new Set(files.filter((f) => typeof f === 'string' && f))];
  if (changed.length === 0) {
    return false;
  }
  const globs = Array.isArray(codeowners.paths) ? codeowners.paths : [];
  if (globs.length === 0) {
    return true;
  }
  if (changed.some((file) => !isSafeRepoPathForPolicy(file))) {
    return true;
  }
  const { pathMatchesAnyGlob } = require('./lib/matchPathGlob.ts');
  return changed.some((file) => pathMatchesAnyGlob(file, globs));
}

/**
 * Empty ``allowedDaysOfWeek`` means unrestricted. Otherwise the UTC weekday
 * of ``when`` must be listed (lowercase English names).
 * @param {AutomergePolicy} policy
 * @param {Date} [when]
 * @returns {boolean}
 */
function isDayAllowedByPolicy(policy, when = new Date()) {
  const allowed = policy.allowedDaysOfWeek || [];
  if (!allowed.length) {
    return true;
  }
  const day = UTC_WEEKDAY_NAMES[when.getUTCDay()];
  return allowed.includes(day);
}

/**
 * @param {Date} [when]
 * @returns {string}
 */
function utcWeekdayName(when = new Date()) {
  return UTC_WEEKDAY_NAMES[when.getUTCDay()];
}

/**
 * @param {string} pattern
 * @param {string} value
 * @returns {boolean}
 */
function regexMatches(pattern, value) {
  return new RegExp(pattern).test(value);
}

/**
 * All listed matchers must match (AND). Within authors / triggerLabels, any
 * entry matches (OR).
 * @param {AutomergeMergeMethodWhen} when
 * @param {{ baseBranch: string, headBranch: string, title: string, authorLogin: string, labelNames: string[] }} ctx
 * @returns {boolean}
 */
function mergeMethodWhenMatches(when, ctx) {
  if (when.baseBranch !== undefined && !regexMatches(when.baseBranch, ctx.baseBranch)) {
    return false;
  }
  if (when.headBranch !== undefined && !regexMatches(when.headBranch, ctx.headBranch)) {
    return false;
  }
  if (when.title !== undefined && !regexMatches(when.title, ctx.title)) {
    return false;
  }
  if (when.authors !== undefined && when.authors.length > 0) {
    const authors = new Set(when.authors);
    if (!authors.has(ctx.authorLogin)) {
      return false;
    }
  }
  if (when.triggerLabels !== undefined && when.triggerLabels.length > 0) {
    const labels = new Set(ctx.labelNames);
    if (!when.triggerLabels.some((name) => labels.has(name))) {
      return false;
    }
  }
  return true;
}

/**
 * First matching rule wins; otherwise ``policy.mergeMethod.default`` (squash).
 * @param {AutomergePolicy} policy
 * @param {{ baseBranch: string, headBranch: string, title: string, authorLogin: string, labelNames: string[] }} ctx
 * @returns {AutomergeMergeMethod}
 */
function resolveMergeMethod(policy, ctx) {
  const mergeMethod = policy.mergeMethod || { default: 'squash', rules: [] };
  for (const rule of mergeMethod.rules || []) {
    if (mergeMethodWhenMatches(rule.when, ctx)) {
      return rule.method;
    }
  }
  return mergeMethod.default || 'squash';
}

module.exports = {
  MERGE_READY_LABEL,
  KNOWN_POLICY_KEYS,
  DEFAULT_TRUSTED_LABEL_ACTOR,
  UTC_WEEKDAY_NAMES,
  ALLOWED_MERGE_METHODS,
  defaultAutomergePolicy,
  normalizeAutomergePolicy,
  parseAutomergePolicyJson,
  normalizeActorLogin,
  hasTriggerLabel,
  isLabelActorGateEnabled,
  isLabelActorAllowed,
  hasTrustedTriggerLabel,
  isAuthorAllowedByPolicy,
  isForkAllowedByPolicy,
  filesMatchAllFilesPathPolicy,
  requiresCodeownersEnforcement,
  isSafeRepoPathForPolicy,
  isDayAllowedByPolicy,
  utcWeekdayName,
  resolveMergeMethod,
  assertSupportedPathGlob,
};
