import re
import unittest

from helpers import SKILL, Repo, script


def check(message, *args):
    """Check a message given on standard input; return (status, error codes, warning codes)."""
    status, output = script("check_commit.py", *args, "-", stdin=message)
    errors = set(re.findall(r"^\s*error \[([\w-]+)\]", output, re.M))
    warnings = set(re.findall(r"^\s*warning \[([\w-]+)\]", output, re.M))
    return status, errors, warnings


class Specification(unittest.TestCase):
    def test_examples_of_the_specification_are_valid(self):
        text = (SKILL / "references/spec/v1.0.0.md").read_text(encoding="utf-8")
        section = text.split("## Examples", 1)[1].split("## Specification", 1)[0]
        examples = re.findall(r"^```[^\n]*\n(.*?)^```", section, re.M | re.S)
        self.assertGreaterEqual(len(examples), 6)
        for message in examples:
            with self.subTest(message=message.splitlines()[0]):
                self.assertEqual(check(message)[:2], (0, set()))

    def test_errors(self):
        for message, code in [
            ("Added stuff", "header-format"),
            ("feat:x", "header-format"),
            ("feat : x", "header-format"),
            ("feat(): x", "empty-scope"),
            ("feat: ", "empty-description"),
            ("", "empty-message"),
            ("fix: x\nbody without a blank line", "body-leading-blank"),
            ("fix: x\n\nbreaking change: y", "breaking-case"),
            ("fix: x\n\nBREAKING CHANGES: y", "breaking-token"),
        ]:
            with self.subTest(message=message):
                status, errors, _ = check(message)
                self.assertEqual(status, 1)
                self.assertIn(code, errors)

    def test_specification_leaves_types_and_casing_free(self):
        for message in ["Feat: X", "wip: try a thing.", "feat(a b)!: x\n\nBREAKING CHANGE: y"]:
            with self.subTest(message=message):
                self.assertEqual(check(message)[0], 0)

    def test_breaking_change_warnings(self):
        self.assertIn("bang-without-footer", check("feat!: x")[2])
        self.assertIn("breaking-not-last", check("fix: x\n\nBREAKING CHANGE: y\n\nmore text")[2])
        self.assertIn("git-trailers", check("fix: x\n\nBREAKING CHANGE: y\nCo-authored-by: A <a@b.io>")[2])
        self.assertEqual(check("fix!: x\n\nBREAKING CHANGE: y\n\nCo-authored-by: A <a@b.io>")[2], set())

    def test_strict_fails_on_warnings(self):
        self.assertEqual(check("feat!: x", "--strict")[0], 1)


class Conventional(unittest.TestCase):
    def test_rules_of_config_conventional(self):
        for message, code in [
            ("wip: x", "type-enum"),
            ("Feat: x", "type-case"),
            ("fix: PDF export", "subject-case"),
            ("fix: add export.", "subject-full-stop"),
            ("fix: " + "x" * 100, "header-max-length"),
            ("fix: x\n\n" + "w" * 101, "line-length"),
        ]:
            with self.subTest(message=message[:40]):
                self.assertIn(code, check(message, "--conventional")[1])

    def test_accepts(self):
        for message in [
            "docs: fix a typo in the README",
            "feat: handle ...",
            "feat: `README` entry",
            "fix: x\n\nsee https://example.com/" + "a" * 120,
            "feat: ajouter l'écran d'accueil",
        ]:
            with self.subTest(message=message[:40]):
                self.assertEqual(check(message, "--conventional")[:2], (0, set()))

    def test_own_types_and_length(self):
        self.assertEqual(check("content: add a lab", "--types", "content,fix")[0], 0)
        self.assertIn("type-enum", check("feat: x", "--types", "content,fix")[1])
        self.assertIn("header-max-length", check("feat: add a thing", "--max-header", "10")[1])


class CommandLine(unittest.TestCase):
    def test_title_and_message_options(self):
        self.assertEqual(script("check_commit.py", "--title=feat: x")[0], 0)
        self.assertEqual(script("check_commit.py", "--title=Update x")[0], 1)
        self.assertEqual(script("check_commit.py", "-m", "feat: x", "-m", "body")[0], 0)

    def test_messages_git_writes_are_skipped(self):
        for message in ["Merge branch 'main' into x", "fixup! feat: x", 'Revert "feat: x"']:
            with self.subTest(message=message):
                self.assertEqual(check(message, "--conventional")[:2], (0, set()))

    def test_quiet(self):
        self.assertEqual(script("check_commit.py", "--quiet", "-m", "feat: x"), (0, ""))

    def test_could_not_run(self):
        self.assertEqual(script("check_commit.py", "no-such-file")[0], 2)

    def test_range(self):
        repo = Repo(self)
        base = repo.commit("chore: start")
        repo.commit("feat: add export")
        self.assertEqual(script("check_commit.py", "--range", f"{base}..HEAD", cwd=repo.path)[0], 0)
        repo.commit("wip")
        status, output = script("check_commit.py", "--range", f"{base}..HEAD", cwd=repo.path)
        self.assertEqual(status, 1)
        self.assertIn("wip", output)

    def test_range_is_not_an_option_for_git(self):
        repo = Repo(self)
        repo.commit("chore: start")
        status, _ = script("check_commit.py", "--range=--output=leak", cwd=repo.path)
        self.assertEqual(status, 2)
        self.assertFalse((repo.path / "leak").exists())


if __name__ == "__main__":
    unittest.main()
