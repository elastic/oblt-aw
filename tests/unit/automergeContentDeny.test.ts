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
  extractActionRefsFromPatch,
  evaluateContentDeny,
} = require('../../scripts/obs/automergeContentDeny.ts');

const HASHICORP_RULE = {
  id: 'hcsec-2026-64-hashicorp-actions',
  collections: ['github-actions'],
  match: { 'action-ref': ['hashicorp/*'] },
  reason: 'HCSEC-2026-64 temporary hold',
  until: '2026-12-31',
};

test('extractActionRefsFromPatch finds owner/name uses on added lines', () => {
  const patch = [
    '@@ -1,3 +1,4 @@',
    ' jobs:',
    '   build:',
    '-    uses: actions/checkout@v4',
    '+    uses: actions/checkout@v5',
    '+    uses: hashicorp/setup-terraform@v3',
    "+    uses: 'hashicorp/vault-action@v2'",
    '+    uses: ./local-action',
    '+    uses: docker://alpine:3.20',
  ].join('\n');
  assert.deepEqual(extractActionRefsFromPatch(patch).sort(), [
    'actions/checkout',
    'hashicorp/setup-terraform',
    'hashicorp/vault-action',
  ]);
});

test('evaluateContentDeny clears when no rules apply', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: '+    uses: actions/checkout@v4\n',
      },
    ],
    [HASHICORP_RULE],
    'python-dependencies'
  );
  assert.deepEqual(result, { status: 'clear' });
});

test('evaluateContentDeny denies matching action-ref glob', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+    uses: hashicorp/setup-terraform@v3',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE],
    'github-actions'
  );
  assert.equal(result.status, 'denied');
  assert.equal(result.hit.ruleId, HASHICORP_RULE.id);
  assert.equal(result.hit.actionRef, 'hashicorp/setup-terraform');
});

test('evaluateContentDeny misses non-matching action refs', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+    uses: actions/setup-node@v4',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE],
    'github-actions'
  );
  assert.deepEqual(result, { status: 'clear' });
});

test('evaluateContentDeny fails closed when patch is missing', () => {
  const result = evaluateContentDeny(
    [{ filename: '.github/workflows/ci.yml', status: 'modified' }],
    [HASHICORP_RULE],
    'github-actions'
  );
  assert.equal(result.status, 'unavailable');
  assert.equal(result.filename, '.github/workflows/ci.yml');
});

test('evaluateContentDeny skips removed files without patch', () => {
  const result = evaluateContentDeny(
    [
      { filename: '.github/workflows/old.yml', status: 'removed' },
      {
        filename: '.github/workflows/ci.yml',
        status: 'modified',
        patch: '+    uses: actions/checkout@v4\n',
      },
    ],
    [HASHICORP_RULE],
    'github-actions'
  );
  assert.deepEqual(result, { status: 'clear' });
});
