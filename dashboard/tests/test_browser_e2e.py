import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest


playwright = pytest.importorskip("playwright.sync_api")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def live_server():
    dashboard_dir = Path(__file__).resolve().parents[1]
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(dashboard_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=os.environ.copy(),
    )
    base_url = f"http://127.0.0.1:{port}"

    try:
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"{base_url}/api/provider", timeout=1):
                    break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Timed out waiting for local dashboard server.")
        yield base_url
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_dashboard_loads_and_shows_expanded_panels(live_server):
    with playwright.sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(live_server, wait_until="networkidle")

        assert "Clinical Trial Analytics" in page.text_content("body")
        assert page.locator("#kpi-grid .kpi-card").count() == 8
        assert page.locator("#exec-signal-grid .signal-card").count() == 4
        assert "Milestone Status & Delays" in page.text_content("body")
        assert "Protocol, Portfolio & Validation" in page.text_content("body")

        browser.close()


def test_chat_ui_handles_missing_api_key_in_browser(live_server):
    with playwright.sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(live_server, wait_until="networkidle")

        page.fill("#chat-input", "What is the status?")
        page.click("#send-btn")
        page.wait_for_timeout(300)

        assert "No API key configured" in page.text_content("#chat-messages")
        browser.close()
