import { useState } from "react";
import { Bot, CheckCircle2, Eye, FileText, Gauge, KeyRound, Mail, MonitorSmartphone, Send, ShieldCheck, FlaskConical, Hand, Rocket } from "lucide-react";
import { api } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { useSettings, SaveBar } from "../lib/useSettings";
import { cx } from "../lib/format";
import { Badge, Button, Card, CardHeader, Field, Input, Select, Spinner, TextField, Toggle } from "../components/ui";

function SecretField({ name, label, configured, placeholder, onSaved }: { name: string; label: string; configured: boolean; placeholder: string; onSaved: () => void }) {
  const [value, setValue] = useState("");
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const save = async (text: string) => {
    setSaving(true);
    try {
      await api.put("/secrets", { [name]: text });
      setValue("");
      toast(text ? "Guardado no arquivo .env do seu computador." : "Removido.");
      onSaved();
    } catch (caught) {
      toast(errorText(caught), "error");
    } finally {
      setSaving(false);
    }
  };
  return (
    <Field label={label} hint={configured ? undefined : "não configurada"}>
      <div className="flex gap-2">
        <Input type="password" autoComplete="off" value={value} placeholder={configured ? "•••••••••••• (configurada)" : placeholder} onChange={(event) => setValue(event.target.value)} />
        <Button variant="secondary" onClick={() => save(value)} disabled={!value} loading={saving}>
          Salvar
        </Button>
        {configured && (
          <Button variant="ghost" onClick={() => save("")}>
            Remover
          </Button>
        )}
      </div>
    </Field>
  );
}

const MODES = [
  { value: "review", title: "Revisão", text: "Preenche tudo e pergunta no painel antes de enviar cada candidatura.", icon: Hand, badge: "Recomendado" },
  { value: "auto", title: "Automático", text: "Envia sozinho. Para quando precisa de você (CAPTCHA, teste, login).", icon: Rocket, badge: "" },
  { value: "dry_run", title: "Teste", text: "Preenche os formulários e nunca envia. Bom para conferir.", icon: FlaskConical, badge: "" },
] as const;

