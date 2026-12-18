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
 * allows MEMBER via author-association, private org membership is verified via
 * GET /orgs/{org}/members/{user} (needs Vault + members:read) and applied as
 * extra evidence per gate — the reported author_association is preserved.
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
    requiredApprovals: {
      logins: [],
      codeowners: { require: false, paths: [] },
    },
    labelActors: { allow: [DEFAULT_TRUSTED_LABEL_ACTOR_FALLBACK] },
    allowedDaysOfWeek: [],
    mergeMethod: { default: 'squash', rules: [] },
  };
}

/**
 * @param {{ mergeMethod?: { default?: string, rules?: Array<{ when: object, method: string }> } }} policy
 * @param {{ baseBranch: string, headBranch: string, title: string, authorLogin: string, labelNames: string[] }} ctx
 */
function fallbackResolveMergeMethod(policy, ctx) {
  void ctx;
  return policy.mergeMethod?.default || 'squash';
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
/**
 * @param {Set<string>} allowedUpper
 * @param {string} authorAssociation
 * @param {boolean} [verifiedOrgMember]
 */
function associationSatisfiesGateFallback(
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
      return associationSatisfiesGateFallback(
        allowed,
        args.authorAssociation,
        args.verifiedOrgMember
      );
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
    return associationSatisfiesGateFallback(
      allowed,
      args.authorAssociation,
      args.verifiedOrgMember
    );
  });
const isDayAllowedByPolicy =
  policyModule?.isDayAllowedByPolicy || fallbackIsDayAllowedByPolicy;
const utcWeekdayName = policyModule?.utcWeekdayName || fallbackUtcWeekdayName;
const resolveMergeMethod =
  policyModule?.resolveMergeMethod || fallbackResolveMergeMethod;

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
 * token (Vault with members:read when minted). Returns whether membership was
 * verified; callers keep the reported association and pass this flag into each
 * association gate.
 *
 * @param {{ rest: { orgs: { checkMembershipForUser: Function } } }} github
 * @param {{
 *   org: string,
 *   username: string,
 *   reportedAssociation: string,
 *   policy: object,
 *   core: { info: Function },
 *   prNumber: number,
 * }} args
 * @returns {Promise<boolean>}
 */
async function resolveVerifiedOrgMembership(github, args) {
  const reportedUpper = String(args.reportedAssociation || '').toUpperCase();
  if (reportedUpper === 'MEMBER' || reportedUpper === 'OWNER') {
    return true;
  }
  const username = String(args.username || '').trim();
  if (!username || !policyAcceptsMemberAssociation(args.policy)) {
    return false;
  }
  try {
    await github.rest.orgs.checkMembershipForUser({
      org: args.org,
      username,
    });
    args.core.info(
      `PR #${args.prNumber}: verified org membership for '${username}' ` +
        `(reported author_association='${args.reportedAssociation}')`
    );
    return true;
  } catch (err) {
    const status =
      err && typeof err === 'object' && 'status' in err
        ? Number(/** @type {{ status?: number }} */ (err).status)
        : undefined;
    if (status === 404) {
      return false;
    }
    const detail = status != null ? `HTTP ${status}` : 'unknown error';
    args.core.info(
      `PR #${args.prNumber}: org membership check unavailable (${detail}); ` +
        `using association='${args.reportedAssociation}' without membership evidence`
    );
    return false;
  }
}

module.exports.policyAcceptsMemberAssociation = policyAcceptsMemberAssociation;
module.exports.resolveVerifiedOrgMembership = resolveVerifiedOrgMembership;
/** @deprecated Use resolveVerifiedOrgMembership; kept for older callers. */
module.exports.resolveEffectiveAuthorAssociation = async function (
  github,
  args
) {
  const verified = await resolveVerifiedOrgMembership(github, args);
  if (verified) {
    const reportedUpper = String(args.reportedAssociation || '').toUpperCase();
    if (reportedUpper === 'MEMBER' || reportedUpper === 'OWNER') {
      return reportedUpper;
    }
    return 'MEMBER';
  }
  return String(args.reportedAssociation || '');
};

