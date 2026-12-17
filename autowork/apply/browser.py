"""O navegador: um Chromium de verdade, com perfil próprio salvo em disco (os logins que você fizer
nele ficam guardados para as próximas candidaturas). Ele abre visível por padrão: o que é feito em
seu nome acontece na sua frente."""

from __future__ import annotations

from pathlib import Path
from typing import Any


class BrowserSession:
    def __init__(self, profile_dir: Path, headless: bool = False, executable_path: str = "", slow_mo_ms: int = 0) -> None:
        self.profile_dir = profile_dir
        self.headless = headless
        self.executable_path = executable_path
        self.slow_mo_ms = slow_mo_ms
        self._playwright: Any = None
        self.context: Any = None

    def __enter__(self) -> "BrowserSession":
        from playwright.sync_api import sync_playwright

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = sync_playwright().start()
        try:
            self.context = self._playwright.chromium.launch_persistent_context(
                str(self.profile_dir),
                headless=self.headless,
                executable_path=self.executable_path or None,
                viewport={"width": 1280, "height": 900},
                locale="pt-BR",
                slow_mo=self.slow_mo_ms,
                accept_downloads=False,
            )
        except Exception as error:
            self._playwright.stop()
            message = str(error)
            if "Executable doesn't exist" in message:
                raise RuntimeError(
                    "O navegador do Playwright não está instalado. Rode: playwright install chromium "
                    "(ou aponte AUTOWORK_CHROMIUM_PATH para um Chromium/Chrome já instalado)."
                ) from error
            if "ProcessSingleton" in message or "SingletonLock" in message:
                raise RuntimeError("O perfil do navegador já está aberto em outra janela. Feche-a e tente de novo.") from error
            raise
        return self

    def new_page(self) -> Any:
        page = self.context.new_page()
        page.set_default_timeout(15000)
        return page

    def __exit__(self, *exc: object) -> None:
        try:
            if self.context is not None:
                self.context.close()
        finally:
            if self._playwright is not None:
                self._playwright.stop()
