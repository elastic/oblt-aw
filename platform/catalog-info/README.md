# catalog-info platform files (oblt-aw)

Files under this tree are **reference copies** for a one-off PR into
[elastic/catalog-info](https://github.com/elastic/catalog-info). Vault only
reads policies merged there.

| Path | Purpose |
|------|---------|
| `resources/github-token-policies/token-policy-oblt-aw-onboard-phase2-ready.yaml` | OIDC TokenPolicy so `.github/workflows/onboard-phase2-ready.yml` can mint (schedule infra only) |

This is **not** part of onboard Phase 1 and is **not** what Phase 2 readiness
validates. Phase 2 waits on the consumer’s Phase 1 TokenPolicy selectors on
catalog-info `main` and a live Vault mint for `gh-aw-onboard-repository`.

Install the poller policy with a separate catalog-info PR when enabling
auto-start. Do not have the onboard agent gap-fill it during Phase 1.
