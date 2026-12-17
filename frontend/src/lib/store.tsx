import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { CheckCircle2, AlertTriangle, Info, X } from "lucide-react";
import { api, type Status, type TaskRun } from "./api";
import { cx } from "./format";

// ------------------------------------------------------------------ avisos (toasts)

type Tone = "success" | "error" | "info";
interface Toast {
  id: number;
  tone: Tone;
  text: string;
}
const ToastContext = createContext<(text: string, tone?: Tone) => void>(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const counter = useRef(0);
  const push = useCallback((text: string, tone: Tone = "success") => {
    const id = ++counter.current;
    setToasts((current) => [...current, { id, tone, text }]);
    setTimeout(() => setToasts((current) => current.filter((toast) => toast.id !== id)), tone === "error" ? 7000 : 4000);
  }, []);
  const icons = { success: <CheckCircle2 className="size-5 text-emerald-500" />, error: <AlertTriangle className="size-5 text-rose-500" />, info: <Info className="size-5 text-indigo-500" /> };
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-full max-w-sm flex-col gap-2">
        {toasts.map((toast) => (
          <div key={toast.id} className={cx("pointer-events-auto flex items-start gap-3 rounded-xl border bg-white p-3.5 shadow-lg animate-fade-in", toast.tone === "error" ? "border-rose-200" : "border-slate-200")}>
            {icons[toast.tone]}
            <p className="flex-1 text-sm text-slate-700">{toast.text}</p>
            <button onClick={() => setToasts((current) => current.filter((item) => item.id !== toast.id))} className="text-slate-400 hover:text-slate-600" aria-label="Fechar">
              <X className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// ------------------------------------------------------------------ estado do robô

interface StatusContextValue {
  status: Status | null;
  error: string;
  refresh: () => Promise<void>;
  startTask: (kind: string, params?: Record<string, unknown>) => Promise<TaskRun | null>;
}
const StatusContext = createContext<StatusContextValue>({ status: null, error: "", refresh: async () => {}, startTask: async () => null });
export const useStatus = () => useContext(StatusContext);

export function StatusProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState("");
  const toast = useToast();
  const refresh = useCallback(async () => {
    try {
      setStatus(await api.get<Status>("/status"));
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, []);
  useEffect(() => {
    refresh();
    const busy = status?.busy || (status?.prompts ?? 0) > 0;
    const id = setInterval(refresh, busy ? 2000 : 6000);
    return () => clearInterval(id);
  }, [refresh, status?.busy, status?.prompts]);
  const startTask = useCallback(
    async (kind: string, params: Record<string, unknown> = {}) => {
      try {
        const run = await api.post<TaskRun>("/tasks", { kind, params });
        toast(`${run.label}: na fila. Acompanhe em Atividade.`, "info");
        refresh();
        return run;
      } catch (caught) {
        toast(caught instanceof Error ? caught.message : String(caught), "error");
        return null;
      }
    },
    [refresh, toast],
  );
  return <StatusContext.Provider value={{ status, error, refresh, startTask }}>{children}</StatusContext.Provider>;
}

export function errorText(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught);
}
