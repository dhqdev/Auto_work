import { useCallback, useEffect, useState } from "react";
import { BellRing, ExternalLink, Hand, KeyRound, Send } from "lucide-react";
import { api, type PromptItem } from "../lib/api";
import { useStatus, useToast, errorText } from "../lib/store";
import { Button, Modal } from "./ui";

// Perguntas do robô: "posso enviar?", "resolva o CAPTCHA", "faça login". Aparecem por cima de qualquer tela.
export function PromptCenter() {
  const { status, refresh } = useStatus();
  const toast = useToast();
  const [prompts, setPrompts] = useState<PromptItem[]>([]);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      setPrompts(await api.get<PromptItem[]>("/prompts"));
    } catch {
      /* o aviso de conexão já aparece no topo */
    }
  }, []);
  useEffect(() => {
    load();
  }, [load, status?.prompts]);
  useEffect(() => {
    if (prompts.length && "Notification" in window && Notification.permission === "granted" && document.hidden) {
      new Notification("Auto_work precisa de você", { body: prompts[0].title });
    }
  }, [prompts]);
  const prompt = prompts[0];
  if (!prompt) return null;
  const answer = async (value: boolean) => {
    setBusy(true);
    try {
      await api.post(`/prompts/${prompt.id}`, { answer: value });
      setPrompts((current) => current.slice(1));
      refresh();
    } catch (caught) {
      toast(errorText(caught), "error");
    } finally {
      setBusy(false);
    }
  };
  const icon = prompt.kind === "confirm" ? <Send className="size-5" /> : prompt.kind === "connect" ? <KeyRound className="size-5" /> : <Hand className="size-5" />;
  return (
    <Modal
      open
      wide={prompt.kind === "confirm"}
      onClose={() => {}}
      title={
        <span className="flex items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-lg bg-amber-100 text-amber-700">{icon}</span>
          {prompt.title}
        </span>
      }
      footer={
        prompt.kind === "confirm" ? (
          <>
            <Button variant="secondary" onClick={() => answer(false)} disabled={busy}>
              Não enviar
            </Button>
            <Button variant="success" icon={<Send className="size-4" />} onClick={() => answer(true)} loading={busy}>
              Enviar candidatura
            </Button>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={() => answer(false)} disabled={busy}>
              {prompt.kind === "connect" ? "Cancelar" : "Pular esta vaga"}
            </Button>
            <Button onClick={() => answer(true)} loading={busy}>
              {prompt.kind === "connect" ? "Concluí o login" : "Pronto, continuar"}
            </Button>
          </>
        )
      }
    >
      {prompt.job && (
        <div className="mb-4 flex items-center justify-between gap-3 rounded-xl bg-slate-50 px-4 py-3 ring-1 ring-slate-100">
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold text-slate-900">{prompt.job.title}</div>
            <div className="truncate text-xs text-slate-500">{prompt.job.company}</div>
          </div>
          <a href={prompt.job.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:underline">
            Ver vaga <ExternalLink className="size-3.5" />
          </a>
        </div>
      )}
      <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-600">{prompt.message}</p>
      {prompt.kind !== "confirm" && (
        <p className="mt-3 flex items-start gap-2 rounded-xl bg-amber-50 p-3 text-xs leading-relaxed text-amber-800">
          <BellRing className="mt-0.5 size-4 shrink-0" />
          Faça isso na janela do navegador do robô (ela abriu no seu computador). O robô nunca resolve CAPTCHA nem digita senhas de sites como LinkedIn e Indeed.
        </p>
      )}
      {prompt.fields.length > 0 && (
        <div className="mt-4 overflow-hidden rounded-xl ring-1 ring-slate-200">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-3 py-2 font-medium">Pergunta</th>
                <th className="px-3 py-2 font-medium">Resposta da IA</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {prompt.fields.map((field, index) => (
                <tr key={index} className="align-top">
                  <td className="w-2/5 px-3 py-2 text-slate-600">{field.question}</td>
                  <td className="whitespace-pre-wrap px-3 py-2 text-slate-900">{field.answer}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {prompt.kind === "confirm" && <p className="mt-3 text-xs text-slate-500">Confira também a janela do navegador: você pode corrigir algo lá antes de enviar.</p>}
    </Modal>
  );
}
