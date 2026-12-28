import React, { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Lock, X } from "lucide-react";
import type { UserProfile } from "../../api/types";
import { useI18n } from "../../i18n";

interface ProfilePasswordModalProps {
  profile: UserProfile | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSubmit: (password: string) => Promise<{ ok: boolean; error?: string }>;
}

export const ProfilePasswordModal: React.FC<ProfilePasswordModalProps> = ({
  profile,
  open,
  onOpenChange,
  onSubmit,
}) => {
  const { dict } = useI18n();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (open) {
      setPassword("");
      setError(null);
    }
  }, [open, profile?.key]);

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!profile) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await onSubmit(password);
      if (res.ok) {
        onOpenChange(false);
      } else {
        setError(res.error || dict.profile.wrongPassword);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay
          className="fixed inset-0 z-[90]"
          style={{ backgroundColor: "var(--overlay-scrim)" }}
        />
        <Dialog.Content
          className="fixed left-1/2 top-1/2 z-[95] w-[380px] max-w-[92vw] -translate-x-1/2 -translate-y-1/2 border p-5"
          style={{
            backgroundColor: "var(--bg-surface)",
            borderColor: "var(--border-strong)",
            color: "var(--text-primary)",
          }}
        >
          <div className="mb-3 flex items-start justify-between gap-2">
            <div className="flex items-center gap-2">
              <Lock className="h-4 w-4" style={{ color: "var(--gate-amber)" }} />
              <Dialog.Title className="font-display text-[15px] font-semibold">
                {dict.profile.passwordModalTitle}
              </Dialog.Title>
            </div>
            <Dialog.Close asChild>
              <button
                type="button"
                className="p-0.5 hover:opacity-75"
                style={{ color: "var(--text-muted)" }}
                aria-label={dict.common.close}
              >
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          {profile && (
            <div
              className="mb-3 flex items-center gap-2 border px-2.5 py-2 text-[12.5px]"
              style={{
                backgroundColor: "var(--bg-canvas)",
                borderColor: "var(--border-hairline)",
              }}
            >
              <span
                className="h-3 w-3 shrink-0 rounded-full"
                style={{ backgroundColor: profile.color || "var(--accent)" }}
              />
              <span className="truncate font-medium">{profile.display_name}</span>
              <span className="font-mono-num ml-auto text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                {profile.key}
              </span>
            </div>
          )}

          <p className="mb-3 text-[12px]" style={{ color: "var(--text-secondary)" }}>
            {dict.profile.passwordModalDesc}
          </p>

          <form onSubmit={(e) => void handleConfirm(e)} className="flex flex-col gap-3">
            <input
              type="password"
              autoFocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="h-9 w-full border bg-[var(--bg-canvas)] px-3 text-[13px] outline-none"
              style={{
                borderColor: error ? "var(--danger-crimson)" : "var(--border-strong)",
              }}
            />

            {error && (
              <div className="text-[11.5px] font-medium" style={{ color: "var(--danger-crimson)" }}>
                {error}
              </div>
            )}

            <div className="flex justify-end gap-2 pt-1">
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="h-8 border px-3 text-[12px]"
                  style={{
                    backgroundColor: "var(--bg-elevated)",
                    borderColor: "var(--border-hairline)",
                  }}
                >
                  {dict.common.cancel}
                </button>
              </Dialog.Close>
              <button
                type="submit"
                disabled={submitting}
                className="h-8 border px-4 text-[12px] font-semibold disabled:opacity-50"
                style={{
                  backgroundColor: "var(--accent)",
                  borderColor: "var(--accent)",
                  color: "#FFFFFF",
                }}
              >
                {dict.profile.unlockBtn}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
};
