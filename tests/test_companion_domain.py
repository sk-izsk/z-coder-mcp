import tempfile
from pathlib import Path
import unittest
from companion.domain import (ChatSummary, ConnectionState as State, Presence, PresenceTransitions,
                              SessionKey, can_open_chat, connection_state, search_chats)
from companion.read_cursors import ReadCursors
from companion.domain import PairingCodeState, pairing_code_state


class CompanionDomainTests(unittest.TestCase):
    def test_qr_expiry_does_not_make_a_connected_computer_offline(self):
        self.assertEqual(pairing_code_state(0), PairingCodeState.EXPIRED)
        self.assertEqual(connection_state(Presence(connected=True, last_heartbeat=100), 110), State.ONLINE)

    def test_offline_computer_does_not_imply_pairing_expired(self):
        self.assertEqual(connection_state(Presence(last_heartbeat=100), 300), State.OFFLINE)
        self.assertEqual(pairing_code_state(200), PairingCodeState.ACTIVE)

    def test_qr_countdown_and_consumption_are_distinct(self):
        self.assertEqual(pairing_code_state(30), PairingCodeState.EXPIRING)
        self.assertEqual(pairing_code_state(31), PairingCodeState.ACTIVE)
        self.assertEqual(pairing_code_state(-1, consumed=True), PairingCodeState.USED)

    def test_live_connection_requires_recent_heartbeat(self):
        self.assertEqual(connection_state(Presence(connected=True, last_heartbeat=100), 110), State.ONLINE)
        self.assertEqual(connection_state(Presence(connected=True, last_heartbeat=100), 145), State.RECONNECTING)
        self.assertEqual(connection_state(Presence(connected=True, last_heartbeat=100), 220), State.OFFLINE)

    def test_network_failure_does_not_require_new_pairing(self):
        self.assertEqual(connection_state(Presence(last_heartbeat=100), 110), State.RECONNECTING)
        self.assertEqual(connection_state(Presence(trusted=False, connected=True, last_heartbeat=100), 110), State.PAIRING_REQUIRED)

    def test_revocation_wins_over_connection_state(self):
        self.assertEqual(connection_state(Presence(revoked=True, connected=True, last_heartbeat=100), 101), State.REVOKED)

    def test_no_green_indicator_from_an_open_socket_alone(self):
        self.assertEqual(connection_state(Presence(connected=True), 10), State.OFFLINE)

    def test_foreign_monotonic_epoch_is_not_online(self):
        self.assertEqual(connection_state(Presence(connected=True, last_heartbeat=100), 20), State.RECONNECTING)

    def test_offline_and_reconnecting_computers_block_chat_entry(self):
        for state in State:
            self.assertEqual(can_open_chat(state), state == State.ONLINE)

    def test_notifications_are_transition_candidates_not_repeated_pings(self):
        transitions = PresenceTransitions()
        self.assertIsNone(transitions.observe("mac", State.ONLINE))
        self.assertIsNone(transitions.observe("mac", State.RECONNECTING))
        self.assertEqual(transitions.observe("mac", State.OFFLINE)["state"], "offline")
        self.assertIsNone(transitions.observe("mac", State.OFFLINE))
        self.assertEqual(transitions.observe("mac", State.ONLINE)["state"], "online")

    def test_search_covers_project_title_description_and_provider(self):
        chats = [ChatSummary(SessionKey("mac", "claude", "same"), "Player", "Z Tube", "Fix iPad cover"),
                 ChatSummary(SessionKey("pc", "codex", "same"), "Service", "Backend", "Queue requests")]
        self.assertEqual(search_chats(chats, "Z TUBE cover"), chats[:1])
        self.assertEqual(search_chats(chats, "queue", "codex"), chats[1:])
        self.assertEqual(search_chats(chats, "queue", "claude"), [])

    def test_unread_markers_are_isolated_and_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "state.sqlite3"
            mac = SessionKey("mac", "claude", "same")
            pc = SessionKey("pc", "claude", "same")
            cursors = ReadCursors(file)
            cursors.mark_read("phone", mac, 12)
            cursors.mark_read("phone", mac, 4)
            self.assertEqual(cursors.get("phone", mac), 12)
            self.assertEqual(cursors.get("phone", pc), 0)
            self.assertEqual(cursors.get("ipad", mac), 0)
            cursors.close()
            reopened = ReadCursors(file)
            self.assertEqual(reopened.get("phone", mac), 12)
            reopened.close()
