# Release

This project has three independent release streams. They are intentionally not forced onto one shared version number.

## Release lines

| Branch | oCIS | Web source | Chart series |
| --- | --- | --- | --- |
| `main` | 9.0.x | `web/` at the same upstream oCIS tag | 0.4.x |
| `release/8.0` | 8.0.x | Standalone ownCloud Web specified in the tagged oCIS Makefile | 0.2.12 and later in 0.2.x |

The oCIS 9.0.0 assets patcher image uses `web-v9.0.0-subpath.1`. The
version in this tag describes the upstream oCIS source. Older standalone Web
tags remain unchanged. The upstream tracker runs from `main` and opens a
separate draft PR targeting each eligible branch. It skips the 8.0 job's PR
until that branch is on at least oCIS 8.0.12 and Chart 0.2.12.

On each branch, a merge with `release-on-merge` or manual execution on the
target release branch resolves publication inputs from the checked-out release
definition. An image and chart must pass the branch's PR verification before
publishing.

## Release streams

`release.yaml` declares backend and patcher artifact versions. The Helm chart version and app version are read from `charts/ocis-subpath/Chart.yaml`. On `release-on-merge` PRs, release targets are inferred from the changed files.

```yaml
release:
  mode: auto
```

The inferred release targets are:

- backend: `images/ocis-subpath/**` changed, or `release.yaml` changed `ocis.upstreamRef`, `ocis.imageTag`, or `ocis.repo`
- patcher: `images/web-assets-patcher/**` or `scripts/build-patcher-image.sh` changed, or `release.yaml` changed `web.*` or `patcher.*`
- chart: `charts/ocis-subpath/**` changed

For bootstrap releases and retry recovery, a target is also inferred when its expected GitHub Release does not exist yet:

- backend: `ocis/v<ocis.imageTag>`
- patcher: `patcher/<patcher.imageTag>`
- chart: `chart/v<charts/ocis-subpath/Chart.yaml version>`

Manual overrides are still supported when needed:

```yaml
release:
  mode: auto
  ocis: false
  patcher: true
  chart: false
```

### Patched oCIS backend image

The backend image version is anchored to the upstream oCIS version.

```text
ghcr.io/<owner>/ocis-subpath:8.0.1-subpath.1
```

The format is:

```text
<upstream-ocis-version>-subpath.<patch-revision>
```

Use a new patch revision when this repository changes the backend patch without changing the upstream oCIS version. Reset the patch revision when moving to a new upstream oCIS version.

Release triggers:

- Merge a PR labeled `release-on-merge`
- Manual workflow: `Release oCIS backend`

The workflow builds `images/ocis-subpath` and pushes `ghcr.io/<owner>/ocis-subpath`.

### ownCloud Web assets patcher image

The patcher image version is anchored to the upstream ownCloud Web version and this repository's patch revision. The `subpath.N` suffix is the patcher revision for that upstream Web bundle.

```text
ghcr.io/<owner>/ocis-web-assets-patcher:web-v12.3.3-subpath.1
ghcr.io/<owner>/ocis-web-assets-patcher:web-12.3.3-subpath.1
```

Release triggers:

- Merge a PR labeled `release-on-merge`
- Manual workflow: `Release Web assets patcher`

The `web-v...-subpath.N` tag describes both the bundled upstream ownCloud Web compatibility and this repository's patcher revision. The workflow also publishes `web-...-subpath.N` without the upstream `v` prefix as a Docker tag alias.

### Helm chart

The chart uses normal Helm SemVer. It represents the Kubernetes manifests, schema, and default image tag combination.

```text
oci://ghcr.io/<owner>/charts/ocis-subpath --version 0.2.0
```

Release triggers:

- Merge a PR labeled `release-on-merge`
- Manual workflow: `Release Helm chart`

`release.yaml` is the source of truth for the default backend and patcher image tags. Run this helper after changing those tags:

```bash
python3 scripts/release/sync_chart_defaults.py
```

It updates `charts/ocis-subpath/values.yaml`, bumps the chart patch version, and keeps `appVersion` aligned with the backend image tag. PR CI and release-on-merge workflows run `python3 scripts/release/sync_chart_defaults.py --check` and fail if the chart defaults drift from `release.yaml`, or if chart defaults changed without a chart version change.

The manual chart release workflow does not accept a version override; it packages the version declared in `Chart.yaml`. The chart should point to released backend and patcher image tags by default.

## Upstream Tracking

Upstream tracking is deliberately separate from publishing.

The `Track upstream releases` workflow runs weekly and can also be started manually. It reads all pages of published GitHub releases for `owncloud/ocis` and `owncloud/web`. For each component, it selects the highest stable `vMAJOR.MINOR.PATCH` tag by SemVer. Drafts, prereleases, and tags outside this format are excluded.

The workflow compares each candidate with its current upstream ref in `release.yaml`. An equal or older candidate keeps that component's ref and image tag, including its patch revision. When either component upgrades, the workflow opens an `upstream-tracking` issue and a draft PR for the resulting pair. This workflow does not build or push release images.

The draft PR updates:

- `release.yaml`
- `images/ocis-subpath/Dockerfile` default `OCIS_REF`
- `scripts/build-patcher-image.sh` default `OWNCLOUD_WEB_REF` and local image tag
- `charts/ocis-subpath/values.yaml` default backend and patcher image tags
- `charts/ocis-subpath/Chart.yaml` chart patch version and `appVersion`
- `docs/e2e.md` example patcher image tag

The tracking script calls `scripts/release/sync_chart_defaults.py` even when only a prior `release.yaml` / chart-default drift needs correction, so the generated draft PR also repairs default image tag drift.

The expected flow is:

