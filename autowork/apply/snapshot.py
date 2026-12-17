"""A "leitura" da página para a IA: cada campo, lista, opção e botão visível ganha uma referência
curta (e1, e2, f1e3 para iframes), com o rótulo que uma pessoa leria, se é obrigatório e o valor atual.

A IA age sempre por essas referências, nunca por seletores inventados.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

REF_ATTR = "data-aw-ref"

# Roda dentro da página. Marca os elementos com data-aw-ref e devolve a descrição deles.
SNAPSHOT_JS = r"""
(args) => {
  const prefix = args.prefix;
  const maxText = args.maxText;
  const REF = 'data-aw-ref';
  const out = {url: location.href, title: document.title, fields: [], buttons: [], options: [], errors: [], captcha: [], text: ''};
  let counter = 0;
  const clean = (t, n) => (t || '').replace(/\s+/g, ' ').trim().slice(0, n || 160);
  const style = el => { try { return getComputedStyle(el); } catch (e) { return null; } };
  const isVisible = el => {
    const s = style(el);
    if (!s || s.display === 'none' || s.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const allElements = (root) => {
    const list = [];
    const walk = (node) => {
      for (const el of node.querySelectorAll('*')) {
        list.push(el);
        if (el.shadowRoot) walk(el.shadowRoot);
      }
    };
    walk(root);
    return list;
  };
  const textById = (el, ids) => ids.split(/\s+/).map(id => {
    const target = (el.getRootNode().getElementById ? el.getRootNode().getElementById(id) : null) || document.getElementById(id);
    return target ? target.innerText || target.textContent : '';
  }).join(' ');
  const ownText = (el) => {
    // O texto de um contêiner sem o texto dos campos dentro dele.
    const clone = el.cloneNode(true);
    clone.querySelectorAll('input,select,textarea,option,script,style,button').forEach(x => x.remove());
    return clean(clone.innerText || clone.textContent, 300);
  };
  const labelOf = (el) => {
    const by = el.getAttribute('aria-labelledby');
    if (by) { const t = clean(textById(el, by)); if (t) return t; }
    if (el.id) {
      const root = el.getRootNode();
      const label = (root.querySelector ? root.querySelector(`label[for="${CSS.escape(el.id)}"]`) : null);
      if (label && clean(label.innerText)) return clean(label.innerText);
    }
    const wrap = el.closest('label');
    if (wrap && ownText(wrap)) return ownText(wrap);
    const aria = el.getAttribute('aria-label');
    if (aria) return clean(aria);
    if (el.placeholder) return clean(el.placeholder);
    if (el.title) return clean(el.title);
    let parent = el.parentElement;
    for (let i = 0; i < 4 && parent; i++, parent = parent.parentElement) {
      const t = ownText(parent);
      if (t) return t;
    }
    return clean(el.name || el.id || '');
  };
  const describedErrors = (el) => {
    const ids = el.getAttribute('aria-describedby') || el.getAttribute('aria-errormessage') || '';
    return ids ? clean(textById(el, ids), 160) : '';
  };
  const required = (el, label) => !!(el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$|\(obrigat[óo]rio\)|\(required\)/i.test(label || ''));
  const mark = (el) => {
    let ref = el.getAttribute(REF);
    if (!ref || !ref.startsWith(prefix)) { counter += 1; ref = prefix + 'e' + counter; el.setAttribute(REF, ref); }
    else { const n = parseInt(ref.slice(prefix.length + 1)); if (n > counter) counter = n; }
    return ref;
  };
  // Referências antigas: os números continuam a partir do maior já usado, para não trocar de dono.
  for (const el of allElements(document)) {
    const ref = el.getAttribute && el.getAttribute(REF);
    if (ref && ref.startsWith(prefix)) { const n = parseInt(ref.slice(prefix.length + 1)); if (n > counter) counter = n; }
  }

  const elements = allElements(document);
  const groups = {};
  for (const el of elements) {
    const tag = el.tagName.toLowerCase();
    const role = (el.getAttribute('role') || '').toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    if (el.closest('[aria-hidden="true"]') && tag !== 'input') continue;

    if (tag === 'iframe') {
      const src = el.src || '';
      if (/recaptcha|hcaptcha|challenges\.cloudflare|turnstile|arkoselabs|funcaptcha|geetest/i.test(src)) out.captcha.push(src.split('?')[0]);
      continue;
    }
    if (el.classList && (el.classList.contains('g-recaptcha') || el.classList.contains('h-captcha') || el.classList.contains('cf-turnstile'))) {
      out.captcha.push(el.className);
    }

    if (tag === 'input' && ['radio', 'checkbox'].includes(type) || ['radio', 'checkbox', 'switch'].includes(role)) {
      const label = tag === 'input' ? labelOf(el) : clean(el.getAttribute('aria-label')
        || (el.getAttribute('aria-labelledby') ? textById(el, el.getAttribute('aria-labelledby')) : '') || el.innerText);
      const labelVisible = isVisible(el) || (el.closest('label') && isVisible(el.closest('label'))) || (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`));
      if (!labelVisible) continue;
      const checked = tag === 'input' ? el.checked : el.getAttribute('aria-checked') === 'true';
      const kind = (type === 'radio' || role === 'radio') ? 'radio' : 'checkbox';
      const name = el.name || '';
      if (kind === 'radio' && name || kind === 'radio' && el.closest('[role=radiogroup]')) {
        let key = name;
        if (!key) {
          const holder = el.closest('[role=radiogroup]');
          if (!holder.dataset.awGroup) holder.dataset.awGroup = 'g' + Object.keys(groups).length + '-' + Math.random().toString(36).slice(2, 7);
          key = 'group-' + holder.dataset.awGroup;
        }
        if (!groups[key]) { groups[key] = {items: [], first: el}; out.fields.push({__group: key}); }
        groups[key].items.push({ref: mark(el), label, checked, el});
        continue;
      }
      out.fields.push({ref: mark(el), kind, label, required: required(el, label), value: checked ? 'marcado' : 'desmarcado', disabled: !!el.disabled, error: describedErrors(el)});
      continue;
    }

    if (tag === 'input') {
      if (['hidden', 'submit', 'button', 'reset', 'image'].includes(type)) {
        if (['submit', 'button'].includes(type) && isVisible(el)) out.buttons.push({ref: mark(el), label: clean(el.value || el.getAttribute('aria-label') || 'Enviar'), submit: type === 'submit', disabled: !!el.disabled});
        continue;
      }
      if (type === 'file') {
        const label = labelOf(el);
        out.fields.push({ref: mark(el), kind: 'file', label, required: required(el, label), value: el.files && el.files.length ? Array.from(el.files).map(f => f.name).join(', ') : '', hidden: !isVisible(el), accept: el.accept || ''});
        continue;
      }
      if (!isVisible(el)) continue;
      const label = labelOf(el);
      const isCombo = role === 'combobox' || el.getAttribute('aria-autocomplete') === 'list' || el.getAttribute('aria-haspopup') === 'listbox';
      const value = type === 'password' ? (el.value ? '(preenchida)' : '') : el.value;
      out.fields.push({ref: mark(el), kind: isCombo ? 'combobox' : (type || 'text'), label, required: required(el, label), value: clean(value, 200), disabled: !!el.disabled || el.readOnly, error: describedErrors(el), invalid: el.getAttribute('aria-invalid') === 'true'});
      continue;
    }
    if (tag === 'textarea') {
      if (!isVisible(el)) continue;
      const label = labelOf(el);
      out.fields.push({ref: mark(el), kind: 'textarea', label, required: required(el, label), value: clean(el.value, 300), maxlength: el.maxLength > 0 ? el.maxLength : null, error: describedErrors(el), invalid: el.getAttribute('aria-invalid') === 'true'});
      continue;
    }
    if (tag === 'select') {
      if (!isVisible(el) && !(el.parentElement && isVisible(el.parentElement))) continue;
      const label = labelOf(el);
      const options = Array.from(el.options).map(o => clean(o.text, 80)).filter(t => t).slice(0, 60);
      const selected = el.selectedIndex >= 0 ? clean(el.options[el.selectedIndex].text, 80) : '';
      out.fields.push({ref: mark(el), kind: 'select', label, required: required(el, label), value: selected, options, multiple: el.multiple, error: describedErrors(el)});
      continue;
    }
    if (el.isContentEditable && el.getAttribute('contenteditable') !== null) {
      if (!isVisible(el)) continue;
      const label = labelOf(el);
      out.fields.push({ref: mark(el), kind: 'richtext', label, required: required(el, label), value: clean(el.innerText, 200)});
      continue;
    }
    if (role === 'combobox' || (role === 'button' && el.getAttribute('aria-haspopup') === 'listbox')) {
      if (!isVisible(el)) continue;
      const label = labelOf(el);
      out.fields.push({ref: mark(el), kind: 'combobox', label, required: required(el, label), value: clean(el.innerText || el.getAttribute('aria-valuetext') || '', 120), expanded: el.getAttribute('aria-expanded') === 'true'});
      continue;
    }
    if (role === 'option' || role === 'menuitem' || role === 'menuitemradio' || role === 'treeitem') {
      if (!isVisible(el)) continue;
      out.options.push({ref: mark(el), label: clean(el.innerText || el.getAttribute('aria-label'), 120), selected: el.getAttribute('aria-selected') === 'true'});
      continue;
    }
    if (tag === 'button' || role === 'button' || role === 'link' && /apply|candidat|inscrev|next|pr[óo]xim|continu|avan|enviar|submit|send|entrar|login|sign|cadastr|register|criar|create|adicionar|add/i.test(el.innerText || '')
        || tag === 'a' && /apply|candidat|inscrev|quero me candidatar|next|pr[óo]xim|continu|avan[çc]ar|enviar|submit|entrar|login|sign in|cadastr|criar conta|create account|adicionar|add another/i.test(clean(el.innerText, 60))) {
      if (!isVisible(el)) continue;
      const label = clean(el.innerText || el.getAttribute('aria-label') || el.title || el.value, 80);
      if (!label) continue;
      out.buttons.push({ref: mark(el), label, submit: tag === 'button' && (type === 'submit' || (!type && !!el.form)), disabled: !!el.disabled || el.getAttribute('aria-disabled') === 'true', link: tag === 'a' ? (el.href || '').slice(0, 120) : ''});
      continue;
    }
    if ((role === 'alert' || /(^|[\s_-])(error|invalid|erro)([\s_-]|$)/i.test(el.className || '')) && isVisible(el)) {
      const t = clean(el.innerText, 200);
      if (t && t.length > 2 && !out.errors.includes(t)) out.errors.push(t);
    }
  }
  for (const key of Object.keys(groups)) {
    const group = groups[key];
    let container = group.first.closest('fieldset, [role=radiogroup]');
    if (!container) {
      container = group.first.parentElement;
      while (container && !group.items.every(item => container.contains(item.el))) container = container.parentElement;
    }
    let question = '';
    if (container) {
      const legend = container.querySelector('legend');
      const by = container.getAttribute('aria-labelledby');
      question = legend ? clean(legend.innerText) : by ? clean(textById(container, by)) : clean(container.getAttribute('aria-label'));
      if (!question) {
        const text = ownText(container);
        const labels = group.items.map(item => item.label);
        question = clean(labels.reduce((t, l) => t.replace(l, ''), text), 200);
      }
      if (!question && container.parentElement) question = ownText(container.parentElement).slice(0, 200);
    }
    const checked = group.items.find(item => item.checked);
    const at = out.fields.findIndex(field => field.__group === key);
    out.fields[at] = {ref: group.items[0].ref, kind: 'radio-group', label: question || key, required: group.items.some(item => item.el.required), value: checked ? checked.label : '',
      choices: group.items.map(item => ({ref: item.ref, label: item.label, checked: item.checked}))};
  }
  out.text = clean(document.body ? document.body.innerText : '', maxText);
  out.errors = out.errors.slice(0, 12);
  out.buttons = out.buttons.slice(0, 50);
  out.options = out.options.slice(0, 60);
  return out;
}
"""


@dataclass
class FieldInfo:
    ref: str
    kind: str
    label: str
    required: bool = False
    value: str = ""
    options: list[str] = field(default_factory=list)
    choices: list[dict[str, Any]] = field(default_factory=list)
    hidden: bool = False
    disabled: bool = False
    error: str = ""
    frame: int = 0


@dataclass
class PageSnapshot:
    url: str
    title: str
    fields: list[FieldInfo]
    buttons: list[dict[str, Any]]
    options: list[dict[str, Any]]
    errors: list[str]
    captcha: list[str]
    text: str

    def labels(self) -> dict[str, str]:
        """Rótulo de cada referência, para registrar o que foi respondido em cada pergunta."""
        found: dict[str, str] = {}
        for item in self.fields:
            found[item.ref] = item.label
            for choice in item.choices:
                found[choice["ref"]] = f"{item.label} → {choice['label']}"
        for button in self.buttons:
            found[button["ref"]] = button["label"]
        for option in self.options:
            found[option["ref"]] = option["label"]
        return found

    def kind_of(self, ref: str) -> str:
        for item in self.fields:
            if item.ref == ref:
                return item.kind
            if any(choice["ref"] == ref for choice in item.choices):
                return "radio"
        if any(button["ref"] == ref for button in self.buttons):
            return "button"
        if any(option["ref"] == ref for option in self.options):
            return "option"
        return ""

    def field(self, ref: str) -> FieldInfo | None:
        for item in self.fields:
            if item.ref == ref:
                return item
        return None

    def render(self, text_chars: int = 2500) -> str:
        """A página como a IA lê."""
        lines = [f"URL: {self.url}", f"Título: {self.title}"]
        if self.captcha:
            lines.append(f"⚠ CAPTCHA na página: {', '.join(sorted(set(self.captcha)))[:200]}")
        if self.errors:
            lines.append("Mensagens de erro visíveis: " + " | ".join(self.errors))
        lines.append("")
        lines.append("CAMPOS:" if self.fields else "CAMPOS: nenhum campo de formulário visível.")
        for item in self.fields:
            flag = "*" if item.required else ""
            extras = []
            if item.kind == "radio-group":
                choices = " | ".join(f"{choice['ref']} \"{choice['label']}\"{' (marcado)' if choice['checked'] else ''}" for choice in item.choices)
                lines.append(f"- [{item.kind}{flag}] \"{item.label}\" opções: {choices}")
                continue
            if item.options:
                shown = item.options[:40]
                extras.append("opções: " + " | ".join(shown) + (f" | …(+{len(item.options) - 40})" if len(item.options) > 40 else ""))
            if item.hidden:
                extras.append("(input oculto: envie o arquivo para ele mesmo assim)")
            if item.disabled:
                extras.append("(desabilitado)")
            if item.error:
                extras.append(f"ERRO: {item.error}")
            value = f" = \"{item.value}\"" if item.value else " = (vazio)"
            lines.append(f"- {item.ref} [{item.kind}{flag}] \"{item.label}\"{value} {' '.join(extras)}".rstrip())
        if self.options:
            lines.append("")
            lines.append("OPÇÕES ABERTAS (lista suspensa visível): " + " | ".join(
                f"{option['ref']} \"{option['label']}\"{' (selecionada)' if option.get('selected') else ''}" for option in self.options
            ))
        if self.buttons:
            lines.append("")
            lines.append("BOTÕES:")
            for button in self.buttons:
                notes = []
                if button.get("submit"):
                    notes.append("submit")
                if button.get("disabled"):
                    notes.append("desabilitado")
                if button.get("link"):
                    notes.append(f"link {button['link']}")
                lines.append(f"- {button['ref']} \"{button['label']}\"{' (' + ', '.join(notes) + ')' if notes else ''}")
        if self.text:
            lines.append("")
            lines.append(f"TEXTO DA PÁGINA (início): {self.text[:text_chars]}")
        return "\n".join(lines)


def parse_snapshot(raw: dict[str, Any], frame_index: int = 0) -> PageSnapshot:
    fields = [
        FieldInfo(
            ref=item["ref"], kind=item.get("kind", ""), label=item.get("label", ""), required=bool(item.get("required")),
            value=str(item.get("value") or ""), options=list(item.get("options") or []), choices=list(item.get("choices") or []),
            hidden=bool(item.get("hidden")), disabled=bool(item.get("disabled")), error=str(item.get("error") or ""), frame=frame_index,
        )
        for item in raw.get("fields") or []
    ]
    return PageSnapshot(
        url=raw.get("url", ""), title=raw.get("title", ""), fields=fields, buttons=list(raw.get("buttons") or []),
        options=list(raw.get("options") or []), errors=list(raw.get("errors") or []), captcha=list(raw.get("captcha") or []),
        text=raw.get("text", ""),
    )


def merge_snapshots(main: PageSnapshot, others: list[PageSnapshot]) -> PageSnapshot:
    """A página com os formulários de iframes (comum em sites de vagas) juntos, como uma pessoa vê."""
    for other in others:
        main.fields += other.fields
        main.buttons += other.buttons
        main.options += other.options
        main.errors += other.errors
        main.captcha += other.captcha
        if other.text and other.fields:
            main.text += "\n[Dentro de um quadro (iframe):] " + other.text[:800]
    return main
