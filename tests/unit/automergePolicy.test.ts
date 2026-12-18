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

// @ts-nocheck
const test = require('node:test');
const assert = require('node:assert/strict');

const {
  MERGE_READY_LABEL,
  DEFAULT_TRUSTED_LABEL_ACTOR,
  defaultAutomergePolicy,
  normalizeAutomergePolicy,
  parseAutomergePolicyJson,
  hasTriggerLabel,
  isLabelActorGateEnabled,
  hasTrustedTriggerLabel,
  isAuthorAllowedByPolicy,
  isForkAllowedByPolicy,
  filesMatchAllFilesPathPolicy,
  requiresCodeownersEnforcement,
  isDayAllowedByPolicy,
  resolveMergeMethod,
} = require('../../scripts/obs/automergePolicy.ts');

test('normalizeAutomergePolicy always keeps merge-ready and defaults forks/authors', () => {
  const policy = normalizeAutomergePolicy({
    'trigger-labels': ['nightshift:risk-low'],
  });
  assert.deepEqual(policy.triggerLabels, [
    MERGE_READY_LABEL,
    'nightshift:risk-low',
  ]);
  assert.equal(policy.forks.mode, 'disabled');
  assert.equal(policy.authors.mode, 'allow-list');
  assert.deepEqual(policy.paths, { allow: [], deny: [] });
  assert.deepEqual(policy.requiredApprovals, {
    logins: [],
    codeowners: { require: false, paths: [] },
  });
  assert.deepEqual(policy.labelActors.allow, [DEFAULT_TRUSTED_LABEL_ACTOR]);
  assert.equal(isLabelActorGateEnabled(policy), true);
  assert.deepEqual(policy.allowedDaysOfWeek, []);
  assert.deepEqual(policy.mergeMethod, { default: 'squash', rules: [] });
  assert.equal(policy.waitForEnabledAutomerge, false);
});

test('normalizeAutomergePolicy accepts wait-for-enabled-automerge boolean', () => {
  const on = normalizeAutomergePolicy({
    'wait-for-enabled-automerge': true,
  });
  assert.equal(on.waitForEnabledAutomerge, true);
  const camel = normalizeAutomergePolicy({
    waitForEnabledAutomerge: true,
  });
  assert.equal(camel.waitForEnabledAutomerge, true);
  const off = normalizeAutomergePolicy({
    'wait-for-enabled-automerge': false,
  });
  assert.equal(off.waitForEnabledAutomerge, false);
});

test('normalizeAutomergePolicy rejects non-boolean wait-for-enabled-automerge', () => {
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'wait-for-enabled-automerge': 'true',
      }),
    /wait-for-enabled-automerge must be a boolean/
  );
});

test('normalizeAutomergePolicy always adds vault bot when label-actors is set', () => {
  const policy = normalizeAutomergePolicy({
    'label-actors': { allow: ['nightshift-bot[bot]'] },
  });
  assert.deepEqual(policy.labelActors.allow, [
    DEFAULT_TRUSTED_LABEL_ACTOR,
    'nightshift-bot[bot]',
  ]);
  assert.equal(isLabelActorGateEnabled(policy), true);
});

test('normalizeAutomergePolicy empty label-actors.allow still trusts vault bot', () => {
  const policy = normalizeAutomergePolicy({
    'label-actors': { allow: [] },
  });
  assert.deepEqual(policy.labelActors.allow, [DEFAULT_TRUSTED_LABEL_ACTOR]);
});

test('parseAutomergePolicyJson without label-actors defaults to Vault-only gate', () => {
  // Omitted label-actors (legacy Python wire or sparse JSON) still enables
  // Vault-only provenance.
  const policy = parseAutomergePolicyJson(
    JSON.stringify({
      'trigger-labels': [MERGE_READY_LABEL, 'nightshift:risk-low'],
      forks: { mode: 'disabled', 'author-associations': [] },
      authors: {
        mode: 'allow-list',
        'allow-list': [],
        'author-associations': [],
      },
    })
  );
  assert.deepEqual(policy.labelActors.allow, [DEFAULT_TRUSTED_LABEL_ACTOR]);
  assert.equal(isLabelActorGateEnabled(policy), true);
});

