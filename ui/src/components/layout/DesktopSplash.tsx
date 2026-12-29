import React, { useEffect, useState } from "react";
import { Loader2, RefreshCw, WifiOff } from "lucide-react";
import { useWorkbench } from "../../context/WorkbenchContext";
import { useI18n } from "../../i18n";
import { VisuoPyLogo } from "../common/VisuoPyLogo";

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
        className="liquid-menu flex w-full max-w-[420px] flex-col items-center gap-5 border p-8 text-center"
      >
        {/* VisuoPy scientific emblem */}
        <div
          className="relative flex items-center justify-center"
          style={{
            filter:
              "drop-shadow(0 10px 26px color-mix(in srgb, var(--accent) 45%, transparent))",
          }}
        >
          <VisuoPyLogo size={76} showFrame animated />
        </div>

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
