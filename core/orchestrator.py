"""Model-proposed plans, validated in code, run in dependency order.

Tools are functions (args, dependency_results) -> result. They run in threads,
so they must not share the SQLite connection.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor


class PlanError(Exception):
    pass


def validate(steps, tools):
    try:
        by_id = {s["id"]: s for s in steps}
        if len(by_id) != len(steps):
            raise PlanError("duplicate step id")
        for s in steps:
            if s["tool"] not in tools:
                raise PlanError("unknown tool: " + s["tool"])
            if any(d not in by_id for d in s.get("deps", [])):
                raise PlanError("unknown dependency in " + s["id"])
    except (KeyError, TypeError):
        raise PlanError("malformed plan")
    seen = set()
    while len(seen) < len(by_id):
        ready = [i for i, s in by_id.items()
                 if i not in seen and set(s.get("deps", [])) <= seen]
        if not ready:
            raise PlanError("dependency cycle")
        seen.update(ready)
    return by_id


def make_plan(llm, actor, goal, tools):
    """tools: {name: description}. Returns a validated list of steps."""
    prompt = ("Plan the goal using only these tools: " + json.dumps(tools) +
              '. Reply with only a JSON list of {"id", "tool", "args", "deps"}. '
              "Use as few steps as possible. Goal: " + goal)
    text = llm.ask(actor, [{"role": "user", "content": prompt}])
    try:
        steps = json.loads(text[text.index("["):text.rindex("]") + 1])
    except ValueError:
        raise PlanError("reply was not a JSON list")
    validate(steps, tools)
    return steps


def run(steps, tools, done=None, parallel=True, fallbacks=None):
    """done holds earlier results, so only missing steps run again."""
    by_id = validate(steps, tools)
    results = {k: v for k, v in (done or {}).items() if k in by_id}
    trace, failed = [], set()

    def one(step):
        inputs = {d: results[d] for d in step.get("deps", [])}
        names = [step["tool"]]
        if step["tool"] in (fallbacks or {}):
            names.append(fallbacks[step["tool"]])
        for name in names:
            start = time.time()
            event = dict(step=step["id"], tool=name, deps=list(inputs), start=start)
            try:
                value = tools[name](step.get("args", {}), inputs)
                trace.append(dict(event, end=time.time(), status="done"))
                return step["id"], True, value
            except Exception as e:
                trace.append(dict(event, end=time.time(), status="failed", error=str(e)))
        return step["id"], False, None

    with ThreadPoolExecutor(max_workers=4 if parallel else 1) as pool:
        while True:
            ready = [s for i, s in by_id.items()
                     if i not in results and i not in failed
                     and all(d in results for d in s.get("deps", []))]
            if not ready:
                break
            for step_id, ok, value in pool.map(one, ready):
                if ok:
                    results[step_id] = value
                else:
                    failed.add(step_id)
    blocked = [i for i in by_id if i not in results and i not in failed]
    return dict(results=results, failed=sorted(failed), blocked=blocked, trace=trace)


def invalidate(steps, results, changed):
    """Drop the changed steps and everything downstream of them."""
    stale = set(changed)
    while True:
        more = {s["id"] for s in steps
                if s["id"] not in stale and stale & set(s.get("deps", []))}
        if not more:
            return {k: v for k, v in results.items() if k not in stale}
        stale |= more
