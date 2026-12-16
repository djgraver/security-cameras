from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
from pathlib import Path


class Store:
    """Event database (SQLite) plus the event snapshot/clip files under <data>/events/."""

    def __init__(self, data_dir: Path):
        self.dir = data_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.dir / "events.db"), check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute("""CREATE TABLE IF NOT EXISTS events(
            id TEXT PRIMARY KEY, camera TEXT, start REAL, end REAL, labels TEXT,
            best_conf REAL, snapshot TEXT, clip TEXT, reviewed INTEGER DEFAULT 0, note TEXT DEFAULT '')""")
        self.db.execute("CREATE INDEX IF NOT EXISTS ev_start ON events(start)")
        self.db.execute("UPDATE events SET end=start WHERE end IS NULL")  # left open by a restart
        self.db.commit()

    def upsert(self, **ev):
        ev["labels"] = json.dumps(ev.get("labels", {}))
        cols = ",".join(ev)
        q = ",".join("?" * len(ev))
        upd = ",".join(f"{k}=excluded.{k}" for k in ev if k != "id")
        with self.lock:
            self.db.execute(f"INSERT INTO events({cols}) VALUES({q}) ON CONFLICT(id) DO UPDATE SET {upd}", list(ev.values()))
            self.db.commit()

    def _rows(self, cur):
        cols = [c[0] for c in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        for r in rows:
            r["labels"] = json.loads(r["labels"] or "{}")
        return rows

    def list(self, camera: str | None = None, label: str | None = None, start: float | None = None,
             end: float | None = None, unreviewed: bool = False, note: str | None = None, limit: int = 100,
             before: float | None = None):
        q, args = "SELECT * FROM events WHERE 1=1", []
        if camera:
            q += " AND camera=?"
            args.append(camera)
        if label:
            q += " AND labels LIKE ?"
            args.append(f'%"{label}"%')
        if start is not None:
            q += " AND start>=?"
            args.append(start)
        if end is not None:
            q += " AND start<?"
            args.append(end)
        if before is not None:
            q += " AND start<?"
            args.append(before)
        if unreviewed:
            q += " AND reviewed=0"
        if note:
            q += " AND note=?"
            args.append(note)
        q += " ORDER BY start DESC LIMIT ?"
        args.append(min(limit, 1000))
        with self.lock:
            return self._rows(self.db.execute(q, args))

    def get(self, event_id: str):
        with self.lock:
            r = self._rows(self.db.execute("SELECT * FROM events WHERE id=?", (event_id,)))
        return r[0] if r else None

    def mark(self, event_id: str, reviewed: int, note: str | None = None):
        with self.lock:
            if note is None:
                self.db.execute("UPDATE events SET reviewed=? WHERE id=?", (reviewed, event_id))
            else:
                self.db.execute("UPDATE events SET reviewed=?, note=? WHERE id=?", (reviewed, note, event_id))
            self.db.commit()

    def mark_all_reviewed(self, camera: str | None = None):
        with self.lock:
            if camera:
                self.db.execute("UPDATE events SET reviewed=1 WHERE camera=?", (camera,))
            else:
                self.db.execute("UPDATE events SET reviewed=1")
            self.db.commit()

    def delete(self, event_id: str):
        ev = self.get(event_id)
        if not ev:
            return
        for k in ("snapshot", "clip"):
            if ev[k]:
                (self.dir / ev[k]).unlink(missing_ok=True)
        with self.lock:
            self.db.execute("DELETE FROM events WHERE id=?", (event_id,))
            self.db.commit()

    def counts(self, since: float):
        with self.lock:
            cur = self.db.execute("SELECT camera, COUNT(*), SUM(reviewed=0) FROM events WHERE start>=? GROUP BY camera", (since,))
            return {c: {"total": n, "unreviewed": u or 0} for c, n, u in cur.fetchall()}

    def cleanup(self, keep_days: int):
        cutoff = time.time() - keep_days * 86400
        with self.lock:
            # events marked real are kept until deleted by hand
            self.db.execute("DELETE FROM events WHERE start<? AND note!='real'", (cutoff,))
            self.db.commit()
            keep = {r[0] for r in self.db.execute("SELECT snapshot FROM events WHERE note='real'")}
        root = self.dir / "events"
        if not root.exists():
            return
        cut_day = time.strftime("%Y-%m-%d", time.localtime(cutoff))
        for day in root.iterdir():
            if day.is_dir() and day.name < cut_day:
                if not any(k.startswith(f"events/{day.name}/") for k in keep):
                    shutil.rmtree(day, ignore_errors=True)
