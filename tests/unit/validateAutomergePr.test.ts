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
  run,
  normalizePrAuthorLogin,
  isAllowedPrAuthor,
  policyAcceptsMemberAssociation,
  resolveVerifiedOrgMembership,
  VERIFY_GATE_COMMENT_MARKER,
  buildVerifyGateCommentBody,
  findVerifyGateComment,
} = require('../../scripts/obs/validateAutomergePr.ts');

function makeCore() {
  const infoMessages = [];
  return {
    core: { info: (msg) => infoMessages.push(msg) },
    infoMessages,
  };
}

const VAULT_LABEL_ACTOR = 'elastic-vault-github-plugin-prod[bot]';

function basePr(overrides = {}) {
  return {
    user: { login: 'dependabot[bot]' },
    labels: [{ name: 'oblt-aw/ai/merge-ready' }],
    draft: false,
    head: { sha: 'abc', repo: { full_name: 'elastic/r' }, ref: 'feat' },
    base: { repo: { full_name: 'elastic/r' }, ref: 'main' },
    ...overrides,
  };
}

/**
 * Default Vault-only label-actors gate needs a trusted timeline applier.
 * @param {object} prData
 * @param {{ timeline?: object[], triggerLabel?: string, issues?: object, orgs?: object, paginate?: Function }} [opts]
 */
function githubForPr(prData, opts = {}) {
  const triggerLabel = opts.triggerLabel || 'oblt-aw/ai/merge-ready';
  const events =
    opts.timeline ||
    [
      {
        event: 'labeled',
        label: { name: triggerLabel },
        actor: { login: VAULT_LABEL_ACTOR },
      },
    ];
  /** @type {Record<string, unknown>} */
  const rest = {
    pulls: { get: async () => ({ data: prData }) },
    issues: {
      listEventsForTimeline: {},
      ...(opts.issues || {}),
    },
  };
  if (opts.orgs) {
    rest.orgs = opts.orgs;
  }
  return {
    paginate: opts.paginate || (async () => events),
    rest,
  };
}

test('normalizePrAuthorLogin maps GraphQL app/ to REST bot login', () => {
  assert.equal(normalizePrAuthorLogin('app/dependabot'), 'dependabot[bot]');
  assert.equal(
    normalizePrAuthorLogin('app/elastic-renovate-prod'),
    'elastic-renovate-prod[bot]'
  );
  assert.equal(
    normalizePrAuthorLogin('app/elastic-vault-github-plugin-prod'),
    'elastic-vault-github-plugin-prod[bot]'
  );
  assert.equal(normalizePrAuthorLogin('app/github-actions'), 'github-actions[bot]');
  assert.equal(normalizePrAuthorLogin('dependabot[bot]'), 'dependabot[bot]');
  assert.equal(normalizePrAuthorLogin('Dependabot'), 'Dependabot');
  assert.equal(normalizePrAuthorLogin(''), '');
});

test('isAllowedPrAuthor uses allowed_pr_authors.json after normalize', () => {
  assert.equal(isAllowedPrAuthor('dependabot[bot]'), true);
  assert.equal(isAllowedPrAuthor('app/dependabot'), true);
  assert.equal(isAllowedPrAuthor('app/renovate'), true);
  assert.equal(isAllowedPrAuthor('elastic-renovate-prod[bot]'), true);
  assert.equal(isAllowedPrAuthor('app/elastic-renovate-prod'), true);
  assert.equal(isAllowedPrAuthor('app/other-bot'), false);
  assert.equal(isAllowedPrAuthor('human'), false);
});

test('validateAutomergePr returns not ok for invalid pr number', async () => {
  const { core } = makeCore();
  const r = await run({
    github: {},
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: NaN,
    core,
  });
  assert.equal(r.ok, false);
});

test('validateAutomergePr returns not ok when author not allowed', async () => {
  const { core } = makeCore();
  const github = {
    rest: {
      pulls: {
        get: async () => ({ data: basePr({ user: { login: 'human' } }) }),
      },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 1,
    core,
  });
  assert.equal(r.ok, false);
});

