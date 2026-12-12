"""Shared semantics for computer presence, chat identity, and unread cursors.

These types are transport-independent and will be mirrored in mobile contracts.
Presence is evaluated by the observer's monotonic clock, not a computer's wall clock.
"""
from dataclasses import dataclass
from enum import Enum


class ConnectionState(str, Enum):
    ONLINE = "online"
    CONNECTING = "connecting"
    RECONNECTING = "reconnecting"
    OFFLINE = "offline"
    PAIRING_REQUIRED = "pairing_required"
    REVOKED = "revoked"


class PairingCodeState(str, Enum):
    ACTIVE = "active"
    EXPIRING = "expiring"
    EXPIRED = "expired"
    USED = "used"


def pairing_code_state(seconds_remaining, consumed=False):
    """QR challenge lifetime never changes computer availability or trust."""
    if consumed:
        return PairingCodeState.USED
    if seconds_remaining <= 0:
        return PairingCodeState.EXPIRED
    if seconds_remaining <= 30:
        return PairingCodeState.EXPIRING
    return PairingCodeState.ACTIVE


@dataclass(frozen=True)
class Presence:
    trusted: bool = True
    revoked: bool = False
    connected: bool = False
    connecting: bool = False
    # Receipt time on this observer, never a timestamp supplied by a remote host.
    last_heartbeat: float | None = None


def connection_state(presence: Presence, now: float, stale_after=45, offline_after=120):
    if stale_after <= 0 or offline_after <= stale_after:
        raise ValueError("Presence thresholds must be positive and ordered.")
    if presence.revoked:
        return ConnectionState.REVOKED
    if not presence.trusted:
        return ConnectionState.PAIRING_REQUIRED
    if presence.last_heartbeat is None:
        return ConnectionState.CONNECTING if presence.connecting else ConnectionState.OFFLINE
    age = now - presence.last_heartbeat
    if age < 0:
        # A monotonic epoch cannot survive a process restart; discard such state.
        return ConnectionState.RECONNECTING
    if age >= offline_after:
        return ConnectionState.OFFLINE
    if presence.connected and age < stale_after:
        return ConnectionState.ONLINE
    return ConnectionState.RECONNECTING


def can_open_chat(state: ConnectionState):
    """User requirement: unavailable computers do not permit entry into chats."""
    return state == ConnectionState.ONLINE


@dataclass(frozen=True)
class SessionKey:
    computer_id: str
    provider: str
    session_id: str

    def __post_init__(self):
        if not self.computer_id or not self.session_id or self.provider not in ("claude", "codex"):
            raise ValueError("A chat needs computer, provider, and provider-session identity.")


@dataclass(frozen=True)
class ChatSummary:
    key: SessionKey
    title: str
    project: str
    description: str = ""


def search_chats(chats, query="", provider=None):
    if provider not in (None, "claude", "codex"):
        raise ValueError("Unknown provider filter.")
    terms = query.casefold().split()
    return [chat for chat in chats
            if (provider is None or chat.key.provider == provider)
            and all(term in " ".join((chat.title, chat.project, chat.description)).casefold()
                    for term in terms)]


class PresenceTransitions:
    """One notification candidate per meaningful transition, not per missed ping.

    This does not send push notifications; the relay consumes these transitions.
    """
    def __init__(self):
        self.previous = {}

    def observe(self, computer_id, state):
        previous = self.previous.get(computer_id)
        self.previous[computer_id] = state
        if previous is None or previous == state:
            return None
        if state in (ConnectionState.OFFLINE, ConnectionState.PAIRING_REQUIRED, ConnectionState.REVOKED):
            return {"computerId": computer_id, "state": state.value}
        if state == ConnectionState.ONLINE and previous != ConnectionState.CONNECTING:
            return {"computerId": computer_id, "state": state.value}
        return None
