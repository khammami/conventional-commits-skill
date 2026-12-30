# Writing good messages

The specification only defines `feat`, `fix` and breaking changes. The rest of this page is common practice; a
project's own rules come first.

## Choosing the type

Ask in this order, and stop at the first yes. Whatever the answer, add `!` and a footer if users must change something.

1. Does it undo an earlier commit? `revert`.
2. Do users of the code get something they could not do before? `feat`.
3. Does it make wrong behaviour right? `fix`.
4. Same behaviour, faster or lighter? `perf`.
5. Code reorganized, behaviour unchanged? `refactor`.
6. Only whitespace, formatting, semicolons? `style`. A change to how the interface looks is `feat` or `fix`.
7. Only tests? `test`. Only documentation or comments? `docs`.
8. Build system, packaging or dependencies (Gradle, npm)? `build`. Pipelines such as GitHub Actions? `ci`.
9. None of these (repository housekeeping, release chores)? `chore`.

Close calls:

| Change | Type |
| --- | --- |
| A bug fix with the test that proves it | `fix`, one commit |
| A dependency upgrade | `build(deps)`; `fix(deps)` when it repairs something users hit, so that a release follows |
| A security patch | `fix` |
| Renaming or removing something public | `refactor!` or `feat!`, with a `BREAKING CHANGE:` footer |
| A setting whose new default changes behaviour | `feat` or `fix` by its effect, not `chore` |
| Documentation or course material is the product | new page or exercise: `feat`; wrong instruction corrected: `fix`; rewording: `docs` |

## Scope

- A noun for an area of the code: module, package, screen, layer. `fix(parser): ...`
- Use the names already in the history (`repo_conventions.py` lists them).
- A change that covers several areas can list them, `feat(api,cli):`, or drop the scope.
- Not an issue number (that goes in a footer), a file path or a person.

## Description

- It completes "If applied, this commit will ...": `add`, `remove`, `handle`, not `added` or `adds`.
- Say what changes for whoever reads the log: `fix: skip empty rows in the roster file`, not `fix: bug` or
  `fix: update roster.py`.
- Lower-case first letter, no final period. commitlint also refuses a leading acronym or name, so reword:
  `docs: fix a typo in the README`, not `docs: README typo`.
- French typography puts a space before a colon. The header does not: `feat: ajouter ...`, never `feat : ...`.

## Body

- One blank line after the header.
- Why the change was needed, what happened before, and side effects. Wrap long lines.
- A line after a blank line that starts `Word: text` can be read as a footer, and a paragraph starting `fix: ...` or
  `feat: ...` is counted by release-please as a second change. Reword such lines unless that is the intent.

## Footers

- `Token: value` or `Token #value`, with `-` in place of spaces in the token.
- Common: `Refs: #12`, `Closes: #12` (GitHub closes the issue when the commit reaches the default branch),
  `Reviewed-by:`, `Co-authored-by:`, `Signed-off-by:`. A sign-off is a legal statement by a person: add it only when
  they ask, for example with `git commit -s`.
- Keep them in one block at the end, with `BREAKING CHANGE:` in its own paragraph just above that block.

## Splitting

A diff that fixes a parser bug, documents the rule and upgrades Gradle is three commits:

```text
fix(parser): ignore blank lines
docs: describe the blank-line rule
build(deps): upgrade the Gradle wrapper
```

Stage by file (`git add <paths>`) or by hunk (`git add -p`) and check `git diff --staged` before each commit.

## Better messages

| Instead of | Write |
| --- | --- |
| `Added login.` | `feat(auth): add a login screen` |
| `fix: bug` | `fix(roster): handle a missing email column` |
| `feat(#123): export` | `feat: export grades as CSV` with `Refs: #123` in the footer |
| `update README.md` | `docs: explain how to install` |
| `wip` | Fine on a private branch; squash it before merging |

A French example:

```text
fix(etudiants): ignorer les lignes vides du fichier CSV

L'import échouait dès qu'une ligne vide terminait le fichier.

Refs: #12
```
