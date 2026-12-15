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
