import { createContext, useContext, useState } from "react";
import { AlertTriangle, Clock4, Globe, KeyRound, Link2, Plus, Radar, Search, ShieldAlert, Trash2, Zap } from "lucide-react";
import { useStatus } from "../lib/store";
import { useSettings, SaveBar } from "../lib/useSettings";
import { ago, cx, sourceLabel, when } from "../lib/format";
import type { Settings, SiteInfo } from "../lib/api";
import { Badge, Button, Card, CardHeader, Field, Input, Select, Spinner, TagInput, TextField, Toggle } from "../components/ui";

const API_SOURCES: { name: string; description: string; companies?: string; placeholder?: string }[] = [
  { name: "gupy", description: "A maior plataforma de vagas do Brasil (busca pública)." },
  { name: "remotive", description: "Vagas remotas internacionais." },
  { name: "himalayas", description: "Vagas remotas, filtráveis por país." },
  { name: "jobicy", description: "Vagas remotas (opção geo, ex.: brazil)." },
  { name: "arbeitnow", description: "Vagas da Europa, muitas remotas." },
  { name: "remoteok", description: "Vagas remotas de tecnologia." },
  { name: "greenhouse", description: "Páginas de carreira de empresas no Greenhouse.", companies: "boards.greenhouse.io/<empresa>", placeholder: "nubank, stone…" },
  { name: "lever", description: "Páginas de carreira no Lever.", companies: "jobs.lever.co/<empresa>" },
  { name: "ashby", description: "Páginas de carreira no Ashby.", companies: "jobs.ashbyhq.com/<empresa>" },
  { name: "workable", description: "Páginas de carreira no Workable.", companies: "apply.workable.com/<empresa>" },
  { name: "smartrecruiters", description: "Páginas de carreira no SmartRecruiters.", companies: "jobs.smartrecruiters.com/<empresa>" },
  { name: "recruitee", description: "Páginas de carreira no Recruitee.", companies: "<empresa>.recruitee.com" },
];

const SITE_COLORS: Record<string, string> = {
  linkedin: "from-sky-600 to-blue-700",
  indeed: "from-blue-600 to-indigo-700",
  empregacampinas: "from-emerald-500 to-teal-600",
  vagascom: "from-orange-500 to-rose-500",
  infojobs: "from-cyan-500 to-blue-600",
  catho: "from-fuchsia-500 to-pink-600",
};

function SiteCard({ info, onConnect }: { info: SiteInfo; onConnect: () => void }) {
  const { settings, update } = useSettingsContext();
  const site = settings.search.sites[info.name];
  if (!site) return null;
  const blocked = info.restricted && !site.accept_terms_risk;
  return (
    <div className={cx("flex flex-col rounded-2xl p-4 ring-1 transition", site.enabled ? "bg-white ring-indigo-200 shadow-sm" : "bg-slate-50/60 ring-slate-200")}>
      <div className="flex items-start gap-3">
        <div className={cx("grid size-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br text-sm font-bold text-white", SITE_COLORS[info.name] ?? "from-slate-500 to-slate-700")}>
          {info.label.slice(0, 2).toUpperCase()}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h4 className="truncate font-semibold text-slate-900">{info.label}</h4>
          </div>
          <div className="mt-1 flex flex-wrap gap-1">
            {info.tags.map((tag) => (
              <Badge key={tag} tone={tag === "Por e-mail" ? "violet" : tag === "Easy Apply" ? "sky" : "slate"}>
                {tag}
              </Badge>
            ))}
            {info.restricted && (
              <Badge tone="amber">
                <ShieldAlert className="size-3" /> Termos restritos
              </Badge>
            )}
          </div>
        </div>
        <Toggle
          checked={site.enabled}
          disabled={blocked}
          onChange={(value) =>
            update((draft) => {
              draft.search.sites[info.name].enabled = value;
            })
          }
        />
      </div>
      <p className="mt-3 text-xs leading-relaxed text-slate-500">{info.notes}</p>
      {info.restricted && (
        <div className="mt-3 rounded-xl bg-amber-50 p-3 ring-1 ring-amber-200/70">
          <p className="flex gap-2 text-xs leading-relaxed text-amber-900">
            <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
            Os termos de uso do {info.label} proíbem robôs. O Auto_work trabalha devagar e não se disfarça, mas o site pode limitar ou bloquear sua conta. A decisão é sua.
          </p>
          <label className="mt-2 flex items-center gap-2 text-xs font-medium text-amber-900">
            <input
              type="checkbox"
              className="size-4 rounded border-amber-300 text-amber-600"
              checked={site.accept_terms_risk}
              onChange={(event) =>
                update((draft) => {
                  draft.search.sites[info.name].accept_terms_risk = event.target.checked;
                  if (!event.target.checked) draft.search.sites[info.name].enabled = false;
                })
              }
            />
            Entendo e aceito o risco
          </label>
        </div>
      )}
      <div className="mt-auto flex flex-wrap items-end gap-3 pt-4">
        <Field label="Vagas por rodada" className="w-32">
          <Input
            type="number"
            min={1}
            max={200}
            value={site.max_results}
            onChange={(event) =>
              update((draft) => {
                draft.search.sites[info.name].max_results = Number(event.target.value) || 1;
              })
            }
          />
        </Field>
        {info.name === "linkedin" && (
          <div className="pb-1.5">
            <Toggle
              checked={site.easy_apply_only}
              onChange={(value) =>
                update((draft) => {
                  draft.search.sites.linkedin.easy_apply_only = value;
                })
              }
              label="Só Easy Apply"
            />
          </div>
        )}
        {info.requires_login && (
          <Button size="sm" variant="secondary" icon={<KeyRound className="size-4" />} className="ml-auto" onClick={onConnect}>
            {info.connected_at ? "Reconectar" : "Conectar conta"}
          </Button>
        )}
      </div>
      {info.connected_at && <p className="mt-2 text-right text-[11px] text-emerald-600">Login feito {ago(info.connected_at)}</p>}
    </div>
  );
}

