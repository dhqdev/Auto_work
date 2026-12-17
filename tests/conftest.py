from __future__ import annotations

import functools
import http.server
import os
import threading
from pathlib import Path

import pytest

FORMS = Path(__file__).parent / "forms"


@pytest.fixture(scope="session")
def form_server():
    """Serve os formulários de teste em 127.0.0.1, numa porta livre."""
    handler = functools.partial(QuietHandler, directory=str(FORMS))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture(scope="session")
def chromium_path() -> str:
    """O Chromium dos testes de navegador: o do Playwright, ou AUTOWORK_CHROMIUM_PATH. Sem nenhum, pula."""
    from playwright.sync_api import sync_playwright

    path = os.environ.get("AUTOWORK_CHROMIUM_PATH", "")
    try:
        with sync_playwright() as playwright:
            playwright.chromium.launch(headless=True, executable_path=path or None).close()
    except Exception as error:  # noqa: BLE001
        pytest.skip(f"Chromium indisponível para testes de navegador: {str(error).splitlines()[0]}")
    return path
