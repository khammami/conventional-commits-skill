#!/usr/bin/env python3
"""Work out the next SemVer version and a changelog from Conventional Commits.

    next_version.py                    commits since the last release tag
    next_version.py --changelog        also print the changelog section in Markdown
    next_version.py --from v1.2.0      commits since another ref

A breaking change is a major release, feat a minor one, fix a patch. A revert of a commit in the
same range cancels it; a revert of released work counts as a patch (a tool habit, not in the spec).
It only reads the repository. Exit status: 0 done, 2 could not run.
"""
from __future__ import annotations

import argparse
import datetime
import re
import sys

from check_commit import REVERTED, Commit, _git, _plural, check, ignored_reason, log_commits

SECTIONS = [("feat", "Features"), ("fix", "Bug fixes"), ("perf", "Performance"), ("revert", "Reverts")]


def release_tags(repo: str, to: str, prefix: str | None):
    """The highest X.Y.Z tag reachable from `to`, and other version-like tags."""
    tags = [t for t in _git(["tag", "--list", "--merged", to], repo).split("\n") if t]
    start = "v?" if prefix is None else re.escape(prefix)
    pattern = re.compile(rf"^{start}(\d+)\.(\d+)\.(\d+)$")
    found = [(tuple(map(int, m.groups())), t) for t in tags for m in [pattern.match(t)] if m]
    others = [t for t in tags if re.search(r"\d+\.\d+\.\d+", t) and not pattern.match(t)]
    return (max(found) if found else None), others


def read_commits(repo: str, revisions: str):
    """The commits of a range as dictionaries, and how many were skipped."""
    commits, skipped = [], 0
    for sha, lines in log_commits(revisions, repo):
        header = lines[0] if lines else ""
        reason = ignored_reason(lines)
        by_git = bool(reason) and header.startswith(("Revert ", "revert "))
        if reason and not by_git and reason != "fixup or squash commit":
            skipped += 1
            continue
        parsed = Commit(lines)
        kind = "revert" if by_git else (parsed.type or "").lower() or None
        reverts = []
        if kind == "revert":
            reverts = REVERTED.findall("\n".join(lines))
            for footer in parsed.footers:
                if footer["token"].lower() == "refs":
                    reverts += re.findall(r"\b[0-9a-f]{7,40}\b", " ".join(footer["value"]))
        problems = []
        if reason == "fixup or squash commit":
            problems.append("an unsquashed fixup or squash commit")
        elif not by_git:
            options = argparse.Namespace(conventional=False, types=None, max_header=0)
            problems = [f"[{code}] {text}" for level, code, text in check(parsed, options)
                        if level == "error" and code.startswith("breaking")]
        commits.append({
            "sha": sha, "header": header, "type": kind, "scope": parsed.scope,
            "description": parsed.description or header, "breaking": parsed.breaking,
            "note": parsed.breaking_note, "reverts": [r.lower() for r in reverts], "problems": problems,
        })
    return commits, skipped


def cancel_reverts(commits):
    """Drop commits that are reverted within the range, together with the revert."""
    cancelled = set()
    for revert in reversed(commits):  # newest first, so that reverting a revert restores
        if revert["sha"] in cancelled or not revert["reverts"]:
            continue
        hits, unresolved = set(), False
        for target in revert["reverts"]:
            matched = {c["sha"] for c in commits if c is not revert and c["sha"].startswith(target)}
            hits |= matched - cancelled
            unresolved |= not matched
        cancelled |= hits
        if hits and not unresolved:
            cancelled.add(revert["sha"])
    return [c for c in commits if c["sha"] not in cancelled], len(cancelled)