test('validateAutomergePr returns not ok without merge-ready label', async () => {
  const { core } = makeCore();
  const github = {
    rest: {
      pulls: {
        get: async () => ({ data: basePr({ labels: [{ name: 'other' }] }) }),
      },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 1,
    core,
  });
  assert.equal(r.ok, false);
  assert.equal(r.skipReason, 'missing_trigger_label');
});

test('validateAutomergePr does not post verify-gate comment when trigger label missing', async () => {
  const { core } = makeCore();
  /** @type {{ id: number, body: string, user: { login: string } }[]} */
  const comments = [
    {
      id: 77,
      body: `${VERIFY_GATE_COMMENT_MARKER}\n\n### Automerge skipped\n\nstale`,
      user: { login: 'github-actions[bot]' },
    },
  ];
  const github = {
    paginate: async () => comments.slice(),
    rest: {
      pulls: {
        get: async () => ({ data: basePr({ labels: [] }) }),
      },
      issues: {
        listComments: async () => ({ data: comments }),
        createComment: async () => {
          throw new Error('should not create verify-gate comment');
        },
        updateComment: async () => {
          throw new Error('should not update verify-gate comment');
        },
        deleteComment: async ({ comment_id }) => {
          const idx = comments.findIndex((c) => c.id === comment_id);
          if (idx >= 0) {
            comments.splice(idx, 1);
          }
        },
      },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 9,
    core,
  });
  assert.equal(r.ok, false);
  assert.equal(r.skipReason, 'missing_trigger_label');
  assert.equal(comments.length, 0);
});

test('validateAutomergePr does not post verify-gate comment when unlabeled even if author blocked', async () => {
  const { core } = makeCore();
  /** @type {{ id: number, body: string, user: { login: string } }[]} */
  const comments = [
    {
      id: 88,
      body: `${VERIFY_GATE_COMMENT_MARKER}\n\n### Automerge skipped\n\nstale`,
      user: { login: 'github-actions[bot]' },
    },
  ];
  const github = {
    paginate: async () => comments.slice(),
    rest: {
      pulls: {
        get: async () => ({
          data: basePr({
            labels: [],
            user: { login: 'LikeTheSalad' },
            author_association: 'MEMBER',
          }),
        }),
      },
      issues: {
        listComments: async () => ({ data: comments }),
        createComment: async () => {
          throw new Error('should not create verify-gate comment');
        },
        updateComment: async () => {
          throw new Error('should not update verify-gate comment');
        },
        deleteComment: async ({ comment_id }) => {
          const idx = comments.findIndex((c) => c.id === comment_id);
          if (idx >= 0) {
            comments.splice(idx, 1);
          }
        },
      },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 1015,
    core,
    policy: {
      authors: {
        mode: 'allow-list',
        'allow-list': [],
      },
    },
  });
  assert.equal(r.ok, false);
  assert.equal(r.skipReason, 'missing_trigger_label');
  assert.equal(comments.length, 0);
});

test('validateAutomergePr returns not ok for draft, fork, or same ref', async () => {
  const { core } = makeCore();
  const cases = [
    {
      data: basePr({ draft: true }),
      skipReason: 'draft',
    },
    {
      data: basePr({
        head: { sha: 'a', repo: { full_name: 'fork/r' }, ref: 'f' },
      }),
      skipReason: 'fork_excluded',
    },
    {
      data: basePr({
        head: {
          sha: 'a',
          repo: { full_name: 'elastic/r' },
          ref: 'main',
        },
        base: { repo: { full_name: 'elastic/r' }, ref: 'main' },
      }),
      skipReason: 'head_equals_base',
    },
  ];
  for (const { data, skipReason } of cases) {
    const r = await run({
      github: githubForPr(data),
      context: { repo: { owner: 'elastic', repo: 'r' } },
      prNumber: 9,
      core,
    });
    assert.equal(r.ok, false);
    assert.equal(r.skipReason, skipReason);
  }
});

test('validateAutomergePr returns ok when all gates pass', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(basePr()),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 42,
    core,
  });
  assert.equal(r.ok, true);
  assert.deepEqual(r.labelActorsAllow, [VAULT_LABEL_ACTOR]);
});

test('validateAutomergePr allows GraphQL app/dependabot via normalize', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(basePr({ user: { login: 'app/dependabot' } })),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 1115,
    core,
  });
  assert.equal(r.ok, true);
});

