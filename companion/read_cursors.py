"""Durable per-device unread markers scoped by computer and provider session."""
import sqlite3
from companion.domain import SessionKey


class ReadCursors:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS read_cursors(
            device TEXT NOT NULL, computer TEXT NOT NULL, provider TEXT NOT NULL,
            session TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence >= 0),
            PRIMARY KEY(device, computer, provider, session))""")
        self.db.commit()

    def mark_read(self, device_id, key: SessionKey, sequence):
        if not device_id or not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
            raise ValueError("A read marker needs a device and nonnegative sequence.")
        with self.db:
            self.db.execute("""INSERT INTO read_cursors VALUES(?,?,?,?,?)
                ON CONFLICT(device, computer, provider, session)
                DO UPDATE SET sequence=MAX(read_cursors.sequence, excluded.sequence)""",
                            (device_id, key.computer_id, key.provider, key.session_id, sequence))

    def get(self, device_id, key: SessionKey):
        row = self.db.execute("SELECT sequence FROM read_cursors WHERE device=? AND computer=? AND provider=? AND session=?",
                              (device_id, key.computer_id, key.provider, key.session_id)).fetchone()
        return row[0] if row else 0

    def close(self):
        self.db.close()
