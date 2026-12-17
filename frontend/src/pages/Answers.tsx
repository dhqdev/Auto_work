import { useCallback, useEffect, useState } from "react";
import { Bot, Check, MessageSquareText, Plus, Trash2, UserRound } from "lucide-react";
import { api, type Answer } from "../lib/api";
import { useToast, errorText } from "../lib/store";
import { Badge, Button, Card, CardHeader, EmptyState, Input, Textarea } from "../components/ui";

function Row({ item, onChanged }: { item: Answer; onChanged: () => void }) {
  const [value, setValue] = useState(item.answer);
  const toast = useToast();
  const changed = value !== item.answer;
  const confirm = async () => {
    await api.put("/answers", { key: item.key, answer: value });
    toast(item.needs_review ? "Resposta confirmada: o robô vai usá-la." : "Resposta atualizada.");
    onChanged();
  };
  return (
    <li className="grid gap-3 px-5 py-4 md:grid-cols-[1fr_1.3fr_auto] md:items-start">
      <div>
        <p className="text-sm font-medium text-slate-800">{item.question}</p>
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          {item.needs_review ? (
            <Badge tone="amber">
              <Bot className="size-3" /> Da IA, revisar
            </Badge>
          ) : item.source === "user" ? (
            <Badge tone="emerald">
              <UserRound className="size-3" /> Sua
            </Badge>
          ) : (
            <Badge>{item.source}</Badge>
          )}
          {item.uses > 0 && <span className="text-xs text-slate-400">usada {item.uses}×</span>}
        </div>
      </div>
      <Textarea rows={2} value={value} onChange={(event) => setValue(event.target.value)} className="min-h-[60px]" />
      <div className="flex gap-1.5">
        {(item.needs_review || changed) && (
          <Button size="sm" variant={item.needs_review ? "success" : "primary"} icon={<Check className="size-4" />} onClick={confirm}>
            {item.needs_review && !changed ? "Confirmar" : "Salvar"}
          </Button>
        )}
        <Button
          size="sm"
          variant="ghost"
          icon={<Trash2 className="size-4" />}
          onClick={async () => {
            await api.del(`/answers?key=${encodeURIComponent(item.key)}`);
            onChanged();
          }}
          aria-label="Apagar"
        />
      </div>
    </li>
  );
}

export default function Answers() {
  const [items, setItems] = useState<Answer[] | null>(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const toast = useToast();
  const load = useCallback(async () => {
    try {
      setItems(await api.get<Answer[]>("/answers"));
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  const pending = (items ?? []).filter((item) => item.needs_review).length;
  const add = async () => {
    try {
      await api.post("/answers", { question, answer });
      setQuestion("");
      setAnswer("");
      toast("Resposta salva: na próxima vez que um formulário perguntar isso, o robô usa a sua.");
      load();
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  };
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <Card>
        <CardHeader title="Ensinar uma resposta" subtitle="Vale para a mesma pergunta ou uma parecida, em qualquer site" icon={<Plus className="size-5" />} />
        <div className="grid gap-3 p-5 md:grid-cols-[1fr_1.3fr_auto]">
          <Input value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ex.: Você tem disponibilidade para trabalhar aos sábados?" />
          <Input value={answer} onChange={(event) => setAnswer(event.target.value)} placeholder="Sim, em sábados alternados." />
          <Button onClick={add} disabled={!question.trim() || !answer.trim()}>
            Salvar
          </Button>
        </div>
      </Card>
      <Card>
        <CardHeader
          title="Banco de respostas"
          subtitle={pending ? `${pending} respostas que a IA deu esperando sua revisão` : "Respostas que o robô usa nos formulários"}
          icon={<MessageSquareText className="size-5" />}
        />
        {items && items.length === 0 ? (
          <EmptyState icon={<MessageSquareText className="size-6" />} title="Nenhuma resposta ainda">
            A cada candidatura, as respostas que a IA deu aparecem aqui para você confirmar ou corrigir. As confirmadas viram regra.
          </EmptyState>
        ) : (
          <ul className="divide-y divide-slate-100">
            {(items ?? []).map((item) => (
              <Row key={`${item.key}-${item.answer}`} item={item} onChanged={load} />
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