test('validateAutomergePr allows elastic-renovate-prod[bot]', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(
      basePr({ user: { login: 'elastic-renovate-prod[bot]' } })
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 6,
    core,
  });
  assert.equal(r.ok, true);
});

test('validateAutomergePr allows elastic-vault-github-plugin-prod[bot]', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(
      basePr({ user: { login: 'elastic-vault-github-plugin-prod[bot]' } })
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 7,
    core,
  });
  assert.equal(r.ok, true);
});

test('validateAutomergePr allows github-actions[bot] when shared-token-policy is set', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(basePr({ user: { login: 'github-actions[bot]' } })),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 8,
    core,
    sharedTokenPolicy: 'token-policy-example',
  });
  assert.equal(r.ok, true);
});

test('validateAutomergePr rejects github-actions[bot] when shared-token-policy is empty', async () => {
  const { core, infoMessages } = makeCore();
  const github = {
    rest: {
      pulls: {
        get: async () => ({ data: basePr({ user: { login: 'github-actions[bot]' } }) }),
      },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 8,
    core,
    sharedTokenPolicy: '',
  });
  assert.equal(r.ok, false);
  assert.match(infoMessages.join('\n'), /shared-token-policy/);
});

test('validateAutomergePr allows custom trigger label from policy', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(
      basePr({ labels: [{ name: 'nightshift:risk-low' }] }),
      { triggerLabel: 'nightshift:risk-low' }
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 20,
    core,
    policy: {
      'trigger-labels': ['nightshift:risk-low'],
    },
  });
  assert.equal(r.ok, true);
});

test('validateAutomergePr accepts trusted label actor from timeline', async () => {
  const { core } = makeCore();
  const github = {
    paginate: async () => [
      {
        event: 'labeled',
        label: { name: 'nightshift:risk-low' },
        actor: { login: 'nightshift-bot[bot]' },
      },
    ],
    rest: {
      pulls: {
        get: async () => ({
          data: basePr({
            labels: [{ name: 'nightshift:risk-low' }],
          }),
        }),
      },
      issues: { listEventsForTimeline: {} },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 30,
    core,
    policy: {
      'trigger-labels': ['nightshift:risk-low'],
      'label-actors': { allow: ['nightshift-bot[bot]'] },
    },
  });
  assert.equal(r.ok, true);
  assert.ok(r.labelActorsAllow.includes('elastic-vault-github-plugin-prod[bot]'));
});

test('validateAutomergePr rejects untrusted label actor', async () => {
  const { core, infoMessages } = makeCore();
  const github = {
    paginate: async () => [
      {
        event: 'labeled',
        label: { name: 'oblt-aw/ai/merge-ready' },
        actor: { login: 'random-triager' },
      },
    ],
    rest: {
      pulls: {
        get: async () => ({ data: basePr() }),
      },
      issues: { listEventsForTimeline: {} },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 31,
    core,
    policy: {
      'label-actors': { allow: [] },
    },
  });
  assert.equal(r.ok, false);
  assert.match(infoMessages.join('\n'), /allowed actor/);
});

test('validateAutomergePr fails closed when timeline cannot be read', async () => {
  const { core, infoMessages } = makeCore();
  const github = {
    paginate: async () => {
      throw new Error('timeline boom');
    },
    rest: {
      pulls: {
        get: async () => ({ data: basePr() }),
      },
      issues: { listEventsForTimeline: {} },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 32,
    core,
    policy: {
      'label-actors': { allow: ['nightshift-bot[bot]'] },
    },
  });
  assert.equal(r.ok, false);
  assert.match(infoMessages.join('\n'), /timeline/);
});

test('validateAutomergePr rejects when latest reapply is untrusted after trusted history', async () => {
  const { core, infoMessages } = makeCore();
  const label = 'oblt-aw/ai/merge-ready';
  const github = {
    paginate: async () => [
      {
        event: 'labeled',
        label: { name: label },
        actor: { login: 'nightshift-bot[bot]' },
      },
      {
        event: 'unlabeled',
        label: { name: label },
        actor: { login: 'nightshift-bot[bot]' },
      },
      {
        event: 'labeled',
        label: { name: label },
        actor: { login: 'random-triager' },
      },
    ],
    rest: {
      pulls: {
        get: async () => ({ data: basePr() }),
      },
      issues: { listEventsForTimeline: {} },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 33,
    core,
    policy: {
      'label-actors': { allow: ['nightshift-bot[bot]'] },
    },
  });
  assert.equal(r.ok, false);
  assert.match(infoMessages.join('\n'), /allowed actor/);
});

