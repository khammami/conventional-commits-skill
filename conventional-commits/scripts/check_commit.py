#!/usr/bin/env python3
"""Check commit messages against Conventional Commits 1.0.0.

    check_commit.py FILE                      a message file (what a commit-msg hook receives)
    check_commit.py -m "feat: x" -m "body"    paragraphs, as with git commit -m
    check_commit.py -                         read the message from standard input
    check_commit.py --range main..HEAD        every commit in a git range
    check_commit.py --title="feat!: x"        a pull request title or squash header

Errors are breaks of the specification. Warnings are valid messages that a common tool misreads.
--conventional adds the rules of @commitlint/config-conventional.
Exit status: 0 valid (warnings allowed), 1 invalid, 2 could not run.
Python 3.8 or later, standard library only.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import unicodedata

# The type list of @commitlint/config-conventional. The specification itself only defines feat and fix.
CONVENTIONAL_TYPES = [
    "build", "chore", "ci", "docs", "feat", "fix", "perf", "refactor", "revert", "style", "test",
]
MAX_LENGTH = 100  # header, body and footer limit of @commitlint/config-conventional

HEADER = re.compile(
    r"^(?P<type>[^\s():!]+)(?:\((?P<scope>[^()]*)\))?(?P<bang>!)?: (?P<description>.*)$")
FOOTER = re.compile(r"^(?P<token>BREAKING CHANGE|\w[\w-]*)(?P<sep>: | #)(?P<value>.*)$")
BREAKING_LINE = re.compile(
    r"^(?P<lead>\s*(?:[*+-]\s+)?)(?P<token>breaking(?:[ _-]?changes?)?)(?P<rest>.*)$", re.IGNORECASE)
BREAKING_TOKENS = ("BREAKING CHANGE", "BREAKING-CHANGE")
REVERTED = re.compile(r"This reverts commit ([0-9a-f]{7,40})\b", re.IGNORECASE)
KNOWN_TRAILER = re.compile(
    r"^(BREAKING[ -]CHANGE|Refs|Closes|Fixes|Resolves|Signed-off-by|Co-authored-by|Reviewed-by|Acked-by)"
    r"(: | #)", re.IGNORECASE)

# Messages that git and release tools write themselves; the list follows commitlint's default ignores.
IGNORED = [
    ("merge commit", re.compile(
        r"^((Merge pull request)|(Merge (.*?) into (.*?)|(Merge branch (.*?)))(?:\r?\n|$))")),
    ("merge commit", re.compile(r"^(Merge tag (.*?))(?:\r?\n|$)")),
    ("merge commit", re.compile(r"^(Merged (.*?)(in|into) (.*)|Merged PR (.*): (.*))")),
    ("merge commit", re.compile(r"^Merge remote-tracking branch(\s*)(.*)")),
    ("merge commit", re.compile(r"^(Automatic merge(.*)|Auto-merged (.*?) into (.*))")),
    ("git revert's own message", re.compile(r"^[Rr](evert|eapply) (.*)")),
    ("fixup or squash commit", re.compile(r"^(amend|fixup|squash)!")),
]
VERSION_ONLY = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")


def clean(text: str, comment_char: str = "") -> list[str]:
    """Split a message into lines the way git stores them.

    With comment_char set, also drop comment lines and everything under the scissors line,
    as git does for a message written in an editor.
    """
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for line in text.split("\n"):
        if comment_char:
            if line.startswith(comment_char + " ------------------------ >8 -----"):
                break
            if line.startswith(comment_char):
                continue
        lines.append(line.rstrip())
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def ignored_reason(lines: list[str]) -> str | None:
    if not lines:
        return None
    message = "\n".join(lines)
    for reason, pattern in IGNORED:
        if pattern.match(message):
            return reason
    header = re.sub(r"^chore(\([^)]+\))?:", "", lines[0])
    header = re.sub(r"[\[(](skip|ci)(-|\s)(ci|skip)[\])]", "", header, flags=re.IGNORECASE)
    if VERSION_ONLY.match(header.strip()):
        return "version number commit"
    return None


def breaking_marker(line: str) -> re.Match | None:
    """A line that reads as an attempt to mark a breaking change, well formed or not."""
    match = BREAKING_LINE.match(line)
    if not match:
        return None
    rest = match.group("rest").lstrip()
    if rest.startswith(":") or (match.group("token") in BREAKING_TOKENS and not match.group("lead")):
        return match
    return None


def split_paragraphs(lines: list[str], first_number: int) -> list[tuple[int, list[str]]]:
    paragraphs: list[tuple[int, list[str]]] = []
    current: list[str] = []
    for number, line in enumerate(lines, first_number):
        if line:
            if not current:
                paragraphs.append((number, current))
            current.append(line)
        else:
            current = []
    return paragraphs


class Commit:
    """A parsed message: header parts, body, footers and the breaking-change marks."""

    def __init__(self, lines: list[str]):
        self.lines = lines
        self.header = lines[0] if lines else ""
        match = HEADER.match(self.header)
        self.type = match.group("type") if match else None
        self.scope = match.group("scope") if match else None
        self.bang = bool(match and match.group("bang"))
        self.description = match.group("description").strip() if match else None
        self.paragraphs = split_paragraphs(lines[1:], 2)

        start = len(self.paragraphs)
        while start and self._starts_footer(self.paragraphs[start - 1][1][0]):
            start -= 1
        self.body = "\n\n".join("\n".join(block) for _, block in self.paragraphs[:start])
        self.footer_line = self.paragraphs[start][0] if start < len(self.paragraphs) else None
        self.footers: list[dict] = []
        for _, block in self.paragraphs[start:]:
            current = None
            for line in block:
                found = FOOTER.match(line)
                if found:
                    current = {"token": found.group("token"), "value": [found.group("value")]}
                    self.footers.append(current)
                elif current:
                    current["value"].append(line)

        # The text of the first well-formed BREAKING CHANGE line, wherever it sits.
        self.breaking_note = None
        for line in lines[1:]:
            token = next((t for t in BREAKING_TOKENS if line.startswith(t + ": ")), None)
            if token:
                value = [f["value"] for f in self.footers if f["token"] == token]
                text = value[0] if value else [line[len(token) + 2:]]
                self.breaking_note = " ".join(part.strip() for part in text).strip()
                break

    @staticmethod
    def _starts_footer(line: str) -> bool:
        return bool(FOOTER.match(line) or breaking_marker(line))

    @property
    def breaking(self) -> bool:
        return self.bang or self.breaking_note is not None


def _check_header(commit: Commit, error, warn) -> None:
    header = commit.header
    if header != header.lstrip():
        error("header-format", "the header starts with spaces")
        return
    if re.match(r"BREAKING([ -]CHANGES?)?\s*(\([^)]*\))?!?:", header, re.IGNORECASE):
        error("breaking-as-type", "BREAKING CHANGE is a footer, not a type: write `feat!: ...` "
                                  "and add the footer under the body")
        return
    if commit.type is None:
        if re.match(r"[^\s():!]+(\([^()]*\))?!?:$", header):
            error("empty-description", "the description is missing")
        else:
            error("header-format", _explain_header(header))
        return
    if not commit.type[0].isalpha():
        error("header-format", "the header must start with the type, before any emoji or bracket")
    if commit.scope is not None:
        if not commit.scope.strip():
            error("empty-scope", "empty scope: name it or drop the parentheses")
        elif commit.scope != commit.scope.strip():
            warn("scope-spaces", "remove the spaces inside the parentheses")
    if not commit.description:
        error("empty-description", "the description is missing")
    elif HEADER.match(header).group("description")[0].isspace():
        warn("extra-space", "only one space after ':'")


def _explain_header(header: str) -> str:
    """Say what is wrong with a header that does not have the form type(scope)!: description."""
    kind = r"[^\s():!]+"
    group = r"(\([^()]*\))?"
    tests = [
        (rf"{kind}!\(", "`!` goes after the scope: `type(scope)!: description`"),
        (rf"{kind}{group}!?\s+:", "remove the space before ':'"),
        (rf"{kind}\s+\(", "no space between the type and the scope"),
        (rf"{kind}\([^()]*\)\(", "only one scope: list several areas inside it, as in `(api,ui)`"),
        (rf"{kind}\([^()]*\(", "no parentheses inside the scope"),
        (rf"{kind}\([^)]*$", "the scope has no closing ')'"),
        (rf"{kind}{group}!?:\S", "add a space after ':'"),
        (rf"{kind}{group}!?：", "use the ASCII colon ':'"),
        (r"\W", "the header must start with the type, before any emoji or bracket"),
    ]
    for pattern, text in tests:
        if re.match(pattern, header):
            return text
    return ("not a Conventional Commits header: expected `type(scope): description`, "
            "for example `fix(parser): handle empty input`")


def _check_body(commit: Commit, error, warn) -> None:
    lines = commit.lines
    if len(lines) > 1 and lines[1]:
        error("body-leading-blank", "leave one blank line after the header")

    paragraph_starts = {number for number, _ in commit.paragraphs}
    for number, line in enumerate(lines[1:], 2):
        marker = breaking_marker(line)
        if not marker:
            continue
        lead, token, rest = marker.group("lead"), marker.group("token"), marker.group("rest")
        where = f"line {number}: "
        if lead:
            if token in BREAKING_TOKENS:
                warn("breaking-indented", where + "a bulleted or indented line is not a footer; "
                     "release-please ignores it. Start the line with `BREAKING CHANGE: `")
        elif token not in BREAKING_TOKENS:
            if token.upper() in BREAKING_TOKENS:
                error("breaking-case", where + f"write `BREAKING CHANGE` in uppercase, not `{token}`; "
                      "tools disagree on other spellings")
            else:
                error("breaking-token", where + f"`{token}:` is not read as a breaking change: "
                      "write `BREAKING CHANGE: `")
        elif not rest.startswith(": ") or not rest[2:].strip():
            if number in paragraph_starts or rest.startswith(":"):
                error("breaking-format", where + "write `BREAKING CHANGE: <description>`, "
                      "with a colon, a space and the text on the same line")
        else:
            if token == "BREAKING-CHANGE":
                warn("breaking-hyphen", where + "write `BREAKING CHANGE:` with a space: semantic-release's "
                     "default preset misses the hyphenated form")
            if commit.footer_line is None or number < commit.footer_line:
                if number not in paragraph_starts:
                    warn("footer-leading-blank", where + "leave a blank line before BREAKING CHANGE")
                if any(n > number and not Commit._starts_footer(block[0]) for n, block in commit.paragraphs):
                    warn("breaking-not-last", where + "text follows the BREAKING CHANGE footer; move it "
                         "into the body above, or tools may fold it into the release note")

    for footer in commit.footers:
        if footer["token"] in BREAKING_TOKENS and len(footer["value"]) > 1:
            warn("breaking-multiline", "keep BREAKING CHANGE on one line and put details in the body: "
                 "release-please keeps only the last indented line, and the reference parser misses "
                 "unindented ones")
            break

    for number, line in enumerate(lines[1:], 2):
        if re.match(r"(Signed off|Co authored|Reviewed|Acked|Tested|Reported) by\s*:", line, re.IGNORECASE):
            warn("footer-token", f"line {number}: a footer token uses '-' for spaces, as in `Reviewed-by:`")
        elif re.match(r"(Refs|Closes|Fixes|Resolves|\w+(-\w+)*-by):[^\s/]", line):
            warn("footer-space", f"line {number}: add a space after ':' or this is not read as a footer")
        elif (number not in paragraph_starts and KNOWN_TRAILER.match(line)
              and (commit.footer_line is None or number < commit.footer_line)
              and not line.upper().startswith("BREAKING")
              and not KNOWN_TRAILER.match(lines[number - 2])):
            warn("footer-leading-blank", f"line {number}: leave a blank line before the footers")

    _check_git_trailers(commit, warn)


def git_reads_trailers(paragraph: list[str]) -> bool:
    """Whether `git interpret-trailers` treats this last paragraph as a trailer block."""
    trailers = others = 0
    after_trailer = False
    generated = False
    for line in paragraph:
        if line.startswith(("Signed-off-by: ", "(cherry picked from commit ")):
            generated = True
            trailers += 1
            after_trailer = True
        elif line[:1] in (" ", "\t"):
            if not after_trailer:
                others += 1
        elif re.match(r"[A-Za-z0-9-]+\s*:", line):
            trailers += 1
            after_trailer = True
        else:
            others += 1
            after_trailer = False
    if generated:
        return trailers * 3 >= others
    return trailers > 0 and others == 0


def _check_git_trailers(commit: Commit, warn) -> None:
    if not commit.paragraphs or (len(commit.lines) > 1 and commit.lines[1] and len(commit.paragraphs) == 1):
        return
    last = commit.paragraphs[-1][1]
    if any(re.match(r"[A-Za-z0-9-]+-by\s*:", line, re.IGNORECASE) for line in last) \
            and not git_reads_trailers(last):
        warn("git-trailers", "git does not read the trailers of the last paragraph (Co-authored-by and "
             "the like): move BREAKING CHANGE or `Token #123` lines to their own paragraph above")


def _subject_is_capitalised(description: str) -> bool:
    """commitlint's subject-case rule as config-conventional sets it."""
    if not description or unicodedata.category(description[0]) not in ("Ll", "Lu", "Lt"):
        return False
    text = re.sub(r"`.*?`|\".*?\"|(?<!\w)'.*?'(?!\w)", "", description).strip()
    return not text or text[0].isdigit() or text[0].upper() == text[0]


