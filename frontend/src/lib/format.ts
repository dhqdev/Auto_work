export const SOURCE_LABELS: Record<string, string> = {
  gupy: "Gupy",
  remotive: "Remotive",
  himalayas: "Himalayas",
  jobicy: "Jobicy",
  arbeitnow: "Arbeitnow",
  remoteok: "RemoteOK",
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  workable: "Workable",
  smartrecruiters: "SmartRecruiters",
  recruitee: "Recruitee",
  linkedin: "LinkedIn",
  indeed: "Indeed",
  empregacampinas: "Emprega Campinas",
  vagascom: "Vagas.com",
  infojobs: "InfoJobs",
  catho: "Catho",
  manual: "Adicionada por você",
};

export const sourceLabel = (name: string) => SOURCE_LABELS[name] ?? name;

export const STATUS_STYLE: Record<string, string> = {
  new: "bg-slate-100 text-slate-700 ring-slate-200",
  filtered: "bg-zinc-100 text-zinc-500 ring-zinc-200",
  scored: "bg-sky-50 text-sky-700 ring-sky-200",
  approved: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  skipped: "bg-zinc-100 text-zinc-500 ring-zinc-200",
  applying: "bg-amber-50 text-amber-700 ring-amber-200",
  submitted: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  unconfirmed: "bg-teal-50 text-teal-700 ring-teal-200",
  blocked: "bg-orange-50 text-orange-700 ring-orange-200",
  failed: "bg-rose-50 text-rose-700 ring-rose-200",
  dry_run: "bg-violet-50 text-violet-700 ring-violet-200",
  closed: "bg-zinc-100 text-zinc-500 ring-zinc-200",
  running: "bg-amber-50 text-amber-700 ring-amber-200",
};

export const STATUS_TEXT: Record<string, string> = {
  new: "Nova",
  filtered: "Descartada",
  scored: "Avaliada",
  approved: "Na fila",
  skipped: "Ignorada",
  applying: "Candidatando",
  submitted: "Enviada",
  unconfirmed: "Enviada (sem confirmação)",
  blocked: "Precisa de você",
  failed: "Falhou",
  dry_run: "Teste",
  closed: "Encerrada",
  running: "Em andamento",
};

const dateTime = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
const dateOnly = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short" });

export function when(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return dateTime.format(date);
}

export function day(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value.length === 10 ? `${value}T12:00:00` : value);
  return Number.isNaN(date.getTime()) ? value : dateOnly.format(date);
}

export function ago(value?: string | null): string {
  if (!value) return "";
  const seconds = (Date.now() - new Date(value).getTime()) / 1000;
  if (Number.isNaN(seconds)) return "";
  const future = seconds < 0;
  const abs = Math.abs(seconds);
  const text =
    abs < 60 ? "menos de 1 min" : abs < 3600 ? `${Math.round(abs / 60)} min` : abs < 86400 ? `${Math.round(abs / 3600)} h` : `${Math.round(abs / 86400)} d`;
  return future ? `em ${text}` : `há ${text}`;
}

export const usd = (value: number) => `US$ ${value.toFixed(value < 1 ? 3 : 2)}`;

export const MODE_TEXT: Record<string, string> = {
  review: "Revisão: pergunta antes de enviar",
  auto: "Automático: envia sozinho",
  dry_run: "Teste: preenche e não envia",
};

export function cx(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}
