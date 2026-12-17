import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Briefcase, CheckCircle2, Circle, Clock, Inbox, KeyRound, ListChecks, Radar, Send, Sparkles, UserRound, Zap } from "lucide-react";
import { api, type Application, type JobList, type Stats } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { ago, cx, MODE_TEXT, sourceLabel, usd, when } from "../lib/format";
import { Badge, Button, Card, CardHeader, EmptyState, ScoreBadge, StatusPill } from "../components/ui";
import { BarList, DailyBars } from "../components/Charts";

function Stat({ label, value, hint, icon, tone, to }: { label: string; value: number | string; hint?: string; icon: React.ReactNode; tone: string; to: string }) {
  return (
    <Link to={to} className="group">
      <Card className="relative overflow-hidden p-5 transition group-hover:-translate-y-0.5 group-hover:shadow-md">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-sm font-medium text-slate-500">{label}</p>
            <p className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-slate-900">{value}</p>
            {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
          </div>
          <div className={cx("grid size-10 place-items-center rounded-xl", tone)}>{icon}</div>
        </div>
      </Card>
    </Link>
  );
}

function Setup() {
  const { status } = useStatus();
  if (!status) return null;
  const steps = [
    { done: status.has_key, label: "Coloque sua chave da OpenRouter", to: "/configuracoes", icon: <KeyRound className="size-4" /> },
    { done: status.has_profile, label: "Envie seu currículo: a IA preenche o perfil", to: "/perfil", icon: <UserRound className="size-4" /> },
    { done: status.keywords.length > 0, label: "Escolha as palavras-chave e as fontes", to: "/fontes", icon: <Radar className="size-4" /> },
    { done: status.total_jobs > 0, label: "Rode a primeira busca", to: "/vagas", icon: <Briefcase className="size-4" /> },
  ];
  if (steps.every((step) => step.done)) return null;
  const done = steps.filter((step) => step.done).length;
  return (
    <Card className="overflow-hidden">
      <div className="relative bg-gradient-to-br from-indigo-600 via-violet-600 to-fuchsia-600 px-6 py-6 text-white">
        <div className="absolute -right-10 -top-10 size-48 rounded-full bg-white/10 blur-2xl" />
        <div className="relative flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-sm font-medium text-indigo-100">
              <Sparkles className="size-4" /> Primeiros passos
            </div>
            <h2 className="mt-1 text-xl font-semibold">Deixe o robô pronto para trabalhar por você</h2>
            <p className="mt-1 text-sm text-indigo-100">
              {done} de {steps.length} concluídos
            </p>
          </div>
          <div className="h-2 w-48 rounded-full bg-white/20">
            <div className="h-2 rounded-full bg-white" style={{ width: `${(done / steps.length) * 100}%` }} />
          </div>
        </div>
      </div>
      <div className="grid gap-px bg-slate-100 sm:grid-cols-2 lg:grid-cols-4">
        {steps.map((step) => (
          <Link key={step.label} to={step.to} className="group flex items-center gap-3 bg-white px-5 py-4 hover:bg-slate-50">
            {step.done ? <CheckCircle2 className="size-5 shrink-0 text-emerald-500" /> : <Circle className="size-5 shrink-0 text-slate-300" />}
            <span className={cx("flex-1 text-sm", step.done ? "text-slate-400 line-through" : "font-medium text-slate-700")}>{step.label}</span>
            {!step.done && <ArrowRight className="size-4 text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-indigo-500" />}
          </Link>
        ))}
      </div>
    </Card>
  );
}

export default function Dashboard() {
  const { status, startTask, refresh } = useStatus();
  const toast = useToast();
  const [stats, setStats] = useState<Stats | null>(null);
  const [best, setBest] = useState<JobList | null>(null);
  const [recent, setRecent] = useState<Application[]>([]);
  const load = useCallback(async () => {
    try {
      const [statsData, bestData, applications] = await Promise.all([
        api.get<Stats>("/stats?days=30"),
        api.get<JobList>("/jobs?filtro=avaliadas&limit=6"),
        api.get<Application[]>("/applications?limit=6"),
      ]);
      setStats(statsData);
      setBest(bestData);
      setRecent(applications);
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load, status?.total_jobs, status?.current?.id]);

  const counts = status?.counts ?? {};
  const sent = (counts.submitted ?? 0) + (counts.unconfirmed ?? 0);
  const approve = async (id: string) => {
    await api.post("/jobs/status", { ids: [id], status: "approved" });
    toast("Vaga na fila de candidatura.");
    load();
    refresh();
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <Setup />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Vagas encontradas" value={status?.total_jobs ?? 0} hint={`${counts.new ?? 0} novas aguardando avaliação`} icon={<Briefcase className="size-5" />} tone="bg-sky-50 text-sky-600" to="/vagas" />
        <Stat label="Avaliadas para você ver" value={counts.scored ?? 0} hint="Aprove as que quiser" icon={<ListChecks className="size-5" />} tone="bg-violet-50 text-violet-600" to="/vagas" />
        <Stat label="Na fila" value={counts.approved ?? 0} hint={status ? MODE_TEXT[status.mode].split(":")[0] : ""} icon={<Clock className="size-5" />} tone="bg-indigo-50 text-indigo-600" to="/vagas" />
        <Stat
          label="Candidaturas enviadas"
          value={sent}
          hint={`Hoje: ${status?.sent_today ?? 0} de ${status?.max_per_day ?? 0} · IA ${usd(status?.total_cost ?? 0)}`}
          icon={<Send className="size-5" />}
          tone="bg-emerald-50 text-emerald-600"
          to="/candidaturas"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          {stats ? (
            <div className="grid gap-8 md:grid-cols-2">
              <DailyBars title="Candidaturas enviadas" unit="enviadas" data={stats.daily.map((point) => ({ label: point.day, value: point.sent }))} />
              <DailyBars title="Vagas novas encontradas" unit="vagas" series="var(--series-7)" data={stats.daily.map((point) => ({ label: point.day, value: point.found }))} />
            </div>
          ) : (
            <div className="h-56 animate-pulse rounded-xl bg-slate-100" />
          )}
        </Card>
        <Card className="flex flex-col">
          <CardHeader title="Robô de plantão" subtitle="Busca, avalia e se candidata sozinho" icon={<Zap className="size-5" />} />
          <div className="flex-1 space-y-4 px-5 py-4 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Monitor</span>
              {status?.monitor.enabled ? <Badge tone="emerald">Ligado</Badge> : <Badge>Desligado</Badge>}
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Última rodada</span>
              <span className="text-slate-800">{status?.monitor.last_run ? ago(status.monitor.last_run) : "—"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Próxima</span>
              <span className="text-slate-800">{status?.monitor.enabled && status.monitor.next_run ? when(status.monitor.next_run) : "—"}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-500">Candidata sozinho</span>
              <span className="text-slate-800">{status?.monitor.apply ? "Sim" : "Não"}</span>
            </div>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {[...(status?.sources_enabled ?? []), ...(status?.sites_enabled ?? [])].map((name) => (
                <Badge key={name} tone="indigo">
                  {sourceLabel(name)}
                </Badge>
              ))}
            </div>
          </div>
          <div className="flex gap-2 border-t border-slate-100 px-5 py-4">
            <Button variant="secondary" className="flex-1" onClick={() => startTask("cycle", { apply: true })} icon={<Zap className="size-4" />}>
              Ciclo completo
            </Button>
            <Link to="/fontes" className="flex-1">
              <Button variant="ghost" className="w-full">
                Ajustar
              </Button>
            </Link>
          </div>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Melhores vagas para você"
            subtitle="Avaliadas pela IA, esperando sua aprovação"
            icon={<Sparkles className="size-5" />}
            actions={
              <Link to="/vagas" className="text-sm font-medium text-indigo-600 hover:underline">
                Ver todas
              </Link>
            }
          />
          {best && best.jobs.length > 0 ? (
            <ul className="divide-y divide-slate-100">
              {best.jobs.map((job) => (
                <li key={job.id} className="flex items-center gap-4 px-5 py-3.5">
                  <ScoreBadge score={job.score} />
                  <div className="min-w-0 flex-1">
                    <Link to={`/vagas?vaga=${encodeURIComponent(job.id)}`} className="block truncate text-sm font-semibold text-slate-900 hover:text-indigo-600">
                      {job.title}
                    </Link>
                    <p className="truncate text-xs text-slate-500">
                      {job.company} · {job.location || (job.remote ? "Remoto" : "Local não informado")} · {sourceLabel(job.source)}
                    </p>
                  </div>
                  <Button size="sm" variant="secondary" onClick={() => approve(job.id)}>
                    Aprovar
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState icon={<Inbox className="size-6" />} title="Nenhuma vaga avaliada esperando você">
              Clique em Buscar agora: o robô procura nas fontes ativas e a IA dá uma nota para cada vaga.
            </EmptyState>
          )}
        </Card>
        <div className="space-y-6">
          <Card>
            <CardHeader title="De onde vêm as vagas" />
            <div className="px-5 py-4">
              <BarList
                emptyText="Ainda sem vagas"
                items={Object.entries(stats?.sources ?? {})
                  .slice(0, 6)
                  .map(([name, value]) => ({ label: sourceLabel(name), value }))}
              />
            </div>
          </Card>
          <Card>
            <CardHeader
              title="Últimas candidaturas"
              actions={
                <Link to="/candidaturas" className="text-sm font-medium text-indigo-600 hover:underline">
                  Ver todas
                </Link>
              }
            />
            {recent.length ? (
              <ul className="divide-y divide-slate-100">
                {recent.slice(0, 5).map((application) => (
                  <li key={application.id} className="px-5 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-sm font-medium text-slate-800">{application.title}</span>
                      <StatusPill status={application.status} />
                    </div>
                    <p className="truncate text-xs text-slate-500">
                      {application.company} · {ago(application.started_at)}
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-5 py-6 text-center text-sm text-slate-400">Nenhuma candidatura ainda.</p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
