# CI/CD

[automation-traverse](https://github.com/SudoVim/automation-traverse) is a sibling with the same CI/CD shape: GitHub Actions, uv, PyPI, Dependabot, and docs on `docs.sudovim.net`. When you change CI/CD here, check whether automation-traverse needs the same change and flag it to Michael. Keep this file aligned with `docs/ci-cd.md` in that repo.

## Workflows

| File | Trigger | Role |
|------|---------|------|
| `.github/workflows/python.yml` | push | `uv sync --locked`, then format, pyright, tests, and docs on Python 3.10–3.14 (`ubuntu-22.04`). The test step uses the runner's Google Chrome when it is already installed, and otherwise `browser-actions/setup-chrome`. `test_new_tab_user_agent.py` launches that Chrome; a missing Chrome fails that test when `CI` is set. |
| `.github/workflows/publish.yml` | `workflow_dispatch` (`patch`, `minor`, or `major`) | Bump the version, build, publish to PyPI, push the tag, open the GitHub release, dispatch docs |
| `.github/workflows/docs.yml` | pull request, push to `master`, tag `v*`, `workflow_dispatch` | Build Sphinx and sync it to the `PackageDocs` stack in `SudoVim/infra` |
| `.github/dependabot.yml` | weekly, Saturday 08:00 `America/Chicago` | Grouped updates for GitHub Actions and for uv |

Python CI runs on push, including Dependabot branches in this repository. The docs workflow is what runs on pull requests. Release concurrency does not cancel an in-progress run. Docs concurrency is one group per pull request, `publish_ref`, or ref, and it cancels the older run.

Pinned actions: `actions/checkout@v7`, `astral-sh/setup-uv@v10.4.2`, `browser-actions/setup-chrome@v2.2.0`, `aws-actions/configure-aws-credentials@v6.3.2`, `pypa/gh-action-pypi-publish@release/v1`.

## Release

The operator sequence (test plan, run, merge, dispatch, verify) is in [release-process.md](release-process.md). automation-traverse records its sequence in [pull request #54](https://github.com/SudoVim/automation-traverse/pull/54).

`publish.yml` uses Python 3.10.

1. Install only the `release` group: `uv sync --locked --only-group release --no-install-project`.
2. `bump2version --no-commit --no-tag`, then `uv lock`. Commit `pyproject.toml`, `.bumpversion.cfg`, and `uv.lock` together, then create the annotated tag `v<new>`.
3. `uv build`.
4. Publish to PyPI with trusted publishing. The workflow grants `id-token: write` and does not pass an API token. The job sets no GitHub environment. The trusted publisher on PyPI should match workflow file `publish.yml` and an empty environment.
5. `git push --follow-tags`, then `gh release create --generate-notes` with the `release-notes` block from [default-behavior.md](default-behavior.md) as the body. GitHub prepends that body to the generated pull-request list.
6. Dispatch `docs.yml` twice, both with `--ref master`: once with `publish_ref` set to the new tag, once with no input.

The PyPI upload runs before the push. A rejected upload leaves `master` unmoved, so the next dispatch retries the same version.

## Docs

`docs.yml` publishes to `https://docs.sudovim.net`. The Docs hosting section of `AGENTS.md` has the longer form.

- `master`, and a dispatch with an empty `publish_ref`, publish `https://docs.sudovim.net/automation-entities/latest/`.
- A tag `v<major>.<minor>.<patch>`, or a dispatch whose `publish_ref` is that tag, publishes `https://docs.sudovim.net/automation-entities/<version>/` and leaves older versions in place. The dispatch checks out the tag and still assumes the `master` IAM role.
- A pull request from this repository publishes `https://docs.sudovim.net/automation-entities/pr/<number>/`, comments that URL, and sends `X-Robots-Tag: noindex`. The prefix is removed after 30 days.
- `master` and tags assume `arn:aws:iam::557423447832:role/docs-automation-entities`. Pull requests assume `arn:aws:iam::557423447832:role/docs-automation-entities-preview`, which can write only `pr/`. Dependabot and pull requests from forks still build the docs and skip the publish.
- The Sphinx build sets `html_baseurl` to `https://docs.sudovim.net/<prefix>/`, including the trailing slash.

A push made with `GITHUB_TOKEN` does not start other workflows. The tag push from the release job does not publish docs on its own. The release job dispatches `docs.yml` for that.

## Fixes and gotchas

- **Lockfile and the version bump.** `uv sync --locked` fails once `pyproject.toml` moves ahead of `uv.lock`. The release job installs bump2version only, bumps with `--no-sync`, runs `uv lock`, and commits the lockfile in the same commit as the version. Tagging before that lock leaves a tag that CI cannot install. This landed here first and was ported to automation-traverse in [PR #32](https://github.com/SudoVim/automation-traverse/pull/32).
- **Trusted publishing.** Uploads use `pypa/gh-action-pypi-publish` and the workflow OIDC token. This repo stopped passing `PYPI_API_TOKEN` when the upload moved ahead of the tag push. automation-traverse made the same switch in [PR #31](https://github.com/SudoVim/automation-traverse/pull/31).
- **Publish before push.** Pushing the tag first means a rejected PyPI upload still moves `master`. This repo uploads first.
- **Docs dispatch.** The `v1.0.6` tag did not refresh the site until the release job dispatched `docs.yml`, because a `GITHUB_TOKEN` push does not start workflows. `publish_ref` such as `v1.2.3` selects the version prefix. An empty input publishes `latest`.
- **Default-behavior notes.** The job reads the `release-notes` block in [default-behavior.md](default-behavior.md) before it bumps the version. An empty block fails the job and leaves `master` and PyPI unchanged. The release step prepends that block to the generated notes.
- Do not bump the package version for a docs-host change or for a change to these notes.

## Differences from automation-traverse

Compared with `master` of automation-traverse. `python.yml` and `dependabot.yml` match. These do not:

| Topic | automation-entities | automation-traverse |
|-------|---------------------|----------------------|
| PyPI upload | Before `git push`. A rejected upload leaves `master` unmoved. | After the tag push and the GitHub release. |
| Release notes | Generated pull-request list, with the `release-notes` block from `docs/default-behavior.md` prepended. | `gh release create --generate-notes` only. |
| Build | `uv build` | `uv run python -m build` |
| Docs install | `uv sync --locked` | `uv lock`, then `uv sync --locked`, so a tag whose version moved ahead of the lockfile still installs |
| Trusted publishing | OIDC, workflow file `publish.yml`, no GitHub environment, no API token. The workflow does not comment on the publisher match. | Same action, permissions, and publisher match. The workflow comments say so ([PR #31](https://github.com/SudoVim/automation-traverse/pull/31)). |
| Docs IAM roles | `docs-automation-entities` and `docs-automation-entities-preview` | `docs-automation-traverse` and `docs-automation-traverse-preview` |

Both release jobs already use the lockfile fix from [automation-traverse PR #32](https://github.com/SudoVim/automation-traverse/pull/32): install only the `release` group, pass `--no-sync` to bump2version, then `uv lock` before the version commit. Traverse's copy of that step has a longer comment. The commands match.