test('validateAutomergePr accepts when latest reapply is trusted after untrusted history', async () => {
  const { core } = makeCore();
  const label = 'oblt-aw/ai/merge-ready';
  const github = {
    // Simulate octokit.paginate flattening two timeline pages.
    paginate: async () => [
      {
        event: 'labeled',
        label: { name: label },
        actor: { login: 'random-triager' },
      },
      {
        event: 'unlabeled',
        label: { name: label },
        actor: { login: 'random-triager' },
      },
      {
        event: 'labeled',
        label: { name: label },
        actor: { login: 'nightshift-bot[bot]' },
      },
    ],
    rest: {
      pulls: {
        get: async () => ({ data: basePr() }),
      },
      issues: { listEventsForTimeline: {} },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 34,
    core,
    policy: {
      'label-actors': { allow: ['nightshift-bot[bot]'] },
    },
  });
  assert.equal(r.ok, true);
});

test('validateAutomergePr allows MEMBER fork when forks.mode is author-association', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(
      basePr({
        author_association: 'MEMBER',
        head: { sha: 'a', repo: { full_name: 'alice/r' }, ref: 'feat' },
        base: { repo: { full_name: 'elastic/r' }, ref: 'main' },
      })
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 21,
    core,
    policy: {
      forks: {
        mode: 'author-association',
        'author-associations': ['MEMBER', 'OWNER'],
      },
    },
  });
  assert.equal(r.ok, true);
});

test('validateAutomergePr allows MEMBER author when authors.mode is author-association', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(
      basePr({
        user: { login: 'elastic-engineer' },
        author_association: 'MEMBER',
      }),
      {
        orgs: {
          checkMembershipForUser: async () => {
            throw new Error('should not call membership when already MEMBER');
          },
        },
      }
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 22,
    core,
    policy: {
      authors: {
        mode: 'author-association',
        'author-associations': ['MEMBER', 'OWNER'],
      },
    },
  });
  assert.equal(r.ok, true);
});

test('policyAcceptsMemberAssociation detects MEMBER in authors or forks gates', () => {
  assert.equal(policyAcceptsMemberAssociation({}), false);
  assert.equal(
    policyAcceptsMemberAssociation({
      authors: { mode: 'allow-list', authorAssociations: ['MEMBER'] },
    }),
    false
  );
  assert.equal(
    policyAcceptsMemberAssociation({
      authors: {
        mode: 'author-association',
        authorAssociations: ['OWNER'],
      },
    }),
    false
  );
  assert.equal(
    policyAcceptsMemberAssociation({
      authors: {
        mode: 'author-association',
        authorAssociations: ['MEMBER', 'OWNER'],
      },
    }),
    true
  );
  assert.equal(
    policyAcceptsMemberAssociation({
      forks: {
        mode: 'author-association',
        authorAssociations: ['MEMBER'],
      },
    }),
    true
  );
});

test('resolveVerifiedOrgMembership is true when org member', async () => {
  const { core, infoMessages } = makeCore();
  const github = {
    rest: {
      orgs: {
        checkMembershipForUser: async () => ({}),
      },
    },
  };
  const verified = await resolveVerifiedOrgMembership(github, {
    org: 'elastic',
    username: 'syscl',
    reportedAssociation: 'CONTRIBUTOR',
    policy: {
      authors: {
        mode: 'author-association',
        authorAssociations: ['MEMBER', 'OWNER'],
      },
    },
    core,
    prNumber: 529,
  });
  assert.equal(verified, true);
  assert.ok(infoMessages.some((msg) => msg.includes('verified org membership')));
});

