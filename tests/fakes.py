"""Dublês para os testes: um "modelo" que segue regras simples e um transporte HTTP falso."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

import httpx

from autowork.llm import LLMError, Usage

FIELD = re.compile(r'^- (?P<ref>(?:f\d+)?e\d+) \[(?P<kind>[\w-]+)\*?\] "(?P<label>[^"]*)"(?: = (?P<value>.*))?$')
GROUP = re.compile(r'^- \[radio-group\*?\] "(?P<label>[^"]*)" opções: (?P<choices>.*)$')
BUTTON = re.compile(r'^- (?P<ref>(?:f\d+)?e\d+) "(?P<label>[^"]*)"')


def parse_reading(text: str) -> dict[str, Any]:
    fields, groups, buttons = [], [], []
    section = ""
    for line in text.splitlines():
        if line.startswith("CAMPOS"):
            section = "fields"
            continue
        if line.startswith("BOTÕES"):
            section = "buttons"
            continue
        if line.startswith("OPÇÕES ABERTAS") or line.startswith("TEXTO DA PÁGINA"):
            section = ""
            continue
        if section == "fields":
            if match := GROUP.match(line):
                choices = re.findall(r'((?:f\d+)?e\d+) "([^"]*)"', match["choices"])
                groups.append({"label": match["label"], "choices": choices})
            elif match := FIELD.match(line):
                fields.append(match.groupdict())
        elif section == "buttons" and (match := BUTTON.match(line)):
            buttons.append(match.groupdict())
    return {"fields": fields, "groups": groups, "buttons": buttons}


def tool_call(name: str, arguments: dict[str, Any], index: int) -> dict[str, Any]:
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": f"call_{index}", "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}
    ]}


class RuleAgentLLM:
    """Faz o papel do modelo no agente: lê a última leitura da página e preenche por regras de rótulo.

    rules: lista de (regex do rótulo, ferramenta, valor). Ex.: (r"first name", "fill", "Maria").
    """

    def __init__(self, rules: list[tuple[str, str, Any]], submit: str, next_button: str = r"^$", outcome: str | None = None) -> None:
        self.rules = [(re.compile(pattern, re.I), tool, value) for pattern, tool, value in rules]
        self.submit = re.compile(submit, re.I)
        self.next_button = re.compile(next_button, re.I)
        self.done: set[str] = set()
        self.calls = 0
        self.usage = Usage()
        self.budget = None
        self.outcome = outcome
        self.json_calls: list[str] = []

    def _latest_reading(self, messages: list[dict[str, Any]]) -> str:
        for message in reversed(messages):
            content = message.get("content") or ""
            if isinstance(content, str) and "CAMPOS:" in content:
                return content
        return ""

    def chat(self, model: str, messages: list[dict[str, Any]], tools: Any = None, **_: Any) -> dict[str, Any]:
        self.calls += 1
        self.usage.add(model, {"prompt_tokens": 100, "completion_tokens": 10, "cost": 0.001})
        reading = parse_reading(self._latest_reading(messages))
        for field in reading["fields"]:
            for pattern, tool, value in self.rules:
                key = f"{field['label']}|{tool}"
                if key in self.done or not pattern.search(field["label"]):
                    continue
                self.done.add(key)
                arguments: dict[str, Any] = {"ref": field["ref"]}
                if tool == "fill":
                    arguments["text"] = value
                elif tool == "select_option":
                    arguments["option"] = value
                elif tool == "upload":
                    arguments["document"] = value
                elif tool == "set_checked":
                    arguments["checked"] = value
                elif tool == "fill_secret":
                    arguments["secret"] = value
                return tool_call(tool, arguments, self.calls)
        for group in reading["groups"]:
            for pattern, tool, value in self.rules:
                key = f"{group['label']}|{tool}"
                if key in self.done or not pattern.search(group["label"]):
                    continue
                self.done.add(key)
                ref = next((ref for ref, label in group["choices"] if label.lower() == str(value).lower()), group["choices"][0][0])
                return tool_call("set_checked", {"ref": ref, "checked": True}, self.calls)
        for button in reading["buttons"]:
            if self.next_button.search(button["label"]) and f"next|{button['ref']}" not in self.done:
                self.done.add(f"next|{button['ref']}")
                return tool_call("click", {"ref": button["ref"]}, self.calls)
        for button in reading["buttons"]:
            if self.submit.search(button["label"]):
                return tool_call("finish", {"status": "ready", "submit_ref": button["ref"], "summary": "Tudo preenchido.", "blocked_reason": "none", "missing_field": ""}, self.calls)
        return tool_call("finish", {"status": "blocked", "submit_ref": "", "summary": "Não achei o botão.", "blocked_reason": "other", "missing_field": ""}, self.calls)

    def json(self, model: str, system: str, user: str, schema: Any, name: str = "") -> Any:
        self.json_calls.append(name)
        if name == "resultado" and self.outcome:
            return schema(outcome=self.outcome, evidence="fake")
        raise LLMError("sem resposta estruturada no dublê")


def json_transport(routes: dict[str, Any | Callable[[httpx.Request], httpx.Response]]) -> httpx.MockTransport:
    """Responde JSON pelo começo do endereço (host + caminho)."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = f"{request.url.host}{request.url.path}"
        for prefix, value in routes.items():
            if url.startswith(prefix):
                return value(request) if callable(value) else httpx.Response(200, json=value)
        return httpx.Response(404, json={"error": "not found"})

    return httpx.MockTransport(handler)
