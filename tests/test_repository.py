"""next_version.py, repo_conventions.py and the commit hook, on throwaway repositories."""
import shutil
import sys
import unittest

from helpers import SKILL, SCRIPTS, Repo, script


class NextVersion(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(self)
        self.repo.commit("chore: start")
        self.repo.git("tag", "v1.2.3")

    def run_script(self, *args):
        return script("next_version.py", *args, cwd=self.repo.path)

    def test_minor_then_major(self):
        self.repo.commit("feat: add export")
        self.repo.commit("fix: handle empty rows")
        self.assertIn("minor, 1.2.3 -> 1.3.0", self.run_script()[1])
        self.repo.commit("feat!: drop v1", "BREAKING CHANGE: v1 is gone")
        status, output = self.run_script("--changelog")
        self.assertEqual(status, 0)
        self.assertIn("major, 1.2.3 -> 2.0.0", output)
        for heading in ("Breaking changes", "Features", "Bug fixes", "v1 is gone"):
            self.assertIn(heading, output)

    def test_zero_major(self):
        self.repo.commit("feat!: x")
        output = self.run_script("--current", "0.4.0", "--zero-major", "minor")[1]
        self.assertIn("0.4.0 -> 0.5.0", output)

    def test_revert_in_range_cancels(self):
        sha = self.repo.commit("feat: add export")
        self.repo.commit("revert: feat: add export", f"This reverts commit {sha}.")
        self.assertIn("no release needed", self.run_script()[1])

    def test_lists_what_it_cannot_read(self):
        self.repo.commit("wip stuff")
        self.assertIn("wip stuff", self.run_script()[1])

    def test_outside_a_repository(self):
        shutil.rmtree(self.repo.path / ".git")
        self.assertEqual(self.run_script()[0], 2)


class Conventions(unittest.TestCase):
    def verdict(self, repo):
        status, output = script("repo_conventions.py", cwd=repo.path)
        self.assertEqual(status, 0, output)
        return output

    def test_verdicts(self):
        repo = Repo(self)
        self.assertIn("no history", self.verdict(repo))
        for message in ("feat(api): a", "fix(api): b", "docs: c"):
            repo.commit(message)
        self.assertIn("uses Conventional Commits", self.verdict(repo))
        repo.write("commitlint.config.js", "module.exports = {};\n")
        self.assertIn("configured (commitlint", self.verdict(repo))

    def test_other_style(self):
        repo = Repo(self)
        for message in ("Add a thing", "Fix the other thing", "Update docs"):
            repo.commit(message)
        self.assertIn("does not use Conventional Commits", self.verdict(repo))

    def test_warns_when_semantic_release_ignores_the_bang(self):
        repo = Repo(self)
        repo.write("package.json", '{"devDependencies": {"semantic-release": "^26.0.0"}}')
        self.assertIn("`!`", self.verdict(repo))


class Hook(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "checked with a POSIX shell only")
    def test_refuses_a_bad_message(self):
        repo = Repo(self)
        hooks = repo.path / ".githooks"
        hooks.mkdir()
        shutil.copy(SKILL / "assets/commit-msg", hooks)
        shutil.copy(SCRIPTS / "check_commit.py", hooks)
        (hooks / "commit-msg").chmod(0o755)
        repo.git("config", "core.hooksPath", ".githooks")
        bad = repo.git("commit", "-q", "--allow-empty", "-m", "Added stuff", check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("header-format", bad.stderr)
        repo.commit("feat: add a thing")
        self.assertEqual(repo.git("log", "--format=%s").stdout.strip(), "feat: add a thing")


if __name__ == "__main__":
    unittest.main()
