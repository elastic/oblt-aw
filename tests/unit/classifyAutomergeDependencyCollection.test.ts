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
const fs = require('node:fs');
const path = require('node:path');

const {
  classifyChangedFiles,
  buildGateCommentBody,
  enabledAutomergeCollectionIds,
  parseEnabledWorkflowsJson,
} = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');

const COLLECTIONS = [
  {
    id: 'github-actions',
    'file-glob': ['.github/workflows/**'],
  },
  {
    id: 'python-dependencies',
    'file-glob': ['**/pyproject.toml'],
  },
];

const ENABLED = ['obs:automerge', 'obs:automerge:github-actions'];

const CATALOG_PATH = path.join(
  __dirname,
  '..',
  '..',
  'config',
  'obs',
  'automerge-dependency-collections.json'
);

function catalogCollection(id) {
  const catalog = JSON.parse(fs.readFileSync(CATALOG_PATH, 'utf8'));
  const entry = (catalog.collections || []).find((item) => item.id === id);
  assert.ok(entry, `missing catalog collection: ${id}`);
  assert.ok(
    Array.isArray(entry['file-glob']) && entry['file-glob'].length > 0,
    `catalog collection ${id} must declare file-glob`
  );
  return { id: entry.id, 'file-glob': entry['file-glob'] };
}

test('classifyChangedFiles allows dashboard-enabled github-actions-only PR', () => {
  const outcome = classifyChangedFiles(
    ['.github/workflows/trigger-obs-aw-automerge.yml'],
    COLLECTIONS,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'github-actions',
  });
});

test('classifyChangedFiles allows dashboard-enabled pre-commit-only PR', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'pre-commit',
      'file-glob': ['.pre-commit-config.yaml'],
    },
  ];
  const enabled = [
    'obs:automerge',
    'obs:automerge:github-actions',
    'obs:automerge:pre-commit',
  ];
  const outcome = classifyChangedFiles(
    ['.pre-commit-config.yaml'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'pre-commit',
  });
});

test('classifyChangedFiles rejects dashboard-disabled python collection', () => {
  const outcome = classifyChangedFiles(
    ['pyproject.toml'],
    COLLECTIONS,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'python-dependencies',
  });
});

test('classifyChangedFiles is unclassified when no collection matches', () => {
  const outcome = classifyChangedFiles(
    ['README.md'],
    COLLECTIONS,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'unclassified',
    collectionId: null,
  });
});

test('classifyChangedFiles is ambiguous when multiple collections match', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'also-workflows',
      'file-glob': ['.github/workflows/**'],
    },
  ];
  const outcome = classifyChangedFiles(
    ['.github/workflows/x.yml'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.equal(outcome.status, 'ambiguous');
  assert.equal(outcome.collectionIds.length, 2);
});

test('classifyChangedFiles allows dashboard-enabled terraform collection', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'terraform',
      'file-glob': [
        '**/*.tf',
        '**/*.tfvars',
        '**/*.tfvars.json',
        '**/.terraform.lock.hcl',
        '**/terragrunt.hcl',
        '**/.opentofu-version',
        '**/.terraform-version',
        '**/.terragrunt-version',
      ],
    },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:terraform'];
  const outcome = classifyChangedFiles(
    [
      'environments/dev/main.tf',
      'environments/dev/vars.tfvars',
      'environments/dev/vars.tfvars.json',
      'environments/dev/.terraform.lock.hcl',
      'environments/dev/terragrunt.hcl',
      'environments/dev/.opentofu-version',
      'environments/dev/.terraform-version',
      'environments/dev/.terragrunt-version',
    ],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'terraform',
  });
});

test('classifyChangedFiles allows dashboard-enabled open-policy-agent collection', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'open-policy-agent',
      'file-glob': ['**/*.rego', '**/.opa-version', '**/opa.yaml', '**/opa.yml'],
    },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:open-policy-agent'];
  const outcome = classifyChangedFiles(
    ['policies/authz.rego', '.opa-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'open-policy-agent',
  });
});

