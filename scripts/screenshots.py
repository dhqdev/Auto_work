"""Tira os prints do README a partir do painel rodando com os dados de demonstração.

    python scripts/demo_data.py /tmp/autowork-demo
    AUTOWORK_HOME=/tmp/autowork-demo autowork painel --no-abrir &
    python scripts/screenshots.py docs/images
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("AUTOWORK_URL", "http://127.0.0.1:8765")
SHOTS = [
    ("painel", "/", None),
    ("vagas", "/vagas", None),
    ("vaga-detalhe", "/vagas", "drawer"),
    ("perfil", "/perfil", None),
    ("fontes", "/fontes", None),
    ("candidaturas", "/candidaturas", "expand"),
    ("configuracoes", "/configuracoes", None),
    ("respostas", "/respostas", None),
]


def main(out: Path, scale: float = 2) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("AUTOWORK_CHROMIUM_PATH") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=scale, locale="pt-BR")
        for name, path, action in SHOTS:
            page.goto(BASE + path, wait_until="networkidle")
            page.wait_for_timeout(700)
            if action == "drawer":
                page.locator("tbody tr").first.click()
                page.wait_for_timeout(900)
            elif action == "expand":
                page.locator("ul li button").first.click()
                page.wait_for_timeout(700)
            page.screenshot(path=str(out / f"{name}.png"))
            print(f"✓ {name}.png")
        browser.close()


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "docs/images"), float(sys.argv[2]) if len(sys.argv) > 2 else 2)
