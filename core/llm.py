"""Model wrapper with call budget, per-actor cache and token counts."""
import hashlib
import json
import os
import urllib.request


class BudgetExceeded(Exception):
    pass


class LLM:
    def __init__(self, max_calls=10, send=None):
        self.model = os.getenv("LLM_MODEL", "")
        self.max_calls, self.send = max_calls, send or self._http
        self.cache = {}
        self.usage = dict(model_calls=0, cache_hits=0, input_tokens=0, output_tokens=0)

    def _http(self, messages):
        req = urllib.request.Request(
            os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions",
            json.dumps({"model": self.model, "messages": messages,
                        "temperature": 0}).encode(),
            {"User-Agent": "vaidh-agent", "Content-Type": "application/json",
             "Authorization": "Bearer " + os.environ["LLM_API_KEY"]})
        with urllib.request.urlopen(req, timeout=60) as r:
            body = json.load(r)
        u = body.get("usage", {})
        return (body["choices"][0]["message"]["content"],
                u.get("prompt_tokens"), u.get("completion_tokens"))

    def ask(self, actor, messages):
        key = hashlib.sha256(json.dumps([actor, self.model, messages]).encode()).hexdigest()
        if key in self.cache:
            self.usage["cache_hits"] += 1
            return self.cache[key]
        if self.usage["model_calls"] >= self.max_calls:
            raise BudgetExceeded()
        self.usage["model_calls"] += 1  # failed calls count too
        text, tokens_in, tokens_out = self.send(messages)
        for name, n in (("input_tokens", tokens_in), ("output_tokens", tokens_out)):
            old = self.usage[name]
            self.usage[name] = None if n is None or old is None else old + n
        self.cache[key] = text
        return text
