# How tools read a message, and how to enforce the convention

Contents: [what differs between tools](#what-differs-between-tools), [commitlint](#commitlint),
[semantic-release](#semantic-release), [release-please](#release-please), [squash merges](#squash-merges),
[the bundled hook](#the-bundled-git-hook), [the bundled CI check](#the-bundled-ci-check).

Behaviour below was observed on: commitlint 21.3.0 with config-conventional; semantic-release's commit analyzer 14.0.0
and notes generator 15.0.1 (the majors semantic-release 26 uses) with conventional-changelog-conventionalcommits 10.4.3;
release-please 17.13.1; git 2.43. Tools change: if a project's tool disagrees with this page, the tool is right about
the project.

## What differs between tools

| Message | commitlint | semantic-release, default preset | semantic-release, `conventionalcommits` preset | release-please |
| --- | --- | --- | --- | --- |
| `feat!: x` | accepts | **no release** | major | major |
| `feat!: x` and a `BREAKING CHANGE:` footer | accepts | major | major | major |
| `fix: x` and a `BREAKING-CHANGE:` footer | accepts | **patch** | major | major |
| `fix: x` and lower-case `breaking change:` | accepts | major | major | **patch** |
| `fix: x` and `* BREAKING CHANGE:` | accepts | major | major | **patch** |
| `fix: x` and `BREAKING CHANGES:` | accepts | patch | patch | patch |
| `revert: <header>` and `This reverts commit <sha>.` | accepts | patch | patch | read as a revert |
| `revert(api): x` and that line | accepts | **no release** | **no release** | read as a revert |
| `feat:x` | rejects | no release | no release | **accepts** |
| `feat(): x` | accepts | minor | minor | **ignores the commit** |

Also: release-please keeps only the last line of a `BREAKING CHANGE:` footer whose continuation lines are indented, and
counts a body paragraph starting `fix: ...` as a second change. Text placed after a `BREAKING CHANGE:` footer can end up
in the breaking-change note.

The safe form for a breaking change is therefore `!` in the header plus a one-line `BREAKING CHANGE:` footer.

## commitlint

`@commitlint/config-conventional` adds these rules to the specification:

- type from: `build chore ci docs feat fix perf refactor revert style test`, in lower case
- description not empty, no final period, not starting with a capital (this also rejects `fix: PDF export`)
- header at most 100 characters; body and footer lines at most 100 (lines with a URL or an email trailer are exempt)
- a missing blank line before the body or footers is only a warning

It does not read `feat():` as an error. Setup in a Node project:

```bash
npm install --save-dev @commitlint/cli @commitlint/config-conventional husky
echo "export default { extends: ['@commitlint/config-conventional'] };" > commitlint.config.mjs
npx husky init
echo 'npx --no -- commitlint --edit $1' > .husky/commit-msg
```

`husky init` also creates `.husky/pre-commit` containing `npm test`: delete it if the project has no tests to run
there. In Windows PowerShell 5, `>` writes UTF-16, which git cannot run: create these two files in an editor.

To change rules, add a `rules` key, for example `'scope-enum': [2, 'always', ['api', 'ui']]`. Check a range in CI with
`npx commitlint --from <base> --to <head> --verbose`.

## semantic-release

Default release rules: breaking change major; `feat` minor; `fix`, `perf` and reverts patch; other types none.

The default preset (`angular`) does not read `!`: a `feat!:` header does not match it, so without a footer the commit
releases nothing, and with a footer it releases a major but is not listed under Features. Either keep that preset, always
write the footer and leave `!` out, or select the `conventionalcommits` preset for both the analyzer and the notes, after
`npm install --save-dev conventional-changelog-conventionalcommits`:

```json
{
  "plugins": [
    ["@semantic-release/commit-analyzer", { "preset": "conventionalcommits" }],
    ["@semantic-release/release-notes-generator", { "preset": "conventionalcommits" }],
    "@semantic-release/npm",
    "@semantic-release/github"
  ]
}
```

A `plugins` list replaces the default one, so keep every plugin the project needs.

## release-please

It reads `!` and `BREAKING CHANGE:`, and uses the reference parser with its own additions. A footer `Release-As: x.y.z`
in a commit body asks for that version. It reads squash-merged history best: one conventional header per pull request.

## Squash merges

With squash merging, the message that lands on the main branch is often the pull request title, not the branch's
commits. On GitHub the default takes the commit's title and message when the pull request has one commit, and the
pull request title with the list of commits when it has more. The repository can change this under
**Settings > General > Pull Requests** (the default commit message of **Allow squash merging**), for example to always
use the pull request title.

So: check the title (`check_commit.py --title="..."`), and when a change breaks something, put the `BREAKING CHANGE:`
footer in the pull request description if the repository copies it, or type it in the merge box.

## The bundled git hook

No Node needed, only Python 3.8 or later. From the repository root, with `<skill>` the skill's folder:

```bash
mkdir -p .githooks
cp "<skill>/assets/commit-msg" "<skill>/scripts/check_commit.py" .githooks/
chmod +x .githooks/commit-msg
git config core.hooksPath .githooks
```

- Every clone has to run the `git config` line once. Say so in the README.
- `core.hooksPath` replaces `.git/hooks`: move any hook already there, and do not use it next to husky.
- On Windows, keep LF line endings (add `.githooks/* text eol=lf` to `.gitattributes`) and record the executable bit
  with `git update-index --chmod=+x .githooks/commit-msg` after `git add`.
- Edit `ARGS` in `commit-msg` to set the project's types (`--types`) or header length (`--max-header`).
- `git commit --no-verify` skips any hook; only CI enforces.

## The bundled CI check

Copy `assets/commit-lint.yml` to `.github/workflows/` and keep `.githooks/check_commit.py` in the repository. It checks
the pull request title and every commit of the pull request. In a squash-only repository the title is what matters:
delete the step that checks the commits if contributors need not follow the convention on their branches.