test('hasTrustedTriggerLabel requires allowed applier when gate is on', () => {
  const policy = normalizeAutomergePolicy({
    'trigger-labels': ['nightshift:risk-low'],
    'label-actors': { allow: ['nightshift-bot[bot]'] },
  });
  assert.equal(
    hasTrustedTriggerLabel(policy, ['nightshift:risk-low'], {
      'nightshift:risk-low': 'nightshift-bot[bot]',
    }),
    true
  );
  assert.equal(
    hasTrustedTriggerLabel(policy, ['nightshift:risk-low'], {
      'nightshift:risk-low': DEFAULT_TRUSTED_LABEL_ACTOR,
    }),
    true
  );
  assert.equal(
    hasTrustedTriggerLabel(policy, ['nightshift:risk-low'], {
      'nightshift:risk-low': 'random-human',
    }),
    false
  );
  assert.equal(
    hasTrustedTriggerLabel(policy, ['nightshift:risk-low'], {
      'nightshift:risk-low': null,
    }),
    false
  );
});

test('normalizeAutomergePolicy keeps allowed-days-of-week and dedupes case', () => {
  const policy = normalizeAutomergePolicy({
    'allowed-days-of-week': ['Monday', 'friday', 'monday'],
  });
  assert.deepEqual(policy.allowedDaysOfWeek, ['monday', 'friday']);
});

test('normalizeAutomergePolicy rejects unknown weekday names', () => {
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'allowed-days-of-week': ['monady'],
      }),
    /unknown weekday/
  );
});

test('normalizeAutomergePolicy rejects non-array allowed-days-of-week', () => {
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'allowed-days-of-week': 'monday',
      }),
    /must be an array/
  );
});

test('isDayAllowedByPolicy treats empty list as unrestricted', () => {
  const policy = defaultAutomergePolicy();
  assert.equal(isDayAllowedByPolicy(policy, new Date('2026-11-20T12:00:00Z')), true);
});

test('isDayAllowedByPolicy allows and rejects UTC weekdays', () => {
  const policy = normalizeAutomergePolicy({
    'allowed-days-of-week': ['monday', 'tuesday', 'wednesday', 'thursday'],
  });
  // Friday 2026-11-20 UTC
  assert.equal(isDayAllowedByPolicy(policy, new Date('2026-11-20T12:00:00Z')), false);
  // Monday 2026-11-16 UTC
  assert.equal(isDayAllowedByPolicy(policy, new Date('2026-11-16T12:00:00Z')), true);
});

test('hasTriggerLabel accepts merge-ready or configured extras', () => {
  const policy = normalizeAutomergePolicy({
    'trigger-labels': ['nightshift:risk-low'],
  });
  assert.equal(hasTriggerLabel(policy, [MERGE_READY_LABEL]), true);
  assert.equal(hasTriggerLabel(policy, ['nightshift:risk-low']), true);
  assert.equal(hasTriggerLabel(policy, ['other']), false);
});

test('isAuthorAllowedByPolicy always allows control-plane bots', () => {
  const policy = normalizeAutomergePolicy({
    authors: { mode: 'author-association', 'author-associations': ['MEMBER'] },
  });
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'dependabot[bot]',
      authorAssociation: 'NONE',
      isControlPlaneBot: true,
    }),
    true
  );
});

test('isAuthorAllowedByPolicy author-association mode', () => {
  const policy = normalizeAutomergePolicy({
    authors: { mode: 'author-association', 'author-associations': ['MEMBER', 'OWNER'] },
  });
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'alice',
      authorAssociation: 'MEMBER',
      isControlPlaneBot: false,
    }),
    true
  );
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'alice',
      authorAssociation: 'CONTRIBUTOR',
      isControlPlaneBot: false,
    }),
    false
  );
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'alice',
      authorAssociation: 'CONTRIBUTOR',
      isControlPlaneBot: false,
      verifiedOrgMember: true,
    }),
    true
  );
});

