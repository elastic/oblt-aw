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
  applyFleetOverlays,
  normalizeActionRefForMatch,
} = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');

const HASHICORP_RULE = {
  id: 'hcsec-2026-64-hashicorp-actions',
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
  const { refs, unparseable } = extractActionRefsFromPatch(patch);
  assert.equal(unparseable, null);
  assert.deepEqual(refs.sort(), [
    'actions/checkout',
    'hashicorp/setup-terraform',
    'hashicorp/vault-action',
  ]);
});

test('extractActionRefsFromPatch ignores unchanged context uses lines', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1,4 +1,4 @@',
      '     steps:',
      '       - uses: hashicorp/setup-terraform@v3',
      '-      - uses: actions/checkout@v4',
      '+      - uses: actions/checkout@v5',
    ].join('\n')
  );
  assert.equal(unparseable, null);
  assert.deepEqual(refs, ['actions/checkout']);
});

test('extractActionRefsFromPatch marks unsupported uses forms unparseable', () => {
  const patch = [
    '@@ -1 +1 @@',
    '+    uses: >-',
    '+      hashicorp/setup-terraform@v3',
  ].join('\n');
  const { unparseable } = extractActionRefsFromPatch(patch);
  assert.ok(unparseable);
  assert.match(unparseable.detail, /unsupported uses form/);
});

test('extractActionRefsFromPatch decodes quoted unicode escapes in uses', () => {
  for (const escaped of [
    'hashicorp\\u002fsetup-terraform@v3',
    'hashicorp\\x2fsetup-terraform@v3',
    'hashicorp\\U0000002fsetup-terraform@v3',
  ]) {
    const patch = ['@@ -1 +1 @@', `+    uses: "${escaped}"`].join('\n');
    const { refs, unparseable } = extractActionRefsFromPatch(patch);
    assert.equal(unparseable, null, escaped);
    assert.deepEqual(refs, ['hashicorp/setup-terraform'], escaped);
  }
});

test('extractActionRefsFromPatch fails closed on YAML aliases and nested flow uses', () => {
  const alias = extractActionRefsFromPatch(
    ['@@ -1 +1 @@', '+    uses: *terraform'].join('\n')
  );
  assert.ok(alias.unparseable);
  assert.match(alias.unparseable.detail, /unsupported uses form/);

  const nested = extractActionRefsFromPatch(
    [
      '@@ -1 +1 @@',
      '+    steps: [{uses: hashicorp/setup-terraform@v3}]',
    ].join('\n')
  );
  assert.ok(nested.unparseable);
  assert.match(nested.unparseable.detail, /unsupported uses form/);
});

test('extractActionRefsFromPatch fails closed on escaped uses mapping keys', () => {
  const { unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1 +1 @@',
      '+    steps: [{"\\u0075ses":"hashicorp/setup-terraform@v3"}]',
    ].join('\n')
  );
  assert.ok(unparseable);
  assert.match(unparseable.detail, /unsupported uses form/);
});

test('extractActionRefsFromPatch fails closed on mid-key escapes in mapping keys', () => {
  const { unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1 +1 @@',
      '+    steps: [{"u\\u0073es": "hashicorp/setup-terraform@v3"}]',
    ].join('\n')
  );
  assert.ok(unparseable);
  assert.match(unparseable.detail, /unsupported uses form/);
});

test('extractActionRefsFromPatch extracts action refs from YAML anchors', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1 +1 @@',
      '+    TERRAFORM_ACTION: &terraform hashicorp/setup-terraform@v3',
    ].join('\n')
  );
  assert.equal(unparseable, null);
  assert.deepEqual(refs, ['hashicorp/setup-terraform']);
});

test('extractActionRefsFromPatch extracts digit-prefixed YAML anchor names', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1 +1 @@',
      '+    TERRAFORM_ACTION: &1 hashicorp/setup-terraform@v3',
    ].join('\n')
  );
  assert.equal(unparseable, null);
  assert.deepEqual(refs, ['hashicorp/setup-terraform']);
});

test('extractActionRefsFromPatch extracts dotted YAML anchor names', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1 +1 @@',
      '+    TERRAFORM_ACTION: &terraform.action hashicorp/setup-terraform@v3',
    ].join('\n')
  );
  assert.equal(unparseable, null);
  assert.deepEqual(refs, ['hashicorp/setup-terraform']);
});

