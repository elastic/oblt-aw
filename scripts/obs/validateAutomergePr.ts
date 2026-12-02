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
 * Validates the triggering pull request for automerge (author policy, trigger
 * labels, draft/fork/ref rules, and non-empty shared-token-policy when the author is
 * github-actions[bot] so approve can use Vault instead of self-APPROVE). When policy
 * allows MEMBER via author-association, private org members reported as CONTRIBUTOR
 * are upgraded via GET /orgs/{org}/members/{user} (needs Vault + members:read).
 * Required status checks are enforced by GitHub when auto-merge is enabled, not here.
 *
 * Control-plane bot logins live in `config/obs/allowed_pr_authors.json`, which Prelude
 * loads for ingress and `scripts/sync_allowed_pr_authors_bots.py` syncs onto static GH-AW
 * `on.bots` / prompt copies. Consumer `apm.yml` may extend authors, forks, trigger
 * labels, allowed label appliers, and allowed UTC weekdays via
 * `x-oblt-aw.<org>.workflows.automerge.policy`
 * (see automergePolicy.ts).
 *
 * GraphQL/`gh pr view` (gh ≥ 2.50) may return `app/<slug>` for GitHub Apps while REST
 * and webhooks return `<slug>[bot]`. Matching always normalizes `app/<slug>` →
 * `<slug>[bot]` before comparing to the JSON allow list.
 *
 * ``automergePolicy.ts`` is optional at load time so released ``@v0`` callers that
 * sparse-checkout only this file keep working with control-plane defaults until their
 * workflow YAML is updated to fetch the sibling module.
 */
const path = require('node:path');
const fs = require('node:fs');

const MERGE_READY_LABEL_FALLBACK = 'oblt-aw/ai/merge-ready';

const DEFAULT_TRUSTED_LABEL_ACTOR_FALLBACK =
  'elastic-vault-github-plugin-prod[bot]';

function fallbackDefaultAutomergePolicy() {
  return {
    triggerLabels: [MERGE_READY_LABEL_FALLBACK],
    forks: { mode: 'disabled', authorAssociations: [] },
    authors: { mode: 'allow-list', allowList: [], authorAssociations: [] },
    paths: { allow: [], deny: [] },
    labelActors: { allow: [] },
    allowedDaysOfWeek: [],
  };
}

/** @param {Date} [when] */
function fallbackUtcWeekdayName(when = new Date()) {
  return [
    'sunday',
    'monday',
    'tuesday',
    'wednesday',
    'thursday',
    'friday',
    'saturday',
  ][when.getUTCDay()];
}

/**
 * @param {{ allowedDaysOfWeek?: string[] }} policy
 * @param {Date} [when]
 */
function fallbackIsDayAllowedByPolicy(policy, when = new Date()) {
  const allowed = policy.allowedDaysOfWeek || [];
  if (!allowed.length) {
    return true;
  }
  return allowed.includes(fallbackUtcWeekdayName(when));
}

function loadAutomergePolicyModule() {
  try {
    // eslint-disable-next-line import/no-unresolved -- optional sibling for @v0 sparse checkouts
    return require('./automergePolicy.ts');
  } catch {
    return null;
  }
}

const policyModule = loadAutomergePolicyModule();
const MERGE_READY_LABEL =
  policyModule?.MERGE_READY_LABEL || MERGE_READY_LABEL_FALLBACK;
const DEFAULT_TRUSTED_LABEL_ACTOR =
  policyModule?.DEFAULT_TRUSTED_LABEL_ACTOR ||
  DEFAULT_TRUSTED_LABEL_ACTOR_FALLBACK;
const defaultAutomergePolicy =
  policyModule?.defaultAutomergePolicy || fallbackDefaultAutomergePolicy;
const normalizeAutomergePolicy =
  policyModule?.normalizeAutomergePolicy ||
  ((raw) => {
    if (!raw || typeof raw !== 'object') {
      return fallbackDefaultAutomergePolicy();
    }
    return fallbackDefaultAutomergePolicy();
  });
const parseAutomergePolicyJson =
  policyModule?.parseAutomergePolicyJson ||
  ((rawJson) => {
    if (!rawJson || typeof rawJson !== 'string' || !rawJson.trim()) {
      return fallbackDefaultAutomergePolicy();
    }
    try {
      return normalizeAutomergePolicy(JSON.parse(rawJson));
    } catch {
      return fallbackDefaultAutomergePolicy();
    }
  });
