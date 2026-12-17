import { useState, type ReactNode } from "react";
import { NavLink, useLocation, Link } from "react-router-dom";
import {
  Activity,
  Briefcase,
  LayoutDashboard,
  Menu,
  MessageSquareText,
  Radar,
  Rocket,
  Send,
  Settings as SettingsIcon,
  UserRound,
  X,
  Loader2,
  BellRing,
} from "lucide-react";
import { useStatus } from "../lib/store";
import { ago, cx } from "../lib/format";
import { Button } from "./ui";

const NAV = [
  { to: "/", label: "Painel", icon: LayoutDashboard },
  { to: "/vagas", label: "Vagas", icon: Briefcase },
  { to: "/candidaturas", label: "Candidaturas", icon: Send },
  { to: "/perfil", label: "Meu perfil", icon: UserRound },
  { to: "/respostas", label: "Respostas", icon: MessageSquareText },
  { to: "/fontes", label: "Fontes e monitor", icon: Radar },
  { to: "/atividade", label: "Atividade", icon: Activity },
  { to: "/configuracoes", label: "Configurações", icon: SettingsIcon },
];

const TITLES: Record<string, [string, string]> = {
  "/": ["Painel", "Tudo o que o robô encontrou e fez por você"],
  "/vagas": ["Vagas", "Encontradas, avaliadas pela IA e prontas para você aprovar"],
  "/candidaturas": ["Candidaturas", "O que foi enviado, com o que foi respondido e a prova"],
  "/perfil": ["Meu perfil", "Quem você é: a IA usa só isto para preencher formulários"],
  "/respostas": ["Banco de respostas", "Respostas prontas para as perguntas dos formulários"],
  "/fontes": ["Fontes e monitoramento", "Onde buscar vagas e quando o robô trabalha sozinho"],
  "/atividade": ["Atividade", "O que o robô está fazendo agora e o que já fez"],
  "/configuracoes": ["Configurações", "IA, modo de candidatura, limites e e-mail"],
};

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="grid size-9 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-fuchsia-500 shadow-lg shadow-indigo-500/30">
        <Rocket className="size-5 text-white" />
      </div>
      {!compact && (
        <div className="leading-tight">
          <div className="text-[15px] font-semibold tracking-tight text-white">Auto_work</div>
          <div className="text-[11px] text-slate-400">vagas no piloto automático</div>
        </div>
      )}
    </div>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { status } = useStatus();
  const monitor = status?.monitor;
  return (
    <div className="flex h-full flex-col bg-slate-950 px-3 py-5">
      <div className="px-2">
        <Logo />
      </div>
      <nav className="mt-8 flex-1 space-y-0.5">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              cx(
                "group flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition",
                isActive ? "bg-white/10 text-white" : "text-slate-400 hover:bg-white/5 hover:text-slate-100",
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon className={cx("size-[18px]", isActive ? "text-indigo-300" : "text-slate-500 group-hover:text-slate-300")} />
                <span className="flex-1">{label}</span>
                {to === "/vagas" && (status?.counts.scored ?? 0) > 0 && (
                  <span className="rounded-md bg-indigo-500/20 px-1.5 text-[11px] font-semibold text-indigo-200">{status?.counts.scored}</span>
                )}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-3 px-1">
        <Link to="/fontes" onClick={onNavigate} className="block rounded-xl bg-white/[0.04] p-3 ring-1 ring-white/10 transition hover:bg-white/[0.07]">
          <div className="flex items-center gap-2 text-xs font-medium text-slate-300">
            <span className={cx("size-2 rounded-full", monitor?.enabled ? "bg-emerald-400 shadow-[0_0_0_3px_rgba(52,211,153,0.2)]" : "bg-slate-600")} />
            Monitor {monitor?.enabled ? "ligado" : "desligado"}
          </div>
          <p className="mt-1 text-[11px] leading-relaxed text-slate-500">
            {monitor?.enabled ? (monitor.next_run ? `Próxima rodada ${ago(monitor.next_run)}` : "Aguardando a primeira rodada") : "Ligue para buscar sozinho de tempos em tempos"}
          </p>
        </Link>
        <p className="px-2 text-[11px] text-slate-600">v{status?.version ?? "…"}</p>
      </div>
    </div>
  );
}

function TaskChip() {
  const { status } = useStatus();
  const current = status?.current;
  if (status?.prompts) {
    return (
      <span className="inline-flex items-center gap-2 rounded-xl bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800 ring-1 ring-amber-200">
        <BellRing className="size-4 animate-pulse" /> O robô precisa de você
      </span>
    );
  }
  if (!current) return null;
  return (
    <Link to="/atividade" className="hidden max-w-md items-center gap-2 rounded-xl bg-indigo-50 px-3 py-1.5 text-xs text-indigo-800 ring-1 ring-indigo-100 hover:bg-indigo-100 md:inline-flex">
      <Loader2 className="size-4 shrink-0 animate-spin" />
      <span className="font-medium">{current.label}</span>
      {current.last_line && <span className="truncate text-indigo-600/80">· {current.last_line.replace(/^\d\d:\d\d:\d\d\s+/, "")}</span>}
    </Link>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const { status, startTask, error } = useStatus();
  const [title, subtitle] = TITLES[location.pathname] ?? ["Auto_work", ""];
  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 lg:block">
        <div className="fixed inset-y-0 w-64">
          <Sidebar />
        </div>
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-950/50" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-64 animate-fade-in">
            <Sidebar onNavigate={() => setOpen(false)} />
          </div>
          <button className="absolute left-[16.5rem] top-4 rounded-lg bg-white/10 p-1.5 text-white" onClick={() => setOpen(false)} aria-label="Fechar menu">
            <X className="size-5" />
          </button>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-slate-50/80 backdrop-blur-md">
          <div className="flex items-center gap-4 px-4 py-3.5 sm:px-8">
            <button className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-200/60 lg:hidden" onClick={() => setOpen(true)} aria-label="Abrir menu">
              <Menu className="size-5" />
            </button>
            <div className="min-w-0 flex-1">
              <h1 className="truncate text-xl font-semibold tracking-tight text-slate-900">{title}</h1>
              <p className="hidden truncate text-sm text-slate-500 sm:block">{subtitle}</p>
            </div>
            <TaskChip />
            <Button
              icon={<Radar className="size-4" />}
              onClick={() => startTask("cycle", { apply: false })}
              disabled={!status || Boolean(status.current && status.current.kind === "cycle")}
              title="Busca vagas em todas as fontes e avalia com a IA"
            >
              Buscar agora
            </Button>
          </div>
          {error && <div className="bg-rose-600 px-8 py-1.5 text-xs text-white">Sem conexão com o robô: {error}. O `autowork painel` está rodando?</div>}
        </header>
        <main className="flex-1 px-4 py-6 sm:px-8">{children}</main>
      </div>
    </div>
  );
}
