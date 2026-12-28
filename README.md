# VAIDH Legal Intelligence Agent

Status: **foundation only**. No agent, adapter, UI or experiments yet.

Done: matter/visibility checks, versioned memory with deletion, exact approvals,
exactly-once action ledger, model wrapper (budget, cache, tokens), passage check.

Run tests (Python 3.10+, standard library only):

    python -m unittest discover -s tests -v

Next: benchmark adapter (needs `common/`), single-agent baseline, Tasks 1-5, Streamlit UI.

AI assistance: the initial foundation code was written with Claude (Anthropic).