const hasTriggerLabel =
  policyModule?.hasTriggerLabel ||
  ((policy, labelNames) => {
    const labels = new Set(labelNames);
    return (policy.triggerLabels || [MERGE_READY_LABEL_FALLBACK]).some((name) =>
      labels.has(name)
    );
  });
const isLabelActorGateEnabled =
  policyModule?.isLabelActorGateEnabled ||
  ((policy) => (policy.labelActors?.allow || []).length > 0);
const hasTrustedTriggerLabel =
  policyModule?.hasTrustedTriggerLabel ||
  ((policy, presentLabelNames, latestAppliers) => {
    if (!hasTriggerLabel(policy, presentLabelNames)) {
      return false;
    }
    if (!isLabelActorGateEnabled(policy)) {
      return true;
    }
    const present = new Set(presentLabelNames);
    const allow = new Set(policy.labelActors?.allow || []);
    return (policy.triggerLabels || []).some((name) => {
      if (!present.has(name)) {
        return false;
      }
      const actor =
        latestAppliers instanceof Map
          ? latestAppliers.get(name)
          : latestAppliers[name];
      if (actor == null || actor === '') {
        return false;
      }
      const normalized = normalizePrAuthorLogin(actor);
      return allow.has(normalized);
    });
  });
const isAuthorAllowedByPolicy =
  policyModule?.isAuthorAllowedByPolicy ||
  ((policy, args) => {
    if (args.isControlPlaneBot) {
      return true;
    }
    if (policy.authors?.mode === 'author-association') {
      const allowed = new Set(
        (policy.authors.authorAssociations || []).map((item) =>
          String(item).toUpperCase()
        )
      );
      return allowed.has(String(args.authorAssociation || '').toUpperCase());
    }
    return new Set(policy.authors?.allowList || []).has(args.normalizedLogin);
  });
const isForkAllowedByPolicy =
  policyModule?.isForkAllowedByPolicy ||
  ((policy, args) => {
    if (args.headFull && args.baseFull && args.headFull === args.baseFull) {
      return true;
    }
    if ((policy.forks?.mode || 'disabled') === 'disabled') {
      return false;
    }
    const allowed = new Set(
      (policy.forks?.authorAssociations || []).map((item) =>
        String(item).toUpperCase()
      )
    );
    return allowed.has(String(args.authorAssociation || '').toUpperCase());
  });
const isDayAllowedByPolicy =
  policyModule?.isDayAllowedByPolicy || fallbackIsDayAllowedByPolicy;
const utcWeekdayName = policyModule?.utcWeekdayName || fallbackUtcWeekdayName;

const GITHUB_ACTIONS_BOT = 'github-actions[bot]';

const ALLOWED_PR_AUTHORS = new Set(
  JSON.parse(
    fs.readFileSync(
      path.join(__dirname, '..', '..', 'config', 'obs', 'allowed_pr_authors.json'),
      'utf8'
    )
  )
);

/**
 * Map GraphQL app actor logins to the REST/`…[bot]` form used in allowed_pr_authors.json.
 * Leave other logins unchanged (including human Dependabot/Renovate display names).
 */
