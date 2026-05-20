from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional


class Database:
    def __init__(self, db_path: str = "data/scraper.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._create_schema()

    def _create_schema(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS sites (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL UNIQUE,
                config_path TEXT NOT NULL UNIQUE,
                enabled     INTEGER NOT NULL DEFAULT 1,
                created_at  TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS crawl_runs (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id      INTEGER NOT NULL,
                status       TEXT NOT NULL CHECK(status IN ('running','completed','failed')),
                items_found  INTEGER NOT NULL DEFAULT 0,
                items_new    INTEGER NOT NULL DEFAULT 0,
                started_at   TEXT NOT NULL DEFAULT (datetime('now')),
                finished_at  TEXT,
                error        TEXT,
                FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS items (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id           INTEGER NOT NULL,
                run_id            INTEGER NOT NULL,
                fingerprint       TEXT NOT NULL,
                url               TEXT,
                title             TEXT,
                raw_data          TEXT NOT NULL,
                extracted_at      TEXT NOT NULL DEFAULT (datetime('now')),
                first_seen_run_id INTEGER NOT NULL,
                FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
                FOREIGN KEY (run_id) REFERENCES crawl_runs(id) ON DELETE CASCADE,
                FOREIGN KEY (first_seen_run_id) REFERENCES crawl_runs(id) ON DELETE CASCADE,
                UNIQUE(site_id, fingerprint)
            );

            CREATE TABLE IF NOT EXISTS auth_sessions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id     INTEGER NOT NULL UNIQUE,
                cookies_file TEXT NOT NULL,
                last_validated_at TEXT,
                is_valid    INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_items_site_fp ON items(site_id, fingerprint);
            CREATE INDEX IF NOT EXISTS idx_items_site_url ON items(site_id, url);
            CREATE INDEX IF NOT EXISTS idx_items_extracted ON items(extracted_at);
            CREATE INDEX IF NOT EXISTS idx_crawl_runs_site ON crawl_runs(site_id, started_at);
            CREATE INDEX IF NOT EXISTS idx_crawl_runs_status ON crawl_runs(status);
        """)

    # ---- Sites ----

    def upsert_site(self, name: str, config_path: str, enabled: bool = True) -> int:
        cur = self.conn.execute(
            """INSERT INTO sites (name, config_path, enabled, updated_at)
               VALUES (?, ?, ?, datetime('now'))
               ON CONFLICT(name) DO UPDATE SET
                   config_path=excluded.config_path,
                   enabled=excluded.enabled,
                   updated_at=datetime('now')""",
            (name, config_path, int(enabled)),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_site_by_name(self, name: str) -> Optional[dict]:
        row = self.conn.execute("SELECT * FROM sites WHERE name=?", (name,)).fetchone()
        return dict(row) if row else None

    def get_all_sites(self, enabled_only: bool = True) -> list[dict]:
        query = "SELECT * FROM sites"
        if enabled_only:
            query += " WHERE enabled=1"
        return [dict(r) for r in self.conn.execute(query).fetchall()]

    def disable_site(self, name: str):
        self.conn.execute(
            "UPDATE sites SET enabled=0, updated_at=datetime('now') WHERE name=?",
            (name,),
        )
        self.conn.commit()

    # ---- Crawl Runs ----

    def start_run(self, site_id: int) -> int:
        cur = self.conn.execute(
            "INSERT INTO crawl_runs (site_id, status) VALUES (?, 'running')",
            (site_id,),
        )
        self.conn.commit()
        return cur.lastrowid

    def finish_run(self, run_id: int, status: str, items_found: int = 0,
                   items_new: int = 0, error: Optional[str] = None):
        self.conn.execute(
            """UPDATE crawl_runs SET status=?, items_found=?, items_new=?,
               finished_at=datetime('now'), error=? WHERE id=?""",
            (status, items_found, items_new, error, run_id),
        )
        self.conn.commit()

    def get_recent_runs(self, limit: int = 20) -> list[dict]:
        rows = self.conn.execute(
            """SELECT r.*, s.name as site_name FROM crawl_runs r
               JOIN sites s ON r.site_id = s.id
               ORDER BY r.started_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_runs_for_site(self, site_name: str, limit: int = 10) -> list[dict]:
        rows = self.conn.execute(
            """SELECT r.* FROM crawl_runs r
               JOIN sites s ON r.site_id = s.id
               WHERE s.name=? ORDER BY r.started_at DESC LIMIT ?""",
            (site_name, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def mark_stale_runs_failed(self, stale_minutes: int = 120):
        self.conn.execute(
            """UPDATE crawl_runs SET status='failed', finished_at=datetime('now'),
               error='Process terminated mid-crawl'
               WHERE status='running'
               AND started_at < datetime('now', '-' || ? || ' minutes')""",
            (stale_minutes,),
        )
        self.conn.commit()

    # ---- Items ----

    def insert_item(self, site_id: int, run_id: int, fingerprint: str,
                    url: Optional[str], title: Optional[str],
                    raw_data: str) -> bool:
        """Insert item. Returns True if inserted, False if duplicate."""
        try:
            self.conn.execute(
                """INSERT INTO items (site_id, run_id, fingerprint, url, title,
                   raw_data, first_seen_run_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (site_id, run_id, fingerprint, url, title, raw_data, run_id),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def get_items_for_site(self, site_name: str, limit: int = 50, offset: int = 0) -> list[dict]:
        rows = self.conn.execute(
            """SELECT i.* FROM items i
               JOIN sites s ON i.site_id = s.id
               WHERE s.name=? ORDER BY i.extracted_at DESC LIMIT ? OFFSET ?""",
            (site_name, limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_item_count(self, site_name: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) as cnt FROM items i JOIN sites s ON i.site_id=s.id WHERE s.name=?",
            (site_name,),
        ).fetchone()
        return row["cnt"] if row else 0

    def get_all_items(self, limit: int = 50, offset: int = 0) -> list[dict]:
        rows = self.conn.execute(
            """SELECT i.*, s.name as site_name FROM items i
               JOIN sites s ON i.site_id = s.id
               ORDER BY i.extracted_at DESC LIMIT ? OFFSET ?""",
            (limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]

    # ---- Stats ----

    def get_dashboard_stats(self) -> dict:
        total_sites = self.conn.execute("SELECT COUNT(*) as c FROM sites WHERE enabled=1").fetchone()["c"]
        total_items = self.conn.execute("SELECT COUNT(*) as c FROM items").fetchone()["c"]

        recent_runs = self.conn.execute(
            """SELECT s.name, r.status, r.items_new, r.started_at, r.finished_at
               FROM crawl_runs r JOIN sites s ON r.site_id=s.id
               ORDER BY r.started_at DESC LIMIT 30"""
        ).fetchall()

        success_count = sum(1 for r in recent_runs if r["status"] == "completed")
        fail_count = sum(1 for r in recent_runs if r["status"] == "failed")
        total_runs = len(recent_runs)

        return {
            "total_sites": total_sites,
            "total_items": total_items,
            "recent_runs_total": total_runs,
            "recent_success": success_count,
            "recent_failed": fail_count,
            "success_rate": f"{(success_count / total_runs * 100):.1f}%" if total_runs else "N/A",
            "recent_runs": [dict(r) for r in recent_runs[:10]],
        }