test('extractActionRefsFromPatch extracts every YAML anchor on a line', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1 +1 @@',
      '+    env: { CHECKOUT_ACTION: &checkout actions/checkout@v4, TERRAFORM_ACTION: &terraform hashicorp/setup-terraform@v3 }',
    ].join('\n')
  );
  assert.equal(unparseable, null);
  assert.deepEqual(refs, [
    'actions/checkout',
    'hashicorp/setup-terraform',
  ]);
});

test('evaluateContentDeny denies when only a YAML action anchor changes', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+    TERRAFORM_ACTION: &terraform hashicorp/setup-terraform@v3',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'denied');
  assert.equal(result.hit.actionRef, 'hashicorp/setup-terraform');
});

test('evaluateContentDeny denies digit-prefixed YAML action anchors', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+    TERRAFORM_ACTION: &1 hashicorp/setup-terraform@v3',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'denied');
  assert.equal(result.hit.actionRef, 'hashicorp/setup-terraform');
});

test('evaluateContentDeny denies dotted YAML action anchors', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+    TERRAFORM_ACTION: &terraform.action hashicorp/setup-terraform@v3',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'denied');
  assert.equal(result.hit.actionRef, 'hashicorp/setup-terraform');
});

test('evaluateContentDeny denies a later YAML anchor when an earlier one is allowed', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+    env: { CHECKOUT_ACTION: &checkout actions/checkout@v4, TERRAFORM_ACTION: &terraform hashicorp/setup-terraform@v3 }',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'denied');
  assert.equal(result.hit.actionRef, 'hashicorp/setup-terraform');
});

test('evaluateContentDeny denies after quoted unicode-escaped action ref', () => {
  for (const escaped of [
    'hashicorp\\u002fsetup-terraform@v3',
    'hashicorp\\x2fsetup-terraform@v3',
    'hashicorp\\U0000002fsetup-terraform@v3',
  ]) {
    const result = evaluateContentDeny(
      [
        {
          filename: '.github/workflows/ci.yml',
          patch: ['@@ -1 +1 @@', `+    uses: "${escaped}"`].join('\n'),
        },
      ],
      [HASHICORP_RULE]
    );
    assert.equal(result.status, 'denied', escaped);
    assert.equal(result.hit.actionRef, 'hashicorp/setup-terraform', escaped);
  }
});

test('normalizeActionRefForMatch lowercases owner and repository only', () => {
  assert.equal(
    normalizeActionRefForMatch('HashiCorp/Setup-Terraform'),
    'hashicorp/setup-terraform'
  );
  assert.equal(
    normalizeActionRefForMatch('Owner/Repo/NestedPath'),
    'owner/repo/NestedPath'
  );
});

test('evaluateContentDeny clears when no rules apply', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: '+    uses: actions/checkout@v4\n',
      },
    ],
    []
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
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'denied');
  assert.equal(result.hit.ruleId, HASHICORP_RULE.id);
  assert.equal(result.hit.actionRef, 'hashicorp/setup-terraform');
});

test('evaluateContentDeny matches action refs case-insensitively', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+    uses: HashiCorp/setup-terraform@v3',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'denied');
  assert.equal(result.hit.actionRef, 'HashiCorp/setup-terraform');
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
    [HASHICORP_RULE]
  );
  assert.deepEqual(result, { status: 'clear' });
});

test('evaluateContentDeny clears checkout-only bump with unchanged denied action in context', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1,4 +1,4 @@',
          '     steps:',
          '       - uses: hashicorp/setup-terraform@v3',
          '-      - uses: actions/checkout@v4',
          '+      - uses: actions/checkout@v5',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.deepEqual(result, { status: 'clear' });
});

test('evaluateContentDeny fails closed on folded-scalar version-only bump', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1,3 +1,3 @@',
          '     - uses: >-',
          '-      hashicorp/setup-terraform@v2',
          '+      hashicorp/setup-terraform@v3',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'unavailable');
  assert.match(result.detail, /unsupported uses form/);
});

test('extractActionRefsFromPatch fails closed when folded uses stays in context', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    [
      '@@ -1,3 +1,3 @@',
      '     - uses: >-',
      '-      hashicorp/setup-terraform@v2',
      '+      hashicorp/setup-terraform@v3',
    ].join('\n')
  );
  assert.deepEqual(refs, []);
  assert.ok(unparseable);
  assert.match(unparseable.detail, /unsupported uses form/);
});