test('resolveVerifiedOrgMembership is false when not an org member', async () => {
  const { core } = makeCore();
  const err = Object.assign(new Error('Not Found'), { status: 404 });
  const github = {
    rest: {
      orgs: {
        checkMembershipForUser: async () => {
          throw err;
        },
      },
    },
  };
  const verified = await resolveVerifiedOrgMembership(github, {
    org: 'elastic',
    username: 'outsider',
    reportedAssociation: 'CONTRIBUTOR',
    policy: {
      authors: {
        mode: 'author-association',
        authorAssociations: ['MEMBER'],
      },
    },
    core,
    prNumber: 1,
  });
  assert.equal(verified, false);
});

test('resolveVerifiedOrgMembership is false when membership API denied', async () => {
  const { core, infoMessages } = makeCore();
  const err = Object.assign(new Error('Forbidden'), { status: 403 });
  const github = {
    rest: {
      orgs: {
        checkMembershipForUser: async () => {
          throw err;
        },
      },
    },
  };
  const verified = await resolveVerifiedOrgMembership(github, {
    org: 'elastic',
    username: 'syscl',
    reportedAssociation: 'CONTRIBUTOR',
    policy: {
      authors: {
        mode: 'author-association',
        authorAssociations: ['MEMBER'],
      },
    },
    core,
    prNumber: 2,
  });
  assert.equal(verified, false);
  assert.ok(
    infoMessages.some((msg) => msg.includes('org membership check unavailable'))
  );
});

test('validateAutomergePr allows private org member reported as CONTRIBUTOR', async () => {
  const { core, infoMessages } = makeCore();
  const r = await run({
    github: githubForPr(
      basePr({
        user: { login: 'syscl' },
        author_association: 'CONTRIBUTOR',
        head: { sha: 'abc123', repo: { full_name: 'elastic/r' }, ref: 'feat' },
      }),
      {
        orgs: {
          checkMembershipForUser: async ({ org, username }) => {
            assert.equal(org, 'elastic');
            assert.equal(username, 'syscl');
            return {};
          },
        },
      }
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 529,
    core,
    policy: {
      authors: {
        mode: 'author-association',
        'author-associations': ['MEMBER', 'OWNER'],
      },
    },
  });
  assert.equal(r.ok, true);
  assert.equal(r.verifiedOrgMember, true);
  assert.equal(r.reportedAuthorAssociation, 'CONTRIBUTOR');
  assert.equal(r.authorLogin, 'syscl');
  assert.equal(r.headSha, 'abc123');
  assert.ok(infoMessages.some((msg) => msg.includes('verified org membership')));
});

test('validateAutomergePr mixed authors COLLABORATOR + forks MEMBER keeps same-repo collaborator', async () => {
  const { core } = makeCore();
  let membershipCalls = 0;
  const r = await run({
    github: githubForPr(
      basePr({
        user: { login: 'collab-member' },
        author_association: 'COLLABORATOR',
      }),
      {
        orgs: {
          checkMembershipForUser: async () => {
            membershipCalls += 1;
            return {};
          },
        },
      }
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 700,
    core,
    policy: {
      authors: {
        mode: 'author-association',
        'author-associations': ['COLLABORATOR'],
      },
      forks: {
        mode: 'author-association',
        'author-associations': ['MEMBER'],
      },
    },
  });
  assert.equal(r.ok, true);
  assert.equal(r.reportedAuthorAssociation, 'COLLABORATOR');
  assert.equal(r.verifiedOrgMember, true);
  assert.equal(membershipCalls, 1);
});

test('validateAutomergePr still rejects untrusted fork under author-association policy', async () => {
  const { core } = makeCore();
  const data = basePr({
    author_association: 'NONE',
    head: { sha: 'a', repo: { full_name: 'outsider/r' }, ref: 'feat' },
    base: { repo: { full_name: 'elastic/r' }, ref: 'main' },
  });
  const r = await run({
    github: githubForPr(data),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 23,
    core,
    policy: {
      forks: {
        mode: 'author-association',
        'author-associations': ['MEMBER', 'OWNER'],
      },
    },
  });
  assert.equal(r.ok, false);
  assert.equal(r.skipReason, 'fork_excluded');
});

test('validateAutomergePr soft-defers disallowed UTC weekday (ok true, weekdayOk false)', async () => {
  const { core, infoMessages } = makeCore();
  const r = await run({
    github: githubForPr(basePr()),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 77,
    core,
    policy: {
      'allowed-days-of-week': ['monday', 'tuesday', 'wednesday', 'thursday'],
    },
    now: new Date('2026-11-20T12:00:00Z'), // Friday UTC
  });
  assert.equal(r.ok, true);
  assert.equal(r.weekdayOk, false);
  assert.deepEqual(r.allowedDaysOfWeek, [
    'monday',
    'tuesday',
    'wednesday',
    'thursday',
  ]);
  assert.ok(
    infoMessages.some((msg) => msg.includes("UTC weekday 'friday'")),
    infoMessages.join('\n')
  );
});

test('validateAutomergePr surfaces wait-for-enabled-automerge without blocking approve', async () => {
  const { core, infoMessages } = makeCore();
  const r = await run({
    github: githubForPr(basePr()),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 79,
    core,
    policy: {
      'wait-for-enabled-automerge': true,
    },
  });
  assert.equal(r.ok, true);
  assert.equal(r.waitForEnabledAutomerge, true);
  assert.ok(
    infoMessages.some((msg) => msg.includes('wait-for-enabled-automerge')),
    infoMessages.join('\n')
  );
});

test('validateAutomergePr allows listed UTC weekday', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(basePr()),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 78,
    core,
    policy: {
      'allowed-days-of-week': ['monday', 'tuesday', 'wednesday', 'thursday'],
    },
    now: new Date('2026-11-16T12:00:00Z'), // Monday UTC
  });
  assert.equal(r.ok, true);
  assert.equal(r.weekdayOk, true);
});

