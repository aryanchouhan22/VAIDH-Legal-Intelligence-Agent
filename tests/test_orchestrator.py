import threading
import unittest

from core.orchestrator import PlanError, invalidate, make_plan, run, validate

STEPS = [{"id": "a", "tool": "t", "deps": []},
         {"id": "b", "tool": "t", "deps": []},
         {"id": "c", "tool": "t", "deps": ["a"]}]


def ok(args, inputs):
    return "ok"


def broken(args, inputs):
    raise RuntimeError("unavailable")


class OrchestratorTests(unittest.TestCase):
    def test_bad_plans_rejected(self):
        for plan in ([{"id": "a", "tool": "nope"}],
                     [{"id": "a", "tool": "t", "deps": ["a"]}],
                     [{"tool": "t"}]):
            with self.assertRaises(PlanError):
                validate(plan, {"t": ok})

    def test_independent_steps_overlap(self):
        gate = threading.Barrier(2, timeout=5)

        def meet(args, inputs):
            gate.wait()

        self.assertEqual(run(STEPS[:2], {"t": meet})["failed"], [])

    def test_fallback_and_blocking(self):
        tools = {"t": broken, "u": ok}
        self.assertEqual(len(run(STEPS, tools, fallbacks={"t": "u"})["results"]), 3)
        out = run(STEPS, tools)
        self.assertEqual((out["failed"], out["blocked"]), (["a", "b"], ["c"]))

    def test_replan_runs_only_affected_steps(self):
        first = run(STEPS, {"t": ok})
        kept = invalidate(STEPS, first["results"], ["a"])
        again = run(STEPS, {"t": ok}, done=kept)
        self.assertEqual([e["step"] for e in again["trace"]], ["a", "c"])

    def test_plan_from_model(self):
        class Fake:
            def ask(self, actor, messages):
                return 'Plan: [{"id": "a", "tool": "t"}]'

        self.assertEqual(make_plan(Fake(), "arjun", "g", {"t": "test"})[0]["id"], "a")


if __name__ == "__main__":
    unittest.main()
