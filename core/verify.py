def passage_ok(document_text, start, end, quote):
    """Exact code-point offsets. Proves location only, not that it supports a claim."""
    return 0 <= start < end <= len(document_text) and document_text[start:end] == quote
