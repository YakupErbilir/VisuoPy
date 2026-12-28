import React, { useEffect, useRef, useState } from "react";
import { Eraser, Eye, EyeOff, Loader2, Paintbrush, RotateCcw, Sparkles, Trash2 } from "lucide-react";
import { useI18n } from "../../i18n";

interface MaskBrushCanvasProps {
  imageUrl: string | null;
  liveResultUrl?: string | null;
  isUpdating?: boolean;
  liveEraseEnabled?: boolean;
  onToggleLiveErase?: (enabled: boolean) => void;
  onMaskChange: (maskDataUrl: string | null) => void;
  fillHeight?: boolean;
}

export const MaskBrushCanvas: React.FC<MaskBrushCanvasProps> = ({
  imageUrl,
  liveResultUrl = null,
  isUpdating = false,
  liveEraseEnabled = true,
  onToggleLiveErase,
  onMaskChange,
  fillHeight = false,
}) => {
  const { dict } = useI18n();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);

  const [brushSize, setBrushSize] = useState(24);
  const [drawMode, setDrawMode] = useState<"draw" | "erase">("draw");
  const [maskOpacity, setMaskOpacity] = useState(65);
  const [maskVisible, setMaskVisible] = useState(true);
  const [peekingOriginal, setPeekingOriginal] = useState(false);
  const [isPainting, setIsPainting] = useState(false);
  const [history, setHistory] = useState<string[]>([]);
  const [naturalSize, setNaturalSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });
  const [cursor, setCursor] = useState<{ x: number; y: number; size: number } | null>(null);

  // Reset mask strictly when the SOURCE image changes, never when liveResultUrl updates.
  useEffect(() => {
    setHistory([]);
    onMaskChange(null);
    const cvs = canvasRef.current;
    if (cvs) {
      const ctx = cvs.getContext("2d");
      ctx?.clearRect(0, 0, cvs.width, cvs.height);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [imageUrl]);

  const exportBinaryMask = () => {
    const cvs = canvasRef.current;
    if (!cvs || cvs.width === 0 || cvs.height === 0) {
      onMaskChange(null);
      return;
    }
    const tmp = document.createElement("canvas");
    tmp.width = cvs.width;
    tmp.height = cvs.height;
    const tctx = tmp.getContext("2d");
    const sctx = cvs.getContext("2d");
    if (!tctx || !sctx) return;

    tctx.fillStyle = "#000000";
    tctx.fillRect(0, 0, tmp.width, tmp.height);
    const srcData = sctx.getImageData(0, 0, cvs.width, cvs.height);
    const outData = tctx.getImageData(0, 0, tmp.width, tmp.height);
    let hasPixels = false;
    for (let i = 0; i < srcData.data.length; i += 4) {
      if ((srcData.data[i + 3] ?? 0) > 10) {
        outData.data[i] = 255;
        outData.data[i + 1] = 255;
        outData.data[i + 2] = 255;
        outData.data[i + 3] = 255;
        hasPixels = true;
      }
    }
    if (!hasPixels) {
      onMaskChange(null);
      return;
    }
    tctx.putImageData(outData, 0, 0);
    onMaskChange(tmp.toDataURL("image/png"));
  };

  const updateCursorFromEvent = (clientX: number, clientY: number) => {
    const cvs = canvasRef.current;
    if (!cvs) return;
    const rect = cvs.getBoundingClientRect();
    if (rect.width === 0 || cvs.width === 0) return;
    const displayScale = rect.width / cvs.width;
    setCursor({
      x: clientX - rect.left,
      y: clientY - rect.top,
      size: Math.max(4, brushSize * displayScale),
    });
  };

  const paintAt = (clientX: number, clientY: number) => {
    const cvs = canvasRef.current;
    if (!cvs) return;
    const rect = cvs.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;
    const x = ((clientX - rect.left) / rect.width) * cvs.width;
    const y = ((clientY - rect.top) / rect.height) * cvs.height;
    const ctx = cvs.getContext("2d");
    if (!ctx) return;

    ctx.save();
    ctx.globalCompositeOperation =
      drawMode === "draw" ? "source-over" : "destination-out";
    ctx.fillStyle = "rgba(229, 83, 75, 0.9)";
    ctx.beginPath();
    ctx.arc(x, y, brushSize / 2, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  };

  const pushHistory = () => {
    const cvs = canvasRef.current;
    if (!cvs) return;
    setHistory((prev) => [...prev.slice(-14), cvs.toDataURL("image/png")]);
  };

  const handleUndo = () => {
    const cvs = canvasRef.current;
    if (!cvs || history.length === 0) return;
    const ctx = cvs.getContext("2d");
    if (!ctx) return;
    const last = history[history.length - 1];
    setHistory((prev) => prev.slice(0, -1));
    ctx.clearRect(0, 0, cvs.width, cvs.height);
    if (!last) {
      onMaskChange(null);
      return;
    }
    const im = new Image();
    im.onload = () => {
      ctx.drawImage(im, 0, 0);
      exportBinaryMask();
    };
    im.src = last;
  };

  const handleClear = () => {
    const cvs = canvasRef.current;
    if (!cvs) return;
    pushHistory();
    const ctx = cvs.getContext("2d");
    ctx?.clearRect(0, 0, cvs.width, cvs.height);
    onMaskChange(null);
  };

  if (!imageUrl) {
    return (
      <div
        className={
          fillHeight
            ? "ui-radius-md flex h-full flex-1 items-center justify-center border p-6 text-center text-[12px]"
            : "ui-radius-md border p-4 text-center text-[12px]"
        }
        style={{
          backgroundColor: "var(--bg-canvas)",
          borderColor: "var(--border-hairline)",
          color: "var(--text-muted)",
        }}
      >
        {dict.gap.maskHint}
      </div>
    );
  }

  const showLiveBase = Boolean(liveEraseEnabled && liveResultUrl && !peekingOriginal);
  const displaySrc = showLiveBase ? liveResultUrl! : imageUrl;

  return (
    <div
      className={
        fillHeight
          ? "ui-radius-md flex h-full min-h-0 flex-1 flex-col overflow-hidden border"
          : "ui-radius-md flex flex-col overflow-hidden border"
      }
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-hairline)",
      }}
    >
      {/* Glass Brush toolbar */}
      <div
        className="glass-shell flex flex-wrap items-center justify-between gap-2 border-b px-3 py-2 text-[11.5px]"
        style={{ borderColor: "var(--border-hairline)" }}
      >
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setDrawMode("draw")}
            className="tactile-press ui-radius-sm inline-flex h-7 items-center gap-1 border px-2 font-medium"
            style={{
              backgroundColor: drawMode === "draw" ? "var(--danger-crimson-soft)" : "transparent",
              borderColor: drawMode === "draw" ? "var(--danger-crimson)" : "var(--border-hairline)",
              color: drawMode === "draw" ? "var(--danger-crimson)" : "var(--text-secondary)",
            }}
          >
            <Paintbrush className="h-3 w-3" />
            {dict.gap.drawMode}
          </button>
          <button
            type="button"
            onClick={() => setDrawMode("erase")}
            className="tactile-press ui-radius-sm inline-flex h-7 items-center gap-1 border px-2 font-medium"
            style={{
              backgroundColor: drawMode === "erase" ? "var(--accent-soft)" : "transparent",
              borderColor: drawMode === "erase" ? "var(--accent)" : "var(--border-hairline)",
              color: drawMode === "erase" ? "var(--accent)" : "var(--text-secondary)",
            }}
          >
            <Eraser className="h-3 w-3" />
            {dict.gap.eraseMode}
          </button>

          {onToggleLiveErase && (
            <button
              type="button"
              onClick={() => onToggleLiveErase(!liveEraseEnabled)}
              className="tactile-press ui-radius-pill inline-flex h-7 items-center gap-1.5 border px-2.5 text-[11px] font-medium"
              style={{
                backgroundColor: liveEraseEnabled ? "var(--ready-emerald-soft)" : "transparent",
                borderColor: liveEraseEnabled ? "var(--ready-emerald)" : "var(--border-hairline)",
                color: liveEraseEnabled ? "var(--ready-emerald)" : "var(--text-muted)",
              }}
            >
              {liveEraseEnabled ? (
                <span className="live-beacon h-1.5 w-1.5 rounded-full" style={{ color: "var(--ready-emerald)" }}>
                  <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "var(--ready-emerald)" }} />
                </span>
              ) : (
                <Sparkles className="h-3 w-3" />
              )}
              <span>{dict.studioLive.liveEraserToggle}</span>
            </button>
          )}

          <label className="flex items-center gap-1.5">
            <span style={{ color: "var(--text-muted)" }}>{dict.gap.brushSize}:</span>
            <input
              type="range"
              min={4}
              max={120}
              value={brushSize}
              onChange={(e) => setBrushSize(Number(e.target.value))}
              className="w-20 accent-[var(--accent)]"
            />
            <span className="font-mono-num w-9 text-[10.5px]">{brushSize}px</span>
          </label>

          <label className="flex items-center gap-1.5">
            <span style={{ color: "var(--text-muted)" }}>{dict.phase3.maskOpacity}:</span>
            <input
              type="range"
              min={0}
              max={100}
              value={maskOpacity}
              onChange={(e) => setMaskOpacity(Number(e.target.value))}
              className="w-16 accent-[var(--accent)]"
            />
            <span className="font-mono-num w-8 text-[10.5px]">{maskOpacity}%</span>
          </label>
        </div>

        <div className="flex items-center gap-1">
          {liveResultUrl && liveEraseEnabled && (
            <button
              type="button"
              onClick={() => setPeekingOriginal((v) => !v)}
              title={dict.studioLive.showOriginalHold}
              className="tactile-press ui-radius-sm inline-flex h-7 items-center gap-1 border px-2 text-[11px] font-medium"
              style={{
                backgroundColor: peekingOriginal ? "var(--accent-soft)" : "transparent",
                borderColor: peekingOriginal ? "var(--accent)" : "var(--border-hairline)",
                color: peekingOriginal ? "var(--accent)" : "var(--text-secondary)",
              }}
            >
              <Eye className="h-3 w-3" />
              <span className="hidden xl:inline">{dict.studioLive.showOriginalHold}</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => setMaskVisible((v) => !v)}
            title={dict.phase3.toggleMaskVisible}
            className="tactile-press ui-radius-sm inline-flex h-7 items-center gap-1 border px-2"
            style={{
              borderColor: "var(--border-hairline)",
              color: maskVisible ? "var(--text-primary)" : "var(--text-muted)",
            }}
          >
            {maskVisible ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
          </button>
          <button
            type="button"
            disabled={history.length === 0}
            onClick={handleUndo}
            title={dict.gap.undo}
            className="tactile-press ui-radius-sm inline-flex h-7 items-center gap-1 border px-2 disabled:opacity-35"
            style={{ borderColor: "var(--border-hairline)" }}
          >
            <RotateCcw className="h-3 w-3" />
            {dict.gap.undo}
          </button>
          <button
            type="button"
            onClick={handleClear}
            title={dict.gap.clearMask}
            className="tactile-press ui-radius-sm inline-flex h-7 items-center gap-1 border px-2"
            style={{ borderColor: "var(--border-hairline)", color: "var(--danger-crimson)" }}
          >
            <Trash2 className="h-3 w-3" />
            {dict.gap.clearMask}
          </button>
        </div>
      </div>

      {/* Drawable pixel-accurate surface (NEVER blurred or tinted) */}
      <div
        className={
          fillHeight
            ? "relative flex min-h-0 flex-1 items-center justify-center overflow-hidden p-3"
            : "relative flex items-center justify-center overflow-hidden p-3"
        }
        style={{ backgroundColor: "#0D0F12" }}
      >
        {isUpdating && (
          <div
            className="glass-popover ui-radius-pill pointer-events-none absolute top-3 right-3 z-20 inline-flex items-center gap-1.5 border px-2.5 py-1 text-[11px] font-medium"
            style={{ borderColor: "var(--accent)", color: "var(--text-primary)" }}
          >
            <Loader2 className="h-3 w-3 animate-spin" style={{ color: "var(--accent)" }} />
            <span>{dict.studioLive.updatingPreview}</span>
          </div>
        )}

        <div
          className={
            fillHeight
              ? "relative inline-block max-h-full max-w-full overflow-hidden"
              : "relative inline-block max-h-[340px] max-w-full overflow-hidden"
          }
        >
          <img
            ref={imgRef}
            src={displaySrc}
            alt="mask-base"
            onLoad={(e) => {
              const el = e.currentTarget;
              const w = el.naturalWidth;
              const h = el.naturalHeight;
              setNaturalSize({ w, h });
              const cvs = canvasRef.current;
              if (cvs && (cvs.width !== w || cvs.height !== h)) {
                cvs.width = w;
                cvs.height = h;
              }
            }}
            className={
              fillHeight
                ? "block max-h-full max-w-full select-none object-contain"
                : "block max-h-[340px] max-w-full select-none object-contain"
            }
            draggable={false}
          />
          <canvas
            ref={canvasRef}
            className="absolute inset-0 h-full w-full cursor-none touch-none"
            style={{
              opacity: maskVisible ? (showLiveBase ? Math.min(maskOpacity, 38) / 100 : maskOpacity / 100) : 0,
            }}
            onPointerDown={(e) => {
              pushHistory();
              setIsPainting(true);
              setPeekingOriginal(false);
              e.currentTarget.setPointerCapture(e.pointerId);
              updateCursorFromEvent(e.clientX, e.clientY);
              paintAt(e.clientX, e.clientY);
            }}
            onPointerMove={(e) => {
              updateCursorFromEvent(e.clientX, e.clientY);
              if (!isPainting) return;
              paintAt(e.clientX, e.clientY);
            }}
            onPointerLeave={() => {
              if (!isPainting) setCursor(null);
            }}
            onPointerUp={() => {
              if (!isPainting) return;
              setIsPainting(false);
              exportBinaryMask();
            }}
            onPointerCancel={() => {
              if (!isPainting) return;
              setIsPainting(false);
              exportBinaryMask();
            }}
          />
          {cursor && (
            <div
              className="pointer-events-none absolute rounded-full border"
              style={{
                left: cursor.x - cursor.size / 2,
                top: cursor.y - cursor.size / 2,
                width: cursor.size,
                height: cursor.size,
                borderColor: drawMode === "draw" ? "#E5534B" : "#2F81F7",
                backgroundColor:
                  drawMode === "draw" ? "rgba(229,83,75,0.14)" : "rgba(47,129,247,0.14)",
              }}
            />
          )}
        </div>
      </div>

      <div
        className="flex items-center justify-between border-t px-3 py-1.5 text-[11px]"
        style={{ borderColor: "var(--border-hairline)", color: "var(--text-muted)" }}
      >
        <span>{dict.gap.maskHint}</span>
        {naturalSize.w > 0 && (
          <span className="font-mono-num">
            {naturalSize.w}×{naturalSize.h}
          </span>
        )}
      </div>
    </div>
  );
};