function normalizePrAuthorLogin(login) {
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

function isAllowedPrAuthor(login) {
  return ALLOWED_PR_AUTHORS.has(normalizePrAuthorLogin(login));
}

module.exports.normalizePrAuthorLogin = normalizePrAuthorLogin;
module.exports.isAllowedPrAuthor = isAllowedPrAuthor;
module.exports.MERGE_READY_LABEL = MERGE_READY_LABEL;
module.exports.DEFAULT_TRUSTED_LABEL_ACTOR = DEFAULT_TRUSTED_LABEL_ACTOR;
module.exports.defaultAutomergePolicy = defaultAutomergePolicy;
module.exports.normalizeAutomergePolicy = normalizeAutomergePolicy;

/**
 * Latest labeled/unlabeled applier per label name from the issue timeline.
 * Fail-closed callers must treat thrown errors as gate failure.
 * @param {{ paginate: Function, rest: { issues: { listEventsForTimeline: unknown } } }} github
 * @param {{ owner: string, repo: string, issueNumber: number }} args
 * @returns {Promise<Map<string, string|null>>}
 */
async function resolveLatestLabelAppliers(github, args) {
  const events = await github.paginate(github.rest.issues.listEventsForTimeline, {
    owner: args.owner,
    repo: args.repo,
    issue_number: args.issueNumber,
    per_page: 100,
  });
  /** @type {Map<string, string|null>} */
  const latest = new Map();
  for (const event of events || []) {
    if (event?.event !== 'labeled' && event?.event !== 'unlabeled') {
      continue;
    }
    const name = event.label?.name;
    if (typeof name !== 'string' || !name) {
      continue;
    }
    if (event.event === 'unlabeled') {
      latest.set(name, null);
      continue;
    }
    latest.set(name, normalizePrAuthorLogin(event.actor?.login || ''));
  }
  return latest;
}

module.exports.resolveLatestLabelAppliers = resolveLatestLabelAppliers;

/**
 * Whether any author-association gate in the policy accepts MEMBER.
 * @param {{ authors?: { mode?: string, authorAssociations?: string[] }, forks?: { mode?: string, authorAssociations?: string[] } }} policy
 */
function policyAcceptsMemberAssociation(policy) {
  const lists = [];
  if (policy?.authors?.mode === 'author-association') {
    lists.push(policy.authors.authorAssociations || []);
  }
  if (policy?.forks?.mode === 'author-association') {
    lists.push(policy.forks.authorAssociations || []);
  }
  return lists.some((items) =>
    items.some((item) => String(item).toUpperCase() === 'MEMBER')
  );
}

/**
 * GITHUB_TOKEN often reports CONTRIBUTOR for private org members. When the
 * consumer policy allows MEMBER, re-check org membership with the current
 * token (Vault with members:read when minted). Non-members and tokens that
 * cannot see membership keep the reported association.
 *
 * @param {{ rest: { orgs: { checkMembershipForUser: Function } } }} github
 * @param {{ org: string, username: string, reportedAssociation: string, policy: object, core: { info: Function }, prNumber: number }} args
 * @returns {Promise<string>}
 */
async function resolveEffectiveAuthorAssociation(github, args) {
  const reported = String(args.reportedAssociation || '');
  const reportedUpper = reported.toUpperCase();
  if (reportedUpper === 'MEMBER' || reportedUpper === 'OWNER') {
    return reportedUpper || reported;
  }
  const username = String(args.username || '').trim();
  if (!username || !policyAcceptsMemberAssociation(args.policy)) {
    return reported;
  }
  try {
    await github.rest.orgs.checkMembershipForUser({
      org: args.org,
      username,
    });
    args.core.info(
      `PR #${args.prNumber}: upgraded author_association '${reported}' → 'MEMBER' via org membership check`
    );
    return 'MEMBER';
  } catch (err) {
    const status =
      err && typeof err === 'object' && 'status' in err
        ? Number(/** @type {{ status?: number }} */ (err).status)
        : undefined;
    if (status === 404) {
      return reported;
    }
    const detail = status != null ? `HTTP ${status}` : 'unknown error';
    args.core.info(
      `PR #${args.prNumber}: org membership check unavailable (${detail}); ` +
        `using association='${reported}'`
    );
    return reported;
  }
}

module.exports.policyAcceptsMemberAssociation = policyAcceptsMemberAssociation;
module.exports.resolveEffectiveAuthorAssociation =
  resolveEffectiveAuthorAssociation;

module.exports.run = async function run({
  github,
  context,
  prNumber,
  core,
  sharedTokenPolicy = '',
  policy = undefined,
  policyJson = '',
  now = undefined,
}) {
  const owner = context.repo.owner;
  const repo = context.repo.repo;
  const emptyFail = {
    ok: false,
    weekdayOk: false,
    triggerLabels: [],
    labelActorsAllow: [],
    allowedDaysOfWeek: [],
  };

  if (typeof prNumber !== 'number' || !Number.isFinite(prNumber)) {
    core.info('Automerge: invalid or missing pull request number; skipping.');
    return emptyFail;
  }

  /** @type {ReturnType<typeof defaultAutomergePolicy>} */
  let effectivePolicy;
  try {
    effectivePolicy =
      policy && typeof policy === 'object'
        ? normalizeAutomergePolicy(policy)
        : parseAutomergePolicyJson(policyJson);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    core.info(
      `PR #${prNumber}: invalid consumer policy (${message}); failing closed.`
    );
    return emptyFail;
  }
  const labelActorsAllow = effectivePolicy.labelActors?.allow || [];
  const when = now instanceof Date ? now : new Date();
  const allowedDaysOfWeek = effectivePolicy.allowedDaysOfWeek || [];
  const failResult = {
    ok: false,
    weekdayOk: false,
    triggerLabels: effectivePolicy.triggerLabels,
    labelActorsAllow,
    allowedDaysOfWeek,
  };

  const { data: pr } = await github.rest.pulls.get({
    owner,
    repo,
    pull_number: prNumber,
  });

  const authorRaw = pr.user?.login || '';
  const author = normalizePrAuthorLogin(authorRaw);
  const authorAssociation = await resolveEffectiveAuthorAssociation(github, {
    org: owner,
    username: authorRaw,
    reportedAssociation: String(pr.author_association || ''),
    policy: effectivePolicy,
    core,
    prNumber,
  });
  const isControlPlaneBot = ALLOWED_PR_AUTHORS.has(author);

  if (
    !isAuthorAllowedByPolicy(effectivePolicy, {
      normalizedLogin: author,
      authorAssociation,
      isControlPlaneBot,
    })
  ) {
    core.info(
      `PR #${prNumber}: author '${authorRaw}'` +
        (author !== authorRaw ? ` (normalized '${author}')` : '') +
        ` association='${authorAssociation}' is not allowed by automerge policy`
    );
    return failResult;
  }

  // Approve must use Vault for github-actions-authored PRs (GITHUB_TOKEN would self-APPROVE).
  if (author === GITHUB_ACTIONS_BOT && !(sharedTokenPolicy || '').trim()) {
    core.info(
      `PR #${prNumber}: author '${GITHUB_ACTIONS_BOT}' requires a non-empty shared-token-policy so approve can use Vault instead of GITHUB_TOKEN`
    );
    return failResult;
  }

  const labelNames = (pr.labels || []).map((l) => l.name);
  if (!hasTriggerLabel(effectivePolicy, labelNames)) {
    core.info(
      `PR #${prNumber}: missing trigger label (need one of: ${effectivePolicy.triggerLabels.join(', ')})`
    );
    return failResult;
  }

  if (isLabelActorGateEnabled(effectivePolicy)) {
    let latestAppliers;
    try {
      latestAppliers = await resolveLatestLabelAppliers(github, {
        owner,
        repo,
        issueNumber: prNumber,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      core.info(
        `PR #${prNumber}: could not read label timeline (fail closed): ${message}`
      );
      return failResult;
    }
    if (!hasTrustedTriggerLabel(effectivePolicy, labelNames, latestAppliers)) {
      core.info(
        `PR #${prNumber}: no trigger label applied by an allowed actor ` +
          `(allow: ${labelActorsAllow.join(', ')})`
      );
      return failResult;
    }
  }

  if (pr.draft) {
    core.info(`PR #${prNumber}: draft PRs are excluded`);
    return failResult;
  }

  const headFull = pr.head?.repo?.full_name || '';
  const baseFull = pr.base?.repo?.full_name || '';
  if (
    !isForkAllowedByPolicy(effectivePolicy, {
      headFull,
      baseFull,
      authorAssociation,
    })
  ) {
    core.info(
      `PR #${prNumber}: fork PRs are excluded by automerge policy (forks.mode=${effectivePolicy.forks.mode})`
    );
    return failResult;
  }

  if ((pr.head?.ref || '') === (pr.base?.ref || '')) {
    core.info(`PR #${prNumber}: head ref equals base ref`);
    return failResult;
  }

  // Weekday is soft for PR-path proceed (approve/arm can still run) and hard for
  // merge/deferred. Callers that must not merge today check weekdayOk.
  const weekdayOk = isDayAllowedByPolicy(effectivePolicy, when);
  if (!weekdayOk) {
    const day = utcWeekdayName(when);
    const allowed = allowedDaysOfWeek.join(', ');
    core.info(
      `PR #${prNumber}: UTC weekday '${day}' is not in allowed-days-of-week (${allowed}); deferring merge`
    );
  } else {
    core.info(`PR #${prNumber}: passed automerge validation`);
  }
  return {
    ok: true,
    weekdayOk,
    triggerLabels: effectivePolicy.triggerLabels,
    labelActorsAllow,
    allowedDaysOfWeek,
  };
};