/** Marker for verify skip comments (upsert / remove). */
const VERIFY_GATE_COMMENT_MARKER = '<!-- obs-aw-automerge:verify-gate -->';
/** Bot logins that may own the verify-gate comment (GITHUB_TOKEN or Vault mint). */
const VERIFY_GATE_COMMENT_AUTHORS = new Set([
  'github-actions[bot]',
  'elastic-vault-github-plugin-prod[bot]',
]);
const AUTOMERGE_USER_JOURNEYS_URL =
  'https://codex.elastic.dev/r/oblt-aw/user-guide/automerge-user-journeys';
const AUTOMERGE_AUTHOR_ASSOCIATION_TROUBLESHOOTING_URL =
  'https://codex.elastic.dev/r/oblt-aw/troubleshooting/common-problems/automerge-author-association-contributor';

/**
 * @param {string} reason
 * @param {string} nextStep
 */
function buildVerifyGateCommentBody(reason, nextStep) {
  return [
    VERIFY_GATE_COMMENT_MARKER,
    '',
    '### Automerge skipped',
    '',
    reason,
    '',
    nextStep,
    '',
    `See [Non-dependency Automerge user journeys](${AUTOMERGE_USER_JOURNEYS_URL}) for policy options.`,
  ].join('\n');
}

/**
 * @param {string | undefined | null} login
 * @returns {boolean}
 */
function isVerifyGateCommentAuthor(login) {
  return VERIFY_GATE_COMMENT_AUTHORS.has(normalizePrAuthorLogin(login || ''));
}

/**
 * @param {{ paginate: Function, rest: { issues: { listComments: unknown, updateComment: Function, createComment: Function, deleteComment: Function } } }} github
 * @param {string} owner
 * @param {string} repo
 * @param {number} prNumber
 */
async function findVerifyGateComment(github, owner, repo, prNumber) {
  const comments = await github.paginate(github.rest.issues.listComments, {
    owner,
    repo,
    issue_number: prNumber,
  });
  return (
    comments.find(
      (c) =>
        (c.body || '').includes(VERIFY_GATE_COMMENT_MARKER) &&
        isVerifyGateCommentAuthor(c.user?.login)
    ) || null
  );
}

/**
 * @param {{ paginate: Function, rest: { issues: { listComments: unknown, updateComment: Function, createComment: Function, deleteComment: Function } } }} github
 * @param {string} owner
 * @param {string} repo
 * @param {number} prNumber
 * @param {string} body
 */
async function upsertVerifyGateComment(github, owner, repo, prNumber, body) {
  const existing = await findVerifyGateComment(github, owner, repo, prNumber);
  if (existing) {
    if ((existing.body || '').trim() === body.trim()) {
      return;
    }
    await github.rest.issues.updateComment({
      owner,
      repo,
      comment_id: existing.id,
      body,
    });
    return;
  }
  await github.rest.issues.createComment({
    owner,
    repo,
    issue_number: prNumber,
    body,
  });
}

/**
 * @param {{ paginate: Function, rest: { issues: { listComments: unknown, deleteComment: Function } } }} github
 * @param {string} owner
 * @param {string} repo
 * @param {number} prNumber
 */
async function removeVerifyGateCommentIfPresent(github, owner, repo, prNumber) {
  const existing = await findVerifyGateComment(github, owner, repo, prNumber);
  if (!existing) {
    return;
  }
  await github.rest.issues.deleteComment({
    owner,
    repo,
    comment_id: existing.id,
  });
}

