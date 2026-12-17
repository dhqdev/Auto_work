import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  Award,
  Briefcase,
  CheckCircle2,
  FileUp,
  GraduationCap,
  HeartHandshake,
  IdCard,
  Languages,
  ListPlus,
  MessageSquareText,
  Plus,
  Save,
  Settings2,
  Sparkles,
  Target,
  Trash2,
  UploadCloud,
  UserRound,
  Wand2,
} from "lucide-react";
import { api, type ImportResult, type Profile, type ProfileResponse, type SettingsResponse } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { cx, usd } from "../lib/format";
import { Badge, Button, Card, CardHeader, Field, Input, Select, Spinner, TagInput, TextField, Textarea, Toggle } from "../components/ui";

type Path = (string | number)[];

function setIn<T>(object: T, path: Path, value: unknown): T {
  const copy = structuredClone(object) as Record<string | number, unknown>;
  let cursor = copy as Record<string | number, unknown>;
  path.slice(0, -1).forEach((key) => {
    cursor = cursor[key] as Record<string | number, unknown>;
  });
  cursor[path[path.length - 1]] = value;
  return copy as T;
}

const SECTIONS = [
  { id: "pessoal", label: "Dados pessoais", icon: UserRound },
  { id: "sobre", label: "Sobre você", icon: Sparkles },
  { id: "experiencia", label: "Experiência", icon: Briefcase },
  { id: "formacao", label: "Formação", icon: GraduationCap },
  { id: "habilidades", label: "Habilidades e idiomas", icon: Languages },
  { id: "certificacoes", label: "Certificações e projetos", icon: Award },
  { id: "preferencias", label: "O que você procura", icon: Target },
  { id: "documentos", label: "Autorização e documentos", icon: IdCard },
  { id: "diversidade", label: "Diversidade (opcional)", icon: HeartHandshake },
  { id: "respostas", label: "Respostas prontas", icon: MessageSquareText },
];

function completeness(profile: Profile): number {
  const checks = [
    profile.personal.full_name || profile.personal.first_name,
    profile.personal.email,
    profile.personal.phone,
    profile.personal.city,
    profile.personal.linkedin || profile.personal.github || profile.personal.portfolio,
    profile.headline,
    profile.summary,
    profile.experience.length,
    profile.education.length,
    profile.skills.length >= 5,
    profile.languages.length,
    profile.preferences.desired_roles.length,
    profile.preferences.salary_expectation,
  ];
  return Math.round((checks.filter(Boolean).length / checks.length) * 100);
}

function Section({ id, title, subtitle, icon, children, actions }: { id: string; title: string; subtitle?: string; icon: ReactNode; children: ReactNode; actions?: ReactNode }) {
  return (
    <Card id={id} className="scroll-mt-24">
      <CardHeader title={title} subtitle={subtitle} icon={icon} actions={actions} />
      <div className="p-5">{children}</div>
    </Card>
  );
}

function ListCard({ children, onRemove, title }: { children: ReactNode; onRemove: () => void; title: string }) {
  return (
    <div className="rounded-xl bg-slate-50/70 p-4 ring-1 ring-slate-200/70">
      <div className="mb-3 flex items-center justify-between">
        <span className="truncate text-sm font-semibold text-slate-800">{title}</span>
        <button onClick={onRemove} className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label="Remover">
          <Trash2 className="size-4" />
        </button>
      </div>
      {children}
    </div>
  );
}

function Dropzone({ onFile, loading }: { onFile: (file: File) => void; loading: boolean }) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <div
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        const file = event.dataTransfer.files[0];
        if (file) onFile(file);
      }}
      onClick={() => !loading && input.current?.click()}
      className={cx(
        "group relative flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-8 text-center transition",
        over ? "border-white bg-white/20" : "border-white/40 bg-white/10 hover:border-white/70 hover:bg-white/15",
        loading && "cursor-wait",
      )}
    >
      <input ref={input} type="file" accept=".pdf,.docx,.txt,.md" className="hidden" onChange={(event) => event.target.files?.[0] && onFile(event.target.files[0])} />
      {loading ? (
        <>
          <Spinner className="size-8 text-white" />
          <p className="mt-3 text-sm font-semibold text-white">A IA está lendo seu currículo…</p>
          <p className="mt-1 text-xs text-indigo-100">Separando experiências, formação, habilidades e contatos. Leva até 1 minuto.</p>
        </>
      ) : (
        <>
          <div className="grid size-12 place-items-center rounded-2xl bg-white/20 text-white transition group-hover:scale-105">
            <UploadCloud className="size-6" />
          </div>
          <p className="mt-3 text-sm font-semibold text-white">Arraste seu currículo aqui ou clique para escolher</p>
          <p className="mt-1 text-xs text-indigo-100">PDF, DOCX ou TXT · a IA separa tudo e preenche os campos abaixo</p>
        </>
      )}
    </div>
  );
}

