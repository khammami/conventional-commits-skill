#!/usr/bin/env python3
"""Show which commit convention a repository already follows, before writing a message for it.

    repo_conventions.py [path]

Reports commit tooling (commitlint, release tools, hooks, CI, contributing notes), a summary of the
last 200 commit messages and the most recent headers. It only reads.
Exit status: 0 done, 2 not a git repository.
"""
from __future__ import annotations

import collections
import json
import re
import statistics
import sys
from pathlib import Path

from check_commit import Commit, _git, clean, ignored_reason

CONFIG_FILES = [
    ("commitlint", r"\.commitlintrc(\..+)?|commitlint\.config\.[cm]?[jt]s"),
    ("commitizen", r"\.czrc|\.?cz\.(toml|json|ya?ml)"),
    ("semantic-release", r"\.releaserc(\..+)?|release\.config\.[cm]?[jt]s"),
    ("release-please", r"release-please-config\.json|\.release-please-manifest\.json"),
    ("commit-and-tag-version", r"\.versionrc(\..+)?"),
    ("git-cliff", r"\.?cliff\.toml"),
    ("cocogitto", r"cog\.toml"),
    ("gitlint", r"\.gitlint"),
    ("changesets", r"\.changeset"),
]
PACKAGES = r"commitlint|semantic-release|release-please|commit-and-tag-version|standard-version|commitizen" \
           r"|^husky$|changesets|^lefthook$|simple-git-hooks"
CI_WORDS = r"commitlint|semantic-release|release-please|semantic-pull-request|git-cliff|check_commit" \
           r"|cocogitto|commitizen|conventional"
CONVENTION_TOOLS = {"commitlint", "commitizen", "semantic-release", "release-please", "cocogitto"}


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def git_value(root: str, *args: str) -> str:
    try:
        return _git(list(args), root).strip()
    except (OSError, RuntimeError):
        return ""


def find_tooling(root: Path):
    """(tool, where) pairs, the tools in use, and whether semantic-release is left unable to read `!`."""
    found: list[tuple[str, str]] = []
    packages: list[str] = []
    release_config = ""
    for folder in (root, root / ".github", root / ".config"):
        if folder.is_dir():
            for entry in sorted(folder.iterdir()):
                for tool, pattern in CONFIG_FILES:
                    if re.fullmatch(pattern, entry.name):
                        found.append((tool, str(entry.relative_to(root))))
                        if tool == "semantic-release":
                            release_config += read(entry)

    try:
        package = json.loads(read(root / "package.json") or "{}")
        for key, tool in (("commitlint", "commitlint"), ("release", "semantic-release")):
            if key in package:
                found.append((tool, f'package.json "{key}": {json.dumps(package[key])[:300]}'))
        release_config += json.dumps(package.get("release", ""))
        if "commitizen" in package.get("config", {}):
            found.append(("commitizen", "package.json config.commitizen"))
        names = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
        packages[:] = sorted(n for n in names if re.search(PACKAGES, n))
        if packages:
            found.append(("packages", ", ".join(packages)))
    except (ValueError, AttributeError, TypeError):
        found.append(("package.json", "could not be parsed"))

    for section in re.findall(r"^\[tool\.(commitizen|semantic_release|git-cliff)", read(root / "pyproject.toml"), re.M):
        found.append((section, "pyproject.toml"))
    for name in (".pre-commit-config.yaml", "lefthook.yml", ".lefthook.yml"):
        if re.search(r"commit-msg|commitlint|conventional|commitizen|gitlint", read(root / name)):
            found.append(("hook", name))

    hooks_path = git_value(str(root), "config", "--get", "core.hooksPath")
    places = [".husky", ".githooks"] + ([hooks_path] if hooks_path else [".git/hooks"])
    for place in dict.fromkeys(places):
        hook = root / place / "commit-msg"
        if hook.is_file():
            found.append(("hook", f"{place}/commit-msg"))

    workflows = sorted((root / ".github" / "workflows").glob("*.y*ml")) + [root / ".gitlab-ci.yml"]
    for workflow in workflows:
        words = sorted(set(re.findall(CI_WORDS, read(workflow))))
        if words:
            found.append(("CI", f"{workflow.relative_to(root)} ({', '.join(words)})"))

    for name in ("CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md"):
        hits = [(n, line.strip()) for n, line in enumerate(read(root / name).split("\n"), 1)
                if re.search(r"conventional commit|commit message", line, re.IGNORECASE)]
        for number, line in hits[:2]:
            found.append(("contributing", f"{name}:{number}: {line[:120]}"))
    template = git_value(str(root), "config", "--get", "commit.template")
    if template:
        found.append(("commit template", template))

    in_use = {tool for tool, _ in found}
    in_use |= {tool for tool in CONVENTION_TOOLS for name in packages if tool in name}
    bang_ignored = "semantic-release" in in_use and "conventionalcommits" not in release_config
    return list(dict.fromkeys(found)), in_use, bang_ignored