def changelog(commits, title: str) -> str:
    def entry(commit, text):
        scope = f"**{commit['scope']}:** " if commit["scope"] else ""
        return f"- {scope}{text} ({commit['sha'][:7]})"

    blocks = [f"## {title} ({datetime.date.today().isoformat()})"]
    breaking = [entry(c, c["note"] or c["description"]) for c in commits if c["breaking"]]
    if breaking:
        blocks.append("### Breaking changes\n\n" + "\n".join(breaking))
    for kind, name in SECTIONS:
        lines = [entry(c, c["description"]) for c in commits if c["type"] == kind]
        if lines:
            blocks.append(f"### {name}\n\n" + "\n".join(lines))
    return "\n\n".join(blocks)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=".", help="repository to read (default: the current directory)")
    parser.add_argument("--from", dest="since", help="start after this ref instead of the last release tag")
    parser.add_argument("--to", default="HEAD", help="last commit to include")
    parser.add_argument("--current", help="current version X.Y.Z, instead of the one in the tag")
    parser.add_argument("--tag-prefix", help="tags look like PREFIXX.Y.Z (default: v or nothing)")
    parser.add_argument("--patch-types", default="fix", help="types that make a patch release, comma separated")
    parser.add_argument("--zero-major", choices=["major", "minor"], default="major",
                        help="what a breaking change does while the version is 0.y.z")
    parser.add_argument("--changelog", action="store_true", help="print the changelog section")
    options = parser.parse_args(argv)

    try:
        if options.to.startswith("-") or (options.since or "").startswith("-"):
            raise RuntimeError("a ref cannot start with '-'")
        shallow = _git(["rev-parse", "--is-shallow-repository"], options.repo).strip() == "true"
        tag, others = release_tags(options.repo, options.to, options.tag_prefix)
        since = options.since or (tag[1] if tag else None)
        commits, skipped = read_commits(options.repo, f"{since}..{options.to}" if since else options.to)
    except (OSError, RuntimeError) as problem:
        print(f"VERDICT (exit 2): could not read the repository: {problem}", file=sys.stderr)
        return 2

    version = tag[0] if tag else None
    if options.current:
        match = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", options.current)
        if not match:
            print("VERDICT (exit 2): --current must look like 1.2.3", file=sys.stderr)
            return 2
        version = tuple(map(int, match.groups()))

    live, reverted = cancel_reverts(commits)
    patch_types = [t.strip().lower() for t in options.patch_types.split(",") if t.strip()] + ["revert"]
    breaking = [c for c in live if c["breaking"]]
    features = [c for c in live if c["type"] == "feat"]
    patches = [c for c in live if c["type"] in patch_types]
    level = "major" if breaking else "minor" if features else "patch" if patches else None
    reasons = breaking or features or patches

    if shallow:
        print("warning: shallow clone, tags or commits may be missing (git fetch --unshallow --tags)")
    print(f"last release: {tag[1] if tag else 'no release tag found'}")
    if not tag and others:
        print(f"other version tags: {', '.join(others[-5:])} (select them with --tag-prefix)")
    details = []
    if skipped:
        details.append(f"{skipped} merge or release commit(s) skipped")
    if reverted:
        details.append(f"{reverted} cancelled by reverts")
    print(f"commits: {len(commits)}{' since ' + since if since else ''}"
          + (f" ({', '.join(details)})" if details else ""))

    if level == "major" and version and version[0] == 0:
        if options.zero_major == "minor":
            level = "minor"
            print("note: 0.y.z and --zero-major minor, so the breaking change raises the minor number")
        else:
            print("note: this moves 0.y.z to 1.0.0; if the API is not stable yet, use --zero-major minor")

    if level:
        print("because of:")
        for commit in reasons:
            print(f"  {commit['sha'][:8]} {commit['header']}")
    unknown = [c for c in live if not c["type"] and not c["breaking"]]
    if unknown:
        print("not Conventional Commits, so not counted:")
        for commit in unknown:
            print(f"  {commit['sha'][:8]} {commit['header']}")
    flagged = [c for c in live if c["problems"]]
    if flagged:
        print("check before releasing:")
        for commit in flagged:
            print(f"  {commit['sha'][:8]} {commit['header']}")
            for problem in commit["problems"]:
                print(f"      {problem}")

    new = None
    if level and version:
        major, minor, patch = version
        new = {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0), "patch": (major, minor, patch + 1)}[level]
    name = ".".join(map(str, new)) if new else "Unreleased"
    if options.changelog and live:
        print("\n" + changelog(live, name) + "\n")

    if not level:
        print(f"VERDICT (exit 0): no release needed, {_plural(len(live), 'commit')} with no feat, fix or "
              "breaking change")
    elif not version:
        print(f"VERDICT (exit 0): first release, the commits call for a {level} change; "
              "choose the starting version (0.1.0 and 1.0.0 are usual)")
    else:
        print(f"VERDICT (exit 0): {level}, {'.'.join(map(str, version))} -> {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
