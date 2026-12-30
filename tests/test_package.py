"""The skill and the marketplace file stay loadable."""
import json
import re
import unittest

from helpers import SKILL

ROOT = SKILL.parent


class Package(unittest.TestCase):
    def test_frontmatter(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        front = text.split("---\n")[1]
        fields = dict(line.split(": ", 1) for line in front.strip().splitlines())
        self.assertEqual(sorted(fields), ["description", "name"])
        self.assertEqual(fields["name"], SKILL.name)
        self.assertLessEqual(len(fields["description"]), 1024)
        # ": " inside an unquoted YAML value breaks the frontmatter
        self.assertNotIn(": ", fields["description"])
        self.assertLess(len(text.splitlines()), 500)

    def test_mentioned_files_exist(self):
        pages = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))]
        for page in pages:
            text = page.read_text(encoding="utf-8")
            for name in re.findall(r"\b((?:references|scripts|assets)/[\w./-]*\w)", text):
                with self.subTest(page=page.name, name=name):
                    self.assertTrue((SKILL / name).exists())

    def test_marketplace(self):
        manifest = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        plugin = manifest["plugins"][0]
        self.assertEqual(plugin["name"], SKILL.name)
        self.assertEqual(plugin["skills"], [f"./{SKILL.name}"])


if __name__ == "__main__":
    unittest.main()
