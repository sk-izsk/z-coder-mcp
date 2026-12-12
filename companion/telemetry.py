"""Normalize reported token counters without conflating quota, context or billing."""
import math
from companion.pricing import claude_cost, CONTEXT_WINDOWS


def count(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0 else None


def chat_telemetry(catalog, provider, sid):
    row = catalog.session(provider, sid)
    if not row:
        raise KeyError("Conversation not found")
    records = catalog.telemetry(provider, sid)
    result = {"model": row["model"] or None, "source": "provider_transcript", "availability": "unavailable",
              "tokens": {k: None for k in ("input", "output", "cacheRead", "cacheWrite", "reasoning", "total")},
              "context": {"usedTokens": None, "windowTokens": None, "percent": None, "measurement": "unavailable"},
              "cost": {"amount": None, "currency": "USD", "measurement": "unavailable", "label": "Estimated API-equivalent cost"},
              "observedAt": None, "coverage": "unavailable"}
    records.sort(key=lambda r:r.get("observedAt") or "")
    if not records:
        return result
    if provider == "codex":
        latest = records[-1]; info = latest.get("info", {})
        totals = info.get("total_token_usage", {})
        recent = info.get("last_token_usage", {})
        result["tokens"].update(input=count(totals.get("input_tokens")), output=count(totals.get("output_tokens")),
            cacheRead=count(totals.get("cached_input_tokens")), reasoning=count(totals.get("reasoning_output_tokens")), total=count(totals.get("total_tokens")))
        used = count(recent.get("total_tokens")); window = count(info.get("model_context_window"))
        result["context"] = {"usedTokens": used, "windowTokens": window,
            "percent": min(100, used / window * 100) if used is not None and window else None, "windowSource":"provider",
            "measurement": "estimated" if used is not None else "unavailable"}
        result["observedAt"] = latest.get("observedAt")
        result["coverage"] = "Provider cumulative counters; cached input and reasoning are subsets, not additional tokens. Context uses the latest request estimate."
    else:
        # Catalog upserts a request ID, so streaming/cumulative updates count once.
        fields = {"input": "input_tokens", "output": "output_tokens", "cacheRead": "cache_read_input_tokens", "cacheWrite": "cache_creation_input_tokens"}
        for name, field in fields.items():
            values = [count(r.get("usage", {}).get(field)) for r in records]
            known = [n for n in values if n is not None]
            result["tokens"][name] = sum(known) if known else None
        latest = records[-1]
        if all(result["tokens"][k] is not None for k in fields):
            result["tokens"]["total"] = sum(result["tokens"][k] for k in fields)
        usage = latest.get("usage", {})
        context_parts = [count(usage.get(k)) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")]
        if all(v is not None for v in context_parts):
            result["context"].update(usedTokens=sum(context_parts), measurement="estimated")
        window=CONTEXT_WINDOWS.get(result["model"])
        if window:
            result["context"]["windowTokens"]=window;result["context"]["windowSource"]="model_specification"
            if result["context"]["usedTokens"] is not None:result["context"]["percent"]=min(100,result["context"]["usedTokens"]/window*100)
        result["cost"]=claude_cost(records)
        result["observedAt"] = latest.get("observedAt")
        result["coverage"] = "Deduplicated assistant request records available in this transcript; context is the last request's input estimate. Model maximum, where known, comes from the versioned model reference; the effective desktop limit may differ. Subscription billing is not inferred."
    result["availability"] = "reported" if any(value is not None for value in result["tokens"].values()) else "unavailable"
    return result
