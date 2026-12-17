"""Dicas por site: arquivos Markdown que explicam à IA como o formulário de cada sistema de
recrutamento funciona. Você pode criar os seus em <pasta de trabalho>/hints/<nome>.md: um arquivo com
o mesmo nome de um embutido o substitui.

Formato:
    ---
    hosts: [gupy.io]
    ---
    Texto em linguagem simples para a IA.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

import yaml


@dataclass(frozen=True)
class Hint:
    name: str
    hosts: tuple[str, ...]
    text: str
    always: bool = False

    def matches(self, url: str) -> bool:
        host = (urlsplit(url).hostname or "").lower()
        return any(host == known or host.endswith("." + known) for known in self.hosts)


def parse_hint(name: str, content: str) -> Hint:
    content = content.lstrip("\ufeff")
    if not content.startswith("---"):
        raise ValueError(f"dica {name}: falta o cabeçalho entre ---")
    _, header, body = content.split("---", 2)
    meta = yaml.safe_load(header) or {}
    always = meta.get("when") == "always"
    hosts = tuple(str(host).lower() for host in meta.get("hosts") or [])
    if not hosts and not always:
        raise ValueError(f"dica {name}: informe hosts ou when: always")
    return Hint(name=meta.get("name") or name, hosts=hosts, text=body.strip(), always=always)


def load_hints(workspace: Path | None = None) -> list[Hint]:
    found: dict[str, str] = {}
    bundled = files("autowork.apply") / "hints"
    for entry in bundled.iterdir():
        if entry.name.endswith(".md"):
            found[entry.name[:-3]] = entry.read_text(encoding="utf-8")
    if workspace and (workspace / "hints").is_dir():
        for path in (workspace / "hints").glob("*.md"):
            found[path.stem] = path.read_text(encoding="utf-8")
    return [parse_hint(name, text) for name, text in sorted(found.items())]


def guidance_for(url: str, hints: list[Hint]) -> str:
    own = [hint.text for hint in hints if not hint.always and hint.matches(url)]
    general = [hint.text for hint in hints if hint.always]
    parts = [*own]
    if general:
        parts.append("Em qualquer site:\n" + "\n\n".join(general))
    return "\n\n".join(parts)
