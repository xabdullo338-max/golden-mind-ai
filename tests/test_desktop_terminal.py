from pathlib import Path

import pytest

from app.api import desktop_terminal
from desktop.windows_launcher import build_runtime_environment


@pytest.mark.asyncio
async def test_desktop_terminal_serves_local_dashboard():
    response = await desktop_terminal()
    assert response.media_type == "text/html"
    assert Path(response.path).name == "terminal.html"
    html = Path(response.path).read_text(encoding="utf-8")
    assert "GOLDEN MIND AI" in html
    assert "sessionStorage" in html
    assert "/risk/snapshot" in html


def test_dashboard_escapes_broker_supplied_order_fields():
    html_path = Path(__file__).resolve().parents[1] / "desktop" / "terminal.html"
    html = html_path.read_text(encoding="utf-8")
    assert "function escapeHtml(value)" in html
    assert "escapeHtml(o.symbol)" in html
    assert "escapeHtml(o.side)" in html
    assert "escapeHtml(o.status)" in html


def test_desktop_environment_forces_paper_and_disables_workers_and_live():
    env = build_runtime_environment(
        {
            "TRADING_MODE": "LIVE",
            "RUN_TRADING_WORKER": "true",
            "LIVE_TRADING_ENABLED": "true",
            "LIVE_TRADING_AUTHORIZED": "true",
            "GMAI_ADMIN_USERNAME": "inherited-user",
        },
        {
            "GMAI_ADMIN_USERNAME": "desktop-user",
            "GMAI_JWT_SECRET": "a" * 48,
            "TRADING_MODE": "LIVE",
        },
    )
    assert env["TRADING_MODE"] == "PAPER"
    assert env["RUN_TRADING_WORKER"] == "false"
    assert env["LIVE_TRADING_ENABLED"] == "false"
    assert env["LIVE_TRADING_AUTHORIZED"] == "false"
    assert env["GMAI_ADMIN_USERNAME"] == "desktop-user"
    assert env["GMAI_JWT_SECRET"] == "a" * 48
