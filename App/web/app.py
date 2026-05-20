"""Flask application factory for the web dashboard."""

from __future__ import annotations

from flask import Flask

from storage.database import Database


def create_app(db: Database, scheduler) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__, template_folder="templates")
    app.config["db"] = db
    app.config["scheduler"] = scheduler

    from web.routes import register_routes
    register_routes(app)

    return app
