"""Local regression checks. No API request, API key or setup required."""
from pathlib import Path
import os
import runpy
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills" / "api-work"
api = runpy.run_path(str(SKILL / "scripts" / "api_work.py"))
Task = api["Task"]
Problem = api["Problem"]


class LocalTools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="api-work-local-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / "calc.py"
        self.source.write_bytes(b"answer = 6\n")
        self.check = self.root / "verify.py"
        self.check.write_bytes(
            b"import os, runpy\n"
            b"if os.getenv('CODEX_API_KEY') or os.getenv('OPENAI_API_KEY'): raise SystemExit(9)\n"
            b"if runpy.run_path('calc.py')['answer'] != 7: raise SystemExit(7)\n"
        )
        self.task = Task(self.root, [], ["calc.py"], "verify.py")

    def edit(self, old, new):
        return self.task.tool("edit_file", dict(path="calc.py", old=old, new=new))

    def test_explicit_only(self):
        metadata = (SKILL / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("allow_implicit_invocation: false", metadata)

    def test_path_and_permissions(self):
        for path in ["../sibling", ".env", "auth.json", "secret.dpapi", "data:stream"]:
            with self.subTest(path=path), self.assertRaises(Problem):
                api["file_path"](self.root, path)
        self.assertIn("error", self.task.tool("read_file", {"path": "other.py"}))
        self.assertIn("error", self.task.tool("edit_file", {"path": "verify.py"}))
        with self.assertRaises(Problem):
            Task(self.root, [], ["verify.py"], "verify.py")

    def test_read_before_write_and_concurrent_change(self):
        self.assertIn("error", self.edit("6", "7"))
        self.task.tool("read_file", {"path": "calc.py"})
        self.source.write_bytes(b"answer = 66\n")
        self.assertIn("error", self.edit("66", "7"))
        self.task.tool("read_file", {"path": "calc.py"})
        self.assertIn("error", self.edit("6", "7"))
        self.assertEqual(self.source.read_bytes(), b"answer = 66\n")

    def test_frozen_checker(self):
        self.check.write_bytes(b"pass\n")
        with self.assertRaises(Problem):
            self.task.run()

    def test_preserve_existing_output(self):
        (self.root / "out.txt").write_bytes(b"preserve")
        with self.assertRaises(Problem):
            Task(self.root, [], ["calc.py"], "verify.py", ["out.txt"])

    @unittest.skipUnless(os.name == "nt", "Windows and Codex MXC required")
    def test_mxc_recheck_after_each_edit(self):
        self.task.tool("read_file", {"path": "calc.py"})
        self.assertEqual(self.task.run()["exit_code"], 7)
        self.assertIn("written", self.edit("6", "7"))
        self.assertEqual(self.task.run()["exit_code"], 0)
        self.assertIn("written", self.edit("7", "8"))
        self.assertEqual(self.task.run()["exit_code"], 7)
        self.assertEqual(self.task.results, [7, 0, 7])


if __name__ == "__main__":
    unittest.main()
