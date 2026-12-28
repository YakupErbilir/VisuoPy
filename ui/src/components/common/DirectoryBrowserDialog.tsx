import React, { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { ArrowUp, Folder, Image as ImageIcon, X } from "lucide-react";
import { api } from "../../api/client";
import type { FsBrowseResponse } from "../../api/types";
import { useI18n } from "../../i18n";

interface DirectoryBrowserDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialPath: string;
  mode: "dir" | "file";
  onSelect: (path: string) => void;
}

export const DirectoryBrowserDialog: React.FC<DirectoryBrowserDialogProps> = ({
  open,
  onOpenChange,
  initialPath,
  mode,
  onSelect,
}) => {
  const { dict, fmt } = useI18n();
  const [data, setData] = useState<FsBrowseResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const loadPath = (target: string) => {
    setLoading(true);
    api
      .browseFolder(target)
      .then((res) => setData(res))
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (open) {
      loadPath(initialPath || "");
    }
  }, [open, initialPath]);

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay
          className="fixed inset-0 z-50"
          style={{ backgroundColor: "var(--overlay-scrim)" }}
        />
        <Dialog.Content
          className="fixed left-1/2 top-1/2 z-50 flex h-[520px] max-h-[85vh] w-[580px] max-w-[92vw] -translate-x-1/2 -translate-y-1/2 flex-col border"
          style={{
            backgroundColor: "var(--bg-surface)",
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          {/* Header */}
          <div
            className="flex h-11 shrink-0 items-center justify-between border-b px-4"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <Dialog.Title className="font-display text-[13.5px] font-semibold">
              {mode === "dir" ? dict.batch.inputFolder : dict.ext.sourceA}
            </Dialog.Title>
            <Dialog.Close asChild>
              <button
                type="button"
                className="p-1"
                style={{ color: "var(--text-muted)" }}
                aria-label={dict.common.close}
              >
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          {/* Drives + Current Path + Up */}
          <div
            className="flex flex-col gap-2 border-b p-3"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            {data && data.drives.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {data.drives.map((drv) => (
                  <button
                    key={drv}
                    type="button"
                    onClick={() => loadPath(drv)}
                    className="font-mono-num border px-2 py-0.5 text-[11px]"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      borderColor: "var(--border-hairline)",
                    }}
                  >
                    {drv}
                  </button>
                ))}
              </div>
            )}
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={!data?.parent}
                onClick={() => data?.parent && loadPath(data.parent)}
                title={dict.ext.parentFolder}
                className="flex h-7 w-7 shrink-0 items-center justify-center border disabled:opacity-35"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <ArrowUp className="h-3.5 w-3.5" />
              </button>
              <code
                className="font-mono-num flex-1 truncate border px-2 py-1 text-[11.5px]"
                style={{
                  backgroundColor: "var(--bg-canvas)",
                  borderColor: "var(--border-hairline)",
                  color: "var(--text-secondary)",
                }}
              >
                {data?.path || "—"}
              </code>
              {data && (
                <span
                  className="font-mono-num shrink-0 text-[10.5px]"
                  style={{ color: "var(--text-muted)" }}
                >
                  {fmt(dict.batch.imagesFound, { count: data.image_count })}
                </span>
              )}
            </div>
          </div>

          {/* Entries */}
          <div className="flex-1 overflow-y-auto p-2">
            {loading ? (
              <div className="p-4 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                {dict.batch.checkingFolder}
              </div>
            ) : !data || (data.dirs.length === 0 && (mode === "dir" || data.files.length === 0)) ? (
              <div className="p-4 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                {dict.ext.emptyDir}
              </div>
            ) : (
              <div className="flex flex-col">
                {data.dirs.map((d) => (
                  <button
                    key={d.path}
                    type="button"
                    onClick={() => loadPath(d.path)}
                    className="flex items-center gap-2.5 px-2.5 py-1.5 text-left text-[12.5px]"
                    onMouseEnter={(e) => {
                      e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.backgroundColor = "transparent";
                    }}
                  >
                    <Folder className="h-4 w-4 shrink-0" style={{ color: "var(--accent)" }} />
                    <span className="truncate">{d.name}</span>
                  </button>
                ))}
                {mode === "file" &&
                  data.files.map((f) => (
                    <button
                      key={f.path}
                      type="button"
                      onClick={() => {
                        onSelect(f.path);
                        onOpenChange(false);
                      }}
                      className="flex items-center gap-2.5 px-2.5 py-1.5 text-left text-[12px]"
                      onMouseEnter={(e) => {
                        e.currentTarget.style.backgroundColor = "var(--bg-hover)";
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.backgroundColor = "transparent";
                      }}
                    >
                      <ImageIcon className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--ready-emerald)" }} />
                      <span className="font-mono-num truncate">{f.name}</span>
                    </button>
                  ))}
              </div>
            )}
          </div>

          {/* Footer */}
          <div
            className="flex shrink-0 items-center justify-end gap-2 border-t px-4 py-2.5"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <Dialog.Close asChild>
              <button
                type="button"
                className="h-8 border px-3 text-[12px]"
                style={{ borderColor: "var(--border-strong)" }}
              >
                {dict.common.cancel}
              </button>
            </Dialog.Close>
            {mode === "dir" && (
              <button
                type="button"
                disabled={!data?.path}
                onClick={() => {
                  if (data?.path) {
                    onSelect(data.path);
                    onOpenChange(false);
                  }
                }}
                className="h-8 border px-3 text-[12px] font-semibold disabled:opacity-45"
                style={{
                  backgroundColor: "var(--accent)",
                  borderColor: "var(--accent)",
                  color: "#FFFFFF",
                }}
              >
                {dict.ext.selectCurrentFolder}
              </button>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
};