// O estado das configurações é compartilhado pelos cartões desta tela.
const SettingsContext = createContext<{ settings: Settings; update: (change: (draft: Settings) => void) => void } | null>(null);
function useSettingsContext() {
  const value = useContext(SettingsContext);
  if (!value) throw new Error("SettingsContext ausente");
  return value;
}

export default function Sources() {
  const { data, settings, update, save, saving, dirty, reset } = useSettings();
  const { startTask, status } = useStatus();
  const [custom, setCustom] = useState({ label: "", search_url: "", link_pattern: "", requires_login: false });
  if (!settings || !data) {
    return (
      <div className="grid h-64 place-items-center">
        <Spinner className="size-6" />
      </div>
    );
  }
  const search = settings.search;
  const monitor = settings.monitor;
  const addCustom = () => {
    const name = custom.label.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || `site-${Date.now()}`;
    update((draft) => {
      draft.search.sites[name] = { enabled: true, accept_terms_risk: false, max_results: 20, easy_apply_only: false, label: custom.label, search_url: custom.search_url, link_pattern: custom.link_pattern, requires_login: custom.requires_login };
    });
    setCustom({ label: "", search_url: "", link_pattern: "", requires_login: false });
  };
  const sites: SiteInfo[] = [
    ...data.sites,
    ...Object.keys(search.sites)
      .filter((name) => !data.sites.some((site) => site.name === name))
      .map((name) => ({ name, label: search.sites[name].label || name, builtin: false, restricted: false, requires_login: search.sites[name].requires_login, home: search.sites[name].search_url, notes: "Site cadastrado por você (salve para ativar).", tags: ["Seu site"], connected_at: "" })),
  ];

  return (
    <SettingsContext.Provider value={{ settings, update }}>
      <div className="mx-auto max-w-6xl space-y-6 pb-24">
        <Card>
          <CardHeader title="O que buscar" subtitle="Vale para todas as fontes e sites" icon={<Search className="size-5" />} />
          <div className="grid gap-5 p-5 md:grid-cols-2">
            <Field label="Cargos / palavras-chave" hint="em português e inglês ajuda" className="md:col-span-2">
              <TagInput value={search.keywords} onChange={(value) => update((draft) => void (draft.search.keywords = value))} placeholder="desenvolvedor python, analista de dados…" />
            </Field>
            <Field label="Locais (presencial/híbrido)">
              <TagInput value={search.locations} onChange={(value) => update((draft) => void (draft.search.locations = value))} placeholder="Campinas, São Paulo, Brasil" />
            </Field>
            <Field label="Palavras que descartam a vaga" hint="no título">
              <TagInput value={search.exclude_keywords} onChange={(value) => update((draft) => void (draft.search.exclude_keywords = value))} placeholder="estágio, sênior…" />
            </Field>
            <Field label="Empresas para ignorar">
              <TagInput value={search.exclude_companies} onChange={(value) => update((draft) => void (draft.search.exclude_companies = value))} />
            </Field>
            <TextField label="Idade máxima da vaga (dias)" type="number" value={search.max_age_days} onChange={(value) => update((draft) => void (draft.search.max_age_days = Number(value) || 0))} />
            <Toggle checked={search.remote_only} onChange={(value) => update((draft) => void (draft.search.remote_only = value))} label="Só vagas remotas" />
            <Toggle checked={search.accept_remote} onChange={(value) => update((draft) => void (draft.search.accept_remote = value))} label="Aceito vagas remotas" description="Remotas restritas a outros países são descartadas." />
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Sites pesquisados pelo navegador"
            subtitle="O robô abre a busca do site, lê os resultados e cada vaga, como você faria. Sites com login usam a conta que você conectar."
            icon={<Globe className="size-5" />}
          />
          <div className="grid gap-4 p-5 md:grid-cols-2 xl:grid-cols-3">
            {sites.map((info) => (
              <SiteCard key={info.name} info={info} onConnect={() => startTask("connect", { url: info.home, site: info.name, label: info.label })} />
            ))}
          </div>
          <div className="border-t border-slate-100 p-5">
            <h4 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-800">
              <Plus className="size-4 text-indigo-500" /> Cadastrar outro site de vagas
            </h4>
            <div className="grid gap-3 md:grid-cols-[1fr_2fr_1.4fr_auto] md:items-end">
              <TextField label="Nome" value={custom.label} onChange={(label) => setCustom({ ...custom, label })} placeholder="Ex.: BNE" />
              <TextField label="Endereço da busca" hint="{keywords} e {location}" value={custom.search_url} onChange={(search_url) => setCustom({ ...custom, search_url })} placeholder="https://site.com/vagas?q={keywords}&l={location}" />
              <TextField label="Padrão dos links" hint="opcional (regex)" value={custom.link_pattern} onChange={(link_pattern) => setCustom({ ...custom, link_pattern })} placeholder={"/vaga/(\\d+)"} />
              <Button icon={<Link2 className="size-4" />} onClick={addCustom} disabled={!custom.label || !custom.search_url.includes("{keywords")}>
                Adicionar
              </Button>
            </div>
            <p className="mt-2 text-xs text-slate-500">Sem padrão de links, a IA identifica quais links da página de resultados são vagas.</p>
            {Object.entries(search.sites)
              .filter(([name]) => !data.sites.some((site) => site.name === name && site.builtin))
              .map(([name, site]) => (
                <div key={name} className="mt-3 flex items-center gap-3 rounded-xl bg-slate-50 px-3 py-2 text-sm">
                  <span className="font-medium text-slate-700">{site.label || name}</span>
                  <span className="flex-1 truncate text-xs text-slate-500">{site.search_url}</span>
                  <button
                    onClick={() =>
                      update((draft) => {
                        delete draft.search.sites[name];
                      })
                    }
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    aria-label={`Remover ${site.label || name}`}
                  >
                    <Trash2 className="size-4" />
                  </button>
                </div>
              ))}
          </div>
        </Card>

        <Card>
          <CardHeader title="APIs públicas de vagas" subtitle="Rápidas e sem login: o robô consulta direto, com limite de ritmo" icon={<Radar className="size-5" />} />
          <ul className="divide-y divide-slate-100">
            {API_SOURCES.map((source) => {
              const value = search.sources[source.name] ?? { enabled: false, companies: [], options: {} };
              return (
                <li key={source.name} className="px-5 py-4">
                  <div className="flex items-start gap-4">
                    <div className="min-w-0 flex-1">
                      <div className="font-medium text-slate-800">{sourceLabel(source.name)}</div>
                      <p className="text-sm text-slate-500">{source.description}</p>
                    </div>
                    <Toggle
                      checked={value.enabled}
                      onChange={(enabled) =>
                        update((draft) => {
                          draft.search.sources[source.name] = { ...value, enabled };
                        })
                      }
                    />
                  </div>
                  {source.companies && value.enabled && (
                    <div className="mt-3">
                      <Field label="Empresas" hint={source.companies}>
                        <TagInput value={value.companies} placeholder={source.placeholder ?? "identificador da empresa no link"} onChange={(companies) => update((draft) => void (draft.search.sources[source.name] = { ...value, companies }))} />
                      </Field>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        </Card>

        <Card id="monitor">
          <CardHeader
            title="Monitoramento automático"
            subtitle="O robô roda o ciclo sozinho de tempos em tempos enquanto o painel estiver aberto"
            icon={<Zap className="size-5" />}
            actions={monitor.enabled ? <Badge tone="emerald">Ligado</Badge> : <Badge>Desligado</Badge>}
          />
          <div className="grid gap-5 p-5 md:grid-cols-2">
            <div className="space-y-4">
              <Toggle checked={monitor.enabled} onChange={(value) => update((draft) => void (draft.monitor.enabled = value))} label="Ligar o monitor" description="Busca nas fontes e sites ativos e avalia as vagas novas." />
              <Toggle checked={monitor.apply} onChange={(value) => update((draft) => void (draft.monitor.apply = value))} label="Candidatar-se sozinho às vagas aprovadas" description={`Usa o modo de candidatura das Configurações (${settings.apply.mode === "review" ? "revisão: pergunta no painel antes de enviar" : settings.apply.mode === "auto" ? "automático: envia sozinho" : "teste: não envia"}).`} />
              <Toggle checked={settings.matching.auto_approve} onChange={(value) => update((draft) => void (draft.matching.auto_approve = value))} label={`Aprovar sozinho vagas com nota ≥ ${settings.matching.min_score}`} description="Sem isso, você aprova as vagas na tela Vagas." />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Rodar a cada">
                <Select value={monitor.interval_minutes} onChange={(event) => update((draft) => void (draft.monitor.interval_minutes = Number(event.target.value)))}>
                  {[30, 60, 120, 180, 360, 720, 1440].map((minutes) => (
                    <option key={minutes} value={minutes}>
                      {minutes < 60 ? `${minutes} minutos` : minutes === 1440 ? "1 dia" : `${minutes / 60} horas`}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Esperar sua confirmação" hint="modo revisão">
                <Select value={monitor.confirm_timeout_minutes} onChange={(event) => update((draft) => void (draft.monitor.confirm_timeout_minutes = Number(event.target.value)))}>
                  {[10, 30, 60, 120].map((minutes) => (
                    <option key={minutes} value={minutes}>
                      {minutes} minutos
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Das">
                <Select value={monitor.active_hours[0]} onChange={(event) => update((draft) => void (draft.monitor.active_hours = [Number(event.target.value), draft.monitor.active_hours[1]]))}>
                  {Array.from({ length: 24 }, (_, hour) => (
                    <option key={hour} value={hour}>
                      {String(hour).padStart(2, "0")}:00
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Até">
                <Select value={monitor.active_hours[1]} onChange={(event) => update((draft) => void (draft.monitor.active_hours = [draft.monitor.active_hours[0], Number(event.target.value)]))}>
                  {Array.from({ length: 25 }, (_, hour) => (
                    <option key={hour} value={hour}>
                      {String(hour).padStart(2, "0")}:00
                    </option>
                  ))}
                </Select>
              </Field>
              <div className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-2.5 text-xs text-slate-600 sm:col-span-2">
                <Clock4 className="size-4 text-slate-400" />
                {status?.monitor.enabled
                  ? `Última rodada: ${status.monitor.last_run ? when(status.monitor.last_run) : "nenhuma"} · Próxima: ${status.monitor.next_run ? when(status.monitor.next_run) : "em instantes"}`
                  : "Desligado. Você também pode rodar quando quiser pelo botão Buscar agora."}
              </div>
            </div>
          </div>
        </Card>
      </div>
      <SaveBar dirty={dirty} saving={saving} onSave={save} onReset={reset} />
    </SettingsContext.Provider>
  );
}
