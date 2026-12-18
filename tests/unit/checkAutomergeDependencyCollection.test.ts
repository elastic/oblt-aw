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

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { createRequire } = require('node:module');

const root = path.join(__dirname, '../..');
const rq = createRequire(path.join(root, 'package.json'));
rq('tsx/cjs/api').register();
const { run, splitFileNamesForGates } = rq(
  './scripts/obs/checkAutomergeDependencyCollection.ts'
);

function makeCore() {
  /** @type {string[]} */
  const infos = [];
  return {
    infos,
    info: (msg) => {
      infos.push(String(msg));
    },
  };
}

function makeGithub({
  headSha,
  baseSha = 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb',
  changedFiles = 1,
  files = [{ filename: 'README.md' }],
  headAfter,
  baseAfter,
}) {
  let getCount = 0;
  /** @type {any} */
  const github = {
    rest: {
      pulls: {
        listFiles: async () => ({ data: files }),
        get: async () => {
          getCount += 1;
          const sha = getCount === 1 ? headSha : headAfter || headSha;
          const base =
            getCount === 1 ? baseSha : baseAfter || baseSha;
          return {
            data: {
              changed_files: changedFiles,
              head: { sha },
              base: { sha: base },
            },
          };
        },
      },
      issues: {
        listComments: async () => ({ data: [] }),
        createComment: async () => ({ data: {} }),
        updateComment: async () => ({ data: {} }),
        deleteComment: async () => ({ data: {} }),
      },
    },
    paginate: async (endpoint) => {
      if (endpoint === github.rest.pulls.listFiles) {
        return files;
      }
      return [];
    },
  };
  return github;
}

const policyJson = JSON.stringify({
  paths: { allow: [], deny: [] },
  'trigger-labels': ['oblt-aw/ai/merge-ready'],
  forks: { mode: 'disabled', 'author-associations': [] },
  authors: { mode: 'allow-list', allow: [], 'author-associations': [] },
  'allowed-days-of-week': [],
  'label-actors': { allow: [] },
});

test('splitFileNamesForGates includes previous_filename for path policy', () => {
  const split = splitFileNamesForGates([
    { filename: 'b.txt', previous_filename: 'a.txt' },
  ]);
  assert.deepEqual(split.filenames, ['b.txt']);
  assert.deepEqual(split.pathPolicyNames, ['b.txt', 'a.txt']);
});

const ENABLED_WORKFLOWS_JSON = JSON.stringify([
  'obs:automerge',
  'obs:automerge:all-files',
]);

test('checkAutomergeDependencyCollection denies when expected head mismatches', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  const github = makeGithub({ headSha: head, files: [{ filename: 'README.md' }] });
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 1,
    core,
    enabledWorkflowsJson: ENABLED_WORKFLOWS_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: 'cccccccccccccccccccccccccccccccccccccccc',
  });
  assert.equal(result.allowed, false);
  assert.equal(result.validatedHeadSha, '');
  assert.match(core.infos.join('\n'), /!= expected/);
});

test('checkAutomergeDependencyCollection denies when head moves during listing', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  const moved = 'dddddddddddddddddddddddddddddddddddddddd';
  const github = makeGithub({
    headSha: head,
    headAfter: moved,
    files: [{ filename: 'README.md' }],
  });
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 2,
    core,
    enabledWorkflowsJson: ENABLED_WORKFLOWS_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: head,
  });
  assert.equal(result.allowed, false);
  assert.equal(result.validatedHeadSha, '');
  assert.match(core.infos.join('\n'), /head moved during collection/);
});

test('checkAutomergeDependencyCollection denies when base moves during listing', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  const base = 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb';
  const baseMoved = 'eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee';
  const github = makeGithub({
    headSha: head,
    baseSha: base,
    baseAfter: baseMoved,
    files: [{ filename: 'README.md' }],
  });
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 4,
    core,
    enabledWorkflowsJson: ENABLED_WORKFLOWS_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: head,
    expectedBaseSha: base,
  });
  assert.equal(result.allowed, false);
  assert.equal(result.validatedHeadSha, '');
  assert.match(core.infos.join('\n'), /base moved during collection/);
});

