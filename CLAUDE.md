# nicobc — project conventions

Personal portfolio built to signal staff-level data engineering to hiring managers, CTOs, and CDOs.

## Workflow

- **Never commit or push to `main`.** Run `git branch --show-current` before committing. If it prints `main`, cut a branch first.
- **Follow `RELEASING.md`** for any branch, push, PR, merge, or tag.
- **Track work in GitHub issues.** Read the issue before starting: `gh issue view <N>`. Its acceptance criteria define done.
- **Be opinionated, not sycophantic.** Push back on bad ideas about priorities, architecture, implementation, or copy, and explain why.

## Design

- Simplest correct solution. No abstraction, module, or option until something needs it.
- One home per concept. Before adding something, look for what already does it.
- Raise structural problems before building on top of them.

## Frontend

- One shared component per kind of element. Reuse or extend it; never restyle the same kind of element by hand on a page.
- Colors, spacing, and type sizes come from `site/src/styles/tokens.css`. No one-off values.
- A new component or token needs a reason the existing ones don't cover. State it in the PR.

## Tests

- Unit tests touch no external system, not even a local Spark session. Tests that do are integration tests.

## Site copy

- Welcome the reader in a personal tone. In the technical text, talk about Spark and use "you" sparingly. Never sound colloquial or condescending.
- Use Spark's vocabulary (partial aggregation, shuffle, stage) and explain each term in the same sentence. Leave out a term that needs a detour.
- Show real output. Read plans, numbers, and screenshots from the experiment files, and say when something is cut.
- Write like a person. No "X, not Y" contrasts, rhetorical triples, punchline fragments, or marketing tone.
