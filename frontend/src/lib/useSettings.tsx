import { useCallback, useEffect, useState } from "react";
import { Save, SlidersHorizontal } from "lucide-react";
import { api, type Settings, type SettingsResponse } from "./api";
import { useStatus, useToast, errorText } from "./store";
import { cx } from "./format";
import { Button } from "../components/ui";

// Carrega config.yaml pela API, deixa editar uma cópia e salva tudo de uma vez.
export function useSettings() {
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [saved, setSaved] = useState("");
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const { refresh } = useStatus();
  const load = useCallback(async () => {
    try {
      const response = await api.get<SettingsResponse>("/settings");
      setData(response);
      setSettings(response.settings);
      setSaved(JSON.stringify(response.settings));
    } catch (caught) {
      toast(errorText(caught), "error");
    }
  }, [toast]);
  useEffect(() => {
    load();
  }, [load]);
  const update = (change: (draft: Settings) => void) =>
    setSettings((current) => {
      if (!current) return current;
      const draft = structuredClone(current);
      change(draft);
      return draft;
    });
  const save = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const response = await api.put<SettingsResponse>("/settings", { settings });
      setData(response);
      setSettings(response.settings);
      setSaved(JSON.stringify(response.settings));
      toast("Configurações salvas.");
      refresh();
    } catch (caught) {
      toast(errorText(caught), "error");
    } finally {
      setSaving(false);
    }
  };
  const dirty = settings !== null && JSON.stringify(settings) !== saved;
  const reset = () => setSettings(JSON.parse(saved));
  return { data, settings, update, save, saving, dirty, reset, reload: load };
}

export function SaveBar({ dirty, saving, onSave, onReset }: { dirty: boolean; saving: boolean; onSave: () => void; onReset: () => void }) {
  return (
    <div className={cx("fixed inset-x-0 bottom-0 z-30 transition-transform lg:left-64", dirty ? "translate-y-0" : "translate-y-full")}>
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 border-t border-slate-200 bg-white/95 px-6 py-3 shadow-[0_-8px_24px_rgba(15,23,42,0.06)] backdrop-blur sm:rounded-t-2xl sm:border-x">
        <span className="flex items-center gap-2 text-sm text-slate-600">
          <SlidersHorizontal className="size-4 text-indigo-500" /> Alterações não salvas
        </span>
        <div className="flex gap-2">
          <Button variant="ghost" onClick={onReset}>
            Descartar
          </Button>
          <Button icon={<Save className="size-4" />} onClick={onSave} loading={saving}>
            Salvar
          </Button>
        </div>
      </div>
    </div>
  );
}
