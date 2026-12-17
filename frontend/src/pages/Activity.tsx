import { useCallback, useEffect, useRef, useState } from "react";
import { Activity as ActivityIcon, CircleStop, Loader2, Terminal } from "lucide-react";
import { api, type TaskRun } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { ago, cx, when } from "../lib/format";
import { Badge, Button, Card, EmptyState, useInterval } from "../components/ui";

const STATUS: Record<TaskRun["status"], { text: string; tone: "slate" | "indigo" | "emerald" | "rose" | "amber" }> = {
  queued: { text: "Na fila", tone: "slate" },
  running: { text: "Rodando", tone: "indigo" },
  done: { text: "Concluída", tone: "emerald" },
  failed: { text: "Falhou", tone: "rose" },
  cancelled: { text: "Parada", tone: "amber" },
};

export default function ActivityPage() {
  const [runs, setRuns] = useState<TaskRun[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [lines, setLines] = useState<string[]>([]);
  const [detail, setDetail] = useState<TaskRun | null>(null);
  const next = useRef(0);
  const box = useRef<HTMLDivElement>(null);
  const { status } = useStatus();
  const toast = useToast();

  const loadRuns = useCallback(async () => {
    try {
      const data = await api.get<TaskRun[]>("/tasks");
      setRuns(data);
      setSelected((current) => current ?? data[0]?.id ?? null);
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [toast]);
  useEffect(() => {
    loadRuns();
  }, [loadRuns, status?.current?.id, status?.busy]);

  useEffect(() => {
    next.current = 0;
    setLines([]);
    setDetail(null);
  }, [selected]);

  const poll = useCallback(async () => {
    if (!selected) return;
    try {
      const data = await api.get<TaskRun>(`/tasks/${selected}?since=${next.current}`);
      setDetail(data);
      if (data.lines?.length) setLines((current) => [...current, ...data.lines!].slice(-3000));
      next.current = data.next ?? next.current;
    } catch {
      /* a tarefa saiu da lista */
    }
  }, [selected]);
  useEffect(() => {
    poll();
  }, [poll]);
  const live = detail && (detail.status === "running" || detail.status === "queued");
  useInterval(poll, live ? 1200 : null);
  useInterval(loadRuns, status?.busy ? 3000 : null);
  useEffect(() => {
    const element = box.current;
    if (element && element.scrollHeight - element.scrollTop - element.clientHeight < 120) element.scrollTop = element.scrollHeight;
  }, [lines]);

  if (!runs.length) {
    return (
      <Card className="mx-auto max-w-4xl">
        <EmptyState icon={<ActivityIcon className="size-6" />} title="Nada rodou ainda nesta sessão">
          Quando você buscar, avaliar ou se candidatar, cada passo do robô aparece aqui em tempo real.
        </EmptyState>
      </Card>
    );
  }

  return (
    <div className="mx-auto grid max-w-7xl gap-5 lg:grid-cols-[320px_1fr]">
      <Card className="h-fit overflow-hidden">
        <ul className="divide-y divide-slate-100">
          {runs.map((run) => (
            <li key={run.id}>
              <button onClick={() => setSelected(run.id)} className={cx("w-full px-4 py-3 text-left transition", selected === run.id ? "bg-indigo-50/70" : "hover:bg-slate-50")}>
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-sm font-semibold text-slate-800">
                    {run.status === "running" && <Loader2 className="size-3.5 animate-spin text-indigo-500" />}
                    {run.label}
                  </span>
                  <Badge tone={STATUS[run.status].tone}>{STATUS[run.status].text}</Badge>
                </div>
                <p className="mt-0.5 text-xs text-slate-500">
                  {run.origin === "monitor" ? "Monitor" : "Você"} · {ago(run.created_at)}
                </p>
                {run.last_line && <p className="mt-1 truncate font-mono text-[11px] text-slate-400">{run.last_line.replace(/^\d\d:\d\d:\d\d\s+/, "")}</p>}
              </button>
            </li>
          ))}
        </ul>
      </Card>
      <Card className="flex min-h-[480px] flex-col overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <div>
            <h3 className="flex items-center gap-2 font-semibold text-slate-900">
              <Terminal className="size-4 text-slate-400" /> {detail?.label ?? "…"}
            </h3>
            <p className="text-xs text-slate-500">
              {detail?.started_at ? `Começou ${when(detail.started_at)}` : "Esperando a vez na fila"}
              {detail?.finished_at ? ` · terminou ${when(detail.finished_at)}` : ""}
            </p>
          </div>
          {live && (
            <Button
              size="sm"
              variant="secondary"
              icon={<CircleStop className="size-4 text-rose-500" />}
              onClick={async () => {
                await api.post(`/tasks/${selected}/cancel`);
                toast("Parando depois do passo atual…", "info");
              }}
            >
              Parar
            </Button>
          )}
        </div>
        {detail?.error && <div className="bg-rose-50 px-5 py-2.5 text-sm text-rose-700">{detail.error}</div>}
        <div ref={box} className="scrollbar-thin flex-1 overflow-y-auto bg-slate-950 px-5 py-4 font-mono text-[12.5px] leading-relaxed text-slate-300" style={{ maxHeight: "calc(100vh - 260px)" }}>
          {lines.map((line, index) => {
            const [time, ...rest] = line.split("  ");
            const text = rest.join("  ");
            return (
              <div key={index} className={cx("whitespace-pre-wrap", text.startsWith("!") || text.startsWith("Erro") ? "text-amber-300" : text.startsWith("—") ? "mt-2 font-semibold text-indigo-300" : text.includes("→") ? "text-emerald-300" : "")}>
                <span className="mr-3 select-none text-slate-600">{time}</span>
                {text}
              </div>
            );
          })}
          {live && <div className="mt-1 h-4 w-2 animate-pulse bg-slate-500" />}
        </div>
      </Card>
    </div>
  );
}
