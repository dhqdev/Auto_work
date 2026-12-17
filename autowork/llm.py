"""Cliente da OpenRouter (API compatível com a da OpenAI), feito direto com httpx.

- Repetição automática quando o serviço está ocupado (429), fora do ar (5xx) ou sem conexão.
- Respostas em JSON validadas por um esquema (structured outputs), com plano B para modelos que não
  suportam `json_schema`.
- Soma o custo de cada chamada, que a OpenRouter devolve em `usage.cost`.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from autowork.config import KEY_ENV, LLMSettings, api_key

T = TypeVar("T", bound=BaseModel)

RETRY_WAITS = (2.0, 5.0, 10.0, 20.0, 40.0)
MAX_WAIT = 90.0
KEY_SHAPE = re.compile(r"sk-[A-Za-z0-9_\-]{6,}")


class LLMError(Exception):
    """Falha ao falar com a OpenRouter, com uma explicação para pessoas."""


class LLMAuthError(LLMError):
    """A chave foi recusada (401)."""


class LLMCreditError(LLMError):
    """Sem crédito na conta (402)."""


class BudgetExceeded(LLMError):
    """O teto de gasto definido no config.yaml foi atingido."""


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost: float = 0.0
    by_model: dict[str, float] = field(default_factory=dict)

    def add(self, model: str, usage: dict[str, Any] | None) -> None:
        self.calls += 1
        if not usage:
            return
        self.prompt_tokens += int(usage.get("prompt_tokens") or 0)
        self.completion_tokens += int(usage.get("completion_tokens") or 0)
        cost = float(usage.get("cost") or 0.0)
        self.cost += cost
        self.by_model[model] = self.by_model.get(model, 0.0) + cost


def _clean(text: str) -> str:
    return KEY_SHAPE.sub("sk-…", text)[:400]


def extract_json(text: str) -> Any:
    """O JSON de uma resposta, mesmo quando o modelo o embrulha em ```json ... ``` ou em texto."""
    text = (text or "").strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except ValueError:
                continue
    raise LLMError("O modelo não respondeu em JSON.")


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """O esquema do Pydantic no formato que o modo `strict` exige: todo objeto fecha suas
    propriedades e lista todas como obrigatórias; referências resolvidas."""
    definitions = schema.get("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(definitions[node["$ref"].split("/")[-1]])
            node = {key: resolve(value) for key, value in node.items() if key not in ("$defs", "title", "default")}
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"].keys())
            return node
        if isinstance(node, list):
            return [resolve(item) for item in node]
        return node

    return resolve(schema)


class LLM:
    def __init__(
        self,
        settings: LLMSettings,
        key: str | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self.key = key if key is not None else api_key()
        if not self.key:
            raise LLMAuthError(
                f"Falta a chave da OpenRouter. Crie uma em https://openrouter.ai/keys e coloque no arquivo .env: {KEY_ENV}=sk-or-..."
            )
        self.usage = Usage()
        self.budget: float | None = None
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=settings.base_url.rstrip("/") + "/",
            timeout=settings.timeout_s,
            transport=transport,
            headers={
                "Authorization": f"Bearer {self.key}",
                "X-Title": settings.app_title,
                "Content-Type": "application/json",
            },
        )

    def close(self) -> None:
        self._http.close()

    # ------------------------------------------------------------------ chamadas brutas

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt, wait in enumerate((*RETRY_WAITS, None)):
            try:
                response = self._http.post("chat/completions", json=body)
            except (httpx.TransportError,) as error:
                last_error = error
                if wait is None:
                    break
                self._sleep(wait)
                continue
            if response.status_code == 200:
                data = response.json()
                if isinstance(data, dict) and data.get("error"):
                    # A OpenRouter às vezes devolve o erro do provedor com status 200.
                    message = str((data["error"] or {}).get("message", data["error"]))
                    last_error = LLMError(f"O provedor do modelo falhou: {_clean(message)}")
                    if wait is None:
                        break
                    self._sleep(wait)
                    continue
                return data
            if response.status_code == 401:
                raise LLMAuthError("A OpenRouter recusou a chave (401). Confira OPENROUTER_API_KEY no .env.")
            if response.status_code == 402:
                raise LLMCreditError("Sua conta da OpenRouter está sem crédito (402). Adicione crédito em https://openrouter.ai/settings/credits.")
            if response.status_code in (408, 429) or response.status_code >= 500:
                last_error = LLMError(f"A OpenRouter respondeu {response.status_code}: {_clean(response.text)}")
                if wait is None:
                    break
                self._sleep(_retry_after(response) or wait)
                continue
            raise LLMError(f"A OpenRouter recusou o pedido ({response.status_code}): {_clean(response.text)}")
        raise LLMError(f"A OpenRouter não respondeu depois de várias tentativas: {last_error}")

    def chat(
        self,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Uma resposta do modelo: a `message` do primeiro `choice`."""
        if self.budget is not None and self.usage.cost >= self.budget:
            raise BudgetExceeded(f"O teto de gasto de US$ {self.budget:.2f} foi atingido.")
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": self.settings.temperature if temperature is None else temperature,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        if response_format:
            body["response_format"] = response_format
        if max_tokens:
            body["max_tokens"] = max_tokens
        data = self._post(body)
        self.usage.add(model, data.get("usage"))
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("A OpenRouter respondeu sem nenhuma escolha (choices vazio).")
        return choices[0].get("message") or {}

    # ------------------------------------------------------------------ JSON estruturado

    def json(self, model: str, system: str, user: str, schema: type[T], name: str = "resposta") -> T:
        """Uma resposta que segue o esquema Pydantic `schema`. Tenta `json_schema` estrito, depois
        `json_object` e por fim texto livre, sempre validando o resultado."""
        json_schema = strict_schema(schema.model_json_schema())
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        formats: list[dict[str, Any] | None] = [
            {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": json_schema}},
            {"type": "json_object"},
            None,
        ]
        hint = (
            "\n\nResponda SOMENTE com um JSON válido que siga este esquema, sem texto antes ou depois:\n"
            + json.dumps(json_schema, ensure_ascii=False)
        )
        last: Exception | None = None
        for response_format in formats:
            asked = messages if response_format and response_format["type"] == "json_schema" else [
                messages[0], {"role": "user", "content": user + hint}
            ]
            try:
                message = self.chat(model, asked, response_format=response_format)
            except (LLMAuthError, LLMCreditError, BudgetExceeded):
                raise
            except LLMError as error:
                # Modelo/provedor que não aceita esse formato: tenta o próximo.
                last = error
                continue
            try:
                return schema.model_validate(extract_json(message.get("content") or ""))
            except (LLMError, ValidationError) as error:
                last = error
                continue
        raise LLMError(f"O modelo {model} não devolveu um JSON válido: {last}")


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    try:
        return min(float(value), MAX_WAIT) if value else None
    except ValueError:
        return None
