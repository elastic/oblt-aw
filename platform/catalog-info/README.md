# catalog-info platform files (oblt-aw)

Files under this tree are meant to be mirrored into [elastic/catalog-info](https://github.com/elastic/catalog-info).

| Path | Purpose |
|------|---------|
| `resources/github-token-policies/token-policy-oblt-aw-onboard-phase2-ready.yaml` | OIDC TokenPolicy for `.github/workflows/onboard-phase2-ready.yml` (`issues` + `contents` on `elastic/oblt-aw`, `contents` on `elastic/catalog-info`) |

Phase 1 of `gh-aw-onboard-repository` gap-fills this TokenPolicy when missing. There is no catalog-info merge bridge: Phase 2 auto-start runs in `elastic/oblt-aw` after selectors are on catalog-info `main`.
