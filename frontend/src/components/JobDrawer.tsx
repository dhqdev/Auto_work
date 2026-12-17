import { useCallback, useEffect, useState } from "react";
import { Ban, Check, ExternalLink, FileText, Mail, Play, Send, Sparkles, X, XCircle, CheckCircle2, MapPin, Building2, Wallet } from "lucide-react";
import { api, fileUrl, type JobDetail } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { ago, sourceLabel, usd, when } from "../lib/format";
import { Badge, Button, Drawer, ScoreBadge, Spinner, StatusPill, Tabs, Textarea } from "./ui";

type Tab = "descricao" | "avaliacao" | "documentos" | "historico";

export function JobDrawer({ jobId, onClose, onChanged }: { jobId: string | null; onClose: () => void; onChanged: () => void }) {
  const [job, setJob] = useState<JobDetail | null>(null);
  const [tab, setTab] = useState<Tab>("descricao");
  const [notes, setNotes] = useState("");
  const { startTask, status } = useStatus();
  const toast = useToast();
  const load = useCallback(async () => {
    if (!jobId) return;
    try {
      const data = await api.get<JobDetail>(`/job?id=${encodeURIComponent(jobId)}`);
      setJob(data);
      setNotes(data.notes);
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [jobId, toast]);
  useEffect(() => {
    setJob(null);
    setTab("descricao");
    load();
  }, [load]);
  useEffect(() => {
    if (jobId && status?.current === null) load();
  }, [status?.current, jobId, load]);

  const setStatus = async (value: string) => {
    if (!job) return;
    await api.post("/jobs/status", { ids: [job.id], status: value });
    toast(value === "approved" ? "Vaga na fila de candidatura." : "Vaga ignorada.");
    load();
    onChanged();
  };

  return (
    <Drawer open={Boolean(jobId)} onClose={onClose}>
      {!job ? (
        <div className="grid flex-1 place-items-center">
          <Spinner className="size-6" />
        </div>
      ) : (
        <>
          <div className="border-b border-slate-100 px-6 pb-4 pt-5">
            <div className="flex items-start gap-4">
              <ScoreBadge score={job.score} size="lg" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusPill status={job.status} />
                  <Badge tone="indigo">{sourceLabel(job.source)}</Badge>
                  {job.apply_email && (
                    <Badge tone="violet">
                      <Mail className="size-3" /> por e-mail
                    </Badge>
                  )}
                </div>
                <h2 className="mt-2 text-lg font-semibold leading-snug text-slate-900">{job.title}</h2>
                <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-500">
                  <span className="inline-flex items-center gap-1.5">
                    <Building2 className="size-4" /> {job.company}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <MapPin className="size-4" /> {job.location || (job.remote ? "Remoto" : "Não informado")}
                    {job.remote && job.region ? ` (${job.region})` : ""}
                  </span>
                  {job.salary && (
                    <span className="inline-flex items-center gap-1.5">
                      <Wallet className="size-4" /> {job.salary}
                    </span>
                  )}
                </div>
              </div>
              <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100" aria-label="Fechar">
                <X className="size-5" />
              </button>
            </div>
            {job.status_reason && <p className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">{job.status_reason}</p>}
            <div className="mt-4 flex flex-wrap gap-2">
              {job.status !== "approved" && (
                <Button size="sm" icon={<Check className="size-4" />} onClick={() => setStatus("approved")}>
                  Aprovar
                </Button>
              )}
              <Button size="sm" variant="success" icon={<Play className="size-4" />} onClick={() => startTask("apply", { job_ids: [job.id] })}>
                Candidatar agora
              </Button>
              <Button size="sm" variant="secondary" icon={<Sparkles className="size-4" />} onClick={() => startTask("documents", { job_id: job.id, force: true })}>
                Gerar currículo e carta
              </Button>
              {job.status !== "skipped" && (
                <Button size="sm" variant="ghost" icon={<Ban className="size-4" />} onClick={() => setStatus("skipped")}>
                  Ignorar
                </Button>
              )}
              <a href={job.url} target="_blank" rel="noreferrer" className="ml-auto">
                <Button size="sm" variant="ghost" icon={<ExternalLink className="size-4" />}>
                  Abrir vaga
                </Button>
              </a>
            </div>
          </div>
          <div className="px-6 pt-4">
            <Tabs<Tab>
              value={tab}
              onChange={setTab}
              items={[
                { value: "descricao", label: "Descrição" },
                { value: "avaliacao", label: "Avaliação da IA" },
                { value: "documentos", label: "Documentos" },
                { value: "historico", label: "Histórico", count: job.applications.length },
              ]}
            />
          </div>
          <div className="scrollbar-thin flex-1 overflow-y-auto px-6 py-5">
            {tab === "descricao" && (
              <div>
                <p className="prose-job text-sm text-slate-700">{job.description || "Sem descrição."}</p>
                <div className="mt-6">
                  <label className="mb-1.5 block text-sm font-medium text-slate-700">Suas anotações</label>
                  <Textarea value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Ex.: falar com fulano, salário combinado..." />
                  <Button
                    size="sm"
                    variant="secondary"
                    className="mt-2"
                    onClick={async () => {
                      await api.post("/jobs/notes", { id: job.id, notes });
                      toast("Anotação salva.");
                    }}
                  >
                    Salvar anotação
                  </Button>
                </div>
              </div>
            )}
            {tab === "avaliacao" && (
              <div className="space-y-5">
                {job.score === null ? (
                  <p className="text-sm text-slate-500">Esta vaga ainda não foi avaliada. Use "Avaliar com IA" na lista de vagas.</p>
                ) : (
                  <>
                    {job.score_details.verdict && <p className="text-sm font-medium text-slate-800">{String(job.score_details.verdict)}</p>}
                    <div>
                      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-emerald-700">Por que combina</h4>
                      <ul className="space-y-1.5">
                        {(job.score_details.reasons ?? []).map((reason) => (
                          <li key={reason} className="flex gap-2 text-sm text-slate-700">
                            <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-500" /> {reason}
                          </li>
                        ))}
                      </ul>
                    </div>
                    {(job.score_details.missing ?? []).length > 0 && (
                      <div>
                        <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-amber-700">O que falta</h4>
                        <ul className="space-y-1.5">
                          {(job.score_details.missing ?? []).map((item) => (
                            <li key={item} className="flex gap-2 text-sm text-slate-700">
                              <XCircle className="mt-0.5 size-4 shrink-0 text-amber-500" /> {item}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}
            {tab === "documentos" && (
              <div className="space-y-3">
                {job.documents.resume ? (
                  <>
                    <a href={fileUrl(job.documents.resume)} target="_blank" rel="noreferrer" className="flex items-center gap-3 rounded-xl p-3 ring-1 ring-slate-200 hover:bg-slate-50">
                      <FileText className="size-5 text-indigo-500" />
                      <span className="flex-1 text-sm font-medium text-slate-800">Currículo sob medida (PDF)</span>
                      <ExternalLink className="size-4 text-slate-400" />
                    </a>
                    {job.documents.cover_letter && (
                      <a href={fileUrl(job.documents.cover_letter)} target="_blank" rel="noreferrer" className="flex items-center gap-3 rounded-xl p-3 ring-1 ring-slate-200 hover:bg-slate-50">
                        <FileText className="size-5 text-violet-500" />
                        <span className="flex-1 text-sm font-medium text-slate-800">Carta de apresentação (PDF)</span>
                        <ExternalLink className="size-4 text-slate-400" />
                      </a>
                    )}
                    {job.documents.cover_letter_text && <p className="prose-job rounded-xl bg-slate-50 p-4 text-sm text-slate-700">{job.documents.cover_letter_text}</p>}
                  </>
                ) : (
                  <p className="text-sm text-slate-500">Os documentos são gerados na hora da candidatura, ou agora pelo botão "Gerar currículo e carta".</p>
                )}
              </div>
            )}
            {tab === "historico" && (
              <div className="space-y-4">
                {job.applications.length === 0 && <p className="text-sm text-slate-500">Nenhuma tentativa de candidatura ainda.</p>}
                {job.applications.map((application) => (
                  <div key={application.id} className="rounded-xl ring-1 ring-slate-200">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
                      <div className="flex items-center gap-2">
                        <StatusPill status={application.status} />
                        <span className="text-xs text-slate-500">
                          #{application.id} · {when(application.started_at)} · modo {application.mode} · {application.steps} passos · {usd(application.cost_usd)}
                        </span>
                      </div>
                    </div>
                    <div className="space-y-3 px-4 py-3 text-sm">
                      {application.reason && <p className="text-slate-700">{application.reason}</p>}
                      {application.evidence && <p className="rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-800">{application.evidence}</p>}
                      {application.fields.length > 0 && (
                        <details>
                          <summary className="cursor-pointer text-xs font-medium text-indigo-600">O que a IA respondeu ({application.fields.length})</summary>
                          <dl className="mt-2 divide-y divide-slate-100 rounded-lg bg-slate-50">
                            {application.fields.map((field, index) => (
                              <div key={index} className="grid grid-cols-5 gap-3 px-3 py-2 text-xs">
                                <dt className="col-span-2 text-slate-500">{field.question}</dt>
                                <dd className="col-span-3 whitespace-pre-wrap text-slate-800">{field.answer}</dd>
                              </div>
                            ))}
                          </dl>
                        </details>
                      )}
                      {application.screenshot && (
                        <a href={fileUrl(application.screenshot)} target="_blank" rel="noreferrer">
                          <img src={fileUrl(application.screenshot)} alt="Print da tela final" className="mt-1 max-h-64 rounded-lg ring-1 ring-slate-200" />
                        </a>
                      )}
                    </div>
                  </div>
                ))}
                {job.events.length > 0 && (
                  <div>
                    <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Linha do tempo</h4>
                    <ol className="space-y-1.5 border-l border-slate-200 pl-4">
                      {job.events.map((event, index) => (
                        <li key={index} className="text-xs text-slate-600">
                          <span className="text-slate-400">{ago(event.at)}</span> · {event.message}
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>
            )}
          </div>
          <div className="border-t border-slate-100 px-6 py-3 text-xs text-slate-400">
            <Send className="mr-1 inline size-3.5" /> Encontrada {ago(job.found_at)} · {job.id}
          </div>
        </>
      )}
    </Drawer>
  );
}
