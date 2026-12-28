import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import CodeMirror from "@uiw/react-codemirror";
import { python } from "@codemirror/lang-python";
import { oneDark } from "@codemirror/theme-one-dark";
import { keymap } from "@codemirror/view";
import * as Popover from "@radix-ui/react-popover";
import {
  BookMarked,
  BookmarkPlus,
  Code2,
  Copy,
  Download,
  FilePlus2,
  Image as ImageIcon,
  Lock,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  SlidersHorizontal,
  Sparkles,
  Table2,
  Terminal,
  Trash2,
  Upload,
} from "lucide-react";
import { api } from "../api/client";
import type {
  PythonLabImageOutput,
  PythonLabStatusResponse,
  PythonLabTableOutput,
  PythonTemplateItem,
  SavedPythonScript,
} from "../api/types";
import { FolderPathField } from "../components/common/FolderPathField";
import { JobRunBar } from "../components/common/JobRunBar";
import { KineticTabs } from "../components/common/KineticTabs";
import { useWorkbench } from "../context/WorkbenchContext";
import { useDefaultFolders } from "../hooks/useDefaultFolders";
import { pickLocalized, useI18n } from "../i18n";

const DEFAULT_STARTER_CODE = `# Hazır değişkenler: input_dir, output_dir, files, current_file, params, suite, np, cv2, pd, Image, plt
print(f"Girdi dosya sayısı: {len(files)}")
for i, path in enumerate(files):
    img = suite.load(path)
    stats = suite.analyze(img, ["luminance", "rms_contrast"])
    print(f"{path.name}: {stats}")
    suite.progress(i + 1, len(files), path.name)
`;

const SUITE_SNIPPETS: { sig: string; note: string; insert: string }[] = [
  { sig: "suite.load(path)", note: "BGR ndarray", insert: "img = suite.load(path)\n" },
  { sig: "suite.edit(img, do_lum=True, lum_val=55)", note: "Editor", insert: "edited = suite.edit(img, do_lum=True, auto_lum=False, lum_val=55)\n" },
  { sig: "suite.resize(img, 512, 512)", note: "Resize", insert: "resized = suite.resize(img, width=512, height=512, method='crop')\n" },
  { sig: "suite.analyze(img, [...])", note: "Metrics", insert: "stats = suite.analyze(img, ['luminance', 'rms_contrast', 'sf_slope', 'entropy'])\n" },
  { sig: "suite.save(img, 'out.png')", note: "Save", insert: "suite.save(img, f'{path.stem}_out.png')\n" },
  { sig: "suite.show(obj, title='')", note: "Preview/Fig", insert: "suite.show(img, title=path.name)\n" },
  { sig: "suite.save_table(df, 'results.csv')", note: "CSV+Table", insert: "suite.save_table(df, 'results.csv')\n" },
  { sig: "suite.progress(i + 1, len(files), msg)", note: "Progress", insert: "suite.progress(i + 1, len(files), path.name)\n" },
];

type LibraryTab = "library" | "templates";
type OutputTab = "console" | "images" | "table";

