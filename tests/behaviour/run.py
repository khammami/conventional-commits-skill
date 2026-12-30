#!/usr/bin/env python3
"""Compare the skill's checker and notes with commitlint, semantic-release, release-please and git.

Run `npm install --ignore-scripts` in this folder first. Exit status 1 means that something differs from what
the skill says.
"""
import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parents[1] / "conventional-commits" / "scripts"))
import check_commit  # noqa: E402

# The checker is meant to be stricter than commitlint on these two points only (the specification requires both).
STRICTER = {"empty-scope", "body-leading-blank"}
SHA = "0123456789abcdef0123456789abcdef01234567"

# The table of references/tooling.md:
# message, accepted by commitlint, semantic-release default, conventionalcommits preset, release-please
TABLE = [
    ("feat!: x", True, "none", "major", "major"),
    ("feat!: x\n\nBREAKING CHANGE: y", True, "major", "major", "major"),
    ("fix: x\n\nBREAKING-CHANGE: y", True, "patch", "major", "major"),
    ("fix: x\n\nbreaking change: y", True, "major", "major", "patch"),
    ("fix: x\n\n* BREAKING CHANGE: y", True, "major", "major", "patch"),
    ("fix: x\n\nBREAKING CHANGES: y", True, "patch", "patch", "patch"),
    (f"revert: feat: a\n\nThis reverts commit {SHA}.", True, "patch", "patch", "revert"),
    (f"revert(api): x\n\nThis reverts commit {SHA}.", True, "none", "none", "revert"),
    ("feat:x", False, "none", "none", "minor"),
    ("feat(): x", True, "minor", "minor", "ignored"),
]


class Options:
    conventional = True
    types = None
    max_header = 0
    strict = False


def generated_messages():
    random.seed(7)
    types = ["feat", "fix", "docs", "chore", "Feat", "FIX", "feature", "ci-cd", "revert", "build", "refactor",
             "perf", "test", "style"]
    scopes = ["", "(api)", "(api,ui)", "()", "(a b)", "(Core)"]
    separators = [": ", ":", " : ", ":  "]
    descriptions = ["add thing", "Add thing", "README typo", "iOS crash", "add `README` entry", "`README` typo fixed",
                    "fix the Bug.", "handle ...", "ajouter l'écran", "Écran d'accueil", "إضافة صفحة", "新增登录",
                    "bump A to 2.0", "2 more cases", '"Quoted" value', "ALL CAPS SUBJECT", "x" * 101]
    bodies = ["", "\n\nplain body.", "\nno blank body", "\n\n" + "w" * 101,
              "\n\nsee https://example.com/" + "a" * 120, "\n\nBREAKING CHANGE: gone", "\n\nbody\n\nRefs: #1",
              "\n\nbody\n\nCo-authored-by: " + "N" * 90 + " <n@x.io>"]
    messages = [f"{t}: {d}" for t, d in itertools.product(types[:3], descriptions)]
    messages += [f"{t}{s}{b}: add thing" for t, s, b in itertools.product(types, scopes, ["", "!"])]
    messages += [f"feat{s}{sep}add thing" for sep, s in itertools.product(separators, scopes)]
    messages += [f"fix: {d}{b}" for b, d in itertools.product(bodies, ["add thing", "Add thing", "x" * 99])]
    for _ in range(600):
        messages.append(random.choice(types) + random.choice(scopes) + random.choice(["", "!"])
                        + random.choice(separators) + random.choice(descriptions) + random.choice(bodies))
    return sorted(set(messages))


def checker_errors(message):
    lines = check_commit.clean(message)
    if check_commit.ignored_reason(lines):
        return set()
    findings = check_commit.check(check_commit.Commit(lines), Options())
    return {code for level, code, _ in findings if level == "error"}


def run_tools(lint_messages, release_messages):
    done = subprocess.run(
        ["node", "tools.mjs"], cwd=HERE, capture_output=True, encoding="utf-8",
        input=json.dumps({"lintMessages": lint_messages, "releaseMessages": release_messages}),
    )
    if done.returncode:
        sys.exit(f"tools.mjs failed (did you run npm install here?)\n{done.stderr}")
    return json.loads(done.stdout)


def git_trailers():
    random.seed(3)
    kinds = ["Signed-off-by: A <a@b.io>", "Co-authored-by: B <b@c.io>", "Reviewed-by: Z", "Refs: #1", "Refs #1",
             "BREAKING CHANGE: x", "BREAKING-CHANGE: x", "some prose text", "  continued",
             "(cherry picked from commit abc1234)", "Closes #12", "Token : v", "Token:v", "Note that: this"]
    paragraphs = [list(p) for n in (1, 2) for p in itertools.product(kinds, repeat=n)]
    paragraphs += [[random.choice(kinds) for _ in range(random.randint(3, 8))] for _ in range(1500)]
    # only paragraphs with a "-by:" line tell whether git saw the block: that line is what git prints
    paragraphs = [p for p in paragraphs if any("-by:" in line for line in p)]
    different = []
    for paragraph in paragraphs:
        message = "subject\n\n" + "\n".join(paragraph) + "\n"
        output = subprocess.run(["git", "interpret-trailers", "--parse"], input=message, capture_output=True,
                                encoding="utf-8", check=True).stdout
        commit = check_commit.Commit(check_commit.clean(message))
        if ("-by:" in output) != check_commit.git_reads_trailers(commit.paragraphs[-1][1]):
            different.append(paragraph)
    return len(paragraphs), different


def main():
    failures = 0
    messages = generated_messages()
    extra = [
        "fix: x\n\nBREAKING CHANGE: one\n  two",
        "docs: x\n\ndetails\n\nfix: and also this",
    ]
    results = run_tools(messages, [row[0] for row in TABLE] + extra)

    stricter = 0
    for message, accepted in zip(messages, results["lint"]):
        errors = checker_errors(message)
        if accepted != (not errors):
            if accepted and errors <= STRICTER:
                stricter += 1
                continue
            failures += 1
            print(f"commitlint {'accepts' if accepted else 'rejects'}, checker says {sorted(errors)}: {message[:80]!r}")
    print(f"checker vs commitlint: {len(messages)} messages, {stricter} where only the specification is stricter")

    for (message, *expected), got in zip(TABLE, results["release"]):
        seen = [got["commitlint"], got["plain"], got["conventional"], got["releasePlease"]["level"]]
        if seen != expected:
            failures += 1
            print(f"tooling.md table is wrong for {message!r}: expected {expected}, got {seen}")
    indented, extra_change = [r["releasePlease"] for r in results["release"][len(TABLE):]]
    if indented["notes"] != ["two"]:
        failures += 1
        print(f"release-please note for an indented footer is now {indented['notes']}")
    if sorted(extra_change["types"]) != ["docs", "fix"]:
        failures += 1
        print(f"release-please reads a `fix:` paragraph in a body as {extra_change['types']}")
    print(f"tooling.md table: {len(TABLE)} rows and {len(extra)} notes checked")

    count, different = git_trailers()
    failures += len(different)
    for paragraph in different[:5]:
        print(f"git trailers differ for {paragraph}")
    print(f"checker vs git interpret-trailers: {count} paragraphs, {len(different)} different")

    print("VERDICT:", "everything matches" if not failures else f"{failures} differences")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
