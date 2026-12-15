from pathlib import Path

import pytest

from app.api import desktop_terminal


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
