# Behaviour checks

For maintainers. The skill does not need any of this. `run.py` compares what the skill says and does with the real tools:

| Check | What it compares |
| --- | --- |
| commitlint | `check_commit.py --conventional` and `@commitlint/config-conventional` on generated messages |
| table | the "What differs between tools" table in `references/tooling.md` and semantic-release's commit analyzer (both presets) and release-please |
| git | when the checker says git reads a paragraph as trailers, and `git interpret-trailers` |

## Run

Needs Python 3.8 or later, git, and Node 22 or later.

```bash
cd tests/behaviour
npm install --ignore-scripts
python3 run.py
```

`package.json` pins the versions that `references/tooling.md` names. To check newer releases, install them (for example
`npm install --ignore-scripts release-please@latest`), run again, and update the table and the versions in
`references/tooling.md` for whatever differs.