def history(root: str, limit: int = 200):
    out = git_value(root, "log", f"-n{limit}", "--no-merges", "-z", "--format=%B")
    messages = [clean(m) for m in out.split("\0") if m.strip()]
    return [lines for lines in messages if lines and not ignored_reason(lines)]


def common(counter: collections.Counter, count: int = 12) -> str:
    return ", ".join(f"{name} {number}" for name, number in counter.most_common(count))


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:] if argv is None else argv
    if args[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    start = args[0] if args else "."
    top = git_value(start, "rev-parse", "--show-toplevel")
    if not top:
        print(f"VERDICT (exit 2): {start} is not a git repository", file=sys.stderr)
        return 2
    root = Path(top)

    print(f"repository: {top} (branch {git_value(top, 'branch', '--show-current') or 'detached'})")
    tooling, in_use, bang_ignored = find_tooling(root)
    print("commit tooling:" + ("" if tooling else " none found"))
    for tool, where in tooling:
        print(f"  {tool}: {where}")
    if bang_ignored:
        print("note: semantic-release does not seem to use the conventionalcommits preset, so it ignores "
              "`!`: give every breaking change a BREAKING CHANGE footer")

    messages = history(top)
    commits = [Commit(lines) for lines in messages]
    good = [c for c in commits if c.type and c.type[0].isalpha()]
    share = len(good) / len(commits) if commits else 0
    if commits:
        print(f"history: last {len(commits)} commits (merges and fixups left out), "
              f"{len(good)} follow Conventional Commits ({share:.0%})")
    if good:
        print(f"  types: {common(collections.Counter(c.type for c in good))}")
        scopes = collections.Counter(c.scope for c in good if c.scope)
        print(f"  scopes: {common(scopes) or 'none used'} (without scope: {len(good) - sum(scopes.values())})")
        lower = sum(1 for c in good if c.description[:1].islower())
        stops = sum(1 for c in good if c.header.endswith("."))
        print(f"  descriptions: {lower} of {len(good)} start in lower case, {stops} end with a period")
    if commits:
        lengths = [len(c.header) for c in commits]
        print(f"  header length: median {statistics.median(lengths):g}, longest {max(lengths)}")
        footers = collections.Counter(f["token"] for c in commits for f in c.footers)
        if footers:
            print(f"  footers: {common(footers, 8)}")
        print("recent headers:")
        for commit in commits[:8]:
            print(f"  {commit.header[:120]}")
    tag = git_value(top, "describe", "--tags", "--abbrev=0")
    print(f"latest tag: {tag or 'none'}")

    configured = sorted(CONVENTION_TOOLS & in_use)
    if configured:
        verdict = f"configured ({', '.join(configured)}): read that configuration and follow it"
        if commits and share < 0.7:
            verdict += f"; only {share:.0%} of the history complies"
    elif not commits:
        verdict = "no history to learn from: use the defaults"
    elif share >= 0.7:
        verdict = "uses Conventional Commits: follow the types and scopes above"
    elif share < 0.3:
        verdict = "does not use Conventional Commits: follow its own style unless the user wants to adopt them"
    else:
        verdict = "mixed history: use Conventional Commits and tell the user the history is mixed"
    print(f"VERDICT (exit 0): {verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
