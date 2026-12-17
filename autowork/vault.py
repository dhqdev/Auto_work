"""Segredos guardados no seu computador: a senha que o robô usa para criar contas em sites de vagas.

Fica cifrada no banco (Fernet), com a chave em data/secret.key. Nunca é enviada à IA: o robô preenche
o campo de senha direto, sem mostrar o valor ao modelo.
"""

from __future__ import annotations

import secrets
import string
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from autowork.db import Tracker

ACCOUNT_PASSWORD = "account_password"
SYMBOLS = "!@#$%&*-_=+?"


def _key(path: Path) -> bytes:
    if path.is_file():
        return path.read_bytes().strip()
    key = Fernet.generate_key()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(key)
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return key


class Vault:
    def __init__(self, tracker: Tracker, key_file: Path) -> None:
        self.tracker = tracker
        self.fernet = Fernet(_key(key_file))

    def get(self, name: str) -> str:
        sealed = self.tracker.get_value(f"secret:{name}")
        if not sealed:
            return ""
        try:
            return self.fernet.decrypt(sealed.encode()).decode()
        except InvalidToken:
            return ""

    def set(self, name: str, value: str) -> None:
        self.tracker.set_value(f"secret:{name}", self.fernet.encrypt(value.encode()).decode())

    def account_password(self) -> str:
        """A senha das contas em sites de vagas, criada na primeira vez: forte e aceita pelos sites."""
        current = self.get(ACCOUNT_PASSWORD)
        if current:
            return current
        groups = (string.ascii_uppercase, string.ascii_lowercase, string.digits, SYMBOLS)
        chars = [secrets.choice(group) for group in groups]
        chars += [secrets.choice("".join(groups)) for _ in range(16 - len(chars))]
        secrets.SystemRandom().shuffle(chars)
        password = "".join(chars)
        self.set(ACCOUNT_PASSWORD, password)
        return password