test('isAuthorAllowedByPolicy keeps COLLABORATOR when MEMBER only via verified membership', () => {
  const policy = normalizeAutomergePolicy({
    authors: {
      mode: 'author-association',
      'author-associations': ['COLLABORATOR'],
    },
  });
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'alice',
      authorAssociation: 'COLLABORATOR',
      isControlPlaneBot: false,
      verifiedOrgMember: true,
    }),
    true
  );
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'alice',
      authorAssociation: 'MEMBER',
      isControlPlaneBot: false,
      verifiedOrgMember: true,
    }),
    false
  );
});

test('isAuthorAllowedByPolicy allow-list extras', () => {
  const policy = normalizeAutomergePolicy({
    authors: { mode: 'allow-list', 'allow-list': ['custom-bot[bot]'] },
  });
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'custom-bot[bot]',
      authorAssociation: 'NONE',
      isControlPlaneBot: false,
    }),
    true
  );
  assert.equal(
    isAuthorAllowedByPolicy(policy, {
      normalizedLogin: 'human',
      authorAssociation: 'MEMBER',
      isControlPlaneBot: false,
    }),
    false
  );
});

test('isForkAllowedByPolicy disabled rejects forks', () => {
  const policy = defaultAutomergePolicy();
  assert.equal(
    isForkAllowedByPolicy(policy, {
      headFull: 'elastic/r',
      baseFull: 'elastic/r',
      authorAssociation: 'MEMBER',
    }),
    true
  );
  assert.equal(
    isForkAllowedByPolicy(policy, {
      headFull: 'alice/r',
      baseFull: 'elastic/r',
      authorAssociation: 'MEMBER',
    }),
    false
  );
});

test('isForkAllowedByPolicy author-association allows trusted forks', () => {
  const policy = normalizeAutomergePolicy({
    forks: {
      mode: 'author-association',
      'author-associations': ['MEMBER', 'OWNER'],
    },
  });
  assert.equal(
    isForkAllowedByPolicy(policy, {
      headFull: 'alice/r',
      baseFull: 'elastic/r',
      authorAssociation: 'MEMBER',
    }),
    true
  );
  assert.equal(
    isForkAllowedByPolicy(policy, {
      headFull: 'alice/r',
      baseFull: 'elastic/r',
      authorAssociation: 'NONE',
    }),
    false
  );
  assert.equal(
    isForkAllowedByPolicy(policy, {
      headFull: 'alice/r',
      baseFull: 'elastic/r',
      authorAssociation: 'CONTRIBUTOR',
      verifiedOrgMember: true,
    }),
    true
  );
});

test('normalizeAutomergePolicy reads paths allow and deny', () => {
  const policy = normalizeAutomergePolicy({
    paths: {
      allow: ['docs/**', 'docs/**'],
      deny: ['**/*.go', 'helm/**'],
    },
  });
  assert.deepEqual(policy.paths, {
    allow: ['docs/**'],
    deny: ['**/*.go', 'helm/**'],
  });
});

test('normalizeAutomergePolicy fails closed on invalid paths', () => {
  assert.throws(
    () => normalizeAutomergePolicy({ paths: 'docs/**' }),
    /paths must be a mapping/
  );
  assert.throws(
    () => normalizeAutomergePolicy({ paths: { allow: 'docs/**' } }),
    /paths\.allow must be an array/
  );
  assert.throws(
    () => normalizeAutomergePolicy({ paths: { deny: [1] } }),
    /paths\.deny entries must be strings/
  );
  assert.throws(
    () => normalizeAutomergePolicy({ paths: { alow: ['docs/**'] } }),
    /unknown key/
  );
  assert.throws(
    () => normalizeAutomergePolicy({ paths: { allow: [''] } }),
    /non-empty/
  );
  assert.throws(
    () => normalizeAutomergePolicy({ paths: { deny: ['helm/values-?.yaml'] } }),
    /unsupported glob/
  );
});