test('classifyChangedFiles allows dashboard-enabled updatecli compose-only PR', () => {
  const updatecli = catalogCollection('updatecli');
  const collections = [
    ...COLLECTIONS,
    updatecli,
    catalogCollection('terraform'),
    catalogCollection('open-policy-agent'),
  ];
  const enabled = ['obs:automerge', 'obs:automerge:updatecli'];
  const outcome = classifyChangedFiles(
    ['updatecli-compose.yaml'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'updatecli',
  });

  const nested = classifyChangedFiles(
    ['catalog/updatecli-compose.yml'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(nested, {
    status: 'allowed',
    collectionId: 'updatecli',
  });
});

test('classifyChangedFiles allows dashboard-enabled updatecli version-only PR', () => {
  const updatecli = catalogCollection('updatecli');
  const collections = [
    ...COLLECTIONS,
    updatecli,
    catalogCollection('terraform'),
    catalogCollection('open-policy-agent'),
  ];
  const enabled = ['obs:automerge', 'obs:automerge:updatecli'];
  const outcome = classifyChangedFiles(
    ['.updatecli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'updatecli',
  });

  const nested = classifyChangedFiles(
    ['tools/.updatecli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(nested, {
    status: 'allowed',
    collectionId: 'updatecli',
  });
});

test('classifyChangedFiles rejects dashboard-disabled updatecli collection', () => {
  const collections = [...COLLECTIONS, catalogCollection('updatecli')];
  const composeOutcome = classifyChangedFiles(
    ['updatecli-compose.yaml'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(composeOutcome, {
    status: 'disabled',
    collectionId: 'updatecli',
  });

  const versionOutcome = classifyChangedFiles(
    ['.updatecli-version'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(versionOutcome, {
    status: 'disabled',
    collectionId: 'updatecli',
  });
});

test('classifyChangedFiles does not match updatecli paths via terraform or open-policy-agent', () => {
  const collections = [
    ...COLLECTIONS,
    catalogCollection('terraform'),
    catalogCollection('open-policy-agent'),
  ];
  const enabled = [
    'obs:automerge',
    'obs:automerge:terraform',
    'obs:automerge:open-policy-agent',
  ];
  const composeOutcome = classifyChangedFiles(
    ['updatecli-compose.yaml'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(composeOutcome, {
    status: 'unclassified',
    collectionId: null,
  });

  const versionOutcome = classifyChangedFiles(
    ['.updatecli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(versionOutcome, {
    status: 'unclassified',
    collectionId: null,
  });
});

test('classifyChangedFiles allows dashboard-enabled Gradle builds, catalogs, and wrappers', () => {
  const collections = [
    catalogCollection('gradle'),
    catalogCollection('node-dependencies'),
    catalogCollection('all-files'),
  ];
  const enabled = ['obs:automerge', 'obs:automerge:gradle'];
  const outcome = classifyChangedFiles(
    [
      'build.gradle',
      'build.gradle.kts',
      'gradle/libs.versions.toml',
      'gradle/instrumentation.versions.toml',
      'gradle/wrapper/gradle-wrapper.properties',
      'gradle/wrapper/gradle-wrapper.jar',
      'gradlew',
      'gradlew.bat',
      'android/build.gradle',
      'android/library/build.gradle',
      'fixture/android/app/build.gradle.kts',
      'fixture/android/gradle/libs.versions.toml',
      'fixture/android/gradle/wrapper/gradle-wrapper.properties',
      'fixture/android/gradle/wrapper/gradle-wrapper.jar',
      'fixture/android/gradlew',
      'fixture/android/gradlew.bat',
    ],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'gradle',
  });
});

test('classifyChangedFiles rejects dashboard-disabled Gradle collection', () => {
  const outcome = classifyChangedFiles(
    ['gradle/libs.versions.toml', 'android/build.gradle'],
    [catalogCollection('gradle'), catalogCollection('all-files')],
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'gradle',
  });
});

test('classifyChangedFiles leaves mixed Gradle/Node and gradle.properties PRs unmerged', () => {
  const collections = [
    catalogCollection('gradle'),
    catalogCollection('node-dependencies'),
    catalogCollection('all-files'),
  ];
  const enabled = [
    'obs:automerge',
    'obs:automerge:gradle',
    'obs:automerge:node-dependencies',
  ];
  for (const files of [
    ['gradle/libs.versions.toml', 'package.json'],
    ['gradle.properties'],
    ['fixture/android/gradle.properties'],
  ]) {
    assert.deepEqual(
      classifyChangedFiles(
        files,
        collections,
        enabledAutomergeCollectionIds(enabled)
      ),
      { status: 'disabled', collectionId: 'all-files' }
    );
  }
});

for (const { id, files } of [
  {
    id: 'swiftpm',
    files: [
      'Package.swift',
      'Package.resolved',
      'packages/sdk/Package.swift',
      'Example/App.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved',
    ],
  },
  {
    id: 'cocoapods',
    files: [
      'ElasticOtelReactNative.podspec',
      'Podfile',
      'Podfile.lock',
      'packages/sdk/ElasticOtelReactNative.podspec',
      'fixture/ios/Podfile',
      'fixture/ios/Podfile.lock',
    ],
  },
]) {
  test(`classifyChangedFiles allows dashboard-enabled ${id} without overlapping other ecosystems`, () => {
    const collections = [
      'gradle',
      'swiftpm',
      'cocoapods',
      'node-dependencies',
      'all-files',
    ].map(catalogCollection);
    const enabled = ['obs:automerge', `obs:automerge:${id}`];
    assert.deepEqual(
      classifyChangedFiles(
        files,
        collections,
        enabledAutomergeCollectionIds(enabled)
      ),
      { status: 'allowed', collectionId: id }
    );
  });

  test(`classifyChangedFiles rejects dashboard-disabled ${id} collection`, () => {
    assert.deepEqual(
      classifyChangedFiles(
        files,
        [catalogCollection(id), catalogCollection('all-files')],
        enabledAutomergeCollectionIds(ENABLED)
      ),
      { status: 'disabled', collectionId: id }
    );
  });
}

for (const { enabled, status } of [
  { enabled: ['obs:automerge', 'obs:automerge:swiftpm'], status: 'allowed' },
  { enabled: ['obs:automerge', 'obs:automerge:all-files'], status: 'disabled' },
]) {
  test(`classifyChangedFiles reports ${status} for Xcode project Swift dependency bumps`, () => {
    const { collections } = JSON.parse(fs.readFileSync(CATALOG_PATH, 'utf8'));
    assert.deepEqual(
      classifyChangedFiles(
        [
          'WeatherDemo.xcodeproj/project.pbxproj',
          'WeatherDemo.xcodeproj/project.xcworkspace/xcshareddata/swiftpm/Package.resolved',
        ],
        collections,
        enabledAutomergeCollectionIds(enabled)
      ),
      { status, collectionId: 'swiftpm' }
    );
  });
}

test('classifyChangedFiles leaves PRs spanning mobile and Node ecosystems unmerged', () => {
  const { collections } = JSON.parse(fs.readFileSync(CATALOG_PATH, 'utf8'));
  const enabled = [
    'obs:automerge',
    'obs:automerge:gradle',
    'obs:automerge:swiftpm',
    'obs:automerge:cocoapods',
    'obs:automerge:node-dependencies',
  ];
  for (const files of [
    ['Package.swift', 'fixture/android/build.gradle'],
    ['Package.resolved', 'package.json'],
    ['Package.swift', 'fixture/ios/Podfile.lock'],
    ['ElasticOtelReactNative.podspec', 'android/build.gradle'],
    ['fixture/ios/Podfile', 'package-lock.json'],
  ]) {
    assert.deepEqual(
      classifyChangedFiles(
        files,
        collections,
        enabledAutomergeCollectionIds(enabled)
      ),
      { status: 'disabled', collectionId: 'all-files' }
    );
  }
});

for (const { id, files } of [
  {
    id: 'gradle',
    files: [
      'build.gradle',
      'build.gradle.kts',
      'gradle/libs.versions.toml',
      'gradle/wrapper/gradle-wrapper.properties',
      'gradle/wrapper/gradle-wrapper.jar',
      'gradlew',
      'gradlew.bat',
    ],
  },
  { id: 'swiftpm', files: ['Package.swift', 'Package.resolved'] },
  { id: 'cocoapods', files: ['SDK.podspec', 'Podfile', 'Podfile.lock'] },
]) {
  for (const { owner, directory } of [
    { owner: 'vm-images', directory: '.buildkite' },
    { owner: 'github-actions', directory: '.github/actions/sdk' },
    { owner: 'github-actions', directory: '.github/workflows/sdk' },
  ]) {
    test(`full catalog preserves ${owner} eligibility for ${id} files in ${directory}`, () => {
      const { collections } = JSON.parse(fs.readFileSync(CATALOG_PATH, 'utf8'));
      const nested = files.map((file) => `${directory}/${file}`);
      for (const changed of [...nested.map((file) => [file]), nested]) {
        for (const enabledMobile of [[], [id]]) {
          assert.deepEqual(
            classifyChangedFiles(changed, collections, [owner, ...enabledMobile]),
            { status: 'allowed', collectionId: owner }
          );
        }
        assert.deepEqual(
          classifyChangedFiles(changed, collections, [id, 'all-files']),
          { status: 'disabled', collectionId: owner }
        );
      }

      assert.deepEqual(
        classifyChangedFiles([...files, ...nested], collections, [id]),
        { status: 'allowed', collectionId: id }
      );
    });
  }
}

test('full catalog keeps unrelated infrastructure overlaps ambiguous', () => {
  const { collections } = JSON.parse(fs.readFileSync(CATALOG_PATH, 'utf8'));
  const outcome = classifyChangedFiles(
    ['.buildkite/action.yml'],
    collections,
    collections.map((collection) => collection.id)
  );
  assert.equal(outcome.status, 'ambiguous');
  assert.deepEqual(outcome.collectionIds.sort(), ['github-actions', 'vm-images']);
});

const NODE_DEPENDENCY_GLOBS = [
  'package.json',
  'package-lock.json',
  'yarn.lock',
  'pnpm-lock.yaml',
  'dist/**/*.cjs',
  'dist/**/*.js',
  'dist/**/*.js.map',
  'dist/**/*.mjs',
  'dist/licenses.txt',
  '**/package.json',
  '**/package-lock.json',
  '**/yarn.lock',
  '**/pnpm-lock.yaml',
  '**/dist/**/*.cjs',
  '**/dist/**/*.js',
  '**/dist/**/*.js.map',
  '**/dist/**/*.mjs',
  '**/dist/licenses.txt',
];

test('classifyChangedFiles allows node-dependencies with bundled dist rebuild', () => {
  const collections = [
    ...COLLECTIONS,
    { id: 'node-dependencies', 'file-glob': NODE_DEPENDENCY_GLOBS },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:node-dependencies'];
  const outcome = classifyChangedFiles(
    ['dist/index.js', 'dist/licenses.txt', 'package-lock.json', 'package.json'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'node-dependencies',
  });
});

test('classifyChangedFiles allows node-dependencies with nested JS dist rebuild', () => {
  const collections = [
    ...COLLECTIONS,
    { id: 'node-dependencies', 'file-glob': NODE_DEPENDENCY_GLOBS },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:node-dependencies'];
  const outcome = classifyChangedFiles(
    ['packages/action/dist/index.js', 'packages/action/package.json'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'node-dependencies',
  });
});

test('classifyChangedFiles rejects dashboard-disabled node-dependencies with dist', () => {
  const collections = [
    ...COLLECTIONS,
    { id: 'node-dependencies', 'file-glob': NODE_DEPENDENCY_GLOBS },
  ];
  const outcome = classifyChangedFiles(
    ['dist/index.js', 'package-lock.json', 'package.json'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'node-dependencies',
  });
});

test('classifyChangedFiles does not treat non-JS dist trees as node-dependencies', () => {
  const collections = [
    ...COLLECTIONS,
    { id: 'node-dependencies', 'file-glob': NODE_DEPENDENCY_GLOBS },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:node-dependencies'];
  const distOnly = classifyChangedFiles(
    ['dist/checksums.txt', 'dist/mytool_linux_amd64'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(distOnly, {
    status: 'unclassified',
    collectionId: null,
  });

  const withManifest = classifyChangedFiles(
    ['dist/checksums.txt', 'package.json'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(withManifest, {
    status: 'unclassified',
    collectionId: null,
  });
});

const UPDATE_BEATS_GLOBS = [
  'NOTICE.txt',
  'NOTICE-fips.txt',
  '**/NOTICE.txt',
  '**/NOTICE-fips.txt',
  'go.mod',
  'go.sum',
  '**/go.mod',
  '**/go.sum',
  'beats',
];

const GO_DEPENDENCY_GLOBS = ['go.mod', 'go.sum', '**/go.mod', '**/go.sum'];
const VM_IMAGES_COLLECTION = {
  id: 'vm-images',
  'file-glob': [
    '.buildkite/**',
    '**/Dockerfile',
    '**/Dockerfile.*',
    '**/docker-compose.yml',
    '**/docker-compose.yaml',
    'testing/environments/snapshot.yml',
  ],
};

test('classifyChangedFiles allows dashboard-enabled update-beats collection', () => {
  const collections = [
    ...COLLECTIONS,
    { id: 'go-dependencies', 'file-glob': GO_DEPENDENCY_GLOBS },
    { id: 'update-beats', 'file-glob': UPDATE_BEATS_GLOBS },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:update-beats'];
  const outcome = classifyChangedFiles(
    [
      'NOTICE-fips.txt',
      'NOTICE.txt',
      'beats',
      'go.mod',
      'go.sum',
      'internal/edot/go.mod',
      'internal/edot/go.sum',
    ],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'update-beats',
  });
});

test('classifyChangedFiles rejects dashboard-disabled update-beats collection', () => {
  const collections = [
    ...COLLECTIONS,
    { id: 'go-dependencies', 'file-glob': GO_DEPENDENCY_GLOBS },
    { id: 'update-beats', 'file-glob': UPDATE_BEATS_GLOBS },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:go-dependencies'];
  const outcome = classifyChangedFiles(
    ['NOTICE.txt', 'NOTICE-fips.txt', 'go.mod', 'go.sum', 'beats'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'update-beats',
  });
});

test('classifyChangedFiles allows dashboard-enabled vm-images snapshot.yml PR', () => {
  const collections = [...COLLECTIONS, VM_IMAGES_COLLECTION];
  const enabled = ['obs:automerge', 'obs:automerge:vm-images'];
  const outcome = classifyChangedFiles(
    ['testing/environments/snapshot.yml'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'vm-images',
  });
});

test('classifyChangedFiles rejects dashboard-disabled vm-images snapshot.yml PR', () => {
  const collections = [...COLLECTIONS, VM_IMAGES_COLLECTION];
  const outcome = classifyChangedFiles(
    ['testing/environments/snapshot.yml'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'vm-images',
  });
});

test('classifyChangedFiles allows dashboard-enabled package-version collection', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'package-version',
      'file-glob': ['.package-version', '**/.package-version'],
    },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:package-version'];
  const outcome = classifyChangedFiles(
    ['nested/.package-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'package-version',
  });

  const rootOutcome = classifyChangedFiles(
    ['.package-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(rootOutcome, {
    status: 'allowed',
    collectionId: 'package-version',
  });
});

test('classifyChangedFiles allows dashboard-enabled apm-cli collection', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'apm-cli',
      'file-glob': [
        '.apm.version',
        '**/.apm.version',
        '.apm-cli-pin/requirements.txt',
      ],
    },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:apm-cli'];
  const outcome = classifyChangedFiles(
    ['.apm.version', '.apm-cli-pin/requirements.txt'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'apm-cli',
  });

  const versionOnly = classifyChangedFiles(
    ['.apm.version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(versionOnly, {
    status: 'allowed',
    collectionId: 'apm-cli',
  });
});

test('classifyChangedFiles rejects dashboard-disabled apm-cli collection', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'apm-cli',
      'file-glob': [
        '.apm.version',
        '**/.apm.version',
        '.apm-cli-pin/requirements.txt',
      ],
    },
  ];
  const outcome = classifyChangedFiles(
    ['.apm.version', '.apm-cli-pin/requirements.txt'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'apm-cli',
  });
});

test('classifyChangedFiles allows dashboard-enabled oblt-cli collection', () => {
  const collections = [...COLLECTIONS, catalogCollection('oblt-cli')];
  const enabled = ['obs:automerge', 'obs:automerge:oblt-cli'];
  const versionOutcome = classifyChangedFiles(
    ['.oblt-cli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(versionOutcome, {
    status: 'allowed',
    collectionId: 'oblt-cli',
  });

  const defaultOutcome = classifyChangedFiles(
    ['.default-oblt-cli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(defaultOutcome, {
    status: 'allowed',
    collectionId: 'oblt-cli',
  });

  const nestedOutcome = classifyChangedFiles(
    ['nested/.oblt-cli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(nestedOutcome, {
    status: 'allowed',
    collectionId: 'oblt-cli',
  });
});

test('classifyChangedFiles rejects dashboard-disabled oblt-cli collection', () => {
  const collections = [...COLLECTIONS, catalogCollection('oblt-cli')];
  const versionOutcome = classifyChangedFiles(
    ['.oblt-cli-version'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(versionOutcome, {
    status: 'disabled',
    collectionId: 'oblt-cli',
  });

  const defaultOutcome = classifyChangedFiles(
    ['.default-oblt-cli-version'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(defaultOutcome, {
    status: 'disabled',
    collectionId: 'oblt-cli',
  });
});

test('classifyChangedFiles does not match oblt-cli paths via apm-cli or package-version', () => {
  const collections = [
    ...COLLECTIONS,
    catalogCollection('apm-cli'),
    catalogCollection('package-version'),
  ];
  const enabled = [
    'obs:automerge',
    'obs:automerge:apm-cli',
    'obs:automerge:package-version',
  ];
  const versionOutcome = classifyChangedFiles(
    ['.oblt-cli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(versionOutcome, {
    status: 'unclassified',
    collectionId: null,
  });

  const defaultOutcome = classifyChangedFiles(
    ['.default-oblt-cli-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(defaultOutcome, {
    status: 'unclassified',
    collectionId: null,
  });
});

test('classifyChangedFiles allows dashboard-enabled root package-version collection', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'package-version',
      'file-glob': ['.package-version', '**/.package-version'],
    },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:package-version'];
  const outcome = classifyChangedFiles(
    ['.package-version'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'package-version',
  });
});

test('classifyChangedFiles rejects dashboard-disabled package-version collection', () => {
  const collections = [
    ...COLLECTIONS,
    {
      id: 'package-version',
      'file-glob': ['.package-version', '**/.package-version'],
    },
  ];
  const outcome = classifyChangedFiles(
    ['nested/.package-version'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'package-version',
  });

  const rootOutcome = classifyChangedFiles(
    ['.package-version'],
    collections,
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.deepEqual(rootOutcome, {
    status: 'disabled',
    collectionId: 'package-version',
  });
});

test('classifyChangedFiles prefers go-dependencies over update-beats for go-only PRs', () => {
  const collections = [
    ...COLLECTIONS,
    { id: 'go-dependencies', 'file-glob': GO_DEPENDENCY_GLOBS },
    { id: 'update-beats', 'file-glob': UPDATE_BEATS_GLOBS },
  ];
  const enabled = [
    'obs:automerge',
    'obs:automerge:go-dependencies',
    'obs:automerge:update-beats',
  ];
  const outcome = classifyChangedFiles(
    ['go.mod', 'go.sum', 'internal/edot/go.mod'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'go-dependencies',
  });
});

test('enabledAutomergeCollectionIds returns empty when parent disabled', () => {
  const enabled = ['obs:automerge:github-actions'];
  assert.deepEqual(enabledAutomergeCollectionIds(enabled), []);
});

test('enabledAutomergeCollectionIds accepts non-obs org parents', () => {
  const enabled = [
    'docs:automerge',
    'docs:automerge:github-actions',
    'docs:automerge:pre-commit',
  ];
  assert.deepEqual(enabledAutomergeCollectionIds(enabled, 'docs').sort(), [
    'github-actions',
    'pre-commit',
  ]);
});

test('enabledAutomergeCollectionIds defaults blank orgKey to obs for released callers', () => {
  const enabled = [
    'docs:automerge',
    'docs:automerge:github-actions',
    'docs:automerge:python-dependencies',
    'obs:automerge',
    'obs:automerge:terraform',
  ];
  // Released @v0 loads tip scripts from main and omits orgKey — Obs scope only.
  assert.deepEqual(enabledAutomergeCollectionIds(enabled).sort(), [
    'terraform',
  ]);
  assert.deepEqual(enabledAutomergeCollectionIds(enabled, '').sort(), [
    'terraform',
  ]);
  assert.deepEqual(enabledAutomergeCollectionIds(enabled, '   ').sort(), [
    'terraform',
  ]);
  // Docs-only python must not authorize the released Obs route.
  assert.deepEqual(
    classifyChangedFiles(
      ['pyproject.toml'],
      COLLECTIONS,
      enabledAutomergeCollectionIds(enabled)
    ),
    { status: 'disabled', collectionId: 'python-dependencies' }
  );
});

test('enabledAutomergeCollectionIds scopes to consuming org when orgKey set', () => {
  const enabled = [
    'docs:automerge',
    'docs:automerge:python-dependencies',
    'obs:automerge',
    'obs:automerge:terraform',
  ];
  assert.deepEqual(
    enabledAutomergeCollectionIds(enabled, 'obs').sort(),
    ['terraform']
  );
  assert.deepEqual(
    enabledAutomergeCollectionIds(enabled, 'docs').sort(),
    ['python-dependencies']
  );
  // Docs-only collection must not authorize the Obs consumer.
  assert.deepEqual(enabledAutomergeCollectionIds(enabled, 'obs'), [
    'terraform',
  ]);
  assert.deepEqual(
    enabledAutomergeCollectionIds(
      [
        'docs:automerge',
        'docs:automerge:python-dependencies',
        'obs:automerge',
      ],
      'obs'
    ),
    []
  );
});

test('parseEnabledWorkflowsJson handles invalid input', () => {
  assert.deepEqual(parseEnabledWorkflowsJson(''), []);
  assert.deepEqual(parseEnabledWorkflowsJson('not-json'), []);
});

test('buildGateCommentBody includes disabled collection and enabled list', () => {
  const body = buildGateCommentBody(
    { status: 'disabled', collectionId: 'python-dependencies' },
    ['pyproject.toml'],
    enabledAutomergeCollectionIds(ENABLED)
  );
  assert.match(body, /python-dependencies/);
  assert.match(body, /github-actions/);
  assert.match(body, /dependency-collection-gate/);
  assert.match(body, /Control Plane Dashboard/);
  assert.match(body, /codex\.elastic\.dev\/r\/oblt-aw\/user-guide\/automerge-services/);
  assert.match(body, /codex\.elastic\.dev\/r\/oblt-aw\/user-guide\/opt-in-opt-out/);
});

test('classifyChangedFiles prefers specific collection over all-files', () => {
  const {
    GENERIC_COLLECTION_ID,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const collections = [
    {
      id: GENERIC_COLLECTION_ID,
      'file-glob': ['**/*'],
    },
    {
      id: 'github-actions',
      'file-glob': ['.github/workflows/**'],
    },
  ];
  const enabled = [
    'obs:automerge',
    `obs:automerge:${GENERIC_COLLECTION_ID}`,
    'obs:automerge:github-actions',
  ];
  const outcome = classifyChangedFiles(
    ['.github/workflows/ci.yml'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'github-actions',
  });
});

test('classifyChangedFiles allows all-files when only the catch-all matches', () => {
  const {
    GENERIC_COLLECTION_ID,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const collections = [
    {
      id: GENERIC_COLLECTION_ID,
      'file-glob': ['**/*'],
    },
    {
      id: 'github-actions',
      'file-glob': ['.github/workflows/**'],
    },
  ];
  const enabled = [
    'obs:automerge',
    `obs:automerge:${GENERIC_COLLECTION_ID}`,
  ];
  const outcome = classifyChangedFiles(
    ['docs/README.md'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: GENERIC_COLLECTION_ID,
  });
});

test('classifyChangedFiles reports disabled all-files when catch-all matches but off', () => {
  const {
    GENERIC_COLLECTION_ID,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const collections = [
    {
      id: GENERIC_COLLECTION_ID,
      'file-glob': ['**/*'],
    },
  ];
  const outcome = classifyChangedFiles(
    ['Makefile'],
    collections,
    enabledAutomergeCollectionIds(['obs:automerge'])
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: GENERIC_COLLECTION_ID,
  });
});

test('classifyChangedFiles allows all-files when path policy matches', () => {
  const {
    GENERIC_COLLECTION_ID,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const collections = [
    {
      id: GENERIC_COLLECTION_ID,
      'file-glob': ['**/*'],
    },
  ];
  const enabled = [
    'obs:automerge',
    `obs:automerge:${GENERIC_COLLECTION_ID}`,
  ];
  const outcome = classifyChangedFiles(
    ['docs/README.md'],
    collections,
    enabledAutomergeCollectionIds(enabled),
    { allow: ['docs/**'], deny: ['**/*.go'] }
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: GENERIC_COLLECTION_ID,
  });
});

test('classifyChangedFiles rejects all-files when any path is outside allow', () => {
  const {
    GENERIC_COLLECTION_ID,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const collections = [
    {
      id: GENERIC_COLLECTION_ID,
      'file-glob': ['**/*'],
    },
  ];
  const enabled = [
    'obs:automerge',
    `obs:automerge:${GENERIC_COLLECTION_ID}`,
  ];
  const outcome = classifyChangedFiles(
    ['docs/README.md', 'main.go'],
    collections,
    enabledAutomergeCollectionIds(enabled),
    { allow: ['docs/**'], deny: [] }
  );
  assert.deepEqual(outcome, {
    status: 'paths-ineligible',
    collectionId: GENERIC_COLLECTION_ID,
  });
});

test('classifyChangedFiles rejects all-files when any path matches deny', () => {
  const {
    GENERIC_COLLECTION_ID,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const collections = [
    {
      id: GENERIC_COLLECTION_ID,
      'file-glob': ['**/*'],
    },
  ];
  const enabled = [
    'obs:automerge',
    `obs:automerge:${GENERIC_COLLECTION_ID}`,
  ];
  const outcome = classifyChangedFiles(
    ['docs/README.md'],
    collections,
    enabledAutomergeCollectionIds(enabled),
    { allow: ['docs/**'], deny: ['docs/**'] }
  );
  assert.deepEqual(outcome, {
    status: 'paths-ineligible',
    collectionId: GENERIC_COLLECTION_ID,
  });
});

test('classifyChangedFiles path policy checks previous_filename separately', () => {
  const {
    GENERIC_COLLECTION_ID,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const collections = [
    {
      id: GENERIC_COLLECTION_ID,
      'file-glob': ['**/*'],
    },
  ];
  const enabled = [
    'obs:automerge',
    `obs:automerge:${GENERIC_COLLECTION_ID}`,
  ];
  const outcome = classifyChangedFiles(
    ['docs/network-policy.yaml'],
    collections,
    enabledAutomergeCollectionIds(enabled),
    { allow: ['docs/**'], deny: [] },
    ['docs/network-policy.yaml', 'helm/network-policy.yaml']
  );
  assert.deepEqual(outcome, {
    status: 'paths-ineligible',
    collectionId: GENERIC_COLLECTION_ID,
  });
});

test('classifyChangedFiles path policy does not affect specific collections', () => {
  const collections = [
    {
      id: 'all-files',
      'file-glob': ['**/*'],
    },
    {
      id: 'github-actions',
      'file-glob': ['.github/workflows/**'],
    },
  ];
  const enabled = [
    'obs:automerge',
    'obs:automerge:all-files',
    'obs:automerge:github-actions',
  ];
  const outcome = classifyChangedFiles(
    ['.github/workflows/ci.yml'],
    collections,
    enabledAutomergeCollectionIds(enabled),
    { allow: ['docs/**'], deny: ['.github/**'] }
  );
  assert.deepEqual(outcome, {
    status: 'allowed',
    collectionId: 'github-actions',
  });
});

test('buildGateCommentBody explains paths-ineligible', () => {
  const {
    GENERIC_COLLECTION_ID,
    buildGateCommentBody,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const body = buildGateCommentBody(
    { status: 'paths-ineligible', collectionId: GENERIC_COLLECTION_ID },
    ['main.go'],
    [GENERIC_COLLECTION_ID]
  );
  assert.match(body, /path policy/);
  assert.match(body, /paths\.allow/);
  assert.match(body, /paths\.deny/);
});

test('classifyChangedFiles returns suspended when collection is fleet-suspended', () => {
  const collections = [
    {
      id: 'terraform',
      'file-glob': ['**/*.tf'],
      suspended: true,
      'suspend-reason': 'HCSEC hold',
    },
  ];
  const enabled = ['obs:automerge', 'obs:automerge:terraform'];
  const outcome = classifyChangedFiles(
    ['main.tf'],
    collections,
    enabledAutomergeCollectionIds(enabled)
  );
  assert.deepEqual(outcome, {
    status: 'suspended',
    collectionId: 'terraform',
    suspendReason: 'HCSEC hold',
  });
});

test('classifyChangedFiles prefers disabled over suspended when dashboard off', () => {
  const collections = [
    {
      id: 'terraform',
      'file-glob': ['**/*.tf'],
      suspended: true,
      'suspend-reason': 'HCSEC hold',
    },
  ];
  const outcome = classifyChangedFiles(
    ['main.tf'],
    collections,
    enabledAutomergeCollectionIds(['obs:automerge'])
  );
  assert.deepEqual(outcome, {
    status: 'disabled',
    collectionId: 'terraform',
  });
});

test('buildGateCommentBody explains fleet suspend without checkbox guidance', () => {
  const body = buildGateCommentBody(
    {
      status: 'suspended',
      collectionId: 'terraform',
      suspendReason: 'temporary freeze',
    },
    ['main.tf'],
    ['terraform']
  );
  assert.match(body, /fleet-suspended/);
  assert.match(body, /temporary freeze/);
  assert.match(body, /Dashboard checkboxes do not override/);
  assert.doesNotMatch(body, /Opt in or opt out/);
});

test('buildGateCommentBody explains content-denied', () => {
  const body = buildGateCommentBody(
    {
      status: 'content-denied',
      collectionId: 'github-actions',
      ruleId: 'hcsec-hashicorp',
      reason: 'advisory hold',
      actionRef: 'hashicorp/setup-terraform',
    },
    ['.github/workflows/ci.yml'],
    ['github-actions']
  );
  assert.match(body, /content-deny rule/);
  assert.match(body, /hcsec-hashicorp/);
  assert.match(body, /hashicorp\/setup-terraform/);
  assert.match(body, /advisory hold/);
  assert.doesNotMatch(body, /Opt in or opt out/);
});

test('loadCollectionsConfig accepts tip catalogue without overlay fields', () => {
  const {
    loadCollectionsConfig,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const config = loadCollectionsConfig();
  assert.equal(config.version, 1);
  assert.ok(Array.isArray(config.collections));
  assert.ok(config.collections.length > 0);
});

test('validateCollectionsConfig fails closed on invalid overlay', () => {
  const {
    validateCollectionsConfig,
    loadCollectionsConfig,
  } = require('../../scripts/obs/classifyAutomergeDependencyCollection.ts');
  const base = loadCollectionsConfig();

  assert.throws(
    () =>
      validateCollectionsConfig({
        ...base,
        collections: base.collections.map((c) => {
          if (c.id !== 'terraform') {
            return c;
          }
          const { 'suspend-reason': _omit, ...rest } = c;
          return { ...rest, suspended: true };
        }),
      }),
    /suspend-reason/
  );

  assert.throws(
    () =>
      validateCollectionsConfig({
        ...base,
        'content-deny-rules': [
          {
            id: 'legacy-top-level',
            match: { 'action-ref': ['hashicorp/*'] },
            reason: 'x',
          },
        ],
      }),
    /top-level content-deny-rules/
  );

  assert.throws(
    () =>
      validateCollectionsConfig({
        ...base,
        collections: base.collections.map((c) =>
          c.id === 'all-files'
            ? {
                ...c,
                'content-deny-rules': [
                  {
                    id: 'all-files-deny',
                    match: { 'action-ref': ['hashicorp/*'] },
                    reason: 'x',
                  },
                ],
              }
            : c
        ),
      }),
    /all-files.*content-deny-rules/
  );

  assert.throws(
    () =>
      validateCollectionsConfig({
        ...base,
        collections: base.collections.map((c) =>
          c.id === 'github-actions'
            ? {
                ...c,
                'content-deny-rules': [
                  {
                    id: 'bad-match',
                    match: {},
                    reason: 'x',
                  },
                ],
              }
            : c
        ),
      }),
    /action-ref/
  );

  assert.throws(
    () =>
      validateCollectionsConfig({
        ...base,
        collections: base.collections.map((c) =>
          c.id === 'github-actions'
            ? {
                ...c,
                'content-deny-rules': [
                  {
                    id: 'bad-glob',
                    match: { 'action-ref': ['hashicorp/[sv]*'] },
                    reason: 'x',
                  },
                ],
              }
            : c
        ),
      }),
    /unsupported glob syntax/
  );

  assert.throws(
    () =>
      validateCollectionsConfig({
        ...base,
        collections: base.collections.map((c) =>
          c.id === 'github-actions'
            ? {
                ...c,
                'content-deny-rules': [
                  {
                    id: 'padded-glob',
                    match: { 'action-ref': [' hashicorp/** '] },
                    reason: 'x',
                  },
                ],
              }
            : c
        ),
      }),
    /leading or trailing whitespace/
  );

  const valid = validateCollectionsConfig({
    ...base,
    collections: base.collections.map((c) => {
      if (c.id === 'terraform') {
        return {
          ...c,
          suspended: true,
          'suspend-reason': 'freeze',
        };
      }
      if (c.id === 'github-actions') {
        return {
          ...c,
          'content-deny-rules': [
            {
              id: 'hcsec-hashicorp',
              match: { 'action-ref': ['hashicorp/*'] },
              reason: 'advisory',
              until: '2026-12-31',
            },
          ],
        };
      }
      return c;
    }),
  });
  assert.equal(
    valid.collections.find((c) => c.id === 'terraform')?.suspended,
    true
  );
  assert.equal(
    valid.collections.find((c) => c.id === 'github-actions')?.[
      'content-deny-rules'
    ]?.length,
    1
  );
});
