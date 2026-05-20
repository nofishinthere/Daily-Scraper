#!/usr/bin/env python3
"""
Daily Scraper — CLI entry point.

Commands:
    init                Initialize directories, database, and example configs
    select  <url>       Launch visual element selector for a URL
    crawl   <site>      Run a single crawl for the named site
    serve               Start scheduler + web dashboard
    list                List all configured sites
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scraper.config_loader import ConfigError, load_all_site_configs, load_settings
from storage.database import Database


def cmd_init(args):
    """Create directory structure, initialize database, write example config."""
    dirs = ["config/sites", "data/cookies"]
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)

    settings_path = Path("config/settings.yaml")
    if not settings_path.exists():
        import shutil
        # Basic settings – if template missing, write a minimal one
        settings_path.write_text(
            "database:\n  path: data/scraper.db\n"
            "defaults:\n  anti_detect:\n    headless: true\n"
            "web:\n  host: 127.0.0.1\n  port: 5000\n  debug: false\n"
        )

    db = Database()
    print("[OK] Database initialized at data/scraper.db")

    # Sync example site configs into DB
    sites = load_all_site_configs()
    for site in sites:
        db.upsert_site(site.name, f"config/sites/{site.name}.yaml", site.enabled)
        print(f"[OK] Site registered: {site.name} ({site.url})")

    if not sites:
        print("[INFO] No site configs found in config/sites/. Add .yaml files there.")

    print("\nDone. Run 'python run.py serve' to start the scheduler.")


def cmd_select(args):
    """Launch the visual element selector."""
    from selector.picker import run_selector
    run_selector(args.url)


def cmd_crawl(args):
    """Run a single crawl for one site."""
    sites = load_all_site_configs()
    target = next((s for s in sites if s.name == args.site), None)
    if target is None:
        print(f"Site '{args.site}' not found in config/sites/")
        sys.exit(1)

    from scraper.engine import run_crawl
    import asyncio
    db = Database()
    result = asyncio.run(run_crawl(target, db))
    status = "OK" if result["status"] == "completed" else "FAILED"
    print(f"[{status}] {target.name}: {result['items_new']} new / {result['items_found']} found")
    if result.get("error"):
        print(f"  Error: {result['error']}")


def cmd_list(args):
    """List all configured sites."""
    sites = load_all_site_configs()
    if not sites:
        print("No sites configured. Add YAML files to config/sites/")
        return
    for s in sites:
        status = "enabled" if s.enabled else "disabled"
        print(f"  [{status}] {s.name:25s} {s.schedule:15s} {s.url}")


def cmd_serve(args):
    """Start the scheduler and web dashboard."""
    import threading
    import time
    import signal

    from scheduler.jobs import SchedulerManager
    from web.app import create_app

    settings = load_settings()
    db = Database()

    # Crash recovery
    db.mark_stale_runs_failed()

    # Start scheduler
    sched = SchedulerManager(db)
    sched.start()

    # Start web UI in main thread
    app = create_app(db, sched)
    print(f"\nDashboard: http://{settings.web.host}:{settings.web.port}")
    print("Press Ctrl+C to stop.\n")

    # Run Flask in a daemon thread so scheduler keeps running
    flask_thread = threading.Thread(
        target=app.run,
        kwargs={
            "host": settings.web.host,
            "port": settings.web.port,
            "debug": False,
            "use_reloader": False,
        },
        daemon=True,
    )
    flask_thread.start()

    # Keep alive with signal handling
    stop_event = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())

    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=1)
    finally:
        sched.stop()
        print("\nShutdown complete.")


def main():
    parser = argparse.ArgumentParser(description="Daily Scraper")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Initialize directories, database, and example configs")

    p_sel = sub.add_parser("select", help="Launch visual element selector")
    p_sel.add_argument("url", help="Target URL to open in the selector")

    p_crawl = sub.add_parser("crawl", help="Run a single crawl")
    p_crawl.add_argument("site", help="Site name (matches name in config/sites/*.yaml)")

    sub.add_parser("list", help="List all configured sites")
    sub.add_parser("serve", help="Start scheduler and web dashboard")

    args = parser.parse_args()

    cmds = {
        "init": cmd_init,
        "select": cmd_select,
        "crawl": cmd_crawl,
        "serve": cmd_serve,
        "list": cmd_list,
    }

    if args.command in cmds:
        cmds[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