test('parseAutomergePolicyJson fails closed on invalid JSON', () => {
  assert.throws(() => parseAutomergePolicyJson('{'), SyntaxError);
});

test('filesMatchAllFilesPathPolicy allow and deny rules', () => {
  assert.equal(
    filesMatchAllFilesPathPolicy(['docs/README.md'], {
      allow: ['docs/**'],
      deny: [],
    }),
    true
  );
  assert.equal(
    filesMatchAllFilesPathPolicy(['docs/README.md', 'main.go'], {
      allow: ['docs/**'],
      deny: [],
    }),
    false
  );
  assert.equal(
    filesMatchAllFilesPathPolicy(['docs/README.md'], {
      allow: ['docs/**'],
      deny: ['docs/**'],
    }),
    false
  );
  assert.equal(
    filesMatchAllFilesPathPolicy(['main.go'], { allow: [], deny: ['**/*.go'] }),
    false
  );
  assert.equal(
    filesMatchAllFilesPathPolicy(['docs/README.md'], { allow: [], deny: [] }),
    true
  );
  assert.equal(
    filesMatchAllFilesPathPolicy([' docs/README.md'], {
      allow: ['docs/**'],
      deny: [],
    }),
    false
  );
  assert.equal(
    filesMatchAllFilesPathPolicy(['docs\\production.yaml'], {
      allow: ['docs/**'],
      deny: [],
    }),
    false
  );
  // Embedded newline must not bypass deny: ['helm/**'] while still matching **/*.
  assert.equal(
    filesMatchAllFilesPathPolicy(['helm/network\npolicy.yaml'], {
      allow: [],
      deny: ['helm/**'],
    }),
    false
  );
});

test('normalizeAutomergePolicy merge-method defaults to squash with empty rules', () => {
  assert.deepEqual(defaultAutomergePolicy().mergeMethod, {
    default: 'squash',
    rules: [],
  });
  const policy = normalizeAutomergePolicy({
    'merge-method': { default: 'rebase' },
  });
  assert.deepEqual(policy.mergeMethod, { default: 'rebase', rules: [] });
});

test('normalizeAutomergePolicy rejects invalid merge-method values', () => {
  assert.throws(
    () => normalizeAutomergePolicy({ 'merge-method': { default: 'fast-forward' } }),
    /merge-method\.default/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'merge-method': {
          rules: [{ when: {}, method: 'merge' }],
        },
      }),
    /at least one matcher/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'merge-method': {
          rules: [
            {
              when: { 'base-branch': '(' },
              method: 'merge',
            },
          ],
        },
      }),
    /not a valid regex/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'merge-method': {
          rules: [
            {
              when: { 'head-branch': '\\Async/main-into-staging\\Z' },
              method: 'merge',
            },
          ],
        },
      }),
    /JavaScript RegExp-compatible/
  );
});

test('resolveMergeMethod uses first matching rule then default', () => {
  const policy = normalizeAutomergePolicy({
    'merge-method': {
      default: 'squash',
      rules: [
        {
          when: {
            'base-branch': '^staging$',
            'head-branch': '^sync/main-into-staging',
          },
          method: 'merge',
        },
        {
          when: { 'trigger-labels': ['oblt-aw/ai/merge-ready'] },
          method: 'rebase',
        },
      ],
    },
  });
  assert.equal(
    resolveMergeMethod(policy, {
      baseBranch: 'staging',
      headBranch: 'sync/main-into-staging',
      title: 'Sync main into staging',
      authorLogin: 'github-actions[bot]',
      labelNames: [MERGE_READY_LABEL],
    }),
    'merge'
  );
  assert.equal(
    resolveMergeMethod(policy, {
      baseBranch: 'main',
      headBranch: 'dependabot/npm_and_yarn/left-pad-1.0.0',
      title: 'Bump left-pad',
      authorLogin: 'dependabot[bot]',
      labelNames: [MERGE_READY_LABEL],
    }),
    'rebase'
  );
  assert.equal(
    resolveMergeMethod(policy, {
      baseBranch: 'main',
      headBranch: 'feature/x',
      title: 'Feature',
      authorLogin: 'alice',
      labelNames: ['unrelated'],
    }),
    'squash'
  );
});

