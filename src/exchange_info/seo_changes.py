"""Durable observations of material page changes, independent of refresh timestamps."""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading


class ContentChanges:
    def __init__(self, directory: Path):
        self.path = directory / "content.sqlite3"
        self._lock = threading.Lock()
        self._sig: tuple[int, int] | None = None
        self._known: dict[str, tuple[str, str | None]] = {}

    def _file_sig(self) -> tuple[int, int] | None:
        try:
            st = self.path.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def observe(self, hashes: dict[str, str], *, now: datetime | None = None) -> dict[str, str]:
        if not hashes:
            return {}
        with self._lock:
            current_sig = self._file_sig()
            if current_sig is not None and current_sig == self._sig:
                if all((prior := self._known.get(p)) is not None and prior[0] == h for p, h in hashes.items()):
                    return {p: lastmod for p in hashes if (lastmod := self._known[p][1])}

            stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=5)) as db:
                db.execute("CREATE TABLE IF NOT EXISTS pages (path TEXT PRIMARY KEY, hash TEXT NOT NULL, lastmod TEXT)")
                known = {p: (h, m) for p, h, m in db.execute("SELECT path, hash, lastmod FROM pages")}
                result: dict[str, str] = {}
                updates: list[tuple[str, str, str | None]] = []
                for path, content_hash in hashes.items():
                    prior = known.get(path)
                    # First observation establishes a baseline, never an invented publication date.
                    changed = prior is not None and prior[0] != content_hash
                    lastmod = max(stamp, prior[1] or stamp) if changed else prior[1] if prior else None
                    if prior is None or changed:
                        updates.append((path, content_hash, lastmod))
                        known[path] = (content_hash, lastmod)
                    if lastmod:
                        result[path] = lastmod
                if updates:
                    with db:
                        db.executemany(
                            "INSERT INTO pages VALUES (?, ?, ?) ON CONFLICT(path) DO UPDATE SET hash=excluded.hash, lastmod=excluded.lastmod",
                            updates,
                        )
            self._known = known
            self._sig = self._file_sig()
            return result

