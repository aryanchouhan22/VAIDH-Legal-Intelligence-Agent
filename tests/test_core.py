import os
import subprocess
import sys
import tempfile
import unittest

from core.llm import LLM, BudgetExceeded
from core.store import Denied, Store
from core.verify import passage_ok

CRASH = """
import os, sys
from core.store import Store
s = Store(sys.argv[1])
try:
    s.execute("dev", "t1", {"due": "d1"}, ["src"], fault=True)
except TimeoutError:
    os._exit(7)
"""


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "s.db")
        self.s = Store(self.path)
        self.s.set_source("src", "v1")

    def tearDown(self):
        self.s.db.close()
        self.tmp.cleanup()

    def test_visibility(self):
        self.s.remember("nisha", "A", "k", "secret", "lawyer_private", "src", "v1")
        for actor in ("meera", "arjun", "farah", "nobody"):
            self.assertEqual(self.s.recall(actor, "A"), [])
        self.assertEqual(len(self.s.recall("kavya", "A")), 1)

    def test_correct_delete_no_resurrection(self):
        def put(value, version):
            return self.s.remember("arjun", "A", "k", value, "team_internal", "src", version)
        put("old", "v1")
        put("new", "v2")
        self.assertEqual([f["value"] for f in self.s.recall("arjun", "A")], ["new"])
        self.s.forget("arjun", "A", "k")
        self.assertFalse(put("new", "v2"))
        reopened = Store(self.path)
        self.assertEqual(reopened.recall("arjun", "A"), [])
        reopened.db.close()

    def test_changed_source_voids_approval(self):
        self.s.approve("nisha", "t1", {"due": "d1"}, ["src"])
        self.s.set_source("src", "v2")
        with self.assertRaises(Denied):
            self.s.execute("dev", "t1", {"due": "d1"}, ["src"])

    def test_crash_after_commit_gives_one_effect(self):
        self.s.approve("nisha", "t1", {"due": "d1"}, ["src"])
        code = subprocess.run([sys.executable, "-c", CRASH, self.path]).returncode
        self.assertEqual(code, 7)
        self.assertEqual(self.s.execute("dev", "t1", {"due": "d1"}, ["src"]), "already_done")
        count = self.s.db.execute("SELECT COUNT(*) FROM ledger").fetchone()[0]
        self.assertEqual(count, 1)

    def test_budget_and_cache(self):
        llm = LLM(max_calls=1, send=lambda m: ("ok", 3, 1))
        llm.ask("arjun", [1])
        llm.ask("arjun", [1])
        with self.assertRaises(BudgetExceeded):
            llm.ask("meera", [1])

    def test_passage(self):
        self.assertTrue(passage_ok("abcdef", 1, 3, "bc"))
        self.assertFalse(passage_ok("abcdef", 2, 4, "bc"))


if __name__ == "__main__":
    unittest.main()
