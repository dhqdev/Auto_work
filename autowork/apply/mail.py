"""Leitura (só leitura!) do seu e-mail por IMAP, para pegar códigos e links de verificação que sites
de vagas mandam no meio da candidatura. Nada é apagado, movido ou respondido."""

from __future__ import annotations

import email
import imaplib
import re
import time
from datetime import UTC, datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

from autowork.config import EmailSettings
from autowork.sources.base import html_to_text

CODE_NEAR_WORD = re.compile(
    r"(?:c[óo]digo|code|token|verifica[çc][ãa]o|verification|confirma[çc][ãa]o|pin)[^\n]{0,60}?\b([0-9]{4,8}|[A-Z0-9]{6,8})\b", re.IGNORECASE
)
LONE_CODE = re.compile(r"(?<![\d/.-])\b(\d{6})\b(?![\d/.-])")
LINK = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
VERIFY_LINK = re.compile(r"verif|confirm|activ|ativ|valid|token", re.IGNORECASE)


def _decoded(value: str | None) -> str:
    return str(make_header(decode_header(value))) if value else ""


def _body(message: email.message.Message) -> str:
    parts = []
    for part in message.walk() if message.is_multipart() else [message]:
        kind = part.get_content_type()
        if kind not in ("text/plain", "text/html"):
            continue
        payload = part.get_payload(decode=True) or b""
        text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        parts.append(html_to_text(text) if kind == "text/html" else text)
    return "\n".join(parts)


def find_code(text: str) -> str:
    near = CODE_NEAR_WORD.search(text)
    if near:
        return near.group(1)
    lone = LONE_CODE.search(text)
    return lone.group(1) if lone else ""


def find_link(text: str) -> str:
    for link in LINK.findall(text):
        if VERIFY_LINK.search(link):
            return link.rstrip(").,;")
    return ""


class MailReader:
    def __init__(self, settings: EmailSettings, password: str, since: datetime | None = None) -> None:
        self.settings = settings
        self.password = password
        self.since = since or datetime.now(UTC)

    def configured(self) -> bool:
        return bool(self.settings.imap_host and self.settings.address and self.password)

    def wait_for_code(self, sender_hint: str, timeout_s: float = 150.0, poll_s: float = 15.0) -> str:
        """Espera um e-mail novo que combine com a dica e devolve o código e/ou link, em palavras para a IA."""
        deadline = time.monotonic() + timeout_s
        while True:
            found = self._look(sender_hint)
            if found:
                return found
            if time.monotonic() > deadline:
                return "Nenhum e-mail com código chegou. Use ask_human ou finish blocked (login)."
            time.sleep(poll_s)

    def _look(self, sender_hint: str) -> str:
        with imaplib.IMAP4_SSL(self.settings.imap_host, self.settings.imap_port) as box:
            box.login(self.settings.address, self.password)
            box.select(self.settings.folder, readonly=True)
            since = (self.since - timedelta(days=1)).strftime("%d-%b-%Y")
            _, data = box.search(None, "SINCE", since)
            ids = (data[0] or b"").split()[-25:]
            for message_id in reversed(ids):
                _, fetched = box.fetch(message_id, "(BODY.PEEK[])")
                raw = next((part[1] for part in fetched if isinstance(part, tuple)), b"")
                message = email.message_from_bytes(raw)
                try:
                    sent = parsedate_to_datetime(message.get("Date"))
                    if sent.tzinfo is None:
                        sent = sent.replace(tzinfo=UTC)
                    if sent < self.since - timedelta(minutes=2):
                        continue
                except (TypeError, ValueError):
                    continue
                sender = _decoded(message.get("From"))
                subject = _decoded(message.get("Subject"))
                hint = sender_hint.lower().strip()
                if hint and hint not in sender.lower() and hint not in subject.lower():
                    continue
                body = _body(message)
                code, link = find_code(f"{subject}\n{body}"), find_link(body)
                if code or link:
                    parts = [f"E-mail de {sender} — \"{subject}\"."]
                    if code:
                        parts.append(f"Código: {code}.")
                    if link:
                        parts.append(f"Link de verificação: {link}")
                    return " ".join(parts)
        return ""
