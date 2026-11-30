"""Renders the signed-out page for AppTest; the test patches the HTTP calls."""

from app.frontend_auth import render_auth_gate

render_auth_gate("http://api.test/api/v1")
