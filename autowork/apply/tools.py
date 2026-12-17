"""As ferramentas que a IA usa no navegador, e quem as executa (o PageDriver).

Cada ferramenta age por referência (e1, e2, f1e3) da última leitura da página, e devolve em
palavras o que aconteceu, para a IA decidir o próximo passo.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from autowork.apply.snapshot import REF_ATTR, SNAPSHOT_JS, PageSnapshot, merge_snapshots, parse_snapshot
from autowork.models import normalize

CAPTCHA_FRAME = re.compile(r"recaptcha|hcaptcha|challenges\.cloudflare|turnstile|arkoselabs|funcaptcha|geetest", re.I)
REF_SHAPE = re.compile(r"^(f\d+)?e\d+$")
ALLOWED_KEYS = {"Enter", "Tab", "Escape", "ArrowDown", "ArrowUp", "ArrowLeft", "ArrowRight", "Space", "Backspace", "PageDown", "PageUp", "Home", "End"}


def _tool(name: str, description: str, properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties or {}, "required": required or [], "additionalProperties": False},
        },
    }


REF = {"type": "string", "description": "Referência do elemento na última leitura, ex.: e12 ou f1e3"}

TOOLS: list[dict[str, Any]] = [
    _tool("read_page", "Lê a página atual de novo: campos, opções, botões, erros e o começo do texto."),
    _tool("fill", "Escreve um texto num campo (texto, e-mail, telefone, número, data AAAA-MM-DD, área de texto). Substitui o que havia.",
          {"ref": REF, "text": {"type": "string"}}, ["ref", "text"]),
    _tool("select_option", "Escolhe uma opção numa lista (select nativo, combobox/lista customizada ou grupo de rádio), pelo texto da opção.",
          {"ref": REF, "option": {"type": "string", "description": "O texto da opção desejada"}}, ["ref", "option"]),
    _tool("set_checked", "Marca ou desmarca uma caixa de seleção, ou marca um botão de rádio.",
          {"ref": REF, "checked": {"type": "boolean"}}, ["ref", "checked"]),
    _tool("click", "Clica num botão, link, opção de lista ou elemento. Use para 'Candidatar-se', 'Próximo', 'Adicionar' etc. NÃO use no botão final de envio: para ele, chame finish.",
          {"ref": REF}, ["ref"]),
    _tool("type_text", "Digita aos poucos num campo de busca/autocompletar (cidade, faculdade, cargo) e devolve as sugestões que aparecerem, para você clicar na certa.",
          {"ref": REF, "text": {"type": "string"}}, ["ref", "text"]),
    _tool("upload", "Envia um arquivo num campo de upload (ou no botão que abre o seletor de arquivo).",
          {"ref": REF, "document": {"type": "string", "enum": ["resume", "cover_letter"]}}, ["ref", "document"]),
    _tool("fill_secret", "Preenche um campo com um dado sigiloso do candidato que você não vê: a senha das contas em sites de vaga, o CPF ou o RG.",
          {"ref": REF, "secret": {"type": "string", "enum": ["account_password", "cpf", "rg"]}}, ["ref", "secret"]),
    _tool("press_key", "Aperta uma tecla (Enter, Tab, Escape, ArrowDown, ArrowUp, Space, Backspace, PageDown...), opcionalmente com foco num elemento.",
          {"key": {"type": "string"}, "ref": {"type": "string", "description": "Opcional: elemento que recebe a tecla"}}, ["key"]),
    _tool("scroll", "Rola a página (para baixo/cima) ou até um elemento.",
          {"direction": {"type": "string", "enum": ["down", "up"]}, "ref": {"type": "string", "description": "Opcional"}}, ["direction"]),
    _tool("wait", "Espera alguns segundos (no máximo 15) para a página carregar ou um e-mail chegar.",
          {"seconds": {"type": "number"}}, ["seconds"]),
    _tool("open_url", "Abre um endereço do próprio site da vaga (ex.: o link de 'Candidatar-se' ou de confirmação de e-mail).",
          {"url": {"type": "string"}}, ["url"]),
    _tool("account_info", "Diz se já existe conta do candidato neste site e qual e-mail usar para entrar ou se cadastrar."),
    _tool("account_created", "Avise depois de criar uma conta do candidato neste site, para as próximas vagas aqui fazerem login."),
    _tool("get_email_code", "Procura no e-mail do candidato (somente leitura) um código ou link de verificação que o site acabou de enviar.",
          {"sender_hint": {"type": "string", "description": "Parte do remetente ou assunto esperado, ex.: gupy, workday, verificação"}}, ["sender_hint"]),
    _tool("ask_human", "Pede ao candidato, que está olhando a janela do navegador, para fazer algo que você não deve ou não consegue: resolver um CAPTCHA, fazer login com 2 fatores, fazer um teste/vídeo, ou informar um dado que falta. Devolve se ele fez.",
          {"reason": {"type": "string", "description": "O que exatamente a pessoa precisa fazer, em português, curto"}}, ["reason"]),
    _tool(
        "finish",
        "Termina seu trabalho nesta etapa. Chame uma vez, quando: (a) tudo está preenchido e só falta o botão FINAL de envio (status ready + submit_ref); "
        "ou (b) não dá para continuar (status blocked + motivo); ou (c) a página diz que o candidato já se candidatou (already_applied).",
        {
            "status": {"type": "string", "enum": ["ready", "blocked", "already_applied"]},
            "submit_ref": {"type": "string", "description": "Referência do botão final de envio. Vazio se não for ready."},
            "summary": {"type": "string", "description": "O que você preencheu, ou por que está bloqueado, em português."},
            "blocked_reason": {
                "type": "string",
                "enum": ["none", "captcha", "login", "closed", "missing_info", "assessment", "broken_page", "email_only", "other"],
                "description": "none se ready. missing_info: falta um dado que não pode ser inventado (documento, endereço, referência, qualificação). assessment: teste/vídeo que só o candidato pode fazer. email_only: a vaga não tem formulário e pede o currículo por e-mail.",
            },
            "missing_field": {"type": "string", "description": "Qual campo/dado faltou, quando missing_info. Quando email_only: o e-mail para onde mandar o currículo (e, depois de ' | ', o assunto pedido, se houver)."},
        },
        ["status", "submit_ref", "summary", "blocked_reason", "missing_field"],
    ),
]


@dataclass
class ApplyContext:
    """Tudo o que as ferramentas precisam saber sobre esta candidatura."""

    job_url: str
    resume_path: Path | None
    cover_letter_path: Path | None
    email: str
    secrets: dict[str, str] = field(default_factory=dict)
    account_exists: bool = False
    allow_account_creation: bool = True
    allowed_domains: set[str] = field(default_factory=set)
    ask_human: Callable[[str], bool] = lambda reason: False
    get_email_code: Callable[[str], str] | None = None
    on_answer: Callable[[str, str, str], None] = lambda question, answer, kind: None
    on_account_created: Callable[[], None] = lambda: None


def base_domain(url_or_host: str) -> str:
    host = (urlsplit(url_or_host).hostname if "://" in url_or_host else url_or_host) or ""
    parts = host.lower().split(".")
    if len(parts) >= 3 and parts[-2] in ("com", "net", "org", "gov", "edu", "co") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


class ToolError(Exception):
    pass


class PageDriver:
    """Executa as ferramentas numa página do Playwright."""

    def __init__(self, page: Any, context: ApplyContext, sleep: Callable[[float], None] = time.sleep) -> None:
        self.page = page
        self.context = context
        self.snapshot: PageSnapshot | None = None
        self._frame_prefix: dict[Any, str] = {}
        self._prefix_frame: dict[str, Any] = {}
        self._sleep = sleep

    # ------------------------------------------------------------------ leitura

    def read(self) -> PageSnapshot:
        self._switch_to_newest_page()
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=10000)
        except Exception:  # noqa: BLE001 - página lenta: lê o que houver
            pass
        main = parse_snapshot(self._evaluate(self.page.main_frame, ""))
        others = []
        for frame in self.page.frames[1:]:
            try:
                if frame.is_detached() or CAPTCHA_FRAME.search(frame.url or ""):
                    continue
                prefix = self._frame_prefix.get(frame)
                if prefix is None:
                    prefix = f"f{len(self._frame_prefix) + 1}"
                    self._frame_prefix[frame] = prefix
                    self._prefix_frame[prefix] = frame
                raw = self._evaluate(frame, prefix)
            except Exception:  # noqa: BLE001 - um iframe que não responde não impede a leitura
                continue
            if raw.get("fields") or raw.get("buttons"):
                others.append(parse_snapshot(raw))
        self.snapshot = merge_snapshots(main, others)
        return self.snapshot

    def _evaluate(self, frame: Any, prefix: str) -> dict[str, Any]:
        return frame.evaluate(SNAPSHOT_JS, {"prefix": prefix, "maxText": 4000}) or {}

    def _switch_to_newest_page(self) -> None:
        """Botões 'Candidatar-se' às vezes abrem uma aba nova: o trabalho segue nela."""
        pages = [page for page in self.page.context.pages if not page.is_closed()]
        if pages and pages[-1] is not self.page:
            self.page = pages[-1]
            try:
                self.page.bring_to_front()
            except Exception:  # noqa: BLE001
                pass

    def locate(self, ref: str) -> Any:
        if not REF_SHAPE.match(ref or ""):
            raise ToolError(f"'{ref}' não é uma referência válida: use as da leitura da página (ex.: e12).")
        prefix = re.match(r"^(f\d+)?", ref).group(0)
        frame = self._prefix_frame.get(prefix) if prefix else self.page.main_frame
        if frame is None:
            raise ToolError(f"O quadro de {ref} não existe mais: chame read_page.")
        locator = frame.locator(f'[{REF_ATTR}="{ref}"]').first
        if locator.count() == 0:
            raise ToolError(f"{ref} não está mais na página (ela mudou): chame read_page e use as novas referências.")
        return locator

    def label(self, ref: str) -> str:
        return (self.snapshot.labels().get(ref, ref) if self.snapshot else ref) or ref

    # ------------------------------------------------------------------ execução

    def run(self, name: str, arguments: dict[str, Any]) -> str:
        handler = getattr(self, f"tool_{name}", None)
        if handler is None:
            return f"Ferramenta desconhecida: {name}."
        try:
            return handler(**arguments)
        except ToolError as error:
            return f"ERRO: {error}"
        except TypeError as error:
            return f"ERRO: argumentos inválidos para {name}: {error}"
        except Exception as error:  # noqa: BLE001 - o erro do navegador vira informação para a IA
            message = str(error).split("\n")[0][:300]
            return f"ERRO do navegador em {name}: {message}"

    def tool_read_page(self) -> str:
        return self.read().render()

    def _compact_after_action(self) -> str:
        snapshot = self.read()
        return snapshot.render(text_chars=700)

    def tool_fill(self, ref: str, text: str) -> str:
        locator = self.locate(ref)
        kind = self.snapshot.kind_of(ref) if self.snapshot else ""
        if kind in ("select", "radio-group", "radio", "checkbox", "file"):
            raise ToolError(f"{ref} é do tipo {kind}: use {'select_option' if kind in ('select', 'radio-group') else 'set_checked' if kind != 'file' else 'upload'}.")
        if kind == "richtext":
            locator.click()
            self.page.keyboard.press("ControlOrMeta+A")
            self.page.keyboard.insert_text(text)
        else:
            locator.fill(text, timeout=8000)
            if kind != "combobox":
                locator.evaluate("el => el.blur && el.blur()")
        value = self._value(locator)
        self.context.on_answer(self.label(ref), text, kind or "text")
        if kind == "combobox":
            return f"Escrito em {ref}. É um campo com sugestões: leia a página e clique na sugestão certa (ou use type_text)."
        if value is not None and normalize(value) != normalize(text) and text and not value:
            return f"Escrito, mas o campo {ref} ficou vazio: ele pode exigir escolher uma sugestão (type_text) ou ter formato próprio."
        return f"OK: \"{self.label(ref)}\" = \"{(value if value is not None else text)[:150]}\""

    def _value(self, locator: Any) -> str | None:
        try:
            return locator.evaluate("el => ('value' in el) ? String(el.value) : (el.innerText || '')")
        except Exception:  # noqa: BLE001
            return None

    def tool_select_option(self, ref: str, option: str) -> str:
        locator = self.locate(ref)
        field_info = self.snapshot.field(ref) if self.snapshot else None
        kind = field_info.kind if field_info else locator.evaluate("el => el.tagName.toLowerCase()")
        if kind == "select":
            options = locator.evaluate("el => Array.from(el.options).map(o => [o.value, o.text.trim()])")
            match = best_match(option, [text for _, text in options]) or best_match(option, [value for value, _ in options])
            if match is None:
                return f"Não achei \"{option}\" em {ref}. Opções: " + " | ".join(text for _, text in options[:60])
            value = next(value for value, text in options if text == match or value == match)
            locator.select_option(value=value)
            chosen = locator.evaluate("el => el.selectedIndex >= 0 ? el.options[el.selectedIndex].text.trim() : ''")
            self.context.on_answer(self.label(ref), chosen, "select")
            return f"OK: \"{self.label(ref)}\" = \"{chosen}\""
        if kind == "radio-group" and field_info:
            labels = [choice["label"] for choice in field_info.choices]
            match = best_match(option, labels)
            if match is None:
                return f"Não achei \"{option}\". Opções: " + " | ".join(labels)
            choice = next(choice for choice in field_info.choices if choice["label"] == match)
            result = self._set_checked(self.locate(choice["ref"]), True)
            self.context.on_answer(field_info.label, match, "radio")
            return f"OK: \"{field_info.label}\" = \"{match}\" ({result})"
        return self._choose_in_custom_list(ref, locator, option)

    def _choose_in_custom_list(self, ref: str, locator: Any, option: str) -> str:
        """Listas feitas com div (React Select, MUI, listbox): abre, filtra se der e clica na opção."""
        locator.click(timeout=8000)
        self._sleep(0.4)
        editable = locator.evaluate("el => el.tagName === 'INPUT' || el.isContentEditable || !!el.querySelector('input')")
        if editable:
            try:
                target = locator if locator.evaluate("el => el.tagName === 'INPUT'") else locator.locator("input").first
                target.fill("")
                target.press_sequentially(option[:40], delay=35)
                self._sleep(0.9)
            except Exception:  # noqa: BLE001 - nem toda lista aceita digitação
                pass
        snapshot = self.read()
        labels = [item["label"] for item in snapshot.options]
        match = best_match(option, labels)
        if match is None:
            listed = " | ".join(f"{item['ref']} \"{item['label']}\"" for item in snapshot.options[:40])
            return (
                f"Abri a lista de {ref}, mas nenhuma opção bate com \"{option}\". "
                + (f"Opções visíveis: {listed}. Clique na certa com click." if listed else "Nenhuma opção visível: tente type_text com outra palavra, ou press_key ArrowDown + Enter.")
            )
        chosen = next(item for item in snapshot.options if item["label"] == match)
        self.locate(chosen["ref"]).click(timeout=8000)
        self._sleep(0.4)
        self.context.on_answer(self.label(ref), match, "combobox")
        after = self.read().field(ref)
        shown = f" O campo mostra agora: \"{after.value}\"." if after else ""
        return f"OK: escolhi \"{match}\" em {ref}.{shown}"

    def tool_set_checked(self, ref: str, checked: bool = True) -> str:
        locator = self.locate(ref)
        result = self._set_checked(locator, checked)
        self.context.on_answer(self.label(ref), "sim" if checked else "não", "checkbox")
        return f"OK: \"{self.label(ref)}\" {result}"

    def _set_checked(self, locator: Any, checked: bool) -> str:
        info = locator.evaluate(
            "el => ({tag: el.tagName.toLowerCase(), type: (el.type || '').toLowerCase(), checked: el.checked, aria: el.getAttribute('aria-checked')})"
        )
        if info["tag"] == "input" and info["type"] in ("checkbox", "radio"):
            try:
                locator.set_checked(checked, timeout=4000)
            except Exception:  # noqa: BLE001 - input escondido atrás de um desenho: clica no rótulo
                locator.evaluate(
                    "(el, want) => { if (el.checked !== want) { const l = (el.labels && el.labels[0]) || el.closest('label'); (l || el).click(); } }",
                    checked,
                )
            now = locator.evaluate("el => el.checked")
            return "marcado" if now else "desmarcado"
        if (info["aria"] == "true") != checked:
            locator.click(timeout=6000)
        now = locator.evaluate("el => el.getAttribute('aria-checked')")
        return "marcado" if now == "true" else "desmarcado"

    def tool_click(self, ref: str) -> str:
        locator = self.locate(ref)
        before_url = self.page.url
        pages_before = len(self.page.context.pages)
        label = self.label(ref)
        try:
            locator.click(timeout=6000)
        except Exception:  # noqa: BLE001
            try:
                locator.click(timeout=3000, force=True)
            except Exception:  # noqa: BLE001
                locator.evaluate("el => el.click()")
        self._settle()
        notes = []
        if len(self.page.context.pages) > pages_before:
            notes.append("O clique abriu uma aba nova; continuo nela.")
        snapshot = self._compact_after_action()
        if self.page.url != before_url:
            notes.append(f"A página mudou para {self.page.url}.")
        return f"Cliquei em \"{label}\". {' '.join(notes)}\n\n{snapshot}"

    def _settle(self, seconds: float = 1.2) -> None:
        try:
            self.page.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:  # noqa: BLE001
            pass
        self._sleep(seconds)

    def tool_type_text(self, ref: str, text: str) -> str:
        locator = self.locate(ref)
        locator.click(timeout=6000)
        try:
            locator.fill("")
        except Exception:  # noqa: BLE001
            pass
        locator.press_sequentially(text, delay=45)
        self._sleep(1.2)
        snapshot = self.read()
        self.context.on_answer(self.label(ref), text, "typeahead")
        if not snapshot.options:
            return f"Digitei \"{text}\" em {ref}. Nenhuma sugestão apareceu (talvez o campo aceite o texto livre, ou tente ArrowDown)."
        listed = " | ".join(f"{item['ref']} \"{item['label']}\"" for item in snapshot.options[:30])
        return f"Digitei \"{text}\" em {ref}. Sugestões: {listed}. Clique na certa com click."

    def tool_upload(self, ref: str, document: str) -> str:
        path = self.context.resume_path if document == "resume" else self.context.cover_letter_path
        if not path or not Path(path).is_file():
            raise ToolError(f"Não há arquivo de {'currículo' if document == 'resume' else 'carta'} para enviar.")
        locator = self.locate(ref)
        is_file_input = locator.evaluate("el => el.tagName === 'INPUT' && el.type === 'file'")
        if is_file_input:
            locator.set_input_files(str(path))
            count = locator.evaluate("el => el.files ? el.files.length : 0")
            self._sleep(1.0)
            if not count:
                return "O campo recusou o arquivo: tente o botão que abre o seletor de arquivos (upload nele)."
        else:
            with self.page.expect_file_chooser(timeout=6000) as chooser:
                locator.click()
            chooser.value.set_files(str(path))
            self._sleep(1.5)
        self.context.on_answer(self.label(ref), Path(path).name, "file")
        return f"OK: enviei {Path(path).name}. Leia a página: alguns sites preenchem campos a partir do currículo; confira e corrija."

    def tool_fill_secret(self, ref: str, secret: str) -> str:
        value = self.context.secrets.get(secret, "")
        if not value:
            return f"O candidato não cadastrou '{secret}'. Se o campo for obrigatório, use ask_human ou finish blocked (missing_info)."
        locator = self.locate(ref)
        locator.fill(value, timeout=8000)
        names = {"account_password": "senha", "cpf": "CPF", "rg": "RG"}
        self.context.on_answer(self.label(ref), f"({names.get(secret, secret)})", "secret")
        return f"OK: preenchi {ref} com {names.get(secret, secret)} do candidato."

    def tool_press_key(self, key: str, ref: str = "") -> str:
        if key not in ALLOWED_KEYS:
            raise ToolError(f"Tecla não permitida: {key}. Use uma de: {', '.join(sorted(ALLOWED_KEYS))}")
        if ref:
            self.locate(ref).press(key)
        else:
            self.page.keyboard.press(key)
        self._sleep(0.5)
        return f"Apertei {key}."

    def tool_scroll(self, direction: str = "down", ref: str = "") -> str:
        if ref:
            self.locate(ref).scroll_into_view_if_needed(timeout=5000)
            return f"Rolei até {ref}."
        self.page.mouse.wheel(0, 900 if direction == "down" else -900)
        self._sleep(0.5)
        return f"Rolei para {'baixo' if direction == 'down' else 'cima'}."

    def tool_wait(self, seconds: float = 3) -> str:
        self._sleep(max(0.5, min(float(seconds), 15.0)))
        return "Esperei."

    def tool_open_url(self, url: str) -> str:
        domain = base_domain(url)
        if urlsplit(url).scheme not in ("http", "https") or (self.context.allowed_domains and domain not in self.context.allowed_domains):
            raise ToolError(f"Só posso abrir endereços do site da vaga ({', '.join(sorted(self.context.allowed_domains))}).")
        self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
        self._settle()
        return f"Abri {self.page.url}.\n\n{self._compact_after_action()}"

    def tool_account_info(self) -> str:
        host = urlsplit(self.page.url).hostname or ""
        if self.context.account_exists:
            return f"Já existe conta do candidato em {host} com o e-mail {self.context.email}. Entre com ele e fill_secret('account_password')."
        if not self.context.allow_account_creation:
            return f"Não há conta em {host} e o candidato não autorizou criar contas: use ask_human para ele entrar/cadastrar."
        if not self.context.secrets.get("account_password"):
            return "Não há senha de contas configurada: use ask_human."
        return (
            f"Não há conta conhecida em {host}. Se o site pedir, entre ou cadastre-se com o e-mail {self.context.email} e "
            "fill_secret('account_password') na senha (e na confirmação). Depois de criar, chame account_created."
        )

    def tool_account_created(self) -> str:
        self.context.on_account_created()
        self.context.account_exists = True
        return "Anotado: a conta existe neste site."

    def tool_get_email_code(self, sender_hint: str) -> str:
        if self.context.get_email_code is None:
            return "A leitura de e-mail não está configurada. Use ask_human para o candidato ver o código no e-mail dele."
        return self.context.get_email_code(sender_hint)

    def tool_ask_human(self, reason: str) -> str:
        done = self.context.ask_human(reason)
        if not done:
            return "O candidato não está disponível agora. Se isso for indispensável, chame finish com status blocked."
        return f"O candidato disse que fez: {reason}. Leia a página de novo.\n\n{self._compact_after_action()}"

    # ------------------------------------------------------------------ envio (feito pelo código, não pela IA)

    def click_submit(self, ref: str) -> str:
        locator = self.locate(ref)
        try:
            locator.click(timeout=8000)
        except Exception as error:  # noqa: BLE001
            message = str(error)
            if "not visible" in message or "not enabled" in message or "intercept" in message.lower():
                locator.evaluate("el => el.click()")
            else:
                raise
        return self.page.url

    def page_state(self) -> dict[str, str]:
        """Endereço e texto visível da página (e dos iframes), para conferir o resultado do envio."""
        text = ""
        try:
            text = self.page.evaluate("() => document.body ? document.body.innerText : ''")
        except Exception:  # noqa: BLE001
            pass
        for frame in self.page.frames[1:]:
            try:
                if not CAPTCHA_FRAME.search(frame.url or ""):
                    text += "\n" + (frame.evaluate("() => document.body ? document.body.innerText : ''") or "")
            except Exception:  # noqa: BLE001
                continue
        return {"url": self.page.url, "text": re.sub(r"\s+", " ", text).strip()}

    def invalid_fields(self) -> list[str]:
        """Campos que a validação do próprio navegador está segurando (o envio nem saiu por causa deles)."""
        script = """() => Array.from(document.querySelectorAll(':invalid'))
            .filter(el => !['FORM', 'FIELDSET'].includes(el.tagName)).slice(0, 8)
            .map(el => {
              const label = (el.labels && el.labels[0] && el.labels[0].innerText) || el.getAttribute('aria-label') || el.placeholder || el.name || el.id;
              return String(label).replace(/\\s+/g, ' ').trim().slice(0, 60) + ' (' + String(el.validationMessage).trim().slice(0, 80) + ')';
            })"""
        try:
            return list(self.page.evaluate(script) or [])
        except Exception:  # noqa: BLE001
            return []

    def screenshot(self, path: Path) -> str:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(path), full_page=True)
            return str(path)
        except Exception:  # noqa: BLE001
            return ""


def best_match(wanted: str, options: list[str]) -> str | None:
    """A opção que corresponde ao texto pedido: igual, começa igual, contém, ou parecida o bastante."""
    target = normalize(wanted)
    if not target:
        return None
    normalized = [(option, normalize(option)) for option in options if option and normalize(option)]
    for option, text in normalized:
        if text == target:
            return option
    for option, text in normalized:
        if text.startswith(target) or target.startswith(text) and len(text) >= 3:
            return option
    for option, text in normalized:
        if target in text or (text in target and len(text) >= 4):
            return option
    scored = sorted(((SequenceMatcher(None, target, text).ratio(), option) for option, text in normalized), reverse=True)
    if scored and scored[0][0] >= 0.72:
        return scored[0][1]
    return None


def tool_result_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)