def _length(line: str) -> int:
    return len(line.encode("utf-16-le", "replace")) // 2  # counted as JavaScript tools count it


def _check_style(commit: Commit, options, error) -> None:
    header = commit.header
    types = options.types or (CONVENTIONAL_TYPES if options.conventional else None)
    if commit.type and types and commit.type.lower() not in [t.lower() for t in types]:
        error("type-enum", f"`{commit.type}` is not an allowed type ({', '.join(types)})")
    limit = options.max_header or (MAX_LENGTH if options.conventional else 0)
    if limit and _length(header) > limit:
        error("header-max-length", f"the header has {_length(header)} characters, the limit is {limit}")
    if not options.conventional:
        return
    if commit.type and commit.type != commit.type.lower():
        error("type-case", "write the type in lower case")
    if header.endswith(".") and not header.endswith("..."):
        error("subject-full-stop", "no period at the end of the header")
    if commit.description and _subject_is_capitalised(commit.description):
        error("subject-case", "start the description in lower case (commitlint also rejects a leading "
              "acronym or proper noun: reword so that it does not come first)")
    long_lines = [
        number for number, line in enumerate(commit.lines[1:], 2)
        if _length(line) > MAX_LENGTH
        and not re.search(r"\bhttps?://\S+", line)
        and not re.match(r"[\w-]+:\s.*<[^<>\s@]+@[^<>\s@]+>\s*$", line)
    ]
    if long_lines:
        error("line-length", f"line(s) {', '.join(map(str, long_lines))} longer than "
                             f"{MAX_LENGTH} characters: wrap them")