export default function ProfilePage() {
  const [data, setData] = useState<ProfileResponse | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [saved, setSaved] = useState<string>("");
  const [importing, setImporting] = useState(false);
  const [imported, setImported] = useState<ImportResult | null>(null);
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const { refresh } = useStatus();

  const load = useCallback(async () => {
    try {
      const response = await api.get<ProfileResponse>("/profile");
      setData(response);
      setProfile(response.profile);
      setSaved(JSON.stringify(response.profile));
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);

  const dirty = profile !== null && JSON.stringify(profile) !== saved;
  const set = (path: Path, value: unknown) => setProfile((current) => (current ? setIn(current, path, value) : current));
  const score = useMemo(() => (profile ? completeness(profile) : 0), [profile]);

  const upload = async (file: File) => {
    setImporting(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const result = await api.upload<ImportResult>("/profile/import", form);
      setImported(result);
      setProfile(result.profile);
      toast(`Currículo lido (${result.characters} caracteres, ${usd(result.cost)}). Revise e salve.`);
    } catch (caught) {
      toast(errorText(caught), "error");
    } finally {
      setImporting(false);
    }
  };

  const save = async () => {
    if (!profile) return;
    setSaving(true);
    try {
      const response = await api.put<ProfileResponse>("/profile", { profile });
      setData(response);
      setProfile(response.profile);
      setSaved(JSON.stringify(response.profile));
      toast("Perfil salvo.");
      refresh();
    } catch (caught) {
      toast(errorText(caught), "error");
    } finally {
      setSaving(false);
    }
  };

  const useKeywords = async () => {
    if (!imported) return;
    try {
      const current = await api.get<SettingsResponse>("/settings");
      const settings = current.settings;
      settings.search.keywords = Array.from(new Set([...settings.search.keywords, ...imported.suggested_keywords]));
      settings.search.locations = Array.from(new Set([...settings.search.locations, ...imported.suggested_locations]));
      await api.put("/settings", { settings });
      toast("Palavras-chave e locais adicionados às buscas.");
      setImported({ ...imported, suggested_keywords: [], suggested_locations: [] });
      refresh();
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  };

  if (!profile || !data) {
    return (
      <div className="grid h-64 place-items-center">
        <Spinner className="size-6" />
      </div>
    );
  }
  const personal = profile.personal;
  const initials = (personal.full_name || `${personal.first_name} ${personal.last_name}`).split(" ").filter(Boolean).map((part) => part[0]).slice(0, 2).join("").toUpperCase() || "?";

  return (
    <div className="mx-auto max-w-7xl pb-24">
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="min-w-0 space-y-6">
          <Card className="overflow-hidden">
            <div className="relative bg-gradient-to-br from-indigo-600 via-violet-600 to-fuchsia-600 p-6">
              <div className="absolute -left-16 -top-16 size-56 rounded-full bg-white/10 blur-3xl" />
              <div className="relative grid gap-6 md:grid-cols-[1fr_1.2fr] md:items-center">
                <div className="text-white">
                  <Badge className="bg-white/15 text-white">
                    <Wand2 className="size-3.5" /> Preenchimento com IA
                  </Badge>
                  <h2 className="mt-3 text-2xl font-semibold tracking-tight">Seu currículo vira um perfil completo</h2>
                  <p className="mt-2 text-sm leading-relaxed text-indigo-100">
                    Envie o arquivo e a IA separa dados pessoais, experiências, formação, habilidades e idiomas. Nada é inventado: o que não estiver no currículo fica vazio para você completar.
                  </p>
                </div>
                <Dropzone onFile={upload} loading={importing} />
              </div>
            </div>
            {imported && (
              <div className="flex flex-wrap items-center gap-3 border-t border-indigo-100 bg-indigo-50/70 px-6 py-4">
                <CheckCircle2 className="size-5 text-emerald-600" />
                <p className="flex-1 text-sm text-slate-700">
                  <strong>Pronto!</strong> A IA preencheu o perfil a partir de <em>{imported.file}</em>. Revise os campos e clique em <strong>Salvar perfil</strong>.
                </p>
                {imported.suggested_keywords.length > 0 && (
                  <div className="flex w-full flex-wrap items-center gap-2">
                    <span className="text-xs font-medium text-slate-500">Buscas sugeridas:</span>
                    {imported.suggested_keywords.map((keyword) => (
                      <Badge key={keyword} tone="indigo">
                        {keyword}
                      </Badge>
                    ))}
                    <Button size="sm" variant="secondary" onClick={useKeywords}>
                      Usar nas buscas
                    </Button>
                  </div>
                )}
              </div>
            )}
          </Card>

          <Section id="pessoal" title="Dados pessoais" subtitle="Usados em todo formulário de candidatura" icon={<UserRound className="size-5" />}>
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label="Nome completo" value={personal.full_name} onChange={(value) => set(["personal", "full_name"], value)} className="sm:col-span-2" />
              <TextField label="Nome" value={personal.first_name} onChange={(value) => set(["personal", "first_name"], value)} />
              <TextField label="Sobrenome" value={personal.last_name} onChange={(value) => set(["personal", "last_name"], value)} />
              <TextField label="E-mail" type="email" value={personal.email} onChange={(value) => set(["personal", "email"], value)} />
              <div className="grid grid-cols-[90px_1fr] gap-2">
                <TextField label="DDI" value={personal.phone_country_code} onChange={(value) => set(["personal", "phone_country_code"], value)} />
                <TextField label="Telefone" value={personal.phone} onChange={(value) => set(["personal", "phone"], value)} placeholder="(19) 99999-9999" />
              </div>
              <TextField label="Cidade" value={personal.city} onChange={(value) => set(["personal", "city"], value)} />
              <div className="grid grid-cols-2 gap-2">
                <TextField label="Estado" value={personal.state} onChange={(value) => set(["personal", "state"], value)} placeholder="SP" />
                <TextField label="País" value={personal.country} onChange={(value) => set(["personal", "country"], value)} />
              </div>
              <TextField label="CEP" value={personal.postal_code} onChange={(value) => set(["personal", "postal_code"], value)} />
              <TextField label="Endereço" hint="opcional" value={personal.address} onChange={(value) => set(["personal", "address"], value)} />
              <TextField label="LinkedIn" value={personal.linkedin} onChange={(value) => set(["personal", "linkedin"], value)} placeholder="https://linkedin.com/in/..." />
              <TextField label="GitHub" value={personal.github} onChange={(value) => set(["personal", "github"], value)} />
              <TextField label="Portfólio" value={personal.portfolio} onChange={(value) => set(["personal", "portfolio"], value)} />
              <TextField label="Site" value={personal.website} onChange={(value) => set(["personal", "website"], value)} />
              <TextField label="Data de nascimento" hint="opcional" value={personal.date_of_birth} onChange={(value) => set(["personal", "date_of_birth"], value)} placeholder="AAAA-MM-DD" />
              <TextField label="Nacionalidade" value={personal.nationality} onChange={(value) => set(["personal", "nationality"], value)} />
            </div>
          </Section>

          <Section id="sobre" title="Sobre você" subtitle="Seu título e um resumo: base do currículo e das respostas abertas" icon={<Sparkles className="size-5" />}>
            <div className="space-y-4">
              <TextField label="Título profissional" value={profile.headline} onChange={(value) => set(["headline"], value)} placeholder="Ex.: Desenvolvedor Python Pleno" />
              <Field label="Resumo" hint="3 a 6 frases">
                <Textarea rows={5} value={profile.summary} onChange={(event) => set(["summary"], event.target.value)} />
              </Field>
            </div>
          </Section>

          <Section
            id="experiencia"
            title="Experiência"
            subtitle={`${data.years_of_experience} anos somados (a IA usa isso para "anos de experiência")`}
            icon={<Briefcase className="size-5" />}
            actions={
              <Button size="sm" variant="secondary" icon={<Plus className="size-4" />} onClick={() => set(["experience"], [{ company: "", title: "", location: "", start: "", end: "", description: "", highlights: [], technologies: [] }, ...profile.experience])}>
                Adicionar
              </Button>
            }
          >
            <div className="space-y-4">
              {profile.experience.length === 0 && <p className="text-sm text-slate-500">Nenhuma experiência. Envie o currículo ou adicione à mão.</p>}
              {profile.experience.map((item, index) => (
                <ListCard key={index} title={item.title ? `${item.title}${item.company ? ` · ${item.company}` : ""}` : "Nova experiência"} onRemove={() => set(["experience"], profile.experience.filter((_, other) => other !== index))}>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <TextField label="Cargo" value={item.title} onChange={(value) => set(["experience", index, "title"], value)} />
                    <TextField label="Empresa" value={item.company} onChange={(value) => set(["experience", index, "company"], value)} />
                    <TextField label="Local" value={item.location} onChange={(value) => set(["experience", index, "location"], value)} />
                    <div className="grid grid-cols-2 gap-2">
                      <TextField label="Início" value={item.start} onChange={(value) => set(["experience", index, "start"], value)} placeholder="2021-03" />
                      <TextField label="Fim" hint="vazio = atual" value={item.end} onChange={(value) => set(["experience", index, "end"], value)} placeholder="2024-01" />
                    </div>
                    <Field label="Descrição" className="sm:col-span-2">
                      <Textarea rows={2} value={item.description} onChange={(event) => set(["experience", index, "description"], event.target.value)} />
                    </Field>
                    <Field label="Conquistas" hint="uma por linha" className="sm:col-span-2">
                      <Textarea rows={3} value={item.highlights.join("\n")} onChange={(event) => set(["experience", index, "highlights"], event.target.value.split("\n"))} />
                    </Field>
                    <Field label="Tecnologias" className="sm:col-span-2">
                      <TagInput value={item.technologies} onChange={(value) => set(["experience", index, "technologies"], value)} placeholder="Python, Django, AWS…" />
                    </Field>
                  </div>
                </ListCard>
              ))}
            </div>
          </Section>

          <Section
            id="formacao"
            title="Formação"
            icon={<GraduationCap className="size-5" />}
            actions={
              <Button size="sm" variant="secondary" icon={<Plus className="size-4" />} onClick={() => set(["education"], [...profile.education, { institution: "", degree: "", field: "", start: "", end: "", status: "" }])}>
                Adicionar
              </Button>
            }
          >
            <div className="space-y-4">
              {profile.education.length === 0 && <p className="text-sm text-slate-500">Nenhuma formação cadastrada.</p>}
              {profile.education.map((item, index) => (
                <ListCard key={index} title={item.institution || "Nova formação"} onRemove={() => set(["education"], profile.education.filter((_, other) => other !== index))}>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <TextField label="Instituição" value={item.institution} onChange={(value) => set(["education", index, "institution"], value)} />
                    <TextField label="Grau" value={item.degree} onChange={(value) => set(["education", index, "degree"], value)} placeholder="Bacharelado, Tecnólogo, MBA…" />
                    <TextField label="Curso / área" value={item.field} onChange={(value) => set(["education", index, "field"], value)} />
                    <Field label="Situação">
                      <Select value={item.status} onChange={(event) => set(["education", index, "status"], event.target.value)}>
                        <option value="">—</option>
                        <option value="concluído">Concluído</option>
                        <option value="cursando">Cursando</option>
                        <option value="trancado">Trancado</option>
                      </Select>
                    </Field>
                    <TextField label="Início" value={item.start} onChange={(value) => set(["education", index, "start"], value)} />
                    <TextField label="Fim" value={item.end} onChange={(value) => set(["education", index, "end"], value)} />
                  </div>
                </ListCard>
              ))}
            </div>
          </Section>

          <Section id="habilidades" title="Habilidades e idiomas" icon={<Languages className="size-5" />}>
            <div className="space-y-5">
              <Field label="Habilidades" hint="Enter ou vírgula para adicionar">
                <TagInput value={profile.skills} onChange={(value) => set(["skills"], value)} placeholder="Python, SQL, Excel, Atendimento…" />
              </Field>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-700">Idiomas</span>
                  <Button size="sm" variant="ghost" icon={<Plus className="size-4" />} onClick={() => set(["languages"], [...profile.languages, { language: "", level: "" }])}>
                    Idioma
                  </Button>
                </div>
                <div className="space-y-2">
                  {profile.languages.map((item, index) => (
                    <div key={index} className="grid grid-cols-[1fr_1fr_auto] gap-2">
                      <Input value={item.language} placeholder="Inglês" onChange={(event) => set(["languages", index, "language"], event.target.value)} />
                      <Select value={item.level} onChange={(event) => set(["languages", index, "level"], event.target.value)}>
                        <option value="">Nível</option>
                        {["Nativo", "Fluente", "Avançado", "Intermediário", "Básico"].map((level) => (
                          <option key={level} value={level}>
                            {level}
                          </option>
                        ))}
                        {item.level && !["Nativo", "Fluente", "Avançado", "Intermediário", "Básico"].includes(item.level) && <option value={item.level}>{item.level}</option>}
                      </Select>
                      <button onClick={() => set(["languages"], profile.languages.filter((_, other) => other !== index))} className="rounded-lg px-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label="Remover idioma">
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </Section>

          <Section id="certificacoes" title="Certificações e projetos" icon={<Award className="size-5" />}>
            <div className="space-y-5">
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-700">Certificações</span>
                  <Button size="sm" variant="ghost" icon={<Plus className="size-4" />} onClick={() => set(["certifications"], [...profile.certifications, { name: "", issuer: "", year: "" }])}>
                    Certificação
                  </Button>
                </div>
                <div className="space-y-2">
                  {profile.certifications.map((item, index) => (
                    <div key={index} className="grid grid-cols-[2fr_1.4fr_80px_auto] gap-2">
                      <Input value={item.name} placeholder="Nome" onChange={(event) => set(["certifications", index, "name"], event.target.value)} />
                      <Input value={item.issuer} placeholder="Emissor" onChange={(event) => set(["certifications", index, "issuer"], event.target.value)} />
                      <Input value={item.year} placeholder="Ano" onChange={(event) => set(["certifications", index, "year"], event.target.value)} />
                      <button onClick={() => set(["certifications"], profile.certifications.filter((_, other) => other !== index))} className="rounded-lg px-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600" aria-label="Remover certificação">
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm font-medium text-slate-700">Projetos</span>
                  <Button size="sm" variant="ghost" icon={<Plus className="size-4" />} onClick={() => set(["projects"], [...profile.projects, { name: "", description: "", url: "", technologies: [] }])}>
                    Projeto
                  </Button>
                </div>
                <div className="space-y-3">
                  {profile.projects.map((item, index) => (
                    <ListCard key={index} title={item.name || "Novo projeto"} onRemove={() => set(["projects"], profile.projects.filter((_, other) => other !== index))}>
                      <div className="grid gap-3 sm:grid-cols-2">
                        <TextField label="Nome" value={item.name} onChange={(value) => set(["projects", index, "name"], value)} />
                        <TextField label="Link" value={item.url} onChange={(value) => set(["projects", index, "url"], value)} />
                        <Field label="Descrição" className="sm:col-span-2">
                          <Textarea rows={2} value={item.description} onChange={(event) => set(["projects", index, "description"], event.target.value)} />
                        </Field>
                        <Field label="Tecnologias" className="sm:col-span-2">
                          <TagInput value={item.technologies} onChange={(value) => set(["projects", index, "technologies"], value)} />
                        </Field>
                      </div>
                    </ListCard>
                  ))}
                </div>
              </div>
            </div>
          </Section>

          <Section id="preferencias" title="O que você procura" subtitle="Usado para avaliar vagas e responder perguntas de pretensão e disponibilidade" icon={<Target className="size-5" />}>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Cargos desejados" className="sm:col-span-2">
                <TagInput value={profile.preferences.desired_roles} onChange={(value) => set(["preferences", "desired_roles"], value)} placeholder="Desenvolvedor Back-end, Engenheiro de Software…" />
              </Field>
              <Field label="Senioridade">
                <Select value={profile.preferences.seniority} onChange={(event) => set(["preferences", "seniority"], event.target.value)}>
                  <option value="">—</option>
                  {["Estágio", "Júnior", "Pleno", "Sênior", "Especialista", "Liderança"].map((level) => (
                    <option key={level} value={level}>
                      {level}
                    </option>
                  ))}
                  {profile.preferences.seniority && !["Estágio", "Júnior", "Pleno", "Sênior", "Especialista", "Liderança"].includes(profile.preferences.seniority) && (
                    <option value={profile.preferences.seniority}>{profile.preferences.seniority}</option>
                  )}
                </Select>
              </Field>
              <TextField label="Pretensão salarial" value={profile.preferences.salary_expectation} onChange={(value) => set(["preferences", "salary_expectation"], value)} placeholder="R$ 9.000/mês CLT" />
              <TextField
                label="Salário mínimo mensal (R$)"
                hint="para filtrar"
                type="number"
                value={profile.preferences.salary_min_monthly_brl ?? ""}
                onChange={(value) => set(["preferences", "salary_min_monthly_brl"], value ? Number(value) : null)}
              />
              <Field label="Contratos aceitos">
                <TagInput value={profile.preferences.contract_types} onChange={(value) => set(["preferences", "contract_types"], value)} suggestions={["CLT", "PJ", "Estágio", "Temporário", "Freelancer"]} />
              </Field>
              <Field label="Modelos de trabalho" className="sm:col-span-2">
                <TagInput value={profile.preferences.work_modes} onChange={(value) => set(["preferences", "work_modes"], value)} suggestions={["remoto", "híbrido", "presencial"]} />
              </Field>
              <TextField label="Aviso prévio" value={profile.preferences.notice_period} onChange={(value) => set(["preferences", "notice_period"], value)} />
              <TextField label="Pode começar em" value={profile.preferences.available_start} onChange={(value) => set(["preferences", "available_start"], value)} />
              <TextField label="Como soube das vagas" value={profile.preferences.how_did_you_hear} onChange={(value) => set(["preferences", "how_did_you_hear"], value)} className="sm:col-span-2" />
              <Toggle checked={profile.preferences.willing_to_relocate} onChange={(value) => set(["preferences", "willing_to_relocate"], value)} label="Aceito mudar de cidade" />
              <Toggle checked={profile.preferences.willing_to_travel} onChange={(value) => set(["preferences", "willing_to_travel"], value)} label="Aceito viajar a trabalho" />
            </div>
          </Section>

          <Section id="documentos" title="Autorização e documentos" subtitle="Ficam só no seu computador. CPF e RG nunca são mostrados à IA: o robô preenche direto." icon={<IdCard className="size-5" />}>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Países onde pode trabalhar" className="sm:col-span-2">
                <TagInput value={profile.work_authorization.authorized_countries} onChange={(value) => set(["work_authorization", "authorized_countries"], value)} />
              </Field>
              <Toggle checked={profile.work_authorization.requires_sponsorship} onChange={(value) => set(["work_authorization", "requires_sponsorship"], value)} label="Preciso de patrocínio de visto" />
              <Toggle checked={profile.work_authorization.has_driver_license} onChange={(value) => set(["work_authorization", "has_driver_license"], value)} label="Tenho CNH" />
              {profile.work_authorization.has_driver_license && (
                <TextField label="Categoria da CNH" value={profile.work_authorization.driver_license_category} onChange={(value) => set(["work_authorization", "driver_license_category"], value)} />
              )}
              <TextField label="CPF" hint="a Gupy pede no cadastro" value={profile.documents.cpf} onChange={(value) => set(["documents", "cpf"], value)} />
              <TextField label="RG" value={profile.documents.rg} onChange={(value) => set(["documents", "rg"], value)} />
            </div>
          </Section>

          <Section id="diversidade" title="Diversidade (opcional)" subtitle='Em branco, o robô escolhe "Prefiro não informar" quando houver' icon={<HeartHandshake className="size-5" />}>
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label="Gênero" value={profile.diversity.gender} onChange={(value) => set(["diversity", "gender"], value)} />
              <TextField label="Raça/cor" value={profile.diversity.ethnicity} onChange={(value) => set(["diversity", "ethnicity"], value)} />
              <TextField label="Pessoa com deficiência (PcD)" value={profile.diversity.disability} onChange={(value) => set(["diversity", "disability"], value)} />
              <TextField label="LGBTQIA+" value={profile.diversity.lgbtqia} onChange={(value) => set(["diversity", "lgbtqia"], value)} />
            </div>
          </Section>

          <Section
            id="respostas"
            title="Respostas prontas"
            subtitle="Perguntas que os formulários sempre fazem. Mais respostas aprendidas ficam em Respostas."
            icon={<MessageSquareText className="size-5" />}
            actions={
              <Button size="sm" variant="secondary" icon={<ListPlus className="size-4" />} onClick={() => set(["extra_answers"], { ...profile.extra_answers, [`Nova pergunta ${Object.keys(profile.extra_answers).length + 1}`]: "" })}>
                Adicionar
              </Button>
            }
          >
            <div className="space-y-3">
              {Object.entries(profile.extra_answers).length === 0 && <p className="text-sm text-slate-500">Ex.: "Por que quer trabalhar aqui?", "Tem disponibilidade para plantões?"</p>}
              {Object.entries(profile.extra_answers).map(([question, answer], index) => (
                <div key={index} className="grid gap-2 sm:grid-cols-[1fr_1.4fr_auto]">
                  <Input
                    value={question}
                    onChange={(event) => {
                      const entries = Object.entries(profile.extra_answers);
                      entries[index] = [event.target.value, answer];
                      set(["extra_answers"], Object.fromEntries(entries));
                    }}
                  />
                  <Input value={answer} placeholder="Sua resposta" onChange={(event) => set(["extra_answers"], { ...profile.extra_answers, [question]: event.target.value })} />
                  <button
                    onClick={() => set(["extra_answers"], Object.fromEntries(Object.entries(profile.extra_answers).filter(([key]) => key !== question)))}
                    className="rounded-lg px-2 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    aria-label="Remover resposta"
                  >
                    <Trash2 className="size-4" />
                  </button>
                </div>
              ))}
            </div>
          </Section>
        </div>

        <aside className="hidden lg:block">
          <div className="sticky top-24 space-y-4">
            <Card className="p-5">
              <div className="flex items-center gap-3">
                <div className="grid size-12 place-items-center rounded-2xl bg-gradient-to-br from-indigo-500 to-fuchsia-500 text-base font-semibold text-white">{initials}</div>
                <div className="min-w-0">
                  <div className="truncate font-semibold text-slate-900">{personal.full_name || "Seu nome"}</div>
                  <div className="truncate text-xs text-slate-500">{profile.headline || "Seu título profissional"}</div>
                </div>
              </div>
              <div className="mt-5">
                <div className="mb-1.5 flex justify-between text-xs">
                  <span className="font-medium text-slate-600">Perfil completo</span>
                  <span className="tabular-nums text-slate-500">{score}%</span>
                </div>
                <div className="h-2 rounded-full bg-slate-100">
                  <div className={cx("h-2 rounded-full transition-all", score >= 80 ? "bg-emerald-500" : score >= 50 ? "bg-indigo-500" : "bg-amber-500")} style={{ width: `${score}%` }} />
                </div>
              </div>
              {data.warnings.length > 0 && (
                <ul className="mt-4 space-y-2">
                  {data.warnings.map((warning) => (
                    <li key={warning} className="flex gap-2 text-xs leading-relaxed text-amber-800">
                      <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-amber-500" /> {warning}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card className="p-2">
              <nav className="space-y-0.5">
                {SECTIONS.map(({ id, label, icon: Icon }) => (
                  <a key={id} href={`#${id}`} className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-50 hover:text-slate-900">
                    <Icon className="size-4 text-slate-400" /> {label}
                  </a>
                ))}
              </nav>
            </Card>
            <p className="flex items-start gap-2 px-2 text-xs leading-relaxed text-slate-500">
              <Settings2 className="mt-0.5 size-3.5 shrink-0" /> O perfil fica no arquivo profile.yaml da sua pasta de trabalho. Nada é enviado a ninguém além da IA, na hora de preencher.
            </p>
          </div>
        </aside>
      </div>

      <div className={cx("fixed inset-x-0 bottom-0 z-30 transition-transform lg:left-64", dirty ? "translate-y-0" : "translate-y-full")}>
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 border-t border-slate-200 bg-white/95 px-6 py-3 shadow-[0_-8px_24px_rgba(15,23,42,0.06)] backdrop-blur sm:rounded-t-2xl sm:border-x">
          <span className="flex items-center gap-2 text-sm text-slate-600">
            <FileUp className="size-4 text-indigo-500" /> Alterações não salvas
          </span>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={() => setProfile(JSON.parse(saved))}>
              Descartar
            </Button>
            <Button icon={<Save className="size-4" />} onClick={save} loading={saving}>
              Salvar perfil
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
