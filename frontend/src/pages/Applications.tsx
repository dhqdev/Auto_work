import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ExternalLink, FileText, Image as ImageIcon, Send } from "lucide-react";
import { api, fileUrl, type Application } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { cx, usd, when } from "../lib/format";
import { Card, EmptyState, StatusPill, Tabs } from "../components/ui";

const FILTERS = [
  { value: "todas", label: "Todas", statuses: [] as string[] },
  { value: "enviadas", label: "Enviadas", statuses: ["submitted", "unconfirmed"] },
  { value: "problemas", label: "Precisam de você", statuses: ["blocked", "failed"] },
  { value: "teste", label: "Testes", statuses: ["dry_run"] },
  { value: "outras", label: "Puladas", statuses: ["skipped", "closed"] },
];

export default function Applications() {
  const [rows, setRows] = useState<Application[] | null>(null);
  const [filter, setFilter] = useState("todas");
  const [open, setOpen] = useState<number | null>(null);
  const { status } = useStatus();
  const toast = useToast();
  const load = useCallback(async () => {
    try {
      setRows(await api.get<Application[]>("/applications?limit=500"));
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load, status?.current?.id]);
  const statuses = FILTERS.find((item) => item.value === filter)?.statuses ?? [];
  const shown = useMemo(() => (rows ?? []).filter((row) => !statuses.length || statuses.includes(row.status)), [rows, statuses]);
  const counts = useMemo(
    () => Object.fromEntries(FILTERS.map((item) => [item.value, (rows ?? []).filter((row) => !item.statuses.length || item.statuses.includes(row.status)).length])),
    [rows],
  );
  const cost = (rows ?? []).reduce((sum, row) => sum + row.cost_usd, 0);

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs value={filter} onChange={setFilter} items={FILTERS.map((item) => ({ value: item.value, label: item.label, count: counts[item.value] }))} />
        <span className="text-sm text-slate-500">Gasto com IA: {usd(cost)}</span>
      </div>
      <Card>
        {rows && shown.length === 0 ? (
          <EmptyState icon={<Send className="size-6" />} title="Nenhuma candidatura aqui">
            Aprove vagas na tela Vagas e clique em Candidatar. Cada tentativa fica registrada aqui com as respostas e um print da tela final.
          </EmptyState>
        ) : (
          <ul className="divide-y divide-slate-100">
            {shown.map((row) => (
              <li key={row.id}>
                <button onClick={() => setOpen(open === row.id ? null : row.id)} className="flex w-full items-center gap-4 px-5 py-4 text-left hover:bg-slate-50/70">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate font-semibold text-slate-900">{row.title}</span>
                      <StatusPill status={row.status} />
                    </div>
                    <p className="mt-0.5 truncate text-sm text-slate-500">
                      {row.company} · {when(row.started_at)} · modo {row.mode === "review" ? "revisão" : row.mode === "auto" ? "automático" : "teste"}
                    </p>
                    {(row.evidence || row.reason) && <p className="mt-1 truncate text-xs text-slate-500">{row.evidence || row.reason}</p>}
                  </div>
                  <span className="hidden text-xs tabular-nums text-slate-400 sm:block">{usd(row.cost_usd)}</span>
                  <ChevronDown className={cx("size-4 text-slate-400 transition", open === row.id && "rotate-180")} />
                </button>
                {open === row.id && (
                  <div className="grid gap-5 border-t border-slate-100 bg-slate-50/50 px-5 py-4 md:grid-cols-[1.4fr_1fr]">
                    <div>
                      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">O que foi respondido ({row.fields.length})</h4>
                      {row.fields.length === 0 ? (
                        <p className="text-sm text-slate-500">Nenhum campo registrado.</p>
                      ) : (
                        <dl className="divide-y divide-slate-100 overflow-hidden rounded-xl bg-white ring-1 ring-slate-200">
                          {row.fields.map((field, index) => (
                            <div key={index} className="grid grid-cols-5 gap-3 px-3 py-2 text-sm">
                              <dt className="col-span-2 text-slate-500">{field.question}</dt>
                              <dd className="col-span-3 whitespace-pre-wrap text-slate-800">{field.answer}</dd>
                            </div>
                          ))}
                        </dl>
                      )}
                      {row.summary && <p className="mt-3 text-sm text-slate-600">{row.summary}</p>}
                    </div>
                    <div className="space-y-3">
                      {row.screenshot && (
                        <a href={fileUrl(row.screenshot)} target="_blank" rel="noreferrer" className="block">
                          <img src={fileUrl(row.screenshot)} alt="Print da tela final" className="w-full rounded-xl ring-1 ring-slate-200" />
                        </a>
                      )}
                      <div className="flex flex-wrap gap-2 text-sm">
                        {row.resume_path && (
                          <a href={fileUrl(row.resume_path)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">
                            <FileText className="size-4 text-indigo-500" /> Currículo
                          </a>
                        )}
                        {row.cover_letter_path && (
                          <a href={fileUrl(row.cover_letter_path)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">
                            <FileText className="size-4 text-violet-500" /> Carta
                          </a>
                        )}
                        {row.screenshot && (
                          <a href={fileUrl(row.screenshot)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">
                            <ImageIcon className="size-4 text-slate-500" /> Print
                          </a>
                        )}
                        <a href={row.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50">
                          <ExternalLink className="size-4 text-slate-500" /> Vaga
                        </a>
                        <Link to={`/vagas?filtro=todas&vaga=${encodeURIComponent(row.job_id)}`} className="inline-flex items-center rounded-lg px-3 py-1.5 font-medium text-indigo-600 hover:bg-indigo-50">
                          Detalhes
                        </Link>
                      </div>
                      <p className="text-xs text-slate-400">
                        {row.steps} passos da IA · {usd(row.cost_usd)} · candidatura #{row.id}
                      </p>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
