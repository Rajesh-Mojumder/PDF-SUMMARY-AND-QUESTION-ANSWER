"""
Serve the frontend index.html from the root route.
Add this to app.py or run alongside it.
"""
from flask import render_template


def register_frontend_route(app):
    @app.route("/", methods=["GET"])
    def index():
        return render_template("index.html")
