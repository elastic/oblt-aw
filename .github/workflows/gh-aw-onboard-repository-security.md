---
inlined-imports: true
name: "Onboard Repository (security)"
description: "Onboard a repository for the security org-key (shared host steps + prompt fragments)"
imports:
  - gh-aw-fragments/elastic-tools.md
  - gh-aw-fragments/ephemeral-github-token.md
  - gh-aw-fragments/formatting.md
  - gh-aw-fragments/messages-footer.md
  - gh-aw-fragments/obs-defaults.md
  - gh-aw-fragments/onboard-repository-host.md
  - gh-aw-fragments/onboard-repository-prompt.md
  - gh-aw-fragments/rigor.md
  - gh-aw-fragments/runtime-bootstrap.md
engine:
  id: copilot
  # Required on gh-aw >= v0.91.x: BYOK Copilot disables native web-fetch unless SDK mode is on.
  copilot-sdk: true
on:
  stale-check: false
  # Router / poller dispatch only (distinct lock path → distinct Vault role).
  # Issue form label is handled by onboard-repository-route.yml.
  repository_dispatch:
    types: [oblt-aw-onboard-security]
  reaction: eyes
  roles: [admin, maintainer, write]
  bots:
    - "elastic-vault-github-plugin-prod[bot]"
    - "github-actions[bot]"
concurrency:
  group: ${{ github.workflow }}-onboard-repository-${{ github.event.client_payload.issue_number }}
  cancel-in-progress: false
env:
  WORKFLOW_TOKEN_POLICY_CONFIG: config/onboard-repository-security.json
  ONBOARD_ORG_SUFFIX: security
permissions:
  copilot-requests: write
  actions: read
  contents: read
  issues: read
  pull-requests: read
  id-token: write
tools:
  github:
    # Override obs-defaults `approved`: DIFC tags human onboard issues as
    # `none:public`, so issue_read under approved filters the body. Must be on
    # this thin frontmatter (not only the host fragment) or the import loses.
    min-integrity: none
strict: false
timeout-minutes: 90
---

# Onboard repository (security)

Org lock for `security`. Shared host steps and prompt come from
`gh-aw-fragments/onboard-repository-host.md` and
`gh-aw-fragments/onboard-repository-prompt.md`.
