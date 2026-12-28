import unittest

from core.agent import run_agent
from core.llm import LLM


def scripted(*replies, max_calls=10):
    queue = list(replies)
    return LLM(max_calls=max_calls, send=lambda m: (queue.pop(0), 1, 1))


def fail(args):
    raise RuntimeError("down")


TOOLS = {"primary": ("search", fail), "backup": ("search", lambda a: "found")}


class AgentTests(unittest.TestCase):
    def test_recovers_from_failed_tool(self):
        llm = scripted('{"tool": "primary"}', '{"tool": "backup"}', '{"final": "x"}')
        out = run_agent(llm, "arjun", "g", TOOLS)
        self.assertEqual((out["outcome"], out["tool_calls"]), ("success", 2))
        self.assertEqual([e["status"] for e in out["trace"]], ["failed", "done"])

    def test_bad_reply_then_abstain(self):
        out = run_agent(scripted("hello", '{"abstain": "no date"}'), "arjun", "g", TOOLS)
        self.assertEqual((out["outcome"], out["tool_calls"]), ("abstained", 0))

    def test_budget_stops_the_loop(self):
        out = run_agent(scripted('{"tool": "backup"}', max_calls=1), "arjun", "g", TOOLS)
        self.assertEqual(out["answer"], "model call budget reached")


if __name__ == "__main__":
    unittest.main()
