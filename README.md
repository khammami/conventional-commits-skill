# Conventional Commits skill for Claude

Helps Claude write, check and fix commit messages and pull request titles with [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/), in Claude Code and on claude.ai.

- Writes the message from your staged diff, following your repository's own types, scopes and tools.
- Checks messages with a bundled script: the specification alone, or with the rules of commitlint's `config-conventional`.
- Marks breaking changes in a form that release tools read. `!` alone, for example, releases nothing with semantic-release's default preset.
- Works out the next SemVer version and a changelog from the git history.
- Sets up a commit hook (Python, no Node needed), commitlint, or a GitHub Actions check.

It bundles the specification in English and French.

This is an unofficial project. It is not affiliated with or endorsed by the Conventional Commits project or Anthropic.

## Install

### Claude Code

In a session, on Claude Code 2.1.275 or later:

```text
/plugin install conventional-commits --marketplace khammami/conventional-commits-skill
```

On older versions:

```text
/plugin marketplace add khammami/conventional-commits-skill
/plugin install conventional-commits@conventional-commits-skills
```

Then ask Claude to commit your changes, or call the skill with `/conventional-commits:conventional-commits`. Claude Code may ask for permission before it runs one of the skill's scripts.

To use it without the plugin system, copy the `conventional-commits` folder into `~/.claude/skills/` (or a project's `.claude/skills/`) and call it with `/conventional-commits`.

The scripts need git and Python 3.8 or later. If your Claude Code session also loads the skills you uploaded to claude.ai, you may see this one twice: keep one.

### Claude on the web and desktop

1. In **Settings > Capabilities**, turn on code execution and file creation.
2. Get this repository (`git clone`, or **Code > Download ZIP** on GitHub), then zip the `conventional-commits` folder itself:

   ```bash
   zip -r conventional-commits.zip conventional-commits -x '*/__pycache__/*'
   ```

3. Open the **Plugins** page (claude.ai/plugins), choose **Add > Upload plugin**, pick the zip and turn the skill on. If your sidebar still shows **Customize**, go to **Customize > Skills** and use **Upload a skill** there.
4. Paste a diff, or describe a change, and ask: "Write the commit message."

Anthropic's guides: [Create custom skills](https://claude.com/docs/skills/how-to) and [Use skills in Claude](https://support.claude.com/en/articles/12512180-using-skills-in-claude). On Team and Enterprise plans, an owner controls whether members can upload.

## Use the scripts without Claude

```bash
python3 conventional-commits/scripts/check_commit.py -m "feat(api): add export"
python3 conventional-commits/scripts/check_commit.py --conventional --range main..HEAD
python3 conventional-commits/scripts/next_version.py --changelog
```

`check_commit.py` exits with 0 (valid), 1 (invalid) or 2 (could not run). For the commit hook and the CI check, see [tooling.md](conventional-commits/references/tooling.md).

## What is inside

| Path | Contents |
|---|---|
| `conventional-commits/SKILL.md` | What Claude reads first: the project's convention, how to write a message, breaking changes, workflows |
| `conventional-commits/references/` | `writing.md` (types, scopes, examples), `tooling.md` (how commitlint, semantic-release and release-please differ; hook and CI setup), `spec/` (the specification) |
| `conventional-commits/scripts/` | `check_commit.py`, `repo_conventions.py`, `next_version.py` (Python standard library only) |
| `conventional-commits/assets/` | `commit-msg` (git hook), `commit-lint.yml` (GitHub Actions) |
| `tests/` | Unit tests; `tests/behaviour/` compares the skill with the real tools ([details](tests/behaviour/README.md)) |
| `.claude-plugin/` | The Claude Code marketplace manifest |

## Maintain

The specification is final; what ages is the description of the tools.

1. Run `python3 -m unittest discover -s tests`.
2. Run `tests/behaviour/run.py` against newer tool releases, and update `references/tooling.md` for what differs.
3. Raise `version` in `.claude-plugin/marketplace.json`, so installed copies update.
4. Keep the `description` line in `conventional-commits/SKILL.md` free of `: ` (colon and space), which breaks the unquoted YAML.

## What was checked

- 26 unit tests pass on Linux with Python 3.13 and 3.8, including the commit hook in a real git repository.
- On 853 generated messages, `--conventional` differs from commitlint 21.3.0 only where it is stricter: it refuses `feat(): x` and a body with no blank line before it, as the specification does, while commitlint accepts the first and only warns about the second.
- The table of tool differences matches semantic-release's commit analyzer 14.0.0 and release-please 17.13.1. The rule for when git still reads trailers matches git 2.43 on 1,132 paragraphs.
- The marketplace passes `claude plugin validate`, and the plugin installs from GitHub in Claude Code 2.1.358 with both methods above (run as `claude plugin` commands).
- Added to a claude.ai account, the skill loads and its scripts run.
- The copies of the specification are identical to its source at the commit named in [MIRROR-README.md](conventional-commits/references/spec/MIRROR-README.md).
- Not tested: uploading the zip from the Plugins page, Windows and macOS, the CI workflow on GitHub Actions, and how often Claude picks the skill up without being asked.

## License and credits

The specification in `conventional-commits/references/spec/` is by the Conventional Commits contributors and copied unmodified. The website licenses its content under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), and its repository carries the MIT license ([license text](conventional-commits/references/spec/LICENSE-MIT.txt)).

No license has been chosen yet for the rest of this repository, so normal copyright applies to it.
