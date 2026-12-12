"""Read-only normalization of an explicitly supplied SessionWatcher snapshot.

No credentials, provider requests, MCP dependency, or billing inference live here.
Source-local account IDs must not be assumed identical across computers.
"""
from datetime import datetime, timezone
import math


def _number(value, *, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        return None
    if not math.isfinite(value) or value < 0 or (maximum is not None and value > maximum):
        return None
    return value


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except ValueError:
        return None


def normalize_sessionwatcher(snapshot, source_instance_id, *, now=None):
    """Keep missing metrics unknown; calculate freshness at the receiving host."""
    if not isinstance(snapshot, dict) or not source_instance_id:
        raise ValueError("A snapshot and source instance ID are required")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must include a timezone")
    updated = _timestamp(snapshot.get("updatedAt"))
    age = max(0, (now - updated).total_seconds()) if updated else None
    clock_skew = updated is not None and (updated - now).total_seconds() > 60
    stale = snapshot.get("stale") is True or age is None or age > 300 or clock_skew
    accounts = []
    raw_accounts = snapshot.get("accounts")
    for account in raw_accounts if isinstance(raw_accounts, list) else []:
        if not isinstance(account, dict) or account.get("provider") not in ("claude", "codex"):
            continue
        account_id = account.get("id")
        if not isinstance(account_id, str) or not account_id:
            continue
        windows = []
        raw_windows = account.get("windows")
        for window in raw_windows if isinstance(raw_windows, list) else []:
            if not isinstance(window, dict) or not isinstance(window.get("id"), str):
                continue
            used = _number(window.get("usedPercent"), maximum=100)
            remaining = _number(window.get("remainingPercent"), maximum=100)
            # Contradictory fields are not silently repaired or displayed as fact.
            if used is not None and remaining is not None and abs(100 - used - remaining) > 1:
                used = remaining = None
            reset = _timestamp(window.get("resetsAt"))
            windows.append({
                "id": window["id"], "label": window.get("label") or window["id"],
                "usedPercent": used, "remainingPercent": remaining,
                "resetsAt": reset.isoformat() if reset else None,
                "windowSeconds": _number(window.get("windowSeconds")),
            })
        accounts.append({
            "accountKey": {"sourceInstanceId": source_instance_id, "sourceAccountId": account_id},
            "identityScope": "source_local", "provider": account["provider"],
            "label": account.get("name") or account_id, "windows": windows,
            "availability": "reported" if windows else "unavailable",
        })
    return {
        "schemaVersion": 1, "source": "sessionwatcher", "observedAt": now.isoformat(),
        "sourceUpdatedAt": updated.isoformat() if updated else None,
        "ageSeconds": age, "stale": stale, "accounts": accounts,
    }