test('evaluateContentDeny clears checkout bump beside unchanged folded uses', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1,5 +1,5 @@',
          '     steps:',
          '       - uses: >-',
          '         hashicorp/setup-terraform@v3',
          '-      - uses: actions/checkout@v4',
          '+      - uses: actions/checkout@v5',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.deepEqual(result, { status: 'clear' });
});

test('evaluateContentDeny clears checkout bump beside unchanged uses alias', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1,4 +1,4 @@',
          '     steps:',
          '       - uses: *setup-node',
          '-      - uses: actions/checkout@v4',
          '+      - uses: actions/checkout@v5',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.deepEqual(result, { status: 'clear' });
});

test('evaluateContentDeny fails closed on added whole-step YAML alias', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+      - *terraform-step',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'unavailable');
  assert.match(result.detail, /unsupported uses form/);
});

test('extractActionRefsFromPatch fails closed on added whole-step YAML alias', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    ['@@ -1 +1 @@', '+      - *terraform-step'].join('\n')
  );
  assert.deepEqual(refs, []);
  assert.ok(unparseable);
  assert.match(unparseable.detail, /unsupported uses form/);
});

test('evaluateContentDeny fails closed on added job-mapping YAML alias', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1 +1 @@',
          '+  terraform-copy: *terraform-job',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'unavailable');
  assert.match(result.detail, /unsupported uses form/);
});

test('extractActionRefsFromPatch fails closed on added job-mapping YAML alias', () => {
  const { refs, unparseable } = extractActionRefsFromPatch(
    ['@@ -1 +1 @@', '+  terraform-copy: *terraform-job'].join('\n')
  );
  assert.deepEqual(refs, []);
  assert.ok(unparseable);
  assert.match(unparseable.detail, /unsupported uses form/);
});

test('evaluateContentDeny fails closed on folded anchor value-only bump', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: [
          '@@ -1,3 +1,3 @@',
          '     TERRAFORM_ACTION: &terraform >-',
          '-      hashicorp/setup-terraform@v2',
          '+      hashicorp/setup-terraform@v3',
        ].join('\n'),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'unavailable');
  assert.match(result.detail, /unsupported uses form/);
});

test('evaluateContentDeny fails closed when patch is missing', () => {
  const result = evaluateContentDeny(
    [{ filename: '.github/workflows/ci.yml', status: 'modified' }],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'unavailable');
  assert.equal(result.filename, '.github/workflows/ci.yml');
});

test('evaluateContentDeny fails closed on unsupported uses forms', () => {
  const result = evaluateContentDeny(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: ['@@ -1 +1 @@', '+    "uses": hashicorp/setup-terraform@v3'].join(
          '\n'
        ),
      },
    ],
    [HASHICORP_RULE]
  );
  assert.equal(result.status, 'unavailable');
  assert.match(result.detail, /unsupported uses form/);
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
    [HASHICORP_RULE]
  );
  assert.deepEqual(result, { status: 'clear' });
});

test('applyFleetOverlays suspends terraform path subset under all-files PR', () => {
  const overlay = applyFleetOverlays(
    [
      { filename: 'main.tf', patch: '+resource "null" "x" {}\n' },
      { filename: 'README.md', patch: '+note\n' },
    ],
    [
      {
        id: 'all-files',
        'file-glob': ['**/*'],
      },
      {
        id: 'terraform',
        'file-glob': ['**/*.tf'],
        suspended: true,
        'suspend-reason': 'HCSEC hold',
      },
    ]
  );
  assert.deepEqual(overlay, {
    status: 'suspended',
    collectionId: 'terraform',
    suspendReason: 'HCSEC hold',
  });
});

test('applyFleetOverlays denies hashicorp actions under mixed all-files PR', () => {
  const overlay = applyFleetOverlays(
    [
      {
        filename: '.github/workflows/ci.yml',
        patch: '+    uses: hashicorp/setup-terraform@v3\n',
      },
      { filename: 'README.md', patch: '+note\n' },
    ],
    [
      {
        id: 'all-files',
        'file-glob': ['**/*'],
      },
      {
        id: 'github-actions',
        'file-glob': ['.github/workflows/**'],
        'content-deny-rules': [HASHICORP_RULE],
      },
    ]
  );
  assert.equal(overlay.status, 'content-denied');
  assert.equal(overlay.collectionId, 'github-actions');
  assert.equal(overlay.ruleId, HASHICORP_RULE.id);
});