test('checkAutomergeDependencyCollection returns validatedHeadSha when allowed', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  const github = makeGithub({
    headSha: head,
    files: [{ filename: 'README.md' }],
  });
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 3,
    core,
    enabledWorkflowsJson: ENABLED_WORKFLOWS_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: head,
  });
  assert.equal(result.allowed, true);
  assert.equal(result.validatedHeadSha, head);
});

const GITHUB_ACTIONS_ENABLED_JSON = JSON.stringify([
  'obs:automerge',
  'obs:automerge:github-actions',
]);

const ALL_FILES_AND_ACTIONS_JSON = JSON.stringify([
  'obs:automerge',
  'obs:automerge:all-files',
  'obs:automerge:github-actions',
]);

test('run denies github-actions PR when hashicorp action-ref matches', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  /** @type {any[]} */
  const created = [];
  const files = [
    {
      filename: '.github/workflows/ci.yml',
      patch: '+    uses: hashicorp/setup-terraform@v3\n',
      status: 'modified',
    },
  ];
  const github = makeGithub({ headSha: head, files, changedFiles: 1 });
  github.rest.issues.createComment = async ({ body }) => {
    created.push(body);
    return { data: {} };
  };
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 10,
    core,
    enabledWorkflowsJson: GITHUB_ACTIONS_ENABLED_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: head,
  });
  assert.equal(result.allowed, false);
  assert.equal(result.validatedHeadSha, '');
  assert.equal(result.collectionId, 'github-actions');
  assert.match(created.join('\n'), /content-deny rule/);
  assert.match(created.join('\n'), /hashicorp\/setup-terraform/);
});

test('run allows github-actions PR when action-ref does not match deny rules', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  const files = [
    {
      filename: '.github/workflows/ci.yml',
      patch: '+    uses: actions/checkout@v4\n',
      status: 'modified',
    },
  ];
  const github = makeGithub({ headSha: head, files, changedFiles: 1 });
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 11,
    core,
    enabledWorkflowsJson: GITHUB_ACTIONS_ENABLED_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: head,
  });
  assert.equal(result.allowed, true);
  assert.equal(result.validatedHeadSha, head);
  assert.equal(result.collectionId, 'github-actions');
});

test('run denies when content-deny rules apply but patch is missing', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  /** @type {any[]} */
  const created = [];
  const files = [
    {
      filename: '.github/workflows/ci.yml',
      status: 'modified',
    },
  ];
  const github = makeGithub({ headSha: head, files, changedFiles: 1 });
  github.rest.issues.createComment = async ({ body }) => {
    created.push(body);
    return { data: {} };
  };
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 12,
    core,
    enabledWorkflowsJson: GITHUB_ACTIONS_ENABLED_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: head,
  });
  assert.equal(result.allowed, false);
  assert.equal(result.validatedHeadSha, '');
  assert.match(created.join('\n'), /content-deny/);
  assert.match(created.join('\n'), /could not be evaluated|patch missing|content-unavailable/);
});

test('run applies content deny under all-files when workflow subset matches', async () => {
  const head = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
  /** @type {any[]} */
  const created = [];
  const files = [
    {
      filename: '.github/workflows/ci.yml',
      patch: '+    uses: hashicorp/vault-action@v2\n',
      status: 'modified',
    },
    {
      filename: 'README.md',
      patch: '+docs\n',
      status: 'modified',
    },
  ];
  const github = makeGithub({ headSha: head, files, changedFiles: 2 });
  github.rest.issues.createComment = async ({ body }) => {
    created.push(body);
    return { data: {} };
  };
  const core = makeCore();
  const result = await run({
    github,
    context: { repo: { owner: 'elastic', repo: 'demo' } },
    prNumber: 13,
    core,
    enabledWorkflowsJson: ALL_FILES_AND_ACTIONS_JSON,
    orgKey: 'obs',
    policyJson,
    expectedHeadSha: head,
  });
  assert.equal(result.allowed, false);
  assert.equal(result.validatedHeadSha, '');
  assert.equal(result.collectionId, 'github-actions');
  assert.match(created.join('\n'), /content-deny rule/);
});