test('validateAutomergePr treats empty allowed-days-of-week as unrestricted', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(basePr()),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 79,
    core,
    policy: { 'allowed-days-of-week': [] },
    now: new Date('2026-11-20T12:00:00Z'), // Friday UTC
  });
  assert.equal(r.ok, true);
  assert.equal(r.weekdayOk, true);
});

test('validateAutomergePr fails closed on malformed allowed-days-of-week', async () => {
  const { core, infoMessages } = makeCore();
  const github = {
    rest: {
      pulls: { get: async () => ({ data: basePr() }) },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 80,
    core,
    policy: { 'allowed-days-of-week': ['monady'] },
  });
  assert.equal(r.ok, false);
  assert.equal(r.weekdayOk, false);
  assert.ok(
    infoMessages.some((msg) => msg.includes('invalid consumer policy')),
    infoMessages.join('\n')
  );
});

test('buildVerifyGateCommentBody includes marker and reason', () => {
  const body = buildVerifyGateCommentBody(
    'Automerge skipped this pull request because it is still a draft.',
    'Mark the pull request ready for review, or merge it manually.'
  );
  assert.ok(body.includes(VERIFY_GATE_COMMENT_MARKER));
  assert.ok(body.includes('### Automerge skipped'));
  assert.ok(body.includes('still a draft'));
});

test('validateAutomergePr posts verify-gate comment when author blocked', async () => {
  const { core } = makeCore();
  /** @type {{ id: number, body: string, user: { login: string } }[]} */
  const comments = [];
  let nextId = 1;
  const github = {
    paginate: async () => comments.slice(),
    rest: {
      pulls: {
        get: async () => ({
          data: basePr({
            user: { login: 'human' },
            author_association: 'CONTRIBUTOR',
          }),
        }),
      },
      issues: {
        listComments: async () => ({ data: comments }),
        createComment: async ({ body }) => {
          const created = {
            id: nextId++,
            body,
            user: { login: 'github-actions[bot]' },
          };
          comments.push(created);
          return { data: created };
        },
        updateComment: async ({ comment_id, body }) => {
          const existing = comments.find((c) => c.id === comment_id);
          if (existing) {
            existing.body = body;
          }
          return { data: existing };
        },
        deleteComment: async ({ comment_id }) => {
          const idx = comments.findIndex((c) => c.id === comment_id);
          if (idx >= 0) {
            comments.splice(idx, 1);
          }
        },
      },
    },
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 536,
    core,
    policy: {
      authors: {
        mode: 'author-association',
        'author-associations': ['MEMBER', 'OWNER'],
      },
      'trigger-labels': ['oblt-aw/ai/merge-ready'],
    },
  });
  assert.equal(r.ok, false);
  assert.equal(r.skipReason, 'author_not_allowed');
  assert.equal(comments.length, 1);
  assert.ok(comments[0].body.includes(VERIFY_GATE_COMMENT_MARKER));
  assert.ok(comments[0].body.includes('association `CONTRIBUTOR`'));
  assert.ok(comments[0].body.includes('members: read'));
});

