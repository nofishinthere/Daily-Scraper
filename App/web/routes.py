"""Web dashboard routes."""

from __future__ import annotations

import json

from flask import current_app, render_template, request, redirect, url_for


def register_routes(app):
    @app.route("/")
    def dashboard():
        db = current_app.config["db"]
        stats = db.get_dashboard_stats()
        sched = current_app.config.get("scheduler")
        jobs = sched.get_jobs() if sched else []
        return render_template("dashboard.html", stats=stats, jobs=jobs)

    @app.route("/sites")
    def sites():
        db = current_app.config["db"]
        sites_list = db.get_all_sites(enabled_only=False)
        return render_template("sites.html", sites=sites_list)

    @app.route("/site/<name>")
    def site_detail(name: str):
        db = current_app.config["db"]
        page = request.args.get("page", 1, type=int)
        limit = 50
        offset = (page - 1) * limit

        items = db.get_items_for_site(name, limit=limit, offset=offset)
        total = db.get_item_count(name)
        runs = db.get_runs_for_site(name, limit=10)

        parsed_items = []
        for item in items:
            try:
                item["parsed_data"] = json.loads(item["raw_data"])
            except Exception:
                item["parsed_data"] = {}

            # Parse item's raw_data for display
            parsed_data = {}
            try:
                parsed_data = json.loads(item["raw_data"])
            except Exception:
                pass
            parsed_items.append({**item, "parsed_data": parsed_data})


        return render_template(
            "site_detail.html",
            site_name=name,
            items=parsed_items,
            total=total,
            runs=runs,
            page=page,
            total_pages=max(1, (total + limit - 1) // limit),
        )

    @app.route("/crawl/<name>", methods=["POST"])
    def trigger_crawl(name: str):
        sched = current_app.config.get("scheduler")
        if sched:
            sched.trigger_crawl(name)
        return redirect(url_for("site_detail", name=name))

    @app.route("/items")
    def items():
        db = current_app.config["db"]
        page = request.args.get("page", 1, type=int)
        limit = 50
        offset = (page - 1) * limit
        items_list = db.get_all_items(limit=limit, offset=offset)
        return render_template("items.html", items=items_list, page=page)
