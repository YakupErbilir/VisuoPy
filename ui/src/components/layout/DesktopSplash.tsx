import React, { useEffect, useState } from "react";
import { Loader2, RefreshCw, WifiOff } from "lucide-react";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";

export const DesktopSplash: React.FC = () => {
  const { booting, sidecarOnline, splashDismissed, dismissSplash, retryConnection } =
    useWorkbench();
  const { dict } = useI18n();
  const [retrying, setRetrying] = useState(false);

  useEffect(() => {
    if (!booting && sidecarOnline && !splashDismissed) {
      dismissSplash();
    }
  }, [booting, sidecarOnline, splashDismissed, dismissSplash]);

  if (splashDismissed || (!booting && sidecarOnline)) {
    return null;
  }

  const handleRetry = async () => {
    setRetrying(true);
    try {
      await retryConnection();
    } finally {
      setRetrying(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center p-6"
      style={{ backgroundColor: "var(--bg-canvas)" }}
    >
      <div
        className="flex w-full max-w-[420px] flex-col items-center gap-5 border p-8 text-center"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-strong)",
        }}
      >
        {/* Minimal precision geometric mark */}
        <svg width="42" height="42" viewBox="0 0 42 42" fill="none" aria-hidden="true">
          <rect x="2" y="2" width="38" height="38" stroke="var(--border-strong)" strokeWidth="1.5" />
          <circle cx="21" cy="21" r="10" stroke="var(--accent)" strokeWidth="2" />
          <line x1="21" y1="6" x2="21" y2="36" stroke="var(--text-muted)" strokeWidth="1" />
          <line x1="6" y1="21" x2="36" y2="21" stroke="var(--text-muted)" strokeWidth="1" />
        </svg>

        <div>
          <h1 className="font-display text-[22px] font-semibold tracking-tight">
            {dict.appName}
          </h1>
          <p className="mt-1 text-[12px]" style={{ color: "var(--text-muted)" }}>
            {dict.appTagline}
          </p>
        </div>

        {booting || retrying ? (
          <div className="flex items-center gap-2.5 text-[12.5px]" style={{ color: "var(--text-secondary)" }}>
            <Loader2 className="h-4 w-4 animate-spin" style={{ color: "var(--accent)" }} />
            <span>{dict.desktop.splashConnecting}</span>
          </div>
        ) : (
          <div className="flex w-full flex-col items-center gap-3">
            <div
              className="flex w-full items-center justify-center gap-2 border px-3 py-2 text-[12px]"
              style={{
                backgroundColor: "var(--danger-crimson-soft)",
                borderColor: "var(--danger-crimson)",
                color: "var(--danger-crimson)",
              }}
            >
              <WifiOff className="h-4 w-4 shrink-0" />
              <span>{dict.desktop.splashOffline}</span>
            </div>
            <div className="flex w-full items-center gap-2">
              <button
                type="button"
                onClick={() => void handleRetry()}
                className="flex h-9 flex-1 items-center justify-center gap-2 border text-[12px] font-semibold"
                style={{
                  backgroundColor: "var(--accent)",
                  borderColor: "var(--accent)",
                  color: "#FFFFFF",
                }}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                <span>{dict.common.retry}</span>
              </button>
              <button
                type="button"
                onClick={dismissSplash}
                className="flex h-9 flex-1 items-center justify-center border text-[12px] font-medium"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  borderColor: "var(--border-strong)",
                  color: "var(--text-primary)",
                }}
              >
                {dict.desktop.continueOffline}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