def check(commit: Commit, options, title: bool = False) -> list[tuple[str, str, str]]:
    """Return (level, code, text) findings for one message."""
    findings: list[tuple[str, str, str]] = []

    def error(code: str, text: str) -> None:
        findings.append(("error", code, text))

    def warn(code: str, text: str) -> None:
        findings.append(("warning", code, text))

    if not commit.header:
        error("empty-message", "the message is empty")
        return findings
    _check_header(commit, error, warn)
    if not title:
        _check_body(commit, error, warn)

    if commit.type:
        if commit.bang and commit.breaking_note is None:
            warn("bang-without-footer",
                 ("put a `BREAKING CHANGE:` footer in the squash commit body too" if title else
                  "add a `BREAKING CHANGE:` footer as well") +
                 ": `!` alone is valid, but semantic-release's default preset does not read it")
        if commit.type.lower() == "revert":
            if commit.scope:
                warn("revert-scope", "write `revert: <reverted header>` without a scope of its own, "
                     "the form release tools detect")
            if not title and not REVERTED.search("\n".join(commit.lines)):
                warn("revert-sha", "add `This reverts commit <full sha>.` to the body so that release "
                     "tools detect the revert")
    _check_style(commit, options, error)
    return findings


def _git(args: list[str], cwd: str = ".") -> str:
    result = subprocess.run(["git", "-C", cwd, "-c", "i18n.logOutputEncoding=utf-8"] + args,
                            capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace").strip() or "git failed")
    return result.stdout.decode("utf-8", "replace")


def log_commits(revisions: str, cwd: str = ".", extra: tuple = ()) -> list[tuple[str, list[str]]]:
    """(sha, message lines) for each commit of a git range, oldest first."""
    if revisions.startswith("-"):
        raise RuntimeError(f"not a revision range: {revisions}")
    out = _git(["log", "-z", "--reverse", "--format=%H%n%B", *extra, revisions, "--"], cwd)
    commits = []
    for record in out.split("\0"):
        if record.strip():
            sha, _, message = record.partition("\n")
            commits.append((sha, clean(message)))
    return commits


def _comment_char() -> str:
    """The comment marker to strip from a message file, or "" when git keeps such lines."""
    if os.environ.get("GIT_EDITOR") == ":":  # set by git for hooks when no editor was opened
        return ""
    for key in ("core.commentString", "core.commentChar"):
        try:
            value = _git(["config", "--get", key]).rstrip("\n")
        except (OSError, RuntimeError):
            continue
        if value and value != "auto":
            return value
    return "#"


def _report(findings, label: str = "") -> tuple[int, int]:
    if label and findings:
        print(label)
    for level, code, text in findings:
        print(f"{'  ' if label else ''}{level} [{code}] {text}")
    errors = sum(1 for f in findings if f[0] == "error")
    return errors, len(findings) - errors


def _describe(commit: Commit) -> str:
    if not commit.type:
        return ""
    parts = [f"type {commit.type}"]
    if commit.scope:
        parts.append(f"scope {commit.scope}")
    if commit.breaking:
        parts.append("breaking change")
    return ", ".join(parts)


def _plural(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?", help="message file, or - for standard input")
    parser.add_argument("-m", "--message", action="append", help="a paragraph of the message; repeatable")
    parser.add_argument("--range", dest="revisions", help="check the commits of a git range, e.g. main..HEAD")
    parser.add_argument("--title", help="check a header alone: a pull request title")
    parser.add_argument("--conventional", action="store_true",
                        help="add the rules of @commitlint/config-conventional")
    parser.add_argument("--types", type=lambda s: [t.strip() for t in s.split(",") if t.strip()],
                        help="allowed types, comma separated")
    parser.add_argument("--max-header", type=int, default=0, help="longest header allowed")
    parser.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    parser.add_argument("--quiet", action="store_true", help="print nothing when there is nothing to report")
    options = parser.parse_args(argv)

    sources = [options.file, options.message, options.revisions, options.title]
    if sum(source is not None for source in sources) != 1:
        parser.error("give exactly one of FILE, -m, --range or --title")

    errors = warnings = invalid = 0
    summary = ""
    try:
        if options.revisions is not None:
            commits = log_commits(options.revisions)
            skipped = 0
            for sha, lines in commits:
                if ignored_reason(lines):
                    skipped += 1
                    continue
                found = check(Commit(lines), options)
                e, w = _report(found, f"{sha[:8]} {lines[0] if lines else '(empty)'}")
                errors, warnings, invalid = errors + e, warnings + w, invalid + bool(e)
            summary = f"{_plural(len(commits), 'commit')}, {invalid} invalid"
            if skipped:
                summary += f", {skipped} skipped (written by git or a release tool)"
        else:
            title = options.title is not None
            if title:
                lines = clean(options.title)[:1]
            elif options.message is not None:
                lines = clean("\n\n".join(options.message))
            elif options.file == "-":
                lines = clean(sys.stdin.buffer.read().decode("utf-8", "replace"))
            else:
                with open(options.file, "rb") as handle:
                    lines = clean(handle.read().decode("utf-8", "replace"), _comment_char())
            reason = None if title else ignored_reason(lines)
            if reason:
                if not options.quiet:
                    print(f"VERDICT (exit 0): not checked, {reason}")
                return 0
            commit = Commit(lines)
            errors, warnings = _report(check(commit, options, title))
            summary = _describe(commit) if not errors else ""
    except (OSError, RuntimeError) as problem:
        print(f"VERDICT (exit 2): could not check: {problem}", file=sys.stderr)
        return 2

    status = 1 if errors or (options.strict and warnings) else 0
    if options.quiet and not errors and not warnings:
        return status
    state = "invalid" if status else "valid"
    counts = ", ".join(_plural(n, w) for n, w in ((errors, "error"), (warnings, "warning")) if n)
    print(f"VERDICT (exit {status}): {state}" + "".join(f"; {part}" for part in (counts, summary) if part))
    return status


if __name__ == "__main__":
    sys.exit(main())