export default function SettingsPage() {
  const { data, settings, update, save, saving, dirty, reset, reload } = useSettings();
  const { refresh } = useStatus();
  const toast = useToast();
  const [testing, setTesting] = useState(false);
  if (!settings || !data) {
    return (
      <div className="grid h-64 place-items-center">
        <Spinner className="size-6" />
      </div>
    );
  }
  const test = async () => {
    setTesting(true);
    try {
      const result = await api.post<{ ok: boolean; message: string }>("/llm/test");
      toast(result.message, result.ok ? "success" : "error");
    } finally {
      setTesting(false);
    }
  };
  const after = () => {
    reload();
    refresh();
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 pb-24">
      <Card>
        <CardHeader
          title="Inteligência artificial (OpenRouter)"
          subtitle="Um único cadastro dá acesso a centenas de modelos. A chave fica só no .env do seu computador."
          icon={<Bot className="size-5" />}
          actions={data.secrets.openrouter_api_key ? <Badge tone="emerald"><CheckCircle2 className="size-3" /> Chave configurada</Badge> : <Badge tone="amber">Sem chave</Badge>}
        />
        <div className="space-y-5 p-5">
          <SecretField name="openrouter_api_key" label="Chave da OpenRouter" configured={data.secrets.openrouter_api_key} placeholder="sk-or-v1-…" onSaved={after} />
          <p className="-mt-2 text-xs text-slate-500">
            Crie em <a className="font-medium text-indigo-600 hover:underline" href="https://openrouter.ai/keys" target="_blank" rel="noreferrer">openrouter.ai/keys</a>. Os modelos podem ser trocados por qualquer um da lista em openrouter.ai/models.
          </p>
          <div className="grid gap-4 md:grid-cols-3">
            <TextField label="Preenche formulários" hint="precisa de tool calling" value={settings.llm.agent_model} onChange={(value) => update((draft) => void (draft.llm.agent_model = value))} />
            <TextField label="Escreve currículo e carta" value={settings.llm.writer_model} onChange={(value) => update((draft) => void (draft.llm.writer_model = value))} />
            <TextField label="Tarefas rápidas" hint="notas, leitura" value={settings.llm.fast_model} onChange={(value) => update((draft) => void (draft.llm.fast_model = value))} />
            <TextField label="Teto por candidatura (US$)" type="number" value={settings.llm.max_cost_per_application_usd} onChange={(value) => update((draft) => void (draft.llm.max_cost_per_application_usd = Number(value) || 0))} />
          </div>
          <Button variant="secondary" icon={<KeyRound className="size-4" />} onClick={test} loading={testing}>
            Testar conexão
          </Button>
        </div>
      </Card>

      <Card>
        <CardHeader title="Como se candidatar" subtitle="Você pode trocar quando quiser" icon={<Send className="size-5" />} />
        <div className="grid gap-3 p-5 md:grid-cols-3">
          {MODES.map(({ value, title, text, icon: Icon, badge }) => (
            <button
              key={value}
              onClick={() => update((draft) => void (draft.apply.mode = value))}
              className={cx(
                "relative rounded-2xl p-4 text-left ring-1 transition",
                settings.apply.mode === value ? "bg-indigo-50/60 ring-2 ring-indigo-500" : "bg-white ring-slate-200 hover:ring-slate-300",
              )}
            >
              <div className="flex items-center justify-between">
                <span className={cx("grid size-9 place-items-center rounded-xl", settings.apply.mode === value ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-500")}>
                  <Icon className="size-5" />
                </span>
                {badge && <Badge tone="indigo">{badge}</Badge>}
              </div>
              <div className="mt-3 font-semibold text-slate-900">{title}</div>
              <p className="mt-1 text-xs leading-relaxed text-slate-500">{text}</p>
            </button>
          ))}
        </div>
        <div className="grid gap-4 border-t border-slate-100 p-5 md:grid-cols-4">
          <TextField label="Por rodada" type="number" value={settings.apply.max_applications_per_run} onChange={(value) => update((draft) => void (draft.apply.max_applications_per_run = Number(value) || 1))} />
          <TextField label="Por dia (máximo)" type="number" value={settings.apply.max_applications_per_day} onChange={(value) => update((draft) => void (draft.apply.max_applications_per_day = Number(value) || 1))} />
          <TextField label="Pausa mínima (s)" type="number" value={settings.apply.delay_between_applications_s[0]} onChange={(value) => update((draft) => void (draft.apply.delay_between_applications_s = [Number(value) || 0, draft.apply.delay_between_applications_s[1]]))} />
          <TextField label="Pausa máxima (s)" type="number" value={settings.apply.delay_between_applications_s[1]} onChange={(value) => update((draft) => void (draft.apply.delay_between_applications_s = [draft.apply.delay_between_applications_s[0], Number(value) || 0]))} />
          <div className="space-y-4 md:col-span-4 md:grid md:grid-cols-2 md:gap-4 md:space-y-0">
            <Toggle checked={!settings.apply.headless} onChange={(value) => update((draft) => void (draft.apply.headless = !value))} label="Mostrar o navegador trabalhando" description="Recomendado: você vê tudo e pode ajudar com CAPTCHA e logins." />
            <Toggle checked={settings.apply.interactive} onChange={(value) => update((draft) => void (draft.apply.interactive = value))} label="Me chamar quando precisar" description="CAPTCHA, testes e login com 2 fatores viram uma pergunta no painel." />
            <Toggle checked={settings.apply.allow_account_creation} onChange={(value) => update((draft) => void (draft.apply.allow_account_creation = value))} label="Criar conta em sites que exigem" description="Gupy, Workday… com seu e-mail e uma senha guardada cifrada." />
          </div>
        </div>
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader title="Avaliação das vagas" icon={<Gauge className="size-5" />} />
          <div className="space-y-4 p-5">
            <Field label={`Nota mínima para aprovar: ${settings.matching.min_score}`}>
              <input type="range" min={0} max={100} step={5} value={settings.matching.min_score} onChange={(event) => update((draft) => void (draft.matching.min_score = Number(event.target.value)))} className="w-full accent-indigo-600" />
            </Field>
            <TextField label="Vagas avaliadas por rodada" type="number" value={settings.matching.max_jobs_to_score} onChange={(value) => update((draft) => void (draft.matching.max_jobs_to_score = Number(value) || 1))} />
            <Toggle checked={settings.matching.use_llm} onChange={(value) => update((draft) => void (draft.matching.use_llm = value))} label="Usar IA para dar nota" description="Sem IA, a nota vem das suas habilidades citadas na vaga." />
            <Toggle checked={settings.matching.auto_approve} onChange={(value) => update((draft) => void (draft.matching.auto_approve = value))} label="Aprovar sozinho acima da nota mínima" />
          </div>
        </Card>
        <Card>
          <CardHeader title="Documentos" icon={<FileText className="size-5" />} />
          <div className="space-y-4 p-5">
            <Toggle checked={settings.documents.tailor_resume} onChange={(value) => update((draft) => void (draft.documents.tailor_resume = value))} label="Adaptar o currículo a cada vaga" description="Reordena e destaca o que importa, sem inventar nada." />
            <Toggle checked={settings.documents.cover_letter} onChange={(value) => update((draft) => void (draft.documents.cover_letter = value))} label="Escrever carta de apresentação" />
            <Field label="Idioma">
              <Select value={settings.documents.language} onChange={(event) => update((draft) => void (draft.documents.language = event.target.value as "auto" | "pt" | "en"))}>
                <option value="auto">O mesmo da vaga</option>
                <option value="pt">Sempre português</option>
                <option value="en">Sempre inglês</option>
              </Select>
            </Field>
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Seu e-mail"
          subtitle="IMAP (só leitura) pega códigos de verificação; SMTP envia candidaturas para vagas que pedem currículo por e-mail"
          icon={<Mail className="size-5" />}
        />
        <div className="grid gap-4 p-5 md:grid-cols-2">
          <TextField label="Seu e-mail" value={settings.email.address} onChange={(value) => update((draft) => void (draft.email.address = value))} placeholder="voce@gmail.com" />
          <TextField label="Nome do remetente" hint="vazio = nome do perfil" value={settings.email.sender_name} onChange={(value) => update((draft) => void (draft.email.sender_name = value))} />
          <div className="grid grid-cols-[1fr_90px] gap-2">
            <TextField label="Servidor IMAP" value={settings.email.imap_host} onChange={(value) => update((draft) => void (draft.email.imap_host = value))} placeholder="imap.gmail.com" />
            <TextField label="Porta" type="number" value={settings.email.imap_port} onChange={(value) => update((draft) => void (draft.email.imap_port = Number(value) || 993))} />
          </div>
          <div className="grid grid-cols-[1fr_90px] gap-2">
            <TextField label="Servidor SMTP" value={settings.email.smtp_host} onChange={(value) => update((draft) => void (draft.email.smtp_host = value))} placeholder="smtp.gmail.com" />
            <TextField label="Porta" type="number" value={settings.email.smtp_port} onChange={(value) => update((draft) => void (draft.email.smtp_port = Number(value) || 587))} />
          </div>
          <SecretField name="imap_password" label="Senha do e-mail (IMAP)" configured={data.secrets.imap_password} placeholder="senha de app" onSaved={after} />
          <SecretField name="smtp_password" label="Senha do envio (SMTP)" configured={data.secrets.smtp_password} placeholder="vazio = a mesma do IMAP" onSaved={after} />
          <div className="md:col-span-2">
            <Toggle checked={settings.email.apply_by_email} onChange={(value) => update((draft) => void (draft.email.apply_by_email = value))} label="Candidatar-se por e-mail quando a vaga pedir" description="Comum no Emprega Campinas. No modo revisão, você vê o e-mail antes de sair." />
          </div>
          <p className="flex gap-2 rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-600 md:col-span-2">
            <ShieldCheck className="mt-0.5 size-4 shrink-0 text-emerald-500" />
            No Gmail, ative a verificação em 2 etapas e crie uma "senha de app" (myaccount.google.com/apppasswords). Ela fica só no .env do seu computador, nunca no Git nem na IA.
          </p>
        </div>
      </Card>

      <Card>
        <CardHeader title="Navegador do robô" icon={<MonitorSmartphone className="size-5" />} />
        <div className="grid gap-4 p-5 md:grid-cols-3">
          <TextField label="Pasta do perfil" value={settings.browser.profile_dir} onChange={(value) => update((draft) => void (draft.browser.profile_dir = value))} />
          <TextField label="Chrome/Chromium" hint="vazio = do Playwright" value={settings.browser.executable_path} onChange={(value) => update((draft) => void (draft.browser.executable_path = value))} />
          <TextField label="Câmera lenta (ms)" type="number" value={settings.browser.slow_mo_ms} onChange={(value) => update((draft) => void (draft.browser.slow_mo_ms = Number(value) || 0))} />
          <p className="flex items-start gap-2 text-xs text-slate-500 md:col-span-3">
            <Eye className="mt-0.5 size-3.5 shrink-0" /> Os logins que você faz no navegador do robô (LinkedIn, Indeed, Gupy…) ficam salvos nessa pasta, só no seu computador.
          </p>
        </div>
      </Card>
      <SaveBar dirty={dirty} saving={saving} onSave={save} onReset={reset} />
    </div>
  );
}