test('validateAutomergePr removes verify-gate comment when validation passes', async () => {
  const { core } = makeCore();
  /** @type {{ id: number, body: string, user: { login: string } }[]} */
  const comments = [
    {
      id: 99,
      body: `${VERIFY_GATE_COMMENT_MARKER}\n\n### Automerge skipped\n\nold`,
      user: { login: 'github-actions[bot]' },
    },
  ];
  /** @type {any} */
  const github = {
    rest: {
      pulls: { get: async () => ({ data: basePr() }) },
      issues: {
        listEventsForTimeline: {},
        listComments: async () => ({ data: comments }),
        createComment: async () => {
          throw new Error('should not create');
        },
        updateComment: async () => {
          throw new Error('should not update');
        },
        deleteComment: async ({ comment_id }) => {
          const idx = comments.findIndex((c) => c.id === comment_id);
          if (idx >= 0) {
            comments.splice(idx, 1);
          }
        },
      },
    },
  };
  github.paginate = async (fn) => {
    if (fn === github.rest.issues.listEventsForTimeline) {
      return [
        {
          event: 'labeled',
          label: { name: 'oblt-aw/ai/merge-ready' },
          actor: { login: VAULT_LABEL_ACTOR },
        },
      ];
    }
    return comments.slice();
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 42,
    core,
  });
  assert.equal(r.ok, true);
  assert.equal(comments.length, 0);
});

test('findVerifyGateComment ignores human comments that quote the marker', async () => {
  /** @type {{ id: number, body: string, user: { login: string } }[]} */
  const comments = [
    {
      id: 1,
      body: `${VERIFY_GATE_COMMENT_MARKER}\n\nhuman troubleshooting note`,
      user: { login: 'human-debugger' },
    },
    {
      id: 2,
      body: `${VERIFY_GATE_COMMENT_MARKER}\n\n### Automerge skipped\n\nbot`,
      user: { login: 'github-actions[bot]' },
    },
  ];
  const github = {
    paginate: async () => comments.slice(),
    rest: { issues: { listComments: async () => ({ data: comments }) } },
  };
  const found = await findVerifyGateComment(github, 'elastic', 'r', 1);
  assert.equal(found?.id, 2);
});

test('validateAutomergePr leaves human marker quote untouched when removing bot gate comment', async () => {
  const { core } = makeCore();
  /** @type {{ id: number, body: string, user: { login: string } }[]} */
  const comments = [
    {
      id: 1,
      body: `${VERIFY_GATE_COMMENT_MARKER}\n\nhuman quote of the marker`,
      user: { login: 'human-debugger' },
    },
    {
      id: 2,
      body: `${VERIFY_GATE_COMMENT_MARKER}\n\n### Automerge skipped\n\nold`,
      user: { login: 'elastic-vault-github-plugin-prod[bot]' },
    },
  ];
  /** @type {any} */
  const github = {
    rest: {
      pulls: { get: async () => ({ data: basePr() }) },
      issues: {
        listEventsForTimeline: {},
        listComments: async () => ({ data: comments }),
        createComment: async () => {
          throw new Error('should not create');
        },
        updateComment: async () => {
          throw new Error('should not update');
        },
        deleteComment: async ({ comment_id }) => {
          const idx = comments.findIndex((c) => c.id === comment_id);
          if (idx >= 0) {
            comments.splice(idx, 1);
          }
        },
      },
    },
  };
  github.paginate = async (fn) => {
    if (fn === github.rest.issues.listEventsForTimeline) {
      return [
        {
          event: 'labeled',
          label: { name: 'oblt-aw/ai/merge-ready' },
          actor: { login: VAULT_LABEL_ACTOR },
        },
      ];
    }
    return comments.slice();
  };
  const r = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 43,
    core,
  });
  assert.equal(r.ok, true);
  assert.equal(comments.length, 1);
  assert.equal(comments[0].id, 1);
  assert.equal(comments[0].user.login, 'human-debugger');
});