function downloadText(filename: string, content: string, mime = "text/x-python;charset=utf-8") {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function downloadDataUrl(filename: string, dataUrl: string) {
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = filename;
  a.click();
}

function safeFileSlug(name: string): string {
  return (name || "script").trim().toLowerCase().replace(/[^a-z0-9_-]+/g, "_").replace(/^_|_$/g, "") || "script";
}

function exportTableCsv(tbl: PythonLabTableOutput) {
  const esc = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const lines = [
    tbl.columns.map(esc).join(","),
    ...tbl.rows.map((r) => r.map(esc).join(",")),
  ];
  downloadText(`${safeFileSlug(tbl.title || "python_lab_table")}.csv`, `\uFEFF${lines.join("\n")}`, "text/csv;charset=utf-8;");
}

export const PythonLabView: React.FC = () => {
  const { jobs, trackJob, sidecarOnline, fileMode, theme, pushNotification } = useWorkbench();
  const { defaultInput, defaultOutput } = useDefaultFolders();
  const { dict, lang } = useI18n();

  const [status, setStatus] = useState<PythonLabStatusResponse | null>(null);
  const [templates, setTemplates] = useState<PythonTemplateItem[]>([]);
  const [scripts, setScripts] = useState<SavedPythonScript[]>([]);

  const [libOpen, setLibOpen] = useState(true);
  const [libTab, setLibTab] = useState<LibraryTab>("templates");
  const [libQuery, setLibQuery] = useState("");
  const [outTab, setOutTab] = useState<OutputTab>("console");
  const [activeTableIdx, setActiveTableIdx] = useState(0);

  const [inputDir, setInputDir] = useState("");
  const [singleFile, setSingleFile] = useState("");
  const [outputDir, setOutputDir] = useState("");

  useEffect(() => {
    if (defaultInput) setInputDir((prev) => prev || defaultInput);
    if (defaultOutput) setOutputDir((prev) => prev || defaultOutput);
  }, [defaultInput, defaultOutput]);

  const [activeScriptId, setActiveScriptId] = useState<string | null>(null);
  const [scriptName, setScriptName] = useState("Yeni Analiz Betiği");
  const [scriptDesc, setScriptDesc] = useState("");
  const [scriptCategory, setScriptCategory] = useState("custom");
  const [scriptTags, setScriptTags] = useState("");
  const [code, setCode] = useState(DEFAULT_STARTER_CODE);
  const [dirty, setDirty] = useState(false);

  const [showParams, setShowParams] = useState(false);
  const [paramsText, setParamsText] = useState('{\n  "lum_target": 55,\n  "min_rms": 0.15\n}');
  const [timeoutSec, setTimeoutSec] = useState(300);

  const [saveOpen, setSaveOpen] = useState(false);
  const [apiOpen, setApiOpen] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const [clearedJobId, setClearedJobId] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const fileImportRef = useRef<HTMLInputElement | null>(null);
  const runRef = useRef<() => void>(() => {});
  const autoSwitchedOutRef = useRef<string | null>(null);

  const loadMeta = useCallback(async () => {
    if (!sidecarOnline) return;
    try {
      const [st, tpl, scr] = await Promise.all([
        api.getPythonLabStatus(),
        api.listPythonTemplates(),
        api.listPythonScripts(),
      ]);
      setStatus(st);
      setTemplates(tpl.templates ?? []);
      setScripts(scr.scripts ?? []);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  }, [sidecarOnline]);

  useEffect(() => {
    void loadMeta();
  }, [loadMeta]);

  const activeJob = jobId ? jobs.find((j) => j.job_id === jobId) ?? null : null;
  const visibleJob = activeJob && activeJob.job_id !== clearedJobId ? activeJob : null;

  const stdout = typeof visibleJob?.result?.stdout === "string" ? visibleJob.result.stdout : "";
  const stderr = typeof visibleJob?.result?.stderr === "string" ? visibleJob.result.stderr : "";
  const images: PythonLabImageOutput[] = Array.isArray(visibleJob?.result?.images)
    ? (visibleJob!.result!.images as PythonLabImageOutput[])
    : [];
  const tables: PythonLabTableOutput[] = Array.isArray(visibleJob?.result?.tables)
    ? (visibleJob!.result!.tables as PythonLabTableOutput[])
    : [];
  const savedFiles: string[] = Array.isArray(visibleJob?.result?.saved_files)
    ? (visibleJob!.result!.saved_files as string[])
    : [];
  const durationMs =
    typeof visibleJob?.result?.duration_ms === "number"
      ? visibleJob.result.duration_ms
      : null;

  // Auto-switch right output tab once when images/tables arrive if console has no error
  useEffect(() => {
    if (!visibleJob || visibleJob.job_id === autoSwitchedOutRef.current) return;
    if (visibleJob.status === "completed") {
      autoSwitchedOutRef.current = visibleJob.job_id;
      if (images.length > 0) setOutTab("images");
      else if (tables.length > 0) setOutTab("table");
      else setOutTab("console");
    } else if (visibleJob.status === "failed") {
      autoSwitchedOutRef.current = visibleJob.job_id;
      setOutTab("console");
    }
  }, [visibleJob, images.length, tables.length]);

  const parsedParams = useMemo<{ ok: boolean; value: Record<string, unknown> }>(() => {
    const raw = paramsText.trim();
    if (!raw) return { ok: true, value: {} };
    try {
      const p = JSON.parse(raw);
      if (p && typeof p === "object" && !Array.isArray(p)) {
        return { ok: true, value: p as Record<string, unknown> };
      }
      return { ok: false, value: {} };
    } catch {
      return { ok: false, value: {} };
    }
  }, [paramsText]);

  const handleRun = useCallback(async () => {
    if (!sidecarOnline || status?.enabled === false) return;
    if (!parsedParams.ok) {
      setErrMsg(dict.pythonLab.paramsInvalid);
      return;
    }
    setErrMsg(null);
    setClearedJobId(null);
    autoSwitchedOutRef.current = null;
    try {
      const res = await api.runPythonLab({
        code,
        input_dir: fileMode === "batch" ? inputDir.trim() : "",
        single_file: fileMode === "single" ? singleFile.trim() : undefined,
        output_dir: outputDir.trim(),
        params: parsedParams.value,
        timeout_sec: timeoutSec,
        script_name: scriptName.trim() || "Python Lab",
      });
      setJobId(res.job_id);
      trackJob(res.job_id, "python_lab", scriptName.trim() || dict.panels.python_lab);
      setOutTab("console");
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  }, [
    sidecarOnline,
    status?.enabled,
    parsedParams,
    dict.pythonLab.paramsInvalid,
    dict.panels.python_lab,
    code,
    fileMode,
    inputDir,
    singleFile,
    outputDir,
    timeoutSec,
    scriptName,
    trackJob,
  ]);

  useEffect(() => {
    runRef.current = () => {
      void handleRun();
    };
  }, [handleRun]);

  const editorExtensions = useMemo(
    () => [
      python(),
      keymap.of([
        {
          key: "Mod-Enter",
          run: () => {
            runRef.current();
            return true;
          },
        },
      ]),
    ],
    []
  );

  const handleSaveToLibrary = async (saveAsNew = false) => {
    const cleanName = scriptName.trim();
    if (!cleanName || !code.trim()) return;
    setErrMsg(null);
    try {
      const res = await api.savePythonScript({
        id: saveAsNew ? undefined : activeScriptId ?? undefined,
        name: cleanName,
        description: scriptDesc.trim(),
        category: scriptCategory.trim() || "custom",
        tags: scriptTags,
        code,
      });
      setScripts(res.scripts);
      setActiveScriptId(res.script.id);
      setDirty(false);
      setSaveOpen(false);
      setLibTab("library");
      pushNotification({
        level: "success",
        title: dict.pythonLab.saveToLibrary,
        message: res.script.name,
      });
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleLoadSaved = (sc: SavedPythonScript) => {
    setActiveScriptId(sc.id);
    setScriptName(sc.name);
    setScriptDesc(sc.description || "");
    setScriptCategory(sc.category || "custom");
    setScriptTags((sc.tags || []).join(", "));
    setCode(sc.code);
    setDirty(false);
    setConfirmDeleteId(null);
  };

  const handleLoadTemplate = (tpl: PythonTemplateItem) => {
    const title = pickLocalized(lang, {
      tr: tpl.title_tr,
      en: tpl.title_en,
      ku: tpl.title_ku,
    });
    const desc = pickLocalized(lang, {
      tr: tpl.desc_tr,
      en: tpl.desc_en,
      ku: tpl.desc_ku,
    });
    setActiveScriptId(null);
    setScriptName(title);
    setScriptDesc(desc);
    setScriptCategory(tpl.category);
    setScriptTags((tpl.tags || []).join(", "));
    setCode(tpl.code);
    setDirty(true);
  };

  const handleNewScript = () => {
    setActiveScriptId(null);
    setScriptName("Yeni Betik");
    setScriptDesc("");
    setScriptCategory("custom");
    setScriptTags("");
    setCode(DEFAULT_STARTER_CODE);
    setDirty(false);
  };

  const handleDeleteSaved = async (id: string) => {
    try {
      const res = await api.deletePythonScript(id);
      setScripts(res.scripts);
      if (activeScriptId === id) {
        setActiveScriptId(null);
        setDirty(true);
      }
      setConfirmDeleteId(null);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const handleImportPy = async (file: File | undefined) => {
    if (!file) return;
    try {
      const txt = await file.text();
      setActiveScriptId(null);
      setScriptName(file.name.replace(/\.py$/i, ""));
      setScriptDesc("");
      setCode(txt);
      setDirty(true);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : String(e));
    }
  };

  const q = libQuery.trim().toLowerCase();
  const filteredScripts = scripts.filter((s) => {
    if (!q) return true;
    return (
      s.name.toLowerCase().includes(q) ||
      s.description.toLowerCase().includes(q) ||
      s.category.toLowerCase().includes(q) ||
      s.tags.some((t) => t.toLowerCase().includes(q))
    );
  });

  const filteredTemplates = templates.filter((t) => {
    if (!q) return true;
    const title = pickLocalized(lang, { tr: t.title_tr, en: t.title_en, ku: t.title_ku });
    const desc = pickLocalized(lang, { tr: t.desc_tr, en: t.desc_en, ku: t.desc_ku });
    return (
      title.toLowerCase().includes(q) ||
      desc.toLowerCase().includes(q) ||
      t.category.toLowerCase().includes(q) ||
      t.tags.some((tg) => tg.toLowerCase().includes(q))
    );
  });

  const activeTable = tables[activeTableIdx] ?? tables[0] ?? null;
  const isDisabled = status?.enabled === false;
  const activeInput = fileMode === "single" ? singleFile : inputDir;

  return (
    <div className="flex h-full min-h-0 overflow-hidden">
      {/* Left Collapsible Script Library Panel */}
      {libOpen && (
        <aside
          className="glass-shell flex w-[268px] shrink-0 flex-col overflow-hidden border-r"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div className="flex flex-col gap-2 border-b p-3" style={{ borderColor: "var(--border-hairline)" }}>
            <KineticTabs<LibraryTab>
              layoutId="py-lib-tabs"
              size="sm"
              fullWidth
              value={libTab}
              onChange={setLibTab}
              items={[
                { id: "templates", label: dict.pythonLab.tabTemplates, icon: Sparkles, color: "var(--group-workbench)" },
                { id: "library", label: dict.pythonLab.tabLibrary, icon: BookMarked, badge: scripts.length, color: "var(--accent)" },
              ]}
            />
            <div className="relative">
              <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} />
              <input
                value={libQuery}
                onChange={(e) => setLibQuery(e.target.value)}
                placeholder={dict.pythonLab.searchScripts}
                className="ui-radius-sm h-7.5 w-full border bg-[var(--bg-canvas)] pr-2 pl-8 text-[11.5px] outline-none"
                style={{ borderColor: "var(--border-hairline)" }}
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2">
            {libTab === "templates" ? (
              <div className="flex flex-col gap-1.5">
                {filteredTemplates.map((tpl) => {
                  const title = pickLocalized(lang, {
                    tr: tpl.title_tr,
                    en: tpl.title_en,
                    ku: tpl.title_ku,
                  });
                  const desc = pickLocalized(lang, {
                    tr: tpl.desc_tr,
                    en: tpl.desc_en,
                    ku: tpl.desc_ku,
                  });
                  return (
                    <button
                      key={tpl.id}
                      type="button"
                      onClick={() => handleLoadTemplate(tpl)}
                      className="glass-card tactile-press ui-radius-md flex flex-col gap-1 border p-2.5 text-left hover:border-[var(--accent)]"
                      style={{ borderColor: "var(--border-hairline)" }}
                    >
                      <div className="flex items-center gap-1.5">
                        <Code2 className="h-3.5 w-3.5 shrink-0" style={{ color: "var(--group-workbench)" }} />
                        <span className="truncate text-[12px] font-semibold">{title}</span>
                      </div>
                      <p className="line-clamp-2 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                        {desc}
                      </p>
                      <div className="mt-0.5 flex flex-wrap gap-1">
                        {tpl.tags.slice(0, 3).map((tg) => (
                          <span
                            key={tg}
                            className="font-mono-num ui-radius-pill border px-1.5 py-0 text-[9.5px]"
                            style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
                          >
                            {tg}
                          </span>
                        ))}
                      </div>
                    </button>
                  );
                })}
              </div>
            ) : filteredScripts.length === 0 ? (
              <div className="p-4 text-center text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                {dict.pythonLab.emptyLibrary}
              </div>
            ) : (
              <div className="flex flex-col gap-1.5">
                {filteredScripts.map((sc) => {
                  const isAct = activeScriptId === sc.id;
                  return (
                    <div
                      key={sc.id}
                      onClick={() => handleLoadSaved(sc)}
                      className="glass-card ui-radius-md group flex cursor-pointer flex-col gap-1 border p-2.5"
                      style={{
                        backgroundColor: isAct ? "var(--accent-soft)" : undefined,
                        borderColor: isAct ? "var(--accent)" : "var(--border-hairline)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="min-w-0 flex-1 truncate text-[12px] font-semibold">
                          {sc.name}
                        </span>
                        <div className="flex shrink-0 items-center gap-0.5" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            title={dict.pythonLab.exportPy}
                            onClick={() => downloadText(`${safeFileSlug(sc.name)}.py`, sc.code)}
                            className="ui-radius-sm p-1 opacity-60 hover:bg-[var(--bg-hover)] hover:opacity-100"
                          >
                            <Download className="h-3 w-3" />
                          </button>
                          <button
                            type="button"
                            title={dict.common.delete}
                            onClick={() =>
                              confirmDeleteId === sc.id
                                ? void handleDeleteSaved(sc.id)
                                : setConfirmDeleteId(sc.id)
                            }
                            className="ui-radius-sm px-1 py-0.5 text-[10px] hover:bg-[var(--danger-crimson-soft)]"
                            style={{ color: "var(--danger-crimson)" }}
                          >
                            {confirmDeleteId === sc.id ? (
                              dict.pythonLab.deleteConfirm
                            ) : (
                              <Trash2 className="h-3 w-3" />
                            )}
                          </button>
                        </div>
                      </div>
                      {sc.description && (
                        <p className="line-clamp-2 text-[10.5px]" style={{ color: "var(--text-secondary)" }}>
                          {sc.description}
                        </p>
                      )}
                      <div className="flex flex-wrap gap-1">
                        <span
                          className="font-mono-num ui-radius-pill px-1.5 py-0 text-[9.5px]"
                          style={{ backgroundColor: "var(--bg-canvas)", color: "var(--accent)" }}
                        >
                          {sc.category}
                        </span>
                        {sc.tags.slice(0, 2).map((tg) => (
                          <span
                            key={tg}
                            className="font-mono-num ui-radius-pill border px-1.5 py-0 text-[9.5px]"
                            style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
                          >
                            {tg}
                          </span>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="grid shrink-0 grid-cols-2 gap-1.5 border-t p-2" style={{ borderColor: "var(--border-hairline)" }}>
            <button
              type="button"
              onClick={handleNewScript}
              className="tactile-press ui-radius-md inline-flex h-8 items-center justify-center gap-1 border text-[11px] font-medium hover:border-[var(--accent)]"
              style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
            >
              <FilePlus2 className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
              {dict.pythonLab.newScript}
            </button>
            <button
              type="button"
              onClick={() => fileImportRef.current?.click()}
              className="tactile-press ui-radius-md inline-flex h-8 items-center justify-center gap-1 border text-[11px] font-medium hover:border-[var(--accent)]"
              style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
            >
              <Upload className="h-3.5 w-3.5" style={{ color: "var(--group-stimulus)" }} />
              {dict.pythonLab.importPy}
            </button>
            <input
              ref={fileImportRef}
              type="file"
              accept=".py,.txt"
              className="hidden"
              onChange={(e) => {
                void handleImportPy(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
          </div>
        </aside>
      )}

      {/* Center Code Editor Workspace */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Toolbar */}
        <div
          className="glass-shell flex shrink-0 flex-col gap-2.5 border-b px-4 py-2.5"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <button
                type="button"
                onClick={() => setLibOpen((v) => !v)}
                title={libOpen ? dict.pythonLab.hideLibrary : dict.pythonLab.showLibrary}
                className="tactile-press ui-radius-sm flex h-7 w-7 shrink-0 items-center justify-center border"
                style={{ borderColor: "var(--border-hairline)", backgroundColor: "var(--bg-canvas)" }}
              >
                {libOpen ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
              </button>
              <h2 className="font-display truncate text-[15px] font-semibold">
                {scriptName || dict.panels.python_lab}
              </h2>
              {dirty && (
                <span
                  className="ui-radius-pill border px-1.5 py-0 text-[10px]"
                  style={{ borderColor: "var(--gate-amber-border)", color: "var(--gate-amber)" }}
                >
                  {dict.pythonLab.unsavedLabel}
                </span>
              )}
              {status && (
                <span
                  className="font-mono-num hidden rounded border px-1.5 py-0 text-[10px] sm:inline"
                  style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
                >
                  Python {status.python_version}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              {/* Suite API Snippet Inserter */}
              <Popover.Root open={apiOpen} onOpenChange={setApiOpen}>
                <Popover.Trigger asChild>
                  <button
                    type="button"
                    className="tactile-press ui-radius-md inline-flex h-7.5 items-center gap-1 border px-2.5 text-[11px] font-medium hover:border-[var(--accent)]"
                    style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
                  >
                    <Code2 className="h-3.5 w-3.5" style={{ color: "var(--group-workbench)" }} />
                    {dict.pythonLab.apiRef}
                  </button>
                </Popover.Trigger>
                <Popover.Portal>
                  <Popover.Content
                    align="end"
                    sideOffset={6}
                    className="glass-popover z-50 w-[330px] border p-2.5"
                    style={{ borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
                  >
                    <div className="mb-1.5 text-[11px] font-semibold" style={{ color: "var(--text-secondary)" }}>
                      {dict.pythonLab.apiRefTitle}
                    </div>
                    <div className="flex flex-col gap-1">
                      {SUITE_SNIPPETS.map((sn) => (
                        <button
                          key={sn.sig}
                          type="button"
                          onClick={() => {
                            setCode((prev) => (prev.endsWith("\n") ? prev : prev + "\n") + sn.insert);
                            setDirty(true);
                            setApiOpen(false);
                          }}
                          className="ui-radius-sm flex items-center justify-between gap-2 px-2 py-1.5 text-left hover:bg-[var(--bg-hover)]"
                        >
                          <code className="font-mono-num truncate text-[11px]" style={{ color: "var(--accent)" }}>
                            {sn.sig}
                          </code>
                          <span className="shrink-0 text-[10px]" style={{ color: "var(--text-muted)" }}>
                            {sn.note}
                          </span>
                        </button>
                      ))}
                    </div>
                  </Popover.Content>
                </Popover.Portal>
              </Popover.Root>

              {/* Save to Library Popover */}
              <Popover.Root open={saveOpen} onOpenChange={setSaveOpen}>
                <Popover.Trigger asChild>
                  <button
                    type="button"
                    className="tactile-press ui-radius-md inline-flex h-7.5 items-center gap-1 border px-2.5 text-[11px] font-medium hover:border-[var(--accent)]"
                    style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                  >
                    <BookmarkPlus className="h-3.5 w-3.5" style={{ color: "var(--accent)" }} />
                    {dict.pythonLab.saveToLibrary}
                  </button>
                </Popover.Trigger>
                <Popover.Portal>
                  <Popover.Content
                    align="end"
                    sideOffset={6}
                    className="glass-popover z-50 flex w-[290px] flex-col gap-2 border p-3 text-[12px]"
                    style={{ borderColor: "var(--border-strong)", color: "var(--text-primary)" }}
                  >
                    <input
                      value={scriptName}
                      onChange={(e) => setScriptName(e.target.value)}
                      placeholder={dict.pythonLab.scriptName}
                      className="ui-radius-sm h-8 border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none"
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                    <input
                      value={scriptDesc}
                      onChange={(e) => setScriptDesc(e.target.value)}
                      placeholder={dict.pythonLab.scriptDesc}
                      className="ui-radius-sm h-8 border bg-[var(--bg-canvas)] px-2 text-[12px] outline-none"
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                    <div className="grid grid-cols-2 gap-1.5">
                      <input
                        value={scriptCategory}
                        onChange={(e) => setScriptCategory(e.target.value)}
                        placeholder={dict.pythonLab.scriptCategory}
                        className="ui-radius-sm h-8 border bg-[var(--bg-canvas)] px-2 text-[11.5px] outline-none"
                        style={{ borderColor: "var(--border-hairline)" }}
                      />
                      <input
                        value={scriptTags}
                        onChange={(e) => setScriptTags(e.target.value)}
                        placeholder={dict.pythonLab.scriptTags}
                        className="ui-radius-sm h-8 border bg-[var(--bg-canvas)] px-2 text-[11.5px] outline-none"
                        style={{ borderColor: "var(--border-hairline)" }}
                      />
                    </div>
                    <div className="flex gap-1.5 pt-1">
                      <button
                        type="button"
                        disabled={!scriptName.trim()}
                        onClick={() => void handleSaveToLibrary(false)}
                        className="btn-spectrum tactile-press ui-radius-md h-8 flex-1 border text-[11.5px] font-semibold disabled:opacity-45"
                      >
                        {activeScriptId ? dict.pythonLab.updateScript : dict.common.save}
                      </button>
                      {activeScriptId && (
                        <button
                          type="button"
                          onClick={() => void handleSaveToLibrary(true)}
                          className="tactile-press ui-radius-md h-8 border px-2.5 text-[11px]"
                          style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-strong)" }}
                        >
                          +
                        </button>
                      )}
                    </div>
                  </Popover.Content>
                </Popover.Portal>
              </Popover.Root>

              <button
                type="button"
                onClick={() => downloadText(`${safeFileSlug(scriptName)}.py`, code)}
                title={dict.pythonLab.exportPy}
                className="tactile-press ui-radius-md inline-flex h-7.5 items-center gap-1 border px-2 text-[11px]"
                style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
              >
                <Download className="h-3.5 w-3.5" />
              </button>

              <button
                type="button"
                onClick={() => setShowParams((v) => !v)}
                className="tactile-press ui-radius-md inline-flex h-7.5 items-center gap-1 border px-2 text-[11px]"
                style={{
                  backgroundColor: showParams ? "var(--accent-soft)" : "var(--bg-canvas)",
                  borderColor: showParams ? "var(--accent)" : "var(--border-hairline)",
                  color: showParams ? "var(--accent)" : "var(--text-secondary)",
                }}
              >
                <SlidersHorizontal className="h-3 w-3" />
                <span className="hidden xl:inline">{dict.pythonLab.paramsToggle}</span>
              </button>

              <select
                value={timeoutSec}
                onChange={(e) => setTimeoutSec(Number(e.target.value))}
                title={dict.pythonLab.timeoutLabel}
                className="font-mono-num ui-radius-md h-7.5 border bg-[var(--bg-canvas)] px-1.5 text-[11px] outline-none"
                style={{ borderColor: "var(--border-hairline)" }}
              >
                <option value={60}>60s</option>
                <option value={300}>300s</option>
                <option value={900}>900s</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[180px] flex-1">
              <FolderPathField
                label={fileMode === "single" ? dict.desktop.inputFile : dict.batch.inputFolder}
                value={activeInput}
                onChange={fileMode === "single" ? setSingleFile : setInputDir}
                mode={fileMode === "single" ? "file" : "dir"}
                inspect
              />
            </div>
            <div className="min-w-[180px] flex-1">
              <FolderPathField
                label={dict.batch.outputFolder}
                value={outputDir}
                onChange={setOutputDir}
              />
            </div>
          </div>

          {showParams && (
            <div className="flex flex-col gap-1">
              <textarea
                value={paramsText}
                onChange={(e) => setParamsText(e.target.value)}
                rows={3}
                placeholder={dict.pythonLab.paramsPlaceholder}
                className="font-mono-num ui-radius-sm w-full resize-y border bg-[var(--bg-canvas)] p-2 text-[11.5px] outline-none"
                style={{ borderColor: parsedParams.ok ? "var(--border-hairline)" : "var(--danger-crimson)" }}
              />
              {!parsedParams.ok && (
                <span className="text-[11px]" style={{ color: "var(--danger-crimson)" }}>
                  {dict.pythonLab.paramsInvalid}
                </span>
              )}
            </div>
          )}

          {isDisabled && (
            <div
              className="ui-radius-md flex items-start gap-2 border p-2.5 text-[11.5px]"
              style={{
                backgroundColor: "var(--gate-amber-soft)",
                borderColor: "var(--gate-amber-border)",
              }}
            >
              <Lock className="mt-0.5 h-4 w-4 shrink-0" style={{ color: "var(--gate-amber)" }} />
              <div>
                <div className="font-semibold" style={{ color: "var(--gate-amber)" }}>
                  {dict.pythonLab.lockedTitle}
                </div>
                <p style={{ color: "var(--text-secondary)" }}>{dict.pythonLab.lockedBody}</p>
              </div>
            </div>
          )}
        </div>

        {/* CodeMirror 6 Editor */}
        <div className="selectable min-h-0 flex-1 overflow-auto" style={{ backgroundColor: theme === "darkroom" ? "#282c34" : "#FFFFFF" }}>
          <CodeMirror
            value={code}
            height="100%"
            theme={theme === "darkroom" ? oneDark : "light"}
            extensions={editorExtensions}
            onChange={(val) => {
              setCode(val);
              setDirty(true);
            }}
            basicSetup={{
              lineNumbers: true,
              foldGutter: true,
              highlightActiveLine: true,
              autocompletion: true,
              tabSize: 4,
            }}
            className="h-full text-[12.5px]"
          />
        </div>

        <JobRunBar
          job={activeJob}
          label={`${dict.pythonLab.runBtn} (${dict.pythonLab.runShortcutHint})`}
          disabled={isDisabled || !code.trim() || !parsedParams.ok}
          onRun={() => void handleRun()}
          errorMsg={errMsg}
        />
      </div>

      {/* Right Output Inspector */}
      <aside
        className="glass-shell flex w-[400px] shrink-0 flex-col overflow-hidden border-l"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <div className="flex shrink-0 items-center justify-between gap-2 border-b p-2" style={{ borderColor: "var(--border-hairline)" }}>
          <KineticTabs<OutputTab>
            layoutId="py-out-tabs"
            size="sm"
            value={outTab}
            onChange={setOutTab}
            items={[
              { id: "console", label: dict.pythonLab.tabConsole, icon: Terminal, color: stderr ? "var(--danger-crimson)" : "var(--accent)" },
              { id: "images", label: dict.pythonLab.tabImages, icon: ImageIcon, badge: images.length || undefined, color: "var(--group-stimulus)" },
              { id: "table", label: dict.pythonLab.tabTable, icon: Table2, badge: tables.length || undefined, color: "var(--group-analysis)" },
            ]}
          />
          {visibleJob && (
            <button
              type="button"
              title={dict.pythonLab.clearOutput}
              onClick={() => setClearedJobId(visibleJob.job_id)}
              className="tactile-press ui-radius-sm p-1.5 hover:bg-[var(--bg-hover)]"
              style={{ color: "var(--text-muted)" }}
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto p-3 text-[12px]">
          {outTab === "console" && (
            <div className="flex flex-col gap-2">
              {durationMs !== null && (
                <div className="font-mono-num flex flex-wrap items-center gap-3 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  <span>
                    {dict.pythonLab.durationLabel}: <strong style={{ color: "var(--text-primary)" }}>{durationMs} ms</strong>
                  </span>
                  {savedFiles.length > 0 && (
                    <span>
                      {dict.pythonLab.savedFilesLabel}: <strong style={{ color: "var(--ready-emerald)" }}>{savedFiles.length}</strong>
                    </span>
                  )}
                </div>
              )}

              {!stdout && !stderr ? (
                <p className="py-6 text-center text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                  {dict.pythonLab.noConsoleOutput}
                </p>
              ) : (
                <>
                  {stdout && (
                    <div className="relative">
                      <button
                        type="button"
                        onClick={() => void navigator.clipboard.writeText(stdout)}
                        title={dict.common.copy}
                        className="tactile-press ui-radius-sm absolute top-1.5 right-1.5 border p-1"
                        style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-hairline)" }}
                      >
                        <Copy className="h-3 w-3" />
                      </button>
                      <pre
                        className="selectable font-mono-num ui-radius-md overflow-x-auto whitespace-pre-wrap break-words border p-3 pr-8 text-[11.5px]"
                        style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
                      >
                        {stdout}
                      </pre>
                    </div>
                  )}
                  {stderr && (
                    <pre
                      className="selectable font-mono-num ui-radius-md overflow-x-auto whitespace-pre-wrap break-words border p-3 text-[11.5px]"
                      style={{
                        backgroundColor: "var(--danger-crimson-soft)",
                        borderColor: "var(--danger-crimson)",
                        color: "var(--danger-crimson)",
                      }}
                    >
                      {stderr}
                    </pre>
                  )}
                </>
              )}
            </div>
          )}

          {outTab === "images" && (
            images.length === 0 ? (
              <p className="py-6 text-center text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                {dict.pythonLab.noImagesOutput}
              </p>
            ) : (
              <div className="flex flex-col gap-3">
                {images.map((im, idx) => (
                  <figure
                    key={idx}
                    className="ui-radius-md overflow-hidden border"
                    style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--border-hairline)" }}
                  >
                    <div className="flex items-center justify-between gap-2 border-b px-2.5 py-1.5 text-[11px]" style={{ borderColor: "var(--border-hairline)" }}>
                      <span className="truncate font-medium">{im.title || `#${idx + 1}`}</span>
                      <div className="flex shrink-0 items-center gap-2">
                        <span className="font-mono-num text-[10px]" style={{ color: "var(--text-muted)" }}>
                          {im.width}×{im.height}
                        </span>
                        <button
                          type="button"
                          title={dict.pythonLab.downloadPng}
                          onClick={() => downloadDataUrl(`${safeFileSlug(im.title || `fig_${idx + 1}`)}.png`, im.data_url)}
                          className="tactile-press ui-radius-sm p-1 hover:bg-[var(--bg-hover)]"
                        >
                          <Download className="h-3 w-3" style={{ color: "var(--accent)" }} />
                        </button>
                      </div>
                    </div>
                    <div className="flex items-center justify-center p-2" style={{ backgroundColor: "#0D0F12" }}>
                      <img src={im.data_url} alt={im.title} className="max-h-[320px] max-w-full object-contain" />
                    </div>
                  </figure>
                ))}
              </div>
            )
          )}

          {outTab === "table" && (
            !activeTable ? (
              <p className="py-6 text-center text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                {dict.pythonLab.noTableOutput}
              </p>
            ) : (
              <div className="flex flex-col gap-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {tables.length > 1 ? (
                      <select
                        value={activeTableIdx}
                        onChange={(e) => setActiveTableIdx(Number(e.target.value))}
                        className="ui-radius-sm h-7 border bg-[var(--bg-canvas)] px-2 text-[11.5px]"
                        style={{ borderColor: "var(--border-hairline)" }}
                      >
                        {tables.map((tb, idx) => (
                          <option key={idx} value={idx}>
                            {tb.title || `#${idx + 1}`}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className="font-semibold">{activeTable.title || "Table"}</span>
                    )}
                    <span className="font-mono-num text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                      {activeTable.total_rows} {dict.pythonLab.rowsCount}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => exportTableCsv(activeTable)}
                    className="tactile-press ui-radius-sm inline-flex h-7 items-center gap-1 border px-2 text-[11px]"
                    style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-strong)" }}
                  >
                    <Download className="h-3 w-3" style={{ color: "var(--ready-emerald)" }} />
                    {dict.pythonLab.exportCsv}
                  </button>
                </div>

                <div className="ui-radius-md overflow-auto border" style={{ borderColor: "var(--border-hairline)" }}>
                  <table className="selectable font-mono-num w-full border-collapse text-left text-[11px]">
                    <thead style={{ backgroundColor: "var(--bg-elevated)" }}>
                      <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                        {activeTable.columns.map((c) => (
                          <th key={c} className="whitespace-nowrap px-2 py-1.5 font-semibold">
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {activeTable.rows.map((row, rIdx) => (
                        <tr key={rIdx} className="border-b last:border-b-0" style={{ borderColor: "var(--border-hairline)" }}>
                          {row.map((cell, cIdx) => (
                            <td key={cIdx} className="whitespace-nowrap px-2 py-1">
                              {cell === null ? "—" : String(cell)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )
          )}
        </div>
      </aside>
    </div>
  );
};
