"""APScheduler wrapper for cron-driven site scraping."""

from __future__ import annotations

import asyncio
import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from scraper.config_loader import load_all_site_configs, load_settings
from scraper.engine import run_crawl
from storage.database import Database

logger = logging.getLogger(__name__)


class SchedulerManager:
    """Manages APScheduler jobs for each configured site."""

    def __init__(self, db: Database):
        self.db = db
        self.scheduler = BackgroundScheduler(daemon=True)
        self._job_ids: dict[str, str] = {}  # site_name -> apscheduler job_id

    def start(self):
        self._sync_jobs()
        self.scheduler.start()
        logger.info("Scheduler started with %d jobs", len(self._job_ids))

    def stop(self):
        self.scheduler.shutdown(wait=False)

    def _sync_jobs(self):
        """Rebuild all scheduled jobs from YAML configs."""
        settings = load_settings()
        sites = load_all_site_configs()

        # Remove stale jobs
        site_names = {s.name for s in sites}
        for name in list(self._job_ids):
            if name not in site_names:
                self.scheduler.remove_job(self._job_ids.pop(name))

        # Create/update jobs
        for site in sites:
            if not site.enabled:
                if site.name in self._job_ids:
                    self.scheduler.remove_job(self._job_ids.pop(site.name))
                continue

            # Register site in DB
            self.db.upsert_site(site.name, f"config/sites/{site.name}.yaml", site.enabled)

            job = self._job_ids.get(site.name)
            trigger = CronTrigger.from_crontab(site.schedule)
            kwargs = {"site_name": site.name}

            if job:
                self.scheduler.reschedule_job(job, trigger=trigger, kwargs=kwargs)
            else:
                job = self.scheduler.add_job(
                    _crawl_job,
                    trigger=trigger,
                    kwargs=kwargs,
                    id=f"crawl_{site.name}",
                    name=f"Crawl {site.name}",
                    replace_existing=True,
                )
                self._job_ids[site.name] = job.id  # type: ignore[union-attr]

    def trigger_crawl(self, site_name: str) -> dict:
        """Manually trigger a crawl for the given site. Returns result dict."""
        sites = load_all_site_configs()
        target = next((s for s in sites if s.name == site_name), None)
        if target is None:
            return {"status": "error", "error": f"Site '{site_name}' not found"}
        return asyncio.run(run_crawl(target, self.db))

    def get_jobs(self) -> list[dict]:
        """Return list of scheduled jobs with their next run time."""
        result = []
        settings = load_settings()
        sites = load_all_site_configs()
        for site in sites:
            jid = self._job_ids.get(site.name)
            job = self.scheduler.get_job(jid) if jid else None
            result.append({
                "site_name": site.name,
                "schedule": site.schedule,
                "enabled": site.enabled,
                "next_run": str(job.next_run_time) if job and job.next_run_time else None,
            })
        return result


def _crawl_job(site_name: str):
    """APScheduler job callback — runs a crawl for one site."""
    logger.info("Scheduled crawl starting: %s", site_name)
    db = Database()
    try:
        sites = load_all_site_configs()
        target = next((s for s in sites if s.name == site_name), None)
        if target is None:
            logger.error("Site config not found: %s", site_name)
            return
        result = asyncio.run(run_crawl(target, db))
        logger.info("[%s] done: %d new / %d found", site_name,
                     result["items_new"], result["items_found"])
    except Exception:
        logger.exception("Unhandled error in crawl job for %s", site_name)
    finally:
        db.conn.close()
