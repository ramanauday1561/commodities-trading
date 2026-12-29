"""store.sh: a cut-off .json never replaces a good one on a data branch (a local repository stands in for GitHub)."""
import json
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "scripts", "store.sh")


class StoreTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = t.name
        subprocess.run(["git", "init", "--quiet", "--bare", self.at("remote.git")], check=True)
        self.env = {**os.environ, "HOME": self.root, "STORE_REMOTE": self.at("remote.git")}      # its own git config
        self.n = 0

    def at(self, *p):
        return os.path.join(self.root, *p)

    def store(self, *args):
        r = subprocess.run(["bash", SCRIPT, *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout + r.stderr

    def push(self, files, *flag):
        self.n += 1
        d = self.at(f"in{self.n}")
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        out = self.store("push", "data", d, *flag)
        got = self.at(f"out{self.n}")
        self.store("pull", "data", got)
        return out, {str(p.relative_to(got)): p.read_text() for p in pathlib.Path(got).rglob("*") if p.is_file()}

    def test_a_cut_off_file_keeps_the_last_good_copy(self):
        for flag in ((), ("--squash",)):
            with self.subTest(flag=flag):
                self.push({"today.json": '{"a":1}', "calls/n.json": "[1,2]", "x.csv": "a,b"}, "--squash")
                out, got = self.push({"today.json": '{"a":2,"wins":', "calls/n.json": "", "x.csv": "a,c"}, *flag)
                self.assertEqual(got, {"today.json": '{"a":1}', "calls/n.json": "[1,2]", "x.csv": "a,c"})
                self.assertIn("today.json was cut off", out)

    def test_good_files_are_pushed_as_they_are(self):
        for flag in ((), ("--squash",)):
            with self.subTest(flag=flag):
                self.push({"today.json": '{"a":1}'}, "--squash")
                out, got = self.push({"today.json": '{"a":2}'}, *flag)
                self.assertEqual((json.loads(got["today.json"]), "cut off" in out), ({"a": 2}, False))

    def test_a_cut_off_new_file_is_left_out(self):
        _, got = self.push({"new.json": "{", "ok.json": "{}"})
        self.assertEqual(got, {"ok.json": "{}"})


if __name__ == "__main__":
    unittest.main()
