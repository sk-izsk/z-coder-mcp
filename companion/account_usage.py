"""Read-only Codex account RPCs, normalized without forwarding credentials.

This creates no thread and never resumes or takes ownership of a desktop chat.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import selectors
import subprocess
import time


class AccountChanged(RuntimeError):
    pass


class CodexUsageReader:
    def __init__(self, binary, timeout=10):
        self.binary, self.timeout = binary, timeout

    def _request(self, operation):
        process = subprocess.Popen([self.binary, "app-server", "--listen", "stdio://"], stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        selector = selectors.DefaultSelector(); selector.register(process.stdout, selectors.EVENT_READ)
        def call(identifier, method, params):
            process.stdin.write(json.dumps({"id": identifier, "method": method, "params": params}) + "\n"); process.stdin.flush()
            deadline = time.monotonic() + self.timeout
            while time.monotonic() < deadline:
                if not selector.select(max(0, deadline - time.monotonic())):
                    break
                line = process.stdout.readline(1024 * 1024)
                if not line: break
                try: message = json.loads(line)
                except ValueError: continue
                if message.get("id") == identifier:
                    if "error" in message: raise RuntimeError("Codex account read unavailable")
                    return message.get("result", {})
            raise TimeoutError("Codex account read timed out")
        try:
            call(1, "initialize", {"clientInfo": {"name": "zcoder-usage-reader", "version": "1.0"}, "capabilities": {"experimentalApi": True}})
            process.stdin.write(json.dumps({"method": "initialized", "params": {}}) + "\n"); process.stdin.flush()
            return operation(call)
        finally:
            selector.close()
            process.terminate()
            try: process.wait(timeout=2)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=2)
            if process.stdin: process.stdin.close()
            if process.stdout: process.stdout.close()

    def read(self, computer_id):
        def operation(call):
            try: account = call(2, "account/read", {"refreshToken": False}).get("account") or {}
            except RuntimeError: account = {}
            limits = call(3, "account/rateLimits/read", {"excludeResetCreditDetails": False})
            return normalize_codex(limits, account, computer_id)
        return self._request(operation)

    def thread_usage(self,session_id):
        result=self._request(lambda call:call(2,"account/usage/read",{"threadId":session_id}))
        value=result.get("threadUsage")
        if not isinstance(value,dict) or value.get("threadId")!=session_id:return None
        # Return only this thread's explicitly reported scalar estimates, not account history.
        return {name:value.get(name) for name in ("estimatedUsageUsdMicros","estimatedUsageCreditsMicros","nativeUsageUsdMicros")}

    def consume_reset(self, credit_id, idempotency_key, expected_account_binding):
        # Verify the active account in this same RPC process before any consumption.
        def operation(call):
            account=call(2,"account/read",{"refreshToken":False}).get("account") or {}
            limits=call(3,"account/rateLimits/read",{"excludeResetCreditDetails":True})
            canonical=limits.get("accountId") or account.get("id")
            binding=hashlib.sha256(str(canonical).encode()).hexdigest() if canonical else None
            if not binding or binding!=expected_account_binding:raise AccountChanged("The active account changed. Review its Usage before starting another reset request.")
            return call(4,"account/rateLimitResetCredit/consume",{"creditId":credit_id,"idempotencyKey":idempotency_key})
        return self._request(operation)


def normalize_codex(limits, account, computer_id, activity=None):
    observed = datetime.now(timezone.utc).isoformat()
    canonical = limits.get("accountId") or account.get("id")
    source_id = "codex:" + (hashlib.sha256(str(canonical).encode()).hexdigest()[:24] if canonical else computer_id)
    buckets = limits.get("rateLimitsByLimitId")
    if not isinstance(buckets, dict) or not buckets:
        buckets = {"codex": limits.get("rateLimits") or {}}
    accounts = []
    reset_summary = limits.get("rateLimitResetCredits")
    resets = normalize_resets(reset_summary)
    for bucket_id, bucket in buckets.items():
        if not isinstance(bucket, dict): continue
        windows = []
        for kind in ("primary", "secondary"):
            value = bucket.get(kind)
            if not isinstance(value, dict): continue
            percent = value.get("usedPercent")
            if isinstance(percent, bool) or not isinstance(percent, (int, float)) or not 0 <= percent <= 100: percent = None
            minutes = value.get("windowDurationMins")
            seconds = minutes * 60 if isinstance(minutes, (int, float)) and not isinstance(minutes, bool) and minutes > 0 else None
            reset = value.get("resetsAt")
            try: reset = datetime.fromtimestamp(reset, timezone.utc).isoformat() if isinstance(reset, (int, float)) else None
            except (ValueError, OverflowError, OSError): reset = None
            label = "5-hour window" if seconds == 18000 else "Weekly window" if seconds == 604800 else f"{minutes:g}-minute window" if seconds else kind.title()
            windows.append({"id": kind, "label": label, "usedPercent": percent, "remainingPercent": 100 - percent if percent is not None else None,
                            "windowSeconds": seconds, "resetsAt": reset})
        accounts.append({"provider": "codex", "accountKey": {"sourceInstanceId": computer_id, "sourceAccountId": source_id + ":" + str(bucket_id)},
                         "identityScope": "canonical" if canonical else "source_local", "accountBinding": hashlib.sha256(str(canonical).encode()).hexdigest() if canonical else None, "label": bucket.get("limitName") or "Codex",
                         "plan": bucket.get("planType") or account.get("planType"), "windows": windows,
                         "availability": "reported" if windows else "unavailable",
                         "ordinaryUsageAllowed": limits.get("ordinaryUsageAllowed"),
                         "resets": resets if bucket_id == next(iter(buckets)) else None})
    return {"schemaVersion": 1, "source": "codex_account_rpc", "sourceUpdatedAt": observed, "observedAt": observed,
            "ageSeconds": 0, "stale": False, "accounts": accounts}


def normalize_resets(summary):
    if not isinstance(summary, dict): return {"availability": "unavailable", "availableCount": None, "credits": []}
    count = summary.get("availableCount")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0: count = None
    credits = []
    for credit in summary.get("credits") or []:
        if not isinstance(credit, dict) or not isinstance(credit.get("id"), str): continue
        def timestamp(value):
            try: return datetime.fromtimestamp(value, timezone.utc).isoformat() if isinstance(value, (int, float)) and not isinstance(value, bool) else None
            except (ValueError, OverflowError, OSError): return None
        credits.append({"id": credit["id"], "title": str(credit.get("title") or "Banked reset")[:200],
            "description": str(credit.get("description") or "")[:2000], "status": credit.get("status", "unknown"),
            "resetType": credit.get("resetType", "unknown"), "expiresAt": timestamp(credit.get("expiresAt")),
            "grantedAt": timestamp(credit.get("grantedAt"))})
    return {"availability": "reported" if count is not None else "unavailable", "availableCount": count, "credits": credits}
