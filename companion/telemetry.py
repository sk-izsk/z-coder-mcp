"""Normalize reported token counters without conflating quota, context or billing."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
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


def tokens(value):
    """12400000 as 12.4M."""
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= size: return f"{value / size:.1f}".removesuffix(".0") + unit
    return str(int(value))


def week(catalog, now=None, days=7):
    """Tokens per local day, project and model, from the chats this computer can see."""
    now = now or datetime.now().astimezone()
    dates = [(now.date() - timedelta(days=n)) for n in reversed(range(days))]
    since = datetime.combine(dates[0], datetime.min.time()).astimezone(timezone.utc)
    daily = {day.isoformat(): {"claude": 0, "codex": 0} for day in dates}
    projects, models, requests = Counter(), Counter(), {}
    for provider, folder, request, record in catalog.token_records(since.strftime("%Y-%m-%dT%H:%M:%S")):
        if provider == "claude":
            # A resumed chat copies earlier requests into its new transcript.
            if request in requests: continue
            requests[request] = record
            used = sum(count(record.get("usage", {}).get(k)) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        else: used = max(0, record["end"] - record["start"])
        day = datetime.fromisoformat(record["observedAt"].replace("Z", "+00:00")).astimezone(now.tzinfo).date().isoformat()
        if day not in daily or not used: continue
        daily[day][provider] += used; projects[Path(folder).name] += used; models[record.get("model") or "Unknown model"] += used
    top = lambda counter: [{"name": name, "tokens": value} for name, value in counter.most_common(6)]
    cost = claude_cost(list(requests.values()))
    return {"days": [{"day": day, **value} for day, value in daily.items()], "projects": top(projects), "models": top(models),
            "cost": {k: cost[k] for k in ("minimum", "maximum", "measurement")}}
