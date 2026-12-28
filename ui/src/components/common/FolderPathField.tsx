import React, { useEffect, useState } from "react";
import { FolderOpen } from "lucide-react";
import { api } from "../../api/client";
import type { FsInspectResponse } from "../../api/types";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";
import { DirectoryBrowserDialog } from "./DirectoryBrowserDialog";

interface FolderPathFieldProps {
  label: string;
  value: string;
  onChange: (val: string) => void;
  inspect?: boolean;
  mode?: "dir" | "file";
  placeholder?: string;
}

function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export const FolderPathField: React.FC<FolderPathFieldProps> = ({
  label,
  value,
  onChange,
  inspect = false,
  mode = "dir",
  placeholder = "C:/stimuli/...",
}) => {
  const { sidecarOnline } = useWorkbench();
  const { dict, fmt } = useI18n();
  const [info, setInfo] = useState<FsInspectResponse | null>(null);
  const [checking, setChecking] = useState(false);
  const [browserOpen, setBrowserOpen] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  useEffect(() => {
    if (!inspect || !sidecarOnline || !value.trim()) {
      setInfo(null);
      return;
    }
    let active = true;
    const timer = window.setTimeout(() => {
      setChecking(true);
      api
        .inspectFolder(value.trim())
        .then((res) => {
          if (active) setInfo(res);
        })
        .catch(() => {
          if (active) setInfo(null);
        })
        .finally(() => {
          if (active) setChecking(false);
        });
    }, 320);

    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [value, inspect, sidecarOnline]);

  const extractDroppedPath = (e: React.DragEvent<HTMLDivElement>): string | null => {
    const file = e.dataTransfer.files?.[0] as (File & { path?: string }) | undefined;
    if (file?.path) return file.path;
    const raw =
      e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain");
    if (!raw) return null;
    const firstLine = raw
      .split(/\r?\n/)
      .map((s) => s.trim())
      .find((s) => s && !s.startsWith("#"));
    if (!firstLine) return null;
    if (firstLine.toLowerCase().startsWith("file:///")) {
      const decoded = decodeURIComponent(firstLine.slice(8));
      return decoded.replace(/\//g, "\\");
    }
    return firstLine;
  };

  const handleBrowse = async () => {
    if (isTauriRuntime()) {
      try {
        const { open } = await import("@tauri-apps/plugin-dialog");
        const selected = await open({
          directory: mode === "dir",
          multiple: false,
          defaultPath: value.trim() || undefined,
          filters:
            mode === "file"
              ? [{ name: "Images", extensions: ["png", "jpg", "jpeg", "bmp", "tif", "tiff", "webp"] }]
              : undefined,
        });
        if (typeof selected === "string" && selected) {
          onChange(selected);
        }
        return;
      } catch {
        // Fallback to browser modal if dialog plugin unavailable
      }
    }
    setBrowserOpen(true);
  };

  const badge = (() => {
    if (!inspect || !value.trim()) return null;
    if (checking) {
      return (
        <span className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
          {dict.batch.checkingFolder}
        </span>
      );
    }
    if (!info) return null;
    if (!info.exists) {
      return (
        <span className="text-[10.5px] font-medium" style={{ color: "var(--danger-crimson)" }}>
          {mode === "file" ? dict.desktop.fileNotFound : dict.batch.folderNotFound}
        </span>
      );
    }
    if (mode === "file") {
      if (!info.is_file) {
        return (
          <span className="text-[10.5px] font-medium" style={{ color: "var(--gate-amber)" }}>
            {dict.desktop.fileNotFound}
          </span>
        );
      }
      return (
        <span className="text-[10.5px] font-medium" style={{ color: "var(--ready-emerald)" }}>
          {dict.desktop.fileReady}
        </span>
      );
    }
    if (!info.is_dir) {
      return (
        <span className="text-[10.5px] font-medium" style={{ color: "var(--gate-amber)" }}>
          {dict.batch.notADirectory}
        </span>
      );
    }
    return (
      <span
        className="font-mono-num text-[10.5px] font-medium"
        style={{
          color: info.image_count > 0 ? "var(--ready-emerald)" : "var(--gate-amber)",
        }}
      >
        {fmt(dict.batch.imagesFound, { count: info.image_count })}
      </span>
    );
  })();

  return (
    <div
      className="flex flex-col gap-1 text-[11.5px]"
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragOver(false);
        const dropped = extractDroppedPath(e);
        if (dropped) onChange(dropped);
      }}
    >
      <div className="flex items-center justify-between gap-2">
        <span style={{ color: "var(--text-secondary)" }}>{label}</span>
        {dragOver ? (
          <span className="text-[10.5px] font-medium" style={{ color: "var(--accent)" }}>
            {dict.desktop.dropHint}
          </span>
        ) : (
          badge
        )}
      </div>
      <div className="flex min-w-0 items-center gap-1.5">
        <div
          className="flex h-8 min-w-0 flex-1 items-center gap-2 border px-2.5"
          style={{
            backgroundColor: dragOver ? "var(--bg-elevated)" : "var(--bg-canvas)",
            borderColor: dragOver
              ? "var(--accent)"
              : inspect && info && !info.exists && value.trim()
                ? "var(--danger-crimson)"
                : "var(--border-hairline)",
          }}
        >
          <FolderOpen className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--text-muted)" }} />
          <input
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder={placeholder}
            className="font-mono-num min-w-0 flex-1 bg-transparent text-[12px] outline-none"
          />
        </div>
        <button
          type="button"
          onClick={() => void handleBrowse()}
          className="surface-transition h-8 shrink-0 border px-2.5 text-[11.5px] font-medium"
          style={{
            backgroundColor: "var(--bg-elevated)",
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          {dict.ext.browse}
        </button>
      </div>

      <DirectoryBrowserDialog
        open={browserOpen}
        onOpenChange={setBrowserOpen}
        initialPath={value.trim()}
        mode={mode}
        onSelect={onChange}
      />
    </div>
  );
};
