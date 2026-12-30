"""Shared helpers: run the skill's scripts and build throwaway git repositories."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "conventional-commits"
SCRIPTS = SKILL / "scripts"

# The user's own git configuration must not change the results.
ENV = dict(
    os.environ,
    GIT_CONFIG_GLOBAL=os.devnull,
    GIT_CONFIG_NOSYSTEM="1",
    GIT_AUTHOR_NAME="Test",
    GIT_AUTHOR_EMAIL="test@example.com",
    GIT_COMMITTER_NAME="Test",
    GIT_COMMITTER_EMAIL="test@example.com",
    PYTHONDONTWRITEBYTECODE="1",
)
ENV.pop("GIT_EDITOR", None)


def script(name, *args, cwd=None, stdin=None):
    """Run one of the skill's scripts; return (exit status, output)."""
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / name), *args], cwd=cwd, env=ENV, input=stdin,
        capture_output=True, encoding="utf-8",
    )
    return done.returncode, done.stdout + done.stderr


class Repo:
    def __init__(self, case):
        self.path = Path(tempfile.mkdtemp(prefix="cc-test-"))
        case.addCleanup(shutil.rmtree, self.path, ignore_errors=True)
        self.git("init", "-q")

    def git(self, *args, check=True):
        done = subprocess.run(["git", *args], cwd=self.path, env=ENV, capture_output=True, encoding="utf-8")
        if check and done.returncode:
            raise AssertionError(f"git {' '.join(args)} failed: {done.stderr}")
        return done

    def commit(self, *paragraphs):
        """Commit (empty is fine) and return the full hash."""
        args = [arg for paragraph in paragraphs for arg in ("-m", paragraph)]
        self.git("commit", "-q", "--allow-empty", *args)
        return self.git("rev-parse", "HEAD").stdout.strip()

    def write(self, name, text):
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
