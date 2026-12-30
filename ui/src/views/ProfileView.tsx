import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Archive,
  BarChart3,
  BookOpen,
  Check,
  Download,
  Lock,
  Plus,
  Search,
  Shield,
  Trash2,
  Unlock,
  Upload,
  User,
} from "lucide-react";
import { api } from "../api/client";
import type { NoteItem, SavedScenario, UserProfile } from "../api/types";
import { FolderPathField } from "../components/common/FolderPathField";
import { KineticTabs } from "../components/common/KineticTabs";
import { ProfilePasswordModal } from "../components/profile/ProfilePasswordModal";
import { useWorkbench } from "../context/WorkbenchContext";
import { useI18n } from "../i18n";

type ProfileTab = "overview" | "notebooks" | "stats" | "portability";

const COLOR_SWATCHES = [
  "#2F81F7",
  "#2EA043",
  "#D29922",
  "#E5534B",
  "#8250DF",
  "#0D9488",
  "#DB6D28",
  "#6E7681",
];

function downloadJsonFile(filename: string, data: unknown): void {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const ProfileView: React.FC = () => {
  const {
    profiles,
    activeProfileKey,
    profileRevision,
    refreshProfiles,
    switchProfile,
    pushNotification,
  } = useWorkbench();
  const { dict } = useI18n();

  const [selectedKey, setSelectedKey] = useState<string>(activeProfileKey);
  const [activeTab, setActiveTab] = useState<ProfileTab>("overview");
  const [showNewForm, setShowNewForm] = useState(false);
  const [confirmDeleteKey, setConfirmDeleteKey] = useState<string | null>(null);
  const [lockedTarget, setLockedTarget] = useState<UserProfile | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  // Create form state
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newColor, setNewColor] = useState(COLOR_SWATCHES[0]);
  const [newPw, setNewPw] = useState("");

  // Edit metadata & defaults
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editColor, setEditColor] = useState(COLOR_SWATCHES[0]);
  const [editEmail, setEditEmail] = useState("");
  const [editPhone, setEditPhone] = useState("");
  const [defIn, setDefIn] = useState("");
  const [defOut, setDefOut] = useState("");

  // Password form
  const [currPw, setCurrPw] = useState("");
  const [setPw, setSetPw] = useState("");

  // Notebooks & notes
  const [notebooks, setNotebooks] = useState<Record<string, NoteItem[]>>({ Genel: [] });
  const [activeNb, setActiveNb] = useState("Genel");
  const [newNbName, setNewNbName] = useState("");
  const [noteText, setNoteText] = useState("");
  const [noteSearch, setNoteSearch] = useState("");

  // Presets & scenarios
  const [allPresets, setAllPresets] = useState<Record<string, Record<string, unknown>>>({});
  const [scenarios, setScenarios] = useState<SavedScenario[]>([]);
  const [sharingDrafts, setSharingDrafts] = useState<
    Record<string, { visibility: "private" | "shared" | "public"; sharedWith: string }>
  >({});

  const importProfileRef = useRef<HTMLInputElement | null>(null);
  const importPresetsRef = useRef<HTMLInputElement | null>(null);

  const selectedProfile = useMemo(
    () =>
      profiles.find((p) => p.key === selectedKey) ??
      profiles.find((p) => p.key === activeProfileKey) ??
      profiles[0] ??
      null,
    [profiles, selectedKey, activeProfileKey]
  );

  const isViewingActive = Boolean(selectedProfile && selectedProfile.key === activeProfileKey);

  useEffect(() => {
    if (!selectedProfile) return;
    setSelectedKey(selectedProfile.key);
    setEditName(selectedProfile.display_name);
    setEditDesc(selectedProfile.description);
    setEditColor(selectedProfile.color || COLOR_SWATCHES[0]);
    setEditEmail(selectedProfile.contact.email);
    setEditPhone(selectedProfile.contact.phone);
    setDefIn(selectedProfile.profile_defaults.default_input_folder);
    setDefOut(selectedProfile.profile_defaults.default_output_folder);
    setCurrPw("");
    setSetPw("");
    setConfirmDeleteKey(null);
  }, [selectedProfile]);

  const loadActiveExtras = useCallback(async () => {
    try {
      const [nbRes, prRes, scRes] = await Promise.all([
        api.listNotebooks(),
        api.exportAllPresets(),
        api.listScenarios(),
      ]);
      setNotebooks(nbRes.notebooks);
      setActiveNb((curr) => (curr in nbRes.notebooks ? curr : "Genel"));
      setAllPresets(prRes.presets);
      setScenarios(scRes.scenarios);
      const drafts: Record<string, { visibility: "private" | "shared" | "public"; sharedWith: string }> = {};
      for (const sc of scRes.scenarios) {
        drafts[sc.name] = {
          visibility: sc.visibility ?? "private",
          sharedWith: (sc.shared_with ?? []).join(", "),
        };
      }
      setSharingDrafts(drafts);
    } catch {
      // Ignore transient offline errors
    }
  }, []);

  useEffect(() => {
    void loadActiveExtras();
  }, [loadActiveExtras, activeProfileKey, profileRevision]);

  const notifyOk = (msg: string) => {
    setErrMsg(null);
    setStatusMsg(msg);
    pushNotification({ level: "success", title: dict.profile.title, message: msg });
  };

  const notifyErr = (e: unknown) => {
    const msg = e instanceof Error ? e.message : String(e);
    setStatusMsg(null);
    setErrMsg(msg);
  };

  const handleRequestSwitch = async (p: UserProfile) => {
    if (p.key === activeProfileKey) return;
    if (p.password_enabled) {
      setLockedTarget(p);
      return;
    }
    const res = await switchProfile(p.key);
    if (!res.ok) {
      if (res.requiresPassword) setLockedTarget(p);
      else setErrMsg(res.error || dict.profile.wrongPassword);
    } else {
      setSelectedKey(p.key);
    }
  };

  const handleCreateProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    try {
      const res = await api.createProfile({
        display_name: newName.trim(),
        description: newDesc.trim(),
        color: newColor,
        password: newPw,
      });
      await refreshProfiles();
      setSelectedKey(res.key);
      setNewName("");
      setNewDesc("");
      setNewPw("");
      setShowNewForm(false);
      notifyOk(res.key);
    } catch (err) {
      notifyErr(err);
    }
  };

  const handleSaveMetadata = async () => {
    if (!selectedProfile) return;
    try {
      await api.updateProfile(selectedProfile.key, {
        display_name: editName.trim(),
        description: editDesc.trim(),
        color: editColor,
        contact_email: editEmail.trim(),
        contact_phone: editPhone.trim(),
      });
      await refreshProfiles();
      notifyOk(dict.common.saved);
    } catch (err) {
      notifyErr(err);
    }
  };

  const handleSaveDefaults = async () => {
    if (!selectedProfile) return;
    try {
      await api.updateProfileDefaults(selectedProfile.key, {
        default_input_folder: defIn.trim(),
        default_output_folder: defOut.trim(),
      });
      await refreshProfiles();
      notifyOk(dict.common.saved);
    } catch (err) {
      notifyErr(err);
    }
  };

  const handlePasswordAction = async (action: "set" | "clear") => {
    if (!selectedProfile) return;
    try {
      await api.updateProfilePassword(selectedProfile.key, {
        action,
        current_password: currPw,
        new_password: setPw,
      });
      setCurrPw("");
      setSetPw("");
      await refreshProfiles();
      notifyOk(dict.common.saved);
    } catch (err) {
      notifyErr(err);
    }
  };

  const handleDeleteProfile = async () => {
    if (!selectedProfile) return;
    try {
      const res = await api.deleteProfile(selectedProfile.key);
      await refreshProfiles();
      setSelectedKey(res.active_user);
      setConfirmDeleteKey(null);
      notifyOk(selectedProfile.display_name);
    } catch (err) {
      notifyErr(err);
    }
  };

  const handleExportProfile = async () => {
    if (!selectedProfile) return;
    try {
      const res = await api.exportProfile(selectedProfile.key);
      downloadJsonFile(`visuopy_profile_${res.key}.json`, res.profile);
    } catch (err) {
      notifyErr(err);
    }
  };

  const handleImportProfileFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text()) as Record<string, unknown>;
      const res = await api.importProfile(parsed);
      await refreshProfiles();
      setSelectedKey(res.key);
      notifyOk(res.key);
    } catch (err) {
      notifyErr(err);
    }
  };

  const handleImportPresetsFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text()) as Record<string, Record<string, unknown>>;
      await api.importAllPresets(parsed);
      await loadActiveExtras();
      await refreshProfiles();
      notifyOk(dict.common.saved);
    } catch (err) {
      notifyErr(err);
    }
  };

  const filteredNotes = useMemo(() => {
    const list = notebooks[activeNb] ?? [];
    const q = noteSearch.trim().toLowerCase();
    if (!q) return list.map((item, idx) => ({ item, idx }));
    return list
      .map((item, idx) => ({ item, idx }))
      .filter(({ item }) => item.text.toLowerCase().includes(q));
  }, [notebooks, activeNb, noteSearch]);

  const inputCls =
    "h-8 w-full border bg-[var(--bg-canvas)] px-2.5 text-[12px] outline-none";

  const tabs: { id: ProfileTab; label: string }[] = [
    { id: "overview", label: dict.profile.tabOverview },
    { id: "notebooks", label: dict.profile.tabNotebooks },
    { id: "stats", label: dict.profile.tabStats },
    { id: "portability", label: dict.profile.tabPortability },
  ];

  const favEntries = selectedProfile
    ? Object.entries(selectedProfile.favorite_tools).sort((a, b) => b[1] - a[1])
    : [];
  const favMax = favEntries[0]?.[1] ?? 1;

  return (
    <div className="flex h-full min-h-0 overflow-hidden">
      {/* Left Master List */}
      <aside
        className="flex w-[264px] shrink-0 flex-col border-r overflow-hidden"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-hairline)",
        }}
      >
        <div
          className="flex shrink-0 flex-col gap-2 border-b p-3"
          style={{ borderColor: "var(--border-hairline)" }}
        >
          <div className="flex items-center justify-between">
            <span className="font-display text-[13.5px] font-semibold">
              {dict.profile.title}
            </span>
            <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
              {profiles.length}
            </span>
          </div>
          <div className="flex gap-1.5">
            <button
              type="button"
              onClick={() => setShowNewForm((v) => !v)}
              className="flex h-7 flex-1 items-center justify-center gap-1 border text-[11px] font-medium"
              style={{
                backgroundColor: "var(--accent)",
                borderColor: "var(--accent)",
                color: "#FFFFFF",
              }}
            >
              <Plus className="h-3.5 w-3.5" />
              <span>{dict.profile.newProfile}</span>
            </button>
            <button
              type="button"
              onClick={() => importProfileRef.current?.click()}
              title={dict.profile.importJson}
              className="flex h-7 w-7 shrink-0 items-center justify-center border"
              style={{
                backgroundColor: "var(--bg-elevated)",
                borderColor: "var(--border-strong)",
              }}
            >
              <Upload className="h-3.5 w-3.5" />
            </button>
            <input
              ref={importProfileRef}
              type="file"
              accept=".json"
              className="hidden"
              onChange={(e) => void handleImportProfileFile(e)}
            />
          </div>

          {showNewForm && (
            <form
              onSubmit={(e) => void handleCreateProfile(e)}
              className="flex flex-col gap-2 border-t pt-2.5 text-[11.5px]"
              style={{ borderColor: "var(--border-hairline)" }}
            >
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder={dict.profile.displayName}
                className={inputCls}
                style={{ borderColor: "var(--border-hairline)" }}
                required
              />
              <input
                value={newDesc}
                onChange={(e) => setNewDesc(e.target.value)}
                placeholder={dict.profile.description}
                className={inputCls}
                style={{ borderColor: "var(--border-hairline)" }}
              />
              <input
                type="password"
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                placeholder={`${dict.profile.newPassword} (${dict.common.all})`}
                className={inputCls}
                style={{ borderColor: "var(--border-hairline)" }}
              />
              <div className="flex flex-wrap gap-1.5">
                {COLOR_SWATCHES.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setNewColor(c)}
                    className="h-4 w-4 border"
                    style={{
                      backgroundColor: c,
                      borderColor: newColor === c ? "var(--text-primary)" : "transparent",
                    }}
                  />
                ))}
              </div>
              <button
                type="submit"
                className="h-7 border text-[11.5px] font-semibold"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  borderColor: "var(--border-strong)",
                }}
              >
                {dict.profile.createBtn}
              </button>
            </form>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-1.5">
          {profiles.map((p) => {
            const isSelected = selectedProfile?.key === p.key;
            const isAct = p.key === activeProfileKey;
            return (
              <button
                key={p.key}
                type="button"
                onClick={() => setSelectedKey(p.key)}
                className="mb-1 flex w-full items-center gap-2.5 border p-2 text-left"
                style={{
                  backgroundColor: isSelected ? "var(--bg-elevated)" : "transparent",
                  borderColor: isSelected ? "var(--accent)" : "transparent",
                }}
              >
                <span
                  className="font-display flex h-7 w-7 shrink-0 items-center justify-center text-[11px] font-semibold text-white"
                  style={{ backgroundColor: p.color || "var(--accent)" }}
                >
                  {(p.display_name.trim()[0] || "Y").toUpperCase()}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate text-[12px] font-medium">{p.display_name}</span>
                    {p.password_enabled && (
                      <Lock className="h-3 w-3 shrink-0" style={{ color: "var(--gate-amber)" }} />
                    )}
                  </div>
                  <div className="font-mono-num truncate text-[10px]" style={{ color: "var(--text-muted)" }}>
                    {p.key}
                  </div>
                </div>
                {isAct && (
                  <span
                    className="shrink-0 border px-1 py-0 text-[9.5px] font-medium"
                    style={{
                      backgroundColor: "var(--ready-emerald-soft)",
                      borderColor: "var(--ready-emerald)",
                      color: "var(--ready-emerald)",
                    }}
                  >
                    {dict.profile.activeBadge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </aside>

      {/* Right Workspace */}
      {selectedProfile && (
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          {/* Header Banner */}
          <div
            className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b px-5 py-3"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-hairline)",
            }}
          >
            <div className="flex min-w-0 items-center gap-3">
              <span
                className="font-display flex h-10 w-10 shrink-0 items-center justify-center text-[15px] font-semibold text-white"
                style={{ backgroundColor: selectedProfile.color || "var(--accent)" }}
              >
                {(selectedProfile.display_name.trim()[0] || "Y").toUpperCase()}
              </span>
              <div className="min-w-0">
                <h2 className="font-display truncate text-[17px] font-semibold">
                  {selectedProfile.display_name}
                </h2>
                <div className="font-mono-num flex items-center gap-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  <span>{selectedProfile.key}</span>
                  {selectedProfile.created_at && <span>· {selectedProfile.created_at}</span>}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {!isViewingActive && (
                <button
                  type="button"
                  onClick={() => void handleRequestSwitch(selectedProfile)}
                  className="inline-flex h-8 items-center gap-1.5 border px-3 text-[12px] font-semibold"
                  style={{
                    backgroundColor: "var(--accent)",
                    borderColor: "var(--accent)",
                    color: "#FFFFFF",
                  }}
                >
                  <Check className="h-3.5 w-3.5" />
                  <span>{dict.profile.switchProfile}</span>
                </button>
              )}
              <button
                type="button"
                onClick={() => void handleExportProfile()}
                className="inline-flex h-8 items-center gap-1.5 border px-2.5 text-[11.5px]"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  borderColor: "var(--border-strong)",
                }}
              >
                <Download className="h-3.5 w-3.5" />
                <span>{dict.profile.exportJson}</span>
              </button>
              {selectedProfile.key !== "Varsayilan" && profiles.length > 1 && (
                <button
                  type="button"
                  onClick={() =>
                    confirmDeleteKey === selectedProfile.key
                      ? void handleDeleteProfile()
                      : setConfirmDeleteKey(selectedProfile.key)
                  }
                  className="inline-flex h-8 items-center gap-1.5 border px-2.5 text-[11.5px]"
                  style={{
                    backgroundColor:
                      confirmDeleteKey === selectedProfile.key
                        ? "var(--danger-crimson)"
                        : "var(--danger-crimson-soft)",
                    borderColor: "var(--danger-crimson)",
                    color:
                      confirmDeleteKey === selectedProfile.key
                        ? "#FFFFFF"
                        : "var(--danger-crimson)",
                  }}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span>
                    {confirmDeleteKey === selectedProfile.key
                      ? dict.profile.confirmDeleteProfile
                      : dict.profile.deleteProfile}
                  </span>
                </button>
              )}
            </div>
          </div>

          {/* Kinetic Tab Bar */}
          <div
            className="glass-shell flex shrink-0 border-b px-5 py-2"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <KineticTabs<ProfileTab>
              layoutId="profile-tabs-pill"
              size="sm"
              value={activeTab}
              onChange={setActiveTab}
              items={tabs.map((t) => ({
                id: t.id,
                label: t.label,
                icon:
                  t.id === "overview"
                    ? User
                    : t.id === "notebooks"
                      ? BookOpen
                      : t.id === "stats"
                        ? BarChart3
                        : Archive,
                color:
                  t.id === "overview"
                    ? "var(--accent)"
                    : t.id === "notebooks"
                      ? "var(--group-stimulus)"
                      : t.id === "stats"
                        ? "var(--group-analysis)"
                        : "var(--group-system)",
              }))}
            />
          </div>

          {(errMsg || statusMsg) && (
            <div
              className="shrink-0 border-b px-5 py-1.5 text-[11.5px]"
              style={{
                backgroundColor: errMsg
                  ? "var(--danger-crimson-soft)"
                  : "var(--ready-emerald-soft)",
                borderColor: errMsg ? "var(--danger-crimson)" : "var(--ready-emerald)",
                color: errMsg ? "var(--danger-crimson)" : "var(--ready-emerald)",
              }}
            >
              {errMsg || statusMsg}
            </div>
          )}

          {/* Tab Body */}
          <div className="flex-1 overflow-y-auto p-5">
            {activeTab === "overview" && (
              <div className="mx-auto grid max-w-[900px] gap-5 lg:grid-cols-2">
                {/* Identity */}
                <section
                  className="flex flex-col gap-3 border p-4"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  <h3 className="font-display text-[13.5px] font-semibold">
                    {dict.profile.tabOverview}
                  </h3>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>
                      {dict.profile.displayName}
                    </span>
                    <input
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                  </label>
                  <label className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>
                      {dict.profile.description}
                    </span>
                    <input
                      value={editDesc}
                      onChange={(e) => setEditDesc(e.target.value)}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="flex flex-col gap-1 text-[11.5px]">
                      <span style={{ color: "var(--text-secondary)" }}>
                        {dict.profile.contactEmail}
                      </span>
                      <input
                        value={editEmail}
                        onChange={(e) => setEditEmail(e.target.value)}
                        className={inputCls}
                        style={{ borderColor: "var(--border-hairline)" }}
                      />
                    </label>
                    <label className="flex flex-col gap-1 text-[11.5px]">
                      <span style={{ color: "var(--text-secondary)" }}>
                        {dict.profile.contactPhone}
                      </span>
                      <input
                        value={editPhone}
                        onChange={(e) => setEditPhone(e.target.value)}
                        className={inputCls}
                        style={{ borderColor: "var(--border-hairline)" }}
                      />
                    </label>
                  </div>
                  <div className="flex flex-col gap-1 text-[11.5px]">
                    <span style={{ color: "var(--text-secondary)" }}>
                      {dict.profile.colorLabel}
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {COLOR_SWATCHES.map((c) => (
                        <button
                          key={c}
                          type="button"
                          onClick={() => setEditColor(c)}
                          className="h-6 w-6 border-2"
                          style={{
                            backgroundColor: c,
                            borderColor: editColor === c ? "var(--text-primary)" : "transparent",
                          }}
                        />
                      ))}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => void handleSaveMetadata()}
                    className="mt-1 h-8 self-start border px-4 text-[12px] font-semibold"
                    style={{
                      backgroundColor: "var(--accent)",
                      borderColor: "var(--accent)",
                      color: "#FFFFFF",
                    }}
                  >
                    {dict.common.save}
                  </button>
                </section>

                <div className="flex flex-col gap-5">
                  {/* Password Card */}
                  <section
                    className="flex flex-col gap-3 border p-4"
                    style={{
                      backgroundColor: "var(--bg-surface)",
                      borderColor: "var(--border-hairline)",
                    }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Shield className="h-4 w-4" style={{ color: "var(--accent)" }} />
                        <h3 className="font-display text-[13.5px] font-semibold">
                          {dict.profile.passwordTitle}
                        </h3>
                      </div>
                      <span
                        className="inline-flex items-center gap-1 border px-2 py-0.5 text-[10.5px] font-medium"
                        style={{
                          backgroundColor: selectedProfile.password_enabled
                            ? "var(--gate-amber-soft)"
                            : "var(--bg-canvas)",
                          borderColor: selectedProfile.password_enabled
                            ? "var(--gate-amber)"
                            : "var(--border-hairline)",
                          color: selectedProfile.password_enabled
                            ? "var(--gate-amber)"
                            : "var(--text-muted)",
                        }}
                      >
                        {selectedProfile.password_enabled ? (
                          <Lock className="h-3 w-3" />
                        ) : (
                          <Unlock className="h-3 w-3" />
                        )}
                        {selectedProfile.password_enabled
                          ? dict.profile.passwordEnabled
                          : dict.profile.passwordDisabled}
                      </span>
                    </div>

                    {selectedProfile.password_enabled && (
                      <input
                        type="password"
                        value={currPw}
                        onChange={(e) => setCurrPw(e.target.value)}
                        placeholder={dict.profile.currentPassword}
                        className={inputCls}
                        style={{ borderColor: "var(--border-hairline)" }}
                      />
                    )}
                    <input
                      type="password"
                      value={setPw}
                      onChange={(e) => setSetPw(e.target.value)}
                      placeholder={dict.profile.newPassword}
                      className={inputCls}
                      style={{ borderColor: "var(--border-hairline)" }}
                    />
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={!setPw.trim()}
                        onClick={() => void handlePasswordAction("set")}
                        className="h-8 border px-3 text-[12px] font-medium disabled:opacity-45"
                        style={{
                          backgroundColor: "var(--bg-elevated)",
                          borderColor: "var(--border-strong)",
                        }}
                      >
                        {dict.profile.setPassword}
                      </button>
                      {selectedProfile.password_enabled && (
                        <button
                          type="button"
                          onClick={() => void handlePasswordAction("clear")}
                          className="h-8 border px-3 text-[12px] font-medium"
                          style={{
                            borderColor: "var(--danger-crimson)",
                            color: "var(--danger-crimson)",
                          }}
                        >
                          {dict.profile.removePassword}
                        </button>
                      )}
                    </div>
                  </section>

                  {/* Defaults */}
                  <section
                    className="flex flex-col gap-3 border p-4"
                    style={{
                      backgroundColor: "var(--bg-surface)",
                      borderColor: "var(--border-hairline)",
                    }}
                  >
                    <h3 className="font-display text-[13.5px] font-semibold">
                      {dict.profile.defaultFoldersTitle}
                    </h3>
                    <FolderPathField
                      label={dict.profile.defaultInputFolder}
                      value={defIn}
                      onChange={setDefIn}
                    />
                    <FolderPathField
                      label={dict.profile.defaultOutputFolder}
                      value={defOut}
                      onChange={setDefOut}
                    />
                    <button
                      type="button"
                      onClick={() => void handleSaveDefaults()}
                      className="h-8 self-start border px-4 text-[12px] font-medium"
                      style={{
                        backgroundColor: "var(--bg-elevated)",
                        borderColor: "var(--border-strong)",
                      }}
                    >
                      {dict.profile.saveDefaults}
                    </button>
                  </section>
                </div>
              </div>
            )}

            {activeTab === "notebooks" && (
              <div className="mx-auto flex max-w-[900px] flex-col gap-4">
                {!isViewingActive ? (
                  <div
                    className="border p-4 text-[12.5px]"
                    style={{
                      backgroundColor: "var(--gate-amber-soft)",
                      borderColor: "var(--gate-amber-border)",
                      color: "var(--gate-amber)",
                    }}
                  >
                    {dict.profile.switchFirstHint}
                  </div>
                ) : (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {Object.keys(notebooks).map((nb) => (
                          <button
                            key={nb}
                            type="button"
                            onClick={() => setActiveNb(nb)}
                            className="inline-flex h-7 items-center gap-1.5 border px-2.5 text-[11.5px] font-medium"
                            style={{
                              backgroundColor:
                                activeNb === nb ? "var(--bg-elevated)" : "var(--bg-surface)",
                              borderColor:
                                activeNb === nb ? "var(--accent)" : "var(--border-hairline)",
                            }}
                          >
                            <span>{nb}</span>
                            <span className="font-mono-num text-[10px]" style={{ color: "var(--text-muted)" }}>
                              {notebooks[nb]?.length ?? 0}
                            </span>
                          </button>
                        ))}
                        {activeNb !== "Genel" && (
                          <button
                            type="button"
                            onClick={async () => {
                              try {
                                const res = await api.deleteNotebook(activeNb);
                                setNotebooks(res.notebooks);
                                setActiveNb("Genel");
                                await refreshProfiles();
                              } catch (err) {
                                notifyErr(err);
                              }
                            }}
                            title={dict.profile.deleteNotebook}
                            className="flex h-7 items-center gap-1 border px-2 text-[11px]"
                            style={{
                              borderColor: "var(--danger-crimson)",
                              color: "var(--danger-crimson)",
                            }}
                          >
                            <Trash2 className="h-3 w-3" />
                          </button>
                        )}
                      </div>

                      <div className="flex items-center gap-1.5">
                        <input
                          value={newNbName}
                          onChange={(e) => setNewNbName(e.target.value)}
                          placeholder={dict.profile.newNotebookPlaceholder}
                          className="h-7 w-40 border bg-[var(--bg-canvas)] px-2 text-[11.5px] outline-none"
                          style={{ borderColor: "var(--border-hairline)" }}
                        />
                        <button
                          type="button"
                          disabled={!newNbName.trim()}
                          onClick={async () => {
                            try {
                              const res = await api.createNotebook(newNbName.trim());
                              setNotebooks(res.notebooks);
                              setActiveNb(newNbName.trim());
                              setNewNbName("");
                              await refreshProfiles();
                            } catch (err) {
                              notifyErr(err);
                            }
                          }}
                          className="h-7 border px-2.5 text-[11px] font-medium disabled:opacity-45"
                          style={{
                            backgroundColor: "var(--bg-elevated)",
                            borderColor: "var(--border-strong)",
                          }}
                        >
                          {dict.profile.addNotebook}
                        </button>
                      </div>
                    </div>

                    <div className="flex gap-2">
                      <textarea
                        rows={2}
                        value={noteText}
                        onChange={(e) => setNoteText(e.target.value)}
                        placeholder={dict.profile.notePlaceholder}
                        className="flex-1 border bg-[var(--bg-canvas)] p-2.5 text-[12px] outline-none"
                        style={{ borderColor: "var(--border-hairline)" }}
                      />
                      <button
                        type="button"
                        disabled={!noteText.trim()}
                        onClick={async () => {
                          try {
                            const res = await api.addNote(activeNb, noteText.trim());
                            setNotebooks(res.notebooks);
                            setNoteText("");
                            await refreshProfiles();
                          } catch (err) {
                            notifyErr(err);
                          }
                        }}
                        className="w-28 shrink-0 border text-[12px] font-semibold disabled:opacity-45"
                        style={{
                          backgroundColor: "var(--accent)",
                          borderColor: "var(--accent)",
                          color: "#FFFFFF",
                        }}
                      >
                        {dict.profile.addNote}
                      </button>
                    </div>

                    <div className="flex items-center gap-2 border bg-[var(--bg-canvas)] px-2.5 h-8" style={{ borderColor: "var(--border-hairline)" }}>
                      <Search className="h-3.5 w-3.5" style={{ color: "var(--text-muted)" }} />
                      <input
                        value={noteSearch}
                        onChange={(e) => setNoteSearch(e.target.value)}
                        placeholder={dict.profile.searchNotes}
                        className="flex-1 bg-transparent text-[12px] outline-none"
                      />
                    </div>

                    {filteredNotes.length === 0 ? (
                      <div className="border p-6 text-center text-[12px]" style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}>
                        {dict.profile.noNotes}
                      </div>
                    ) : (
                      <div className="flex flex-col gap-2">
                        {filteredNotes.map(({ item, idx }) => (
                          <div
                            key={`${activeNb}-${idx}`}
                            className="flex items-start justify-between gap-3 border p-3"
                            style={{
                              backgroundColor: "var(--bg-surface)",
                              borderColor: "var(--border-hairline)",
                            }}
                          >
                            <div className="min-w-0 flex-1">
                              <p className="selectable whitespace-pre-wrap text-[12.5px]">{item.text}</p>
                              <div className="font-mono-num mt-1 text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                                {item.date}
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={async () => {
                                try {
                                  const res = await api.deleteNote(activeNb, idx);
                                  setNotebooks(res.notebooks);
                                  await refreshProfiles();
                                } catch (err) {
                                  notifyErr(err);
                                }
                              }}
                              className="p-1 hover:opacity-75"
                              style={{ color: "var(--danger-crimson)" }}
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            )}

            {activeTab === "stats" && (
              <div className="mx-auto flex max-w-[900px] flex-col gap-5">
                <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  {[
                    { label: dict.profile.totalRuns, val: selectedProfile.usage_stats.total_runs },
                    { label: dict.profile.totalSteps, val: selectedProfile.usage_stats.total_steps },
                    { label: dict.profile.totalProcessed, val: selectedProfile.usage_stats.total_processed },
                    { label: dict.profile.totalErrors, val: selectedProfile.usage_stats.total_errors },
                  ].map((kpi) => (
                    <div
                      key={kpi.label}
                      className="border p-3.5"
                      style={{
                        backgroundColor: "var(--bg-surface)",
                        borderColor: "var(--border-hairline)",
                      }}
                    >
                      <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {kpi.label}
                      </div>
                      <div className="font-mono-num mt-1 text-[22px] font-semibold">
                        {kpi.val}
                      </div>
                    </div>
                  ))}
                </div>

                {favEntries.length > 0 && (
                  <section
                    className="border p-4"
                    style={{
                      backgroundColor: "var(--bg-surface)",
                      borderColor: "var(--border-hairline)",
                    }}
                  >
                    <h3 className="font-display mb-3 text-[13.5px] font-semibold">
                      {dict.profile.favoriteTools}
                    </h3>
                    <div className="flex flex-col gap-2">
                      {favEntries.slice(0, 8).map(([tool, count]) => (
                        <div key={tool} className="flex items-center gap-3 text-[12px]">
                          <span className="font-mono-num w-36 truncate" style={{ color: "var(--text-secondary)" }}>
                            {tool}
                          </span>
                          <div className="h-2 flex-1" style={{ backgroundColor: "var(--bg-canvas)" }}>
                            <div
                              className="h-full"
                              style={{
                                width: `${Math.max(4, Math.round((count / favMax) * 100))}%`,
                                backgroundColor: selectedProfile.color || "var(--accent)",
                              }}
                            />
                          </div>
                          <span className="font-mono-num w-10 text-right font-medium">{count}</span>
                        </div>
                      ))}
                    </div>
                  </section>
                )}

                <section
                  className="border"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  <div className="border-b px-4 py-2.5 text-[13px] font-semibold font-display" style={{ borderColor: "var(--border-hairline)" }}>
                    {dict.profile.runHistory}
                  </div>
                  {selectedProfile.usage_stats.history.length === 0 ? (
                    <div className="p-6 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                      {dict.profile.noHistory}
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-[11.5px]">
                        <thead style={{ backgroundColor: "var(--bg-canvas)" }}>
                          <tr className="border-b" style={{ borderColor: "var(--border-hairline)" }}>
                            <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>Timestamp</th>
                            <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>Tool</th>
                            <th className="px-3 py-2 text-right font-medium" style={{ color: "var(--text-muted)" }}>Processed</th>
                            <th className="px-3 py-2 text-right font-medium" style={{ color: "var(--text-muted)" }}>Errors</th>
                            <th className="px-3 py-2 font-medium" style={{ color: "var(--text-muted)" }}>Status</th>
                          </tr>
                        </thead>
                        <tbody className="font-mono-num">
                          {selectedProfile.usage_stats.history.map((h, i) => (
                            <tr key={i} className="border-b last:border-b-0" style={{ borderColor: "var(--border-hairline)" }}>
                              <td className="px-3 py-1.5" style={{ color: "var(--text-secondary)" }}>{h.ts}</td>
                              <td className="px-3 py-1.5">{h.tool}</td>
                              <td className="px-3 py-1.5 text-right">{h.processed}/{h.total}</td>
                              <td className="px-3 py-1.5 text-right" style={{ color: h.errors > 0 ? "var(--danger-crimson)" : "var(--text-muted)" }}>
                                {h.errors}
                              </td>
                              <td className="px-3 py-1.5" style={{ color: h.success ? "var(--ready-emerald)" : "var(--danger-crimson)" }}>
                                {h.success ? "OK" : "ERR"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>
              </div>
            )}

            {activeTab === "portability" && (
              <div className="mx-auto flex max-w-[900px] flex-col gap-5">
                {!isViewingActive ? (
                  <div
                    className="border p-4 text-[12.5px]"
                    style={{
                      backgroundColor: "var(--gate-amber-soft)",
                      borderColor: "var(--gate-amber-border)",
                      color: "var(--gate-amber)",
                    }}
                  >
                    {dict.profile.switchFirstHint}
                  </div>
                ) : (
                  <>
                    {/* Presets Portability */}
                    <section
                      className="flex flex-col gap-3 border p-4"
                      style={{
                        backgroundColor: "var(--bg-surface)",
                        borderColor: "var(--border-hairline)",
                      }}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="font-display text-[13.5px] font-semibold">
                          {dict.profile.presetsTitle}
                        </h3>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              downloadJsonFile(
                                `visuopy_presets_${activeProfileKey}.json`,
                                allPresets
                              )
                            }
                            className="inline-flex h-7 items-center gap-1.5 border px-2.5 text-[11.5px]"
                            style={{
                              backgroundColor: "var(--bg-elevated)",
                              borderColor: "var(--border-strong)",
                            }}
                          >
                            <Download className="h-3.5 w-3.5" />
                            <span>{dict.profile.exportPresets}</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => importPresetsRef.current?.click()}
                            className="inline-flex h-7 items-center gap-1.5 border px-2.5 text-[11.5px]"
                            style={{
                              backgroundColor: "var(--bg-elevated)",
                              borderColor: "var(--border-strong)",
                            }}
                          >
                            <Upload className="h-3.5 w-3.5" />
                            <span>{dict.profile.importPresets}</span>
                          </button>
                          <input
                            ref={importPresetsRef}
                            type="file"
                            accept=".json"
                            className="hidden"
                            onChange={(e) => void handleImportPresetsFile(e)}
                          />
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {Object.entries(allPresets).map(([tool, map]) => (
                          <div
                            key={tool}
                            className="font-mono-num border px-2.5 py-1 text-[11.5px]"
                            style={{
                              backgroundColor: "var(--bg-canvas)",
                              borderColor: "var(--border-hairline)",
                            }}
                          >
                            {tool}: <strong>{Object.keys(map || {}).length}</strong>
                          </div>
                        ))}
                      </div>
                    </section>

                    {/* Scenario Visibility & Sharing */}
                    <section
                      className="border"
                      style={{
                        backgroundColor: "var(--bg-surface)",
                        borderColor: "var(--border-hairline)",
                      }}
                    >
                      <div className="border-b px-4 py-2.5 font-display text-[13.5px] font-semibold" style={{ borderColor: "var(--border-hairline)" }}>
                        {dict.profile.scenariosTitle}
                      </div>
                      {scenarios.length === 0 ? (
                        <div className="p-6 text-center text-[12px]" style={{ color: "var(--text-muted)" }}>
                          {dict.profile.noScenarios}
                        </div>
                      ) : (
                        <div className="flex flex-col divide-y" style={{ borderColor: "var(--border-hairline)" }}>
                          {scenarios.map((sc) => {
                            const draft = sharingDrafts[sc.name] ?? {
                              visibility: sc.visibility ?? "private",
                              sharedWith: (sc.shared_with ?? []).join(", "),
                            };
                            return (
                              <div key={sc.name} className="flex flex-wrap items-center justify-between gap-3 p-3 text-[12px]">
                                <div className="min-w-[160px]">
                                  <div className="font-medium">{sc.name}</div>
                                  <div className="font-mono-num text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                                    {sc.owner || activeProfileKey} · {sc.step_count ?? sc.steps.length} steps
                                  </div>
                                </div>
                                <div className="flex flex-wrap items-center gap-2">
                                  <select
                                    value={draft.visibility}
                                    onChange={(e) =>
                                      setSharingDrafts((prev) => ({
                                        ...prev,
                                        [sc.name]: {
                                          ...draft,
                                          visibility: e.target.value as "private" | "shared" | "public",
                                        },
                                      }))
                                    }
                                    className="h-7 border bg-[var(--bg-canvas)] px-2 text-[11.5px]"
                                    style={{ borderColor: "var(--border-hairline)" }}
                                  >
                                    <option value="private">{dict.profile.visibilityPrivate}</option>
                                    <option value="shared">{dict.profile.visibilityShared}</option>
                                    <option value="public">{dict.profile.visibilityPublic}</option>
                                  </select>
                                  {draft.visibility === "shared" && (
                                    <input
                                      value={draft.sharedWith}
                                      onChange={(e) =>
                                        setSharingDrafts((prev) => ({
                                          ...prev,
                                          [sc.name]: { ...draft, sharedWith: e.target.value },
                                        }))
                                      }
                                      placeholder={dict.profile.sharedWithLabel}
                                      className="font-mono-num h-7 w-44 border bg-[var(--bg-canvas)] px-2 text-[11px] outline-none"
                                      style={{ borderColor: "var(--border-hairline)" }}
                                    />
                                  )}
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      try {
                                        const shared_with = draft.sharedWith
                                          .split(",")
                                          .map((s) => s.trim())
                                          .filter(Boolean);
                                        const res = await api.updateScenarioSharing(sc.name, {
                                          visibility: draft.visibility,
                                          shared_with,
                                          scenario_id: sc.scenario_id,
                                        });
                                        setScenarios(res.scenarios);
                                        notifyOk(sc.name);
                                      } catch (err) {
                                        notifyErr(err);
                                      }
                                    }}
                                    className="h-7 border px-2.5 text-[11px] font-medium"
                                    style={{
                                      backgroundColor: "var(--bg-elevated)",
                                      borderColor: "var(--border-strong)",
                                    }}
                                  >
                                    {dict.profile.saveSharing}
                                  </button>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </section>
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <ProfilePasswordModal
        profile={lockedTarget}
        open={Boolean(lockedTarget)}
        onOpenChange={(open) => {
          if (!open) setLockedTarget(null);
        }}
        onSubmit={async (pw) => {
          if (!lockedTarget) return { ok: false };
          const res = await switchProfile(lockedTarget.key, pw);
          if (res.ok) setSelectedKey(lockedTarget.key);
          return res;
        }}
      />
    </div>
  );
};
