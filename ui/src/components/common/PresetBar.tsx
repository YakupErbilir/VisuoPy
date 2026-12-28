import React, { useEffect, useState } from "react";
import * as Popover from "@radix-ui/react-popover";
import { BookmarkPlus, Trash2 } from "lucide-react";
import { api } from "../../api/client";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";

interface PresetBarProps {
  toolKey: string;
  getCurrentParams: () => Record<string, unknown>;
  onApplyPreset: (params: Record<string, unknown>) => void;
}

export const PresetBar: React.FC<PresetBarProps> = ({
  toolKey,
  getCurrentParams,
  onApplyPreset,
}) => {
  const { sidecarOnline } = useWorkbench();
  const { dict } = useI18n();

  const [presets, setPresets] = useState<Record<string, Record<string, unknown>>>({});
  const [selectedName, setSelectedName] = useState<string>("");
  const [saveOpen, setSaveOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!sidecarOnline) return;
    let active = true;
    api
      .getPresets(toolKey)
      .then((res) => {
        if (active) setPresets(res.presets ?? {});
      })
      .catch(() => {
        if (active) setPresets({});
      });
    return () => {
      active = false;
    };
  }, [toolKey, sidecarOnline]);

  const handleSave = async () => {
    const clean = newName.trim();
    if (!clean) return;
    setSaving(true);
    try {
      const res = await api.savePreset(toolKey, clean, getCurrentParams());
      setPresets(res.presets ?? {});
      setSelectedName(clean);
      setNewName("");
      setSaveOpen(false);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!selectedName) return;
    const res = await api.deletePreset(toolKey, selectedName);
    setPresets(res.presets ?? {});
    setSelectedName("");
  };

  const names = Object.keys(presets);

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <select
        value={selectedName}
        onChange={(e) => {
          const nm = e.target.value;
          setSelectedName(nm);
          if (nm && presets[nm]) {
            onApplyPreset(presets[nm]);
          }
        }}
        className="h-8 max-w-[180px] border px-2 text-[12px]"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-hairline)",
        }}
      >
        <option value="">
          {names.length > 0 ? dict.batch.loadPreset : dict.batch.noPresetsShort}
        </option>
        {names.map((nm) => (
          <option key={nm} value={nm}>
            {nm}
          </option>
        ))}
      </select>

      <Popover.Root open={saveOpen} onOpenChange={setSaveOpen}>
        <Popover.Trigger asChild>
          <button
            type="button"
            disabled={!sidecarOnline}
            title={dict.gap.savePreset}
            className="inline-flex h-8 items-center gap-1 border px-2.5 text-[11.5px] font-medium disabled:opacity-45"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-strong)",
            }}
          >
            <BookmarkPlus className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
            <span className="hidden sm:inline">{dict.gap.savePreset}</span>
          </button>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content
            align="end"
            sideOffset={6}
            className="z-50 flex w-[250px] flex-col gap-2 border p-3"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
            }}
          >
            <input
              autoFocus
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void handleSave();
              }}
              placeholder={dict.gap.presetName}
              className="h-8 border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none"
              style={{ borderColor: "var(--border-hairline)" }}
            />
            <button
              type="button"
              disabled={!newName.trim() || saving}
              onClick={() => void handleSave()}
              className="h-7 border text-[11.5px] font-semibold disabled:opacity-45"
              style={{
                backgroundColor: "var(--accent)",
                borderColor: "var(--accent)",
                color: "#FFFFFF",
              }}
            >
              {dict.common.save}
            </button>
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>

      {selectedName && (
        <button
          type="button"
          onClick={() => void handleDelete()}
          title={dict.gap.deletePreset}
          className="flex h-8 w-8 items-center justify-center border"
          style={{
            borderColor: "var(--border-hairline)",
            color: "var(--danger-crimson)",
          }}
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
};