module.exports.VERIFY_GATE_COMMENT_MARKER = VERIFY_GATE_COMMENT_MARKER;
module.exports.VERIFY_GATE_COMMENT_AUTHORS = VERIFY_GATE_COMMENT_AUTHORS;
module.exports.isVerifyGateCommentAuthor = isVerifyGateCommentAuthor;
module.exports.buildVerifyGateCommentBody = buildVerifyGateCommentBody;
module.exports.findVerifyGateComment = findVerifyGateComment;
module.exports.upsertVerifyGateComment = upsertVerifyGateComment;
module.exports.removeVerifyGateCommentIfPresent =
  removeVerifyGateCommentIfPresent;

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
    skipReason: '',
    mergeMethod: 'squash',
    requiredApprovalLogins: [],
    waitForEnabledAutomerge: false,
  };

  if (typeof prNumber !== 'number' || !Number.isFinite(prNumber)) {
    core.info('Automerge: invalid or missing pull request number; skipping.');
    return emptyFail;
  }

  /**
   * @param {{
   *   ok: boolean,
   *   weekdayOk: boolean,
   *   triggerLabels: string[],
   *   labelActorsAllow: string[],
   *   allowedDaysOfWeek: string[],
   *   waitForEnabledAutomerge?: boolean,
   *   skipReason?: string,
   * }} result
   * @param {{ reason: string, nextStep: string } | null} gateComment
   */
  async function settle(result, gateComment) {
    const issues = github?.rest?.issues;
    const canComment =
      typeof github?.paginate === 'function' &&
      typeof issues?.listComments === 'function' &&
      typeof issues?.createComment === 'function' &&
      typeof issues?.updateComment === 'function' &&
      typeof issues?.deleteComment === 'function';
    if (!canComment) {
      if (gateComment) {
        core.info(
          `PR #${prNumber}: verify gate comment skipped (issues API unavailable)`
        );
      }
      return result;
    }
    try {
      if (gateComment) {
        await upsertVerifyGateComment(
          github,
          owner,
          repo,
          prNumber,
          buildVerifyGateCommentBody(gateComment.reason, gateComment.nextStep)
        );
      } else {
        // Validation passed, or quiet soft-skip (no trigger label yet): drop any
        // prior verify-gate comment so unlabeled PRs stay silent.
        await removeVerifyGateCommentIfPresent(github, owner, repo, prNumber);
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      core.info(
        `PR #${prNumber}: verify gate comment update failed (${message}); continuing with proceed=${result.ok}`
      );
    }
    return result;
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
    return settle(
      { ...emptyFail, skipReason: 'invalid_policy' },
      {
        reason: `Automerge skipped this pull request because consumer \`apm.yml\` automerge policy is invalid (${message}).`,
        nextStep:
          'Fix `x-oblt-aw.<org>.workflows.automerge.policy` on the PR base branch, or merge the pull request manually.',
      }
    );
  }
  const labelActorsAllow = effectivePolicy.labelActors?.allow || [];
  const when = now instanceof Date ? now : new Date();
  const allowedDaysOfWeek = effectivePolicy.allowedDaysOfWeek || [];
  const requiredApprovalLogins =
    effectivePolicy.requiredApprovals?.logins || [];
  const waitForEnabledAutomerge = Boolean(
    effectivePolicy.waitForEnabledAutomerge
  );
  const failResult = {
    ok: false,
    weekdayOk: false,
    triggerLabels: effectivePolicy.triggerLabels,
    labelActorsAllow,
    allowedDaysOfWeek,
    skipReason: '',
    mergeMethod: effectivePolicy.mergeMethod?.default || 'squash',
    requiredApprovalLogins,
    waitForEnabledAutomerge,
  };

  const { data: pr } = await github.rest.pulls.get({
    owner,
    repo,
    pull_number: prNumber,
  });

  const authorRaw = pr.user?.login || '';
  const author = normalizePrAuthorLogin(authorRaw);
  const reportedAuthorAssociation = String(pr.author_association || '');
  const headSha = String(pr.head?.sha || '');
  const labelNames = (pr.labels || []).map((l) => l.name);

  // Quiet soft-skip before author/draft/fork comments: most PRs never opt into
  // Automerge. Without an effective trigger label, log only and clear any stale
  // verify-gate comment (do not explain author/policy skips on unlabeled PRs).
  if (!hasTriggerLabel(effectivePolicy, labelNames)) {
    core.info(
      `PR #${prNumber}: missing trigger label (need one of: ${effectivePolicy.triggerLabels.join(', ')})`
    );
    return settle(
      {
        ...failResult,
        skipReason: 'missing_trigger_label',
        authorLogin: authorRaw,
        headSha,
        reportedAuthorAssociation,
        verifiedOrgMember: false,
      },
      null
    );
  }

  const verifiedOrgMember = await resolveVerifiedOrgMembership(github, {
    org: owner,
    username: authorRaw,
    reportedAssociation: reportedAuthorAssociation,
    policy: effectivePolicy,
    core,
    prNumber,
  });
  const isControlPlaneBot = ALLOWED_PR_AUTHORS.has(author);
  const membershipMeta = {
    authorLogin: authorRaw,
    headSha,
    reportedAuthorAssociation,
    verifiedOrgMember,
  };

  if (
    !isAuthorAllowedByPolicy(effectivePolicy, {
      normalizedLogin: author,
      authorAssociation: reportedAuthorAssociation,
      isControlPlaneBot,
      verifiedOrgMember,
    })
  ) {
    const logMsg =
      `PR #${prNumber}: author '${authorRaw}'` +
      (author !== authorRaw ? ` (normalized '${author}')` : '') +
      ` association='${reportedAuthorAssociation}'` +
      (verifiedOrgMember ? ' (org member verified)' : '') +
      ' is not allowed by automerge policy';
    core.info(logMsg);
    const memberHint =
      policyAcceptsMemberAssociation(effectivePolicy) &&
      String(reportedAuthorAssociation).toUpperCase() === 'CONTRIBUTOR' &&
      !verifiedOrgMember
        ? ` If this author is an Elastic org member, confirm the consumer TokenPolicy has \`members: read\` ([troubleshooting](${AUTOMERGE_AUTHOR_ASSOCIATION_TROUBLESHOOTING_URL})).`
        : '';
    return settle(
      { ...failResult, skipReason: 'author_not_allowed', ...membershipMeta },
      {
        reason:
          `Automerge skipped this pull request because author \`${authorRaw}\`` +
          ` (association \`${reportedAuthorAssociation}\`) is not allowed by the consumer automerge policy.` +
          memberHint,
        nextStep:
          'Adjust `workflows.automerge.policy.authors` in consumer `apm.yml`, use an allowed author, or merge the pull request manually.',
      }
    );
  }

  // Approve must use Vault for github-actions-authored PRs (GITHUB_TOKEN would self-APPROVE).
  if (author === GITHUB_ACTIONS_BOT && !(sharedTokenPolicy || '').trim()) {
    core.info(
      `PR #${prNumber}: author '${GITHUB_ACTIONS_BOT}' requires a non-empty shared-token-policy so approve can use Vault instead of GITHUB_TOKEN`
    );
    return settle(
      { ...failResult, skipReason: 'missing_shared_token_policy', ...membershipMeta },
      {
        reason: `Automerge skipped this pull request because author \`${GITHUB_ACTIONS_BOT}\` requires a non-empty \`workflow-token-policy\` / \`shared-token-policy\` so approve can use Vault instead of self-APPROVE.`,
        nextStep:
          'Set a non-empty consumer `workflow-token-policy` in `active-repositories.json`, or merge the pull request manually.',
      }
    );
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
      return settle(
        {
          ...failResult,
          skipReason: 'label_timeline_unavailable',
          ...membershipMeta,
        },
        {
          reason: `Automerge skipped this pull request because it could not read the label timeline (fail closed): ${message}.`,
          nextStep:
            'Retry the workflow, or merge the pull request manually if the timeline API stays unavailable.',
        }
      );
    }
    if (!hasTrustedTriggerLabel(effectivePolicy, labelNames, latestAppliers)) {
      core.info(
        `PR #${prNumber}: no trigger label applied by an allowed actor ` +
          `(allow: ${labelActorsAllow.join(', ')})`
      );
      return settle(
        {
          ...failResult,
          skipReason: 'untrusted_label_actor',
          ...membershipMeta,
        },
        {
          reason: `Automerge skipped this pull request because no trigger label was applied by an allowed actor (allow: ${labelActorsAllow.map((n) => `\`${n}\``).join(', ')}).`,
          nextStep:
            'Have an allowed actor apply the trigger label, update `label-actors.allow` in consumer `apm.yml`, or merge the pull request manually.',
        }
      );
    }
  }

  if (pr.draft) {
    core.info(`PR #${prNumber}: draft PRs are excluded`);
    return settle(
      { ...failResult, skipReason: 'draft', ...membershipMeta },
      {
        reason:
          'Automerge skipped this pull request because it is still a draft.',
        nextStep:
          'Mark the pull request ready for review, or merge it manually.',
      }
    );
  }

  const headFull = pr.head?.repo?.full_name || '';
  const baseFull = pr.base?.repo?.full_name || '';
  if (
    !isForkAllowedByPolicy(effectivePolicy, {
      headFull,
      baseFull,
      authorAssociation: reportedAuthorAssociation,
      verifiedOrgMember,
    })
  ) {
    core.info(
      `PR #${prNumber}: fork PRs are excluded by automerge policy (forks.mode=${effectivePolicy.forks.mode})`
    );
    return settle(
      { ...failResult, skipReason: 'fork_excluded', ...membershipMeta },
      {
        reason: `Automerge skipped this pull request because fork pull requests are excluded (\`forks.mode=${effectivePolicy.forks.mode}\`).`,
        nextStep:
          'Open the change from a same-repo branch, adjust `workflows.automerge.policy.forks`, or merge the pull request manually.',
      }
    );
  }

  if ((pr.head?.ref || '') === (pr.base?.ref || '')) {
    core.info(`PR #${prNumber}: head ref equals base ref`);
    return settle(
      { ...failResult, skipReason: 'head_equals_base', ...membershipMeta },
      {
        reason:
          'Automerge skipped this pull request because the head ref equals the base ref.',
        nextStep: 'Push commits onto a distinct branch, or merge manually.',
      }
    );
  }

  const mergeMethod = resolveMergeMethod(effectivePolicy, {
    baseBranch: pr.base?.ref || '',
    headBranch: pr.head?.ref || '',
    title: pr.title || '',
    authorLogin: author,
    labelNames: (labelNames || []).filter(
      (name) => typeof name === 'string' && name
    ),
  });

  // Weekday is soft for PR-path proceed (approve/arm can still run) and hard for
  // merge/deferred. Callers that must not merge today check weekdayOk.
  // wait-for-enabled-automerge is also merge-only: approve/arm still run.
  const weekdayOk = isDayAllowedByPolicy(effectivePolicy, when);
  if (!weekdayOk) {
    const day = utcWeekdayName(when);
    const allowed = allowedDaysOfWeek.join(', ');
    core.info(
      `PR #${prNumber}: UTC weekday '${day}' is not in allowed-days-of-week (${allowed}); deferring merge`
    );
  } else if (waitForEnabledAutomerge) {
    core.info(
      `PR #${prNumber}: passed automerge validation (merge-method=${mergeMethod}; ` +
        'wait-for-enabled-automerge: merge waits until GitHub auto-merge is enabled)'
    );
  } else {
    core.info(
      `PR #${prNumber}: passed automerge validation (merge-method=${mergeMethod})`
    );
  }
  return settle(
    {
      ok: true,
      weekdayOk,
      triggerLabels: effectivePolicy.triggerLabels,
      labelActorsAllow,
      allowedDaysOfWeek,
      requiredApprovalLogins,
      waitForEnabledAutomerge,
      skipReason: '',
      mergeMethod,
      ...membershipMeta,
    },
    null
  );
};
