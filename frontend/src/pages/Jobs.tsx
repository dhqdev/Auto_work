import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Ban, Check, ChevronLeft, ChevronRight, Inbox, Mail, Play, Plus, Search, Sparkles } from "lucide-react";
import { api, type JobList } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { ago, cx, sourceLabel } from "../lib/format";
import { Badge, Button, Card, EmptyState, Input, Modal, ScoreBadge, Select, StatusPill, Tabs, Textarea, TextField, useDebounced } from "../components/ui";
import { JobDrawer } from "../components/JobDrawer";

const TABS = [
  { value: "ativas", label: "Ativas" },
  { value: "avaliadas", label: "Para aprovar" },
  { value: "fila", label: "Na fila" },
  { value: "novas", label: "Novas" },
  { value: "enviadas", label: "Enviadas" },
  { value: "problemas", label: "Precisam de você" },
  { value: "teste", label: "Testes" },
  { value: "descartadas", label: "Descartadas" },
  { value: "todas", label: "Todas" },
];
const PAGE = 50;

export default function Jobs() {
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState(params.get("filtro") || "ativas");
  const [query, setQuery] = useState("");
  const [source, setSource] = useState("");
  const [minScore, setMinScore] = useState("");
  const [order, setOrder] = useState("score");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<JobList | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [adding, setAdding] = useState(false);
  const { startTask, refresh, status } = useStatus();
  const toast = useToast();
  const search = useDebounced(query);
  const open = params.get("vaga");

  const load = useCallback(async () => {
    const query = new URLSearchParams({ filtro: tab, q: search, source, order, limit: String(PAGE), offset: String(offset) });
    if (minScore) query.set("min_score", minScore);
    try {
      setData(await api.get<JobList>(`/jobs?${query}`));
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [tab, search, source, minScore, order, offset, toast]);
  useEffect(() => {
    load();
  }, [load, status?.total_jobs, status?.current?.id]);
  useEffect(() => {
    setOffset(0);
    setSelected(new Set());
  }, [tab, search, source, minScore, order]);

  const bulk = async (value: string) => {
    const ids = [...selected];
    const result = await api.post<{ changed: number }>("/jobs/status", { ids, status: value });
    toast(value === "approved" ? `${result.changed} vagas na fila de candidatura.` : `${result.changed} vagas ignoradas.`);
    setSelected(new Set());
    load();
    refresh();
  };
  const toggle = (id: string) =>
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const jobs = data?.jobs ?? [];
  const allSelected = jobs.length > 0 && jobs.every((job) => selected.has(job.id));

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs value={tab} onChange={(value) => { setTab(value); setParams({}); }} items={TABS.map((item) => ({ ...item, count: data?.tabs[item.value] }))} />
        <div className="flex gap-2">
          <Button variant="secondary" icon={<Sparkles className="size-4" />} onClick={() => startTask("score")}>
            Avaliar novas com IA
          </Button>
          <Button variant="secondary" icon={<Plus className="size-4" />} onClick={() => setAdding(true)}>
            Adicionar vaga
          </Button>
          <Button variant="success" icon={<Play className="size-4" />} onClick={() => startTask("apply")} disabled={!status?.counts.approved}>
            Candidatar à fila ({status?.counts.approved ?? 0})
          </Button>
        </div>
      </div>

      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-slate-100 px-4 py-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
            <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar por cargo, empresa ou local" className="pl-9" />
          </div>
          <Select value={source} onChange={(event) => setSource(event.target.value)} className="w-auto">
            <option value="">Todas as fontes</option>
            {Object.entries(data?.sources ?? {}).map(([name, count]) => (
              <option key={name} value={name}>
                {sourceLabel(name)} ({count})
              </option>
            ))}
          </Select>
          <Select value={minScore} onChange={(event) => setMinScore(event.target.value)} className="w-auto">
            <option value="">Qualquer nota</option>
            <option value="50">Nota 50+</option>
            <option value="65">Nota 65+</option>
            <option value="80">Nota 80+</option>
          </Select>
          <Select value={order} onChange={(event) => setOrder(event.target.value)} className="w-auto">
            <option value="score">Maior nota</option>
            <option value="recent">Mais recentes</option>
            <option value="updated">Atualizadas</option>
          </Select>
        </div>
        {selected.size > 0 && (
          <div className="flex flex-wrap items-center gap-2 border-b border-indigo-100 bg-indigo-50/60 px-4 py-2.5 text-sm">
            <span className="font-medium text-indigo-900">{selected.size} selecionadas</span>
            <Button size="sm" icon={<Check className="size-4" />} onClick={() => bulk("approved")}>
              Aprovar
            </Button>
            <Button size="sm" variant="success" icon={<Play className="size-4" />} onClick={() => { startTask("apply", { job_ids: [...selected] }); setSelected(new Set()); }}>
              Candidatar agora
            </Button>
            <Button size="sm" variant="secondary" icon={<Ban className="size-4" />} onClick={() => bulk("skipped")}>
              Ignorar
            </Button>
            <button className="ml-auto text-xs text-slate-500 hover:text-slate-800" onClick={() => setSelected(new Set())}>
              Limpar seleção
            </button>
          </div>
        )}
        {data && jobs.length === 0 ? (
          <EmptyState icon={<Inbox className="size-6" />} title="Nenhuma vaga aqui" action={<Button onClick={() => startTask("cycle", { apply: false })}>Buscar vagas agora</Button>}>
            Mude o filtro ou rode uma busca. As fontes e palavras-chave ficam em Fontes e monitor.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-500">
                <tr className="border-b border-slate-100">
                  <th className="w-10 px-4 py-2.5">
                    <input type="checkbox" checked={allSelected} onChange={() => setSelected(allSelected ? new Set() : new Set(jobs.map((job) => job.id)))} className="size-4 rounded border-slate-300 text-indigo-600" aria-label="Selecionar todas" />
                  </th>
                  <th className="w-14 py-2.5 font-medium">Nota</th>
                  <th className="py-2.5 font-medium">Vaga</th>
                  <th className="py-2.5 font-medium">Local</th>
                  <th className="py-2.5 font-medium">Fonte</th>
                  <th className="py-2.5 font-medium">Status</th>
                  <th className="px-4 py-2.5 text-right font-medium">Encontrada</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!data &&
                  Array.from({ length: 6 }).map((_, index) => (
                    <tr key={index}>
                      <td colSpan={7} className="px-4 py-4">
                        <div className="h-5 animate-pulse rounded bg-slate-100" />
                      </td>
                    </tr>
                  ))}
                {jobs.map((job) => (
                  <tr key={job.id} className={cx("group cursor-pointer transition hover:bg-slate-50/80", selected.has(job.id) && "bg-indigo-50/40")} onClick={() => setParams({ filtro: tab, vaga: job.id })}>
                    <td className="px-4 py-3" onClick={(event) => event.stopPropagation()}>
                      <input type="checkbox" checked={selected.has(job.id)} onChange={() => toggle(job.id)} className="size-4 rounded border-slate-300 text-indigo-600" aria-label={`Selecionar ${job.title}`} />
                    </td>
                    <td className="py-3">
                      <ScoreBadge score={job.score} />
                    </td>
                    <td className="max-w-[360px] py-3 pr-4">
                      <div className="truncate font-semibold text-slate-900 group-hover:text-indigo-600">{job.title}</div>
                      <div className="flex items-center gap-1.5 truncate text-xs text-slate-500">
                        {job.company}
                        {job.apply_email && <Mail className="size-3.5 text-violet-500" aria-label="candidatura por e-mail" />}
                        {job.verdict && <span className="truncate text-slate-400">· {job.verdict}</span>}
                      </div>
                    </td>
                    <td className="max-w-[180px] truncate py-3 pr-4 text-slate-600">{job.location || (job.remote ? "Remoto" : "—")}</td>
                    <td className="py-3 pr-4">
                      <Badge>{sourceLabel(job.source)}</Badge>
                    </td>
                    <td className="py-3 pr-4">
                      <StatusPill status={job.status} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right text-xs text-slate-500">{ago(job.found_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && data.total > PAGE && (
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-sm text-slate-500">
            <span>
              {offset + 1}–{Math.min(offset + PAGE, data.total)} de {data.total}
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))} icon={<ChevronLeft className="size-4" />}>
                Anteriores
              </Button>
              <Button size="sm" variant="secondary" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>
                Próximas <ChevronRight className="size-4" />
              </Button>
            </div>
          </div>
        )}
      </Card>
      <JobDrawer jobId={open} onClose={() => setParams({ filtro: tab })} onChanged={() => { load(); refresh(); }} />
      <AddJob open={adding} onClose={() => setAdding(false)} onAdded={() => { load(); refresh(); }} />
    </div>
  );
}

function AddJob({ open, onClose, onAdded }: { open: boolean; onClose: () => void; onAdded: () => void }) {
  const [form, setForm] = useState({ url: "", title: "", company: "", description: "" });
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const save = async () => {
    setSaving(true);
    try {
      await api.post("/jobs/manual", form);
      toast("Vaga adicionada e colocada na fila.");
      setForm({ url: "", title: "", company: "", description: "" });
      onAdded();
      onClose();
    } catch (caught) {
      toast(errorText(caught), "error");
    } finally {
      setSaving(false);
    }
  };
  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Adicionar uma vaga que você achou"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button onClick={save} loading={saving} disabled={!form.url}>
            Adicionar à fila
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <TextField label="Link da vaga" value={form.url} onChange={(url) => setForm({ ...form, url })} placeholder="https://empresa.gupy.io/jobs/123" />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Cargo" value={form.title} onChange={(title) => setForm({ ...form, title })} />
          <TextField label="Empresa" value={form.company} onChange={(company) => setForm({ ...form, company })} />
        </div>
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-700">
            Texto da vaga <span className="font-normal text-slate-400">ajuda a adaptar o currículo</span>
          </label>
          <Textarea value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} rows={5} />
        </div>
      </div>
    </Modal>
  );
}
