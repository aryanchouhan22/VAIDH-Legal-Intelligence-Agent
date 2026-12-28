"""SQLite state: versioned memory, approvals, exactly-once action ledger."""
import hashlib
import json
import sqlite3
import time

from .access import APPROVERS, EXECUTORS, can_read

SCHEMA = """
CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY, matter TEXT, key TEXT,
  value TEXT, visibility TEXT, source_id TEXT, source_version TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS sources(source_id TEXT PRIMARY KEY, version TEXT);
CREATE TABLE IF NOT EXISTS approvals(action_id TEXT PRIMARY KEY, digest TEXT);
CREATE TABLE IF NOT EXISTS ledger(action_id TEXT PRIMARY KEY, digest TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS trace(id INTEGER PRIMARY KEY, at REAL, event TEXT, data TEXT);
"""


class Denied(Exception):
    pass


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.executescript(SCHEMA)

    def log(self, event, **data):
        self.db.execute("INSERT INTO trace(at,event,data) VALUES(?,?,?)",
                        (time.time(), event, json.dumps(data)))

    # Memory
    def remember(self, actor, matter, key, value, visibility, source_id, version):
        if not can_read(actor, matter, visibility):
            raise Denied("write not permitted")
        where = (matter, key, visibility)
        if self.db.execute(
                "SELECT 1 FROM memory WHERE matter=? AND key=? AND visibility=? "
                "AND source_id=? AND source_version=? AND status='deleted'",
                where + (source_id, version)).fetchone():
            return False  # deleted facts must not come back
        self.db.execute("UPDATE memory SET status='superseded' WHERE matter=? "
                        "AND key=? AND visibility=? AND status='active'", where)
        self.db.execute(
            "INSERT INTO memory(matter,key,value,visibility,source_id,"
            "source_version,status) VALUES(?,?,?,?,?,?,'active')",
            (matter, key, value, visibility, source_id, version))
        self.log("memory_write", key=key, source=source_id, version=version)
        return True

    def recall(self, actor, matter):
        rows = self.db.execute(
            "SELECT key,value,visibility,source_id,source_version FROM memory "
            "WHERE matter=? AND status='active' ORDER BY id", (matter,))
        names = ("key", "value", "visibility", "source_id", "source_version")
        return [dict(zip(names, r)) for r in rows if can_read(actor, matter, r[2])]

    def forget(self, actor, matter, key):
        visible = [f for f in self.recall(actor, matter) if f["key"] == key]
        for f in visible:
            self.db.execute(
                "UPDATE memory SET status='deleted', value=NULL WHERE matter=? "
                "AND key=? AND visibility=?", (matter, key, f["visibility"]))
        self.log("memory_delete", key=key, count=len(visible))

    # Actions
    def set_source(self, source_id, version):
        self.db.execute("INSERT OR REPLACE INTO sources VALUES(?,?)",
                        (source_id, version))

    def digest(self, payload, source_ids):
        versions = {}
        for s in source_ids:
            row = self.db.execute(
                "SELECT version FROM sources WHERE source_id=?", (s,)).fetchone()
            versions[s] = row[0] if row else None
        blob = json.dumps([payload, versions], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def approve(self, actor, action_id, payload, source_ids):
        if actor not in APPROVERS:
            raise Denied("not an approver")
        self.db.execute("INSERT OR REPLACE INTO approvals VALUES(?,?)",
                        (action_id, self.digest(payload, source_ids)))
        self.log("approved", action=action_id, by=actor)

    def execute(self, actor, action_id, payload, source_ids, fault=False):
        if actor not in EXECUTORS:
            raise Denied("not an executor")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            digest = self.digest(payload, source_ids)
            done = self.db.execute("SELECT digest FROM ledger WHERE action_id=?",
                                   (action_id,)).fetchone()
            if done:
                if done[0] != digest:
                    raise Denied("action already committed with other content")
                status = "already_done"
            else:
                ok = self.db.execute("SELECT digest FROM approvals WHERE action_id=?",
                                     (action_id,)).fetchone()
                if not ok or ok[0] != digest:
                    raise Denied("no current exact approval")
                self.db.execute("INSERT INTO ledger VALUES(?,?,?)",
                                (action_id, digest, json.dumps(payload)))
                status = "committed"
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        self.log("action", action=action_id, status=status)
        if fault and status == "committed":
            raise TimeoutError("committed, then timed out")
        return status