1. Upstream tracking opens an issue.
2. Upstream tracking opens a draft PR with default version updates.
3. CI and Helm-on-kind E2E run against the draft PR.
4. A human closes the PR if the update is not acceptable, or marks it ready and merges it if it is acceptable.
5. The `release-on-merge` label triggers backend, patcher, and chart release workflows after merge.

This keeps GHCR releases tied to validated commits. Automatic upstream release detection should not directly publish images because upstream oCIS or ownCloud Web can break the local patch set, frontend URL assumptions, or E2E behavior. Closing the draft PR discards the proposed version changes because they never reach `main`.

The generated draft PR includes the `release-on-merge` label by default. Merging that PR is the explicit release approval. Remove the label before merging if the defaults should be merged without publishing release artifacts.

## Bootstrap releases

The first accepted `release-on-merge` PR should publish all three artifacts even when the upstream versions already match `release.yaml`. The release workflows fetch existing tags before resolving targets and treat missing expected tags as release targets. This means a small follow-up PR can bootstrap the initial artifacts as long as it has the `release-on-merge` label.

After the bootstrap releases exist, unchanged release targets are skipped again unless their tracked files or `release.yaml` sections change.

## Patcher-only changes

When only the patcher implementation changes, backend is not released because no backend-tracked files changed. Update `release.yaml` for the patcher image tag:

```yaml
release:
  mode: auto

patcher:
  imageTag: web-v12.3.3-subpath.2
```

Then run `python3 scripts/release/sync_chart_defaults.py`. This updates the Helm chart defaults and bumps the chart patch version, so the patcher image and chart are released together when the default patcher image changes.

For a patcher logic change against the same ownCloud Web version, increment the `subpath.N` suffix in `patcher.imageTag`, because the generated patched asset behavior changed for the same upstream Web ref.

For CI/E2E to run on the generated draft PR, configure a repository secret named `UPSTREAM_TRACKING_TOKEN` with permission to push branches and open pull requests. The tracking workflow requires this secret before creating a draft PR. GitHub's default `GITHUB_TOKEN` is not used for the PR because events caused by it may not trigger other workflows due to GitHub's recursion prevention.

`gh` can register the secret, but it cannot safely mint a repository-scoped PAT by itself in a non-interactive command. Create a fine-grained personal access token in GitHub's UI, scoped to this repository.

GitHub UI steps:

1. Open https://github.com/settings/personal-access-tokens/new.
2. Set `Token name` to `ocis-subpath upstream tracking`.
3. Set `Expiration` to a finite value, for example 90 days or 180 days.
4. Set `Resource owner` to the user or organization that owns this repository.
5. Set `Repository access` to `Only select repositories`.
6. Select this repository.
7. Under `Repository permissions`, set:
   - `Contents`: `Read and write`
   - `Pull requests`: `Read and write`
   - `Issues`: `Read and write`

![permissions](permissions.png)

8. Leave other permissions as `No access`.
9. Click `Generate token`.
10. Copy the token immediately; GitHub will not show it again.

For an organization-owned repository:

- Select the organization as `Resource owner`.
- If the organization does not appear, the organization may block fine-grained personal access tokens, or your account may not be eligible to create one for that organization.
- If the organization requires approval, the generated token may be `pending` until an organization owner approves it.
- The token only has the permissions of the user who created it. Use a dedicated automation or bot user that has access to the repository when possible.
- After creating the token, an organization owner may need to approve it from the organization's personal access token settings before the tracking workflow can create branches, issues, and pull requests.

You can also open a pre-filled token form and then confirm the selected owner/repository before generating the token:

```text
https://github.com/settings/personal-access-tokens/new?name=ocis-subpath%20upstream%20tracking&description=Create%20upstream%20tracking%20draft%20PRs%20and%20issues&expires_in=90&contents=write&pull_requests=write&issues=write
```

Required permissions:

- Contents: Read and write
- Pull requests: Read and write
- Issues: Read and write

Then register it:

```bash
read -rsp "UPSTREAM_TRACKING_TOKEN: " UPSTREAM_TRACKING_TOKEN
printf '\n'

gh secret set UPSTREAM_TRACKING_TOKEN \
  --repo "$(gh repo view --json nameWithOwner -q .nameWithOwner)" \
  --body "${UPSTREAM_TRACKING_TOKEN}"

unset UPSTREAM_TRACKING_TOKEN
```

For fish:

```fish
read --silent --prompt-str "UPSTREAM_TRACKING_TOKEN: " UPSTREAM_TRACKING_TOKEN
printf '\n'

gh secret set UPSTREAM_TRACKING_TOKEN \
  --repo (gh repo view --json nameWithOwner -q .nameWithOwner) \
  --body "$UPSTREAM_TRACKING_TOKEN"

set --erase UPSTREAM_TRACKING_TOKEN
```

Verify that the secret exists:

```bash
gh secret list \
  --repo "$(gh repo view --json nameWithOwner -q .nameWithOwner)" \
  | grep '^UPSTREAM_TRACKING_TOKEN'
```

If you already use `gh auth login` with a bot account dedicated to automation, you can inspect that token with `gh auth token`, but do not store your normal personal CLI token as `UPSTREAM_TRACKING_TOKEN` unless you intentionally want PRs to be authored with that account.

## Version examples

Move from oCIS `8.0.1` to `8.0.2`:

```text
ocis/v8.0.2-subpath.1
```

Patch this repository's backend changes while staying on oCIS `8.0.2`:

```text
ocis/v8.0.2-subpath.2
```

Move ownCloud Web from `12.3.3` to `12.4.0` without changing patcher behavior:

```text
patcher/web-v12.4.0-subpath.1
```

Change patcher behavior while staying on ownCloud Web `12.4.0`:

```text
patcher/web-v12.4.0-subpath.2
```

Update chart defaults to consume the above images:

```text
chart/v0.3.0
```
