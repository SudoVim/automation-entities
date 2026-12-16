# Release process

Operator sequence for cutting a release. [ci-cd.md](ci-cd.md) describes what `publish.yml` does inside the job. This page is the order of steps around that job.

This is the sequence used to ship 1.1.0. It is a starting point. Change it when a later release does something different.

A feature pull request leaves the version at the last release. `.github/workflows/publish.yml` bumps `pyproject.toml`, `.bumpversion.cfg`, and `uv.lock`, tags `v<new>`, and publishes.

[automation-traverse pull request #54](https://github.com/SudoVim/automation-traverse/pull/54) records that repository's sequence in `docs/release-process.md`. The operator steps are the same. This repository uploads to PyPI before it pushes the tag.

## Choose the bump

The last release is the git tag, the GitHub Release, and `version` in `pyproject.toml` and `.bumpversion.cfg`. Those should match before a release starts.

| Since the last tag | `publish.yml` input | Example |
|--------------------|---------------------|---------|
| Bug fix | `patch` | 1.1.0 → 1.1.1 |
| Behavior change | `minor` | 1.0.6 → 1.1.0 |
| Breaking change | `major` | 1.1.0 → 2.0.0 |

1.1.0 was a `minor` bump. Behavior since `v1.0.6` shipped as a minor release.

## 1. Open the test plan

Add `docs/release-test-plan-v<version>.md` on its own pull request. The 1.1.0 plan is [release-test-plan-v1.1.0.md](release-test-plan-v1.1.0.md).

The plan names the last release, the next version, and the bump input. It says the version files stay on the last release until `publish.yml` is dispatched. It lists the console checks for behavior since the last tag. The browser sections need Chrome or Chromium on the machine that runs them.

The same pull request edits the marked block in [default-behavior.md](default-behavior.md). `publish.yml` prepends that block to the generated GitHub Release notes. The block starts with the heading `Default behavior`, names this version, and states each default that changed for existing callers. When no default changed, the block says so. The job stops before the version bump when the block is empty. After the release, copy the block under a version heading on that page and replace the marked block with the text for the following release.

That pull request leaves the version files unchanged. Python CI (`check-merge` on 3.10–3.14) and the docs preview should be green before it is merged.

## 2. Run the plan and post the result

Run the plan on the test-plan branch when that branch is `master` plus the plan. For 1.1.0 that was [PR #91](https://github.com/SudoVim/automation-entities/pull/91). The code under test was the code about to merge.

From the repo root:

```bash
uv sync --locked
make check
```

`make check` is the local form of `.github/workflows/python.yml`: format, pyright, the test suite, and the docs build. `make test` is the suite inside that gate. The suite mocks the browser and the network.

Then run each console section in the plan with `uv run python`. Quit each browser before starting the next one.

Post the result on the test-plan pull request. Include:

- that `make check` passed
- each live section, with the values the plan named
- the Chrome version that ran the live sections

The 1.1.0 result is [this comment](https://github.com/SudoVim/automation-entities/pull/91#issuecomment-7735024850).

## 3. Merge the test-plan pull request

Merge with a merge commit after the checks are green and the result is on the pull request. This repository deletes the head branch on merge.

Dispatch the release from `master` after that merge.

## 4. Dispatch

Confirm all of these on `origin/master` before dispatching:

- `master` contains the merge of the test plan
- `pyproject.toml` is still the previous version
- the new tag and GitHub Release are absent
- no `publish.yml` run is in progress

Dispatch from `master` with the bump chosen above. 1.1.0 used `minor`:

```bash
gh workflow run publish.yml --repo SudoVim/automation-entities --ref master -f version=minor
```

Watch the run until it finishes. For 1.1.0 that was [run 49541027606](https://github.com/SudoVim/automation-entities/actions/runs/49541027606).

The job bumps the version, updates the lockfile, commits, creates the annotated tag, builds, uploads to PyPI, pushes the commit and tag, opens the GitHub Release with the default-behavior block prepended to the generated notes, and dispatches `docs.yml` twice. A rejected upload leaves `master` unmoved. The job steps and the failure modes are in [ci-cd.md](ci-cd.md).

## 5. Verify the release

After the publish job succeeds:

- `master` has a commit `Bump version: <old> → <new>`, and `pyproject.toml` shows `<new>`
- `gh release view v<new>` is a published release, and the body starts with the Default behavior block from [default-behavior.md](default-behavior.md), then the generated pull-request list
- `https://pypi.org/pypi/automation-entities/<new>/json` lists the wheel and the sdist
- both docs runs succeed: one publishes `automation-entities/<new>`, the other publishes `automation-entities/latest`
- these pages return 200 and the title is `Automation Entities <new> documentation`:
  - `https://docs.sudovim.net/automation-entities/<new>/`
  - `https://docs.sudovim.net/automation-entities/latest/`

The publish job is what starts the two docs runs. Wait for those runs, then check the public pages.

## 1.1.0

| Item | Value |
|------|--------|
| Previous release | `v1.0.6` |
| Bump | `minor` |
| Test plan | [PR #91](https://github.com/SudoVim/automation-entities/pull/91), merged as `a25a7f1` |
| Plan result | [comment on PR #91](https://github.com/SudoVim/automation-entities/pull/91#issuecomment-7735024850) |
| Publish run | [49541027606](https://github.com/SudoVim/automation-entities/actions/runs/49541027606) |
| Version commit | `3216cf8` (`Bump version: 1.0.6 → 1.1.0`) |
| GitHub Release | https://github.com/SudoVim/automation-entities/releases/tag/v1.1.0 |
| PyPI | https://pypi.org/project/automation-entities/1.1.0/ |
| Version docs | https://docs.sudovim.net/automation-entities/1.1.0/ ([run 49541126935](https://github.com/SudoVim/automation-entities/actions/runs/49541126935)) |
| Latest docs | https://docs.sudovim.net/automation-entities/latest/ ([run 49541131316](https://github.com/SudoVim/automation-entities/actions/runs/49541131316)) |

The live checks used Chrome 159.0.8154.58. Local Python was 3.10.12. `make check` reported 226 passed.
