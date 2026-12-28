# Releasing

Work is tracked in GitHub issues, grouped into milestones. Each issue goes through a branch, a pull request and a squash merge. Pushing a CalVer tag deploys to production; the tag is the deploy decision and is always manual.

## Issues

An issue states why the work matters and lists its acceptance criteria. Its title follows the commit convention, so it can become the PR title. Open means not finished; there are no other statuses to maintain.

Before starting work, read the issue: `gh issue view <N>`. Work discovered along the way gets its own issue.

## Commit convention

`type(scope): description`

- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `perf`, `ci`, `chore`, `build`, `revert`.
- Scope is a short lowercase name for the area changed, such as `spark` or `site`. Hyphens and digits are allowed.
- `agent` is reserved for agent-facing files: `.claude/` and `CLAUDE.md`.

PR titles must follow it, because they become the commit messages on `main`. Commits on a branch are free-form: squash merging discards them.

## Branches

Cut short-lived branches from `main` and name them `type/N-slug`, where `N` is the issue number (e.g. `chore/54-github-issues`). Each branch gets its own Cloudflare Pages preview deployment.

## PR scope

One issue = one PR. Combine issues only when they directly depend on each other. A focused PR is easier to review and revert.

The PR description becomes the commit body on `main`. Keep it current when new commits change the scope, and include `Closes #N` so the merge closes the issue.

Add a test plan only when there is something to test, and tick its items as they are validated.

## Process

1. Cut a branch:
   ```bash
   git fetch origin
   git switch -c type/N-slug origin/main
   ```
2. Commit, then push: `git push -u origin type/N-slug`
3. Create the PR with `Closes #N` in its description: `gh pr create --base main`
4. Watch the checks: `gh pr checks <PR> --watch`. CI is authoritative; passing locally is not sufficient. Fix failures on the branch and push again. Never merge a failing PR.
5. Check the issue's acceptance criteria and tick the ones that are met.
6. Get explicit approval from the owner, then merge: `gh pr merge <PR> --squash --delete-branch`
7. Clean up. `-D` is required because git does not recognise a squash-merged branch as merged.
   ```bash
   git switch main
   git pull origin main
   git branch -D type/N-slug
   ```

## Releases

A milestone ships as one release once all its issues are closed. It needs a tag when it changes non-test files under `app/src/` or `pipelines/`. Changes confined to CI config, tests, `.claude/` or documentation do not.

With the owner's approval, tag `main`:

```bash
git fetch origin main
git tag vYYYY.MM.N origin/main
git push origin vYYYY.MM.N
```

`N` increments within the month: `v2026.05.6` follows `v2026.05.5`. Watch the deploy with `gh run watch <run-id>` and report whether it succeeded.

## Testing GitHub Actions workflows

Push the change, start it with `gh workflow run <file> --ref <branch>`, and watch it with `gh run watch <run-id>`. On failure, read the logs with `gh run view <run-id> --log-failed`, fix and repeat without waiting for the owner to paste output.

If the workflow has no `workflow_dispatch` trigger, add one temporarily and remove it before merging.