test('validateAutomergePr resolves merge-method from policy rules', async () => {
  const { core, infoMessages } = makeCore();
  const r = await run({
    github: githubForPr(
      basePr({
        title: 'Sync main into staging',
        head: {
          sha: 'abc',
          repo: { full_name: 'elastic/r' },
          ref: 'sync/main-into-staging',
        },
        base: { repo: { full_name: 'elastic/r' }, ref: 'staging' },
      })
    ),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 91,
    core,
    policy: {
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
        ],
      },
    },
  });
  assert.equal(r.ok, true);
  assert.equal(r.mergeMethod, 'merge');
  assert.ok(
    infoMessages.some((msg) => msg.includes('merge-method=merge')),
    infoMessages.join('\n')
  );
});

test('validateAutomergePr defaults merge-method to squash', async () => {
  const { core } = makeCore();
  const r = await run({
    github: githubForPr(basePr()),
    context: { repo: { owner: 'elastic', repo: 'r' } },
    prNumber: 92,
    core,
  });
  assert.equal(r.ok, true);
  assert.equal(r.mergeMethod, 'squash');
});

test('validateAutomergePr fallback without automergePolicy rejects untrusted actors', async () => {
  const Module = require('node:module');
  const originalLoad = Module._load;
  const clearRelated = () => {
    for (const key of Object.keys(require.cache)) {
      if (
        key.includes('automergePolicy') ||
        key.includes('validateAutomergePr')
      ) {
        delete require.cache[key];
      }
    }
  };

  Module._load = function loadWithoutPolicy(request, parent, isMain) {
    if (String(request).includes('automergePolicy')) {
      const err = new Error(`Cannot find module '${request}'`);
      err.code = 'MODULE_NOT_FOUND';
      throw err;
    }
    return originalLoad.call(this, request, parent, isMain);
  };

  try {
    clearRelated();
    const isolated = require('../../scripts/obs/validateAutomergePr.ts');
    assert.equal(
      isolated.DEFAULT_TRUSTED_LABEL_ACTOR,
      'elastic-vault-github-plugin-prod[bot]'
    );

    let timelineCalls = 0;
    const humanTimeline = [
      {
        event: 'labeled',
        label: { name: 'oblt-aw/ai/merge-ready' },
        actor: { login: 'human-reviewer' },
      },
    ];
    const ghaTimeline = [
      {
        event: 'labeled',
        label: { name: 'oblt-aw/ai/merge-ready' },
        actor: { login: 'github-actions[bot]' },
      },
    ];
    const vaultTimeline = [
      {
        event: 'labeled',
        label: { name: 'oblt-aw/ai/merge-ready' },
        actor: { login: 'elastic-vault-github-plugin-prod[bot]' },
      },
    ];

    const runIsolated = async (timeline) => {
      const { core } = makeCore();
      return isolated.run({
        github: {
          paginate: async () => {
            timelineCalls += 1;
            return timeline;
          },
          rest: {
            pulls: { get: async () => ({ data: basePr() }) },
            issues: { listEventsForTimeline: {} },
          },
        },
        context: { repo: { owner: 'elastic', repo: 'r' } },
        prNumber: 880,
        core,
      });
    };

    const rejectedHuman = await runIsolated(humanTimeline);
    assert.equal(rejectedHuman.ok, false);
    assert.equal(rejectedHuman.skipReason, 'untrusted_label_actor');
    assert.deepEqual(rejectedHuman.labelActorsAllow, [
      'elastic-vault-github-plugin-prod[bot]',
    ]);

    const rejectedGha = await runIsolated(ghaTimeline);
    assert.equal(rejectedGha.ok, false);
    assert.equal(rejectedGha.skipReason, 'untrusted_label_actor');

    const acceptedVault = await runIsolated(vaultTimeline);
    assert.equal(acceptedVault.ok, true);
    assert.equal(timelineCalls, 3);
  } finally {
    Module._load = originalLoad;
    clearRelated();
    // Restore the sibling-loaded module for any later tests in this file.
    require('../../scripts/obs/validateAutomergePr.ts');
  }
});