test('resolveMergeMethod matches authors and title regex', () => {
  const policy = normalizeAutomergePolicy({
    'merge-method': {
      default: 'squash',
      rules: [
        {
          when: {
            authors: ['sync-bot[bot]'],
            title: '^chore:\\s*sync main',
          },
          method: 'merge',
        },
      ],
    },
  });
  assert.equal(
    resolveMergeMethod(policy, {
      baseBranch: 'staging',
      headBranch: 'sync',
      title: 'chore: sync main into staging',
      authorLogin: 'sync-bot[bot]',
      labelNames: [],
    }),
    'merge'
  );
  assert.equal(
    resolveMergeMethod(policy, {
      baseBranch: 'staging',
      headBranch: 'sync',
      title: 'chore: sync main into staging',
      authorLogin: 'other[bot]',
      labelNames: [],
    }),
    'squash'
  );
});

test('normalizeAutomergePolicy reads required-approvals logins and codeowners', () => {
  const policy = normalizeAutomergePolicy({
    'required-approvals': {
      logins: ['copilot-pull-request-reviewer[bot]', 'app/claude', 'copilot-pull-request-reviewer[bot]'],
      codeowners: {
        require: true,
        paths: ['**/*.go', 'helm/**', '**/*.go'],
      },
    },
  });
  assert.deepEqual(policy.requiredApprovals, {
    logins: ['copilot-pull-request-reviewer[bot]', 'claude[bot]'],
    codeowners: {
      require: true,
      paths: ['**/*.go', 'helm/**'],
    },
  });
});

test('normalizeAutomergePolicy fails closed on invalid required-approvals', () => {
  assert.throws(
    () => normalizeAutomergePolicy({ 'required-approvals': 'copilot' }),
    /required-approvals must be a mapping/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'required-approvals': { logins: 'copilot-pull-request-reviewer[bot]' },
      }),
    /required-approvals\.logins must be an array/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'required-approvals': { logins: [''] },
      }),
    /non-empty login/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'required-approvals': {
          codeowners: { require: true, paths: ['helm/values-?.yaml'] },
        },
      }),
    /unsupported glob/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'required-approvals': { codeowners: { require: 'yes' } },
      }),
    /require must be a boolean/
  );
  assert.throws(
    () =>
      normalizeAutomergePolicy({
        'required-approvals': { teams: ['@elastic/team'] },
      }),
    /unknown key/
  );
});

test('requiresCodeownersEnforcement respects require flag and paths', () => {
  assert.equal(
    requiresCodeownersEnforcement(['main.go'], {
      require: false,
      paths: ['**/*.go'],
    }),
    false
  );
  assert.equal(
    requiresCodeownersEnforcement(['docs/README.md'], {
      require: true,
      paths: [],
    }),
    true
  );
  assert.equal(
    requiresCodeownersEnforcement(['docs/README.md'], {
      require: true,
      paths: ['**/*.go', 'helm/**'],
    }),
    false
  );
  assert.equal(
    requiresCodeownersEnforcement(['main.go'], {
      require: true,
      paths: ['**/*.go', 'helm/**'],
    }),
    true
  );
  assert.equal(
    requiresCodeownersEnforcement(['helm/values.yaml'], {
      require: true,
      paths: ['**/*.go', 'helm/**'],
    }),
    true
  );
  assert.equal(
    requiresCodeownersEnforcement([' docs/README.md'], {
      require: true,
      paths: ['docs/**'],
    }),
    true
  );
});
