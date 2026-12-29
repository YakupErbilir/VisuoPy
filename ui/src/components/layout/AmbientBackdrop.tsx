import React, { useEffect, useRef } from "react";
import { useWorkbench } from "../../context/WorkbenchContext";

interface NeuronNode {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  pulse: number; // 0..1 brief glow when receiving/sending a spark
  hueMix: number; // 0 = accent, 1 = accent-2
}

interface ActionSpark {
  from: number;
  to: number;
  t: number; // 0..1 progress along link
  speed: number;
  hueMix: number;
}

function parseHexToRgb(input: string, fallback: [number, number, number]): [number, number, number] {
  const s = input.trim();
  const hex = s.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (hex) {
    const raw = hex[1]!;
    if (raw.length === 3) {
      return [
        parseInt(raw[0]! + raw[0]!, 16),
        parseInt(raw[1]! + raw[1]!, 16),
        parseInt(raw[2]! + raw[2]!, 16),
      ];
    }
    return [
      parseInt(raw.slice(0, 2), 16),
      parseInt(raw.slice(2, 4), 16),
      parseInt(raw.slice(4, 6), 16),
    ];
  }
  const rgb = s.match(/^rgba?\((\d+)[,\s]+(\d+)[,\s]+(\d+)/i);
  if (rgb) {
    return [Number(rgb[1]), Number(rgb[2]), Number(rgb[3])];
  }
  return fallback;
}

function lerpRgb(
  a: [number, number, number],
  b: [number, number, number],
  t: number
): string {
  const r = Math.round(a[0] + (b[0] - a[0]) * t);
  const g = Math.round(a[1] + (b[1] - a[1]) * t);
  const bl = Math.round(a[2] + (b[2] - a[2]) * t);
  return `${r}, ${g}, ${bl}`;
}

/**
 * Layer 1 Ambient Backdrop:
 * - Strictly behind app chrome (z-0, pointer-events-none).
 * - Never covers or tints scientific stimulus preview canvases.
 * - Automatically pauses when tab is hidden and respects motion/surface settings.
 */
export const AmbientBackdrop: React.FC = () => {
  const { preferences, theme, highContrast } = useWorkbench();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const fx = preferences.ambient_fx || "both";
  const enabled =
    preferences.animations !== false &&
    preferences.motion_profile !== "reduced" &&
    preferences.surface_style !== "flat" &&
    !highContrast &&
    fx !== "off";

  const showWaves = enabled && (fx === "waves" || fx === "both");
  const showSynaptic = enabled && (fx === "synaptic" || fx === "both");
  const isExpressive = preferences.motion_profile === "expressive";
  const isDark = theme === "darkroom";

  useEffect(() => {
    if (!showSynaptic) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const getPalette = (): [[number, number, number], [number, number, number]] => {
      const styles = getComputedStyle(document.documentElement);
      const a1 = parseHexToRgb(styles.getPropertyValue("--accent"), [99, 102, 241]);
      const a2 = parseHexToRgb(styles.getPropertyValue("--accent-2"), [168, 85, 247]);
      return [a1, a2];
    };

    let [accentA, accentB] = getPalette();
    let width = window.innerWidth;
    let height = window.innerHeight;
    let dpr = Math.min(1.5, window.devicePixelRatio || 1);

    const nodes: NeuronNode[] = [];
    const sparks: ActionSpark[] = [];
    const NODE_COUNT = 26;
    const LINK_DIST = 170;

    const resize = () => {
      width = canvas.clientWidth || window.innerWidth;
      height = canvas.clientHeight || window.innerHeight;
      dpr = Math.min(1.5, window.devicePixelRatio || 1);
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    resize();

    for (let i = 0; i < NODE_COUNT; i++) {
      const speed = isExpressive ? 0.22 : 0.14;
      nodes.push({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * speed * 2,
        vy: (Math.random() - 0.5) * speed * 2,
        r: 1.5 + Math.random() * 1.4,
        pulse: 0,
        hueMix: Math.random(),
      });
    }

    const ro = new ResizeObserver(resize);
    ro.observe(canvas);

    let rafId: number | null = null;
    let lastTs = performance.now();
    let nextSparkIn = isExpressive ? 900 : 1600;
    let paused = document.hidden;

    const spawnSpark = () => {
      if (sparks.length >= (isExpressive ? 4 : 2)) return;
      const candidates: [number, number][] = [];
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const dx = nodes[i]!.x - nodes[j]!.x;
          const dy = nodes[i]!.y - nodes[j]!.y;
          const dist = Math.hypot(dx, dy);
          if (dist > 45 && dist < LINK_DIST) {
            candidates.push([i, j]);
          }
        }
      }
      if (candidates.length === 0) return;
      const [a, b] = candidates[Math.floor(Math.random() * candidates.length)]!;
      const reverse = Math.random() > 0.5;
      const from = reverse ? b : a;
      const to = reverse ? a : b;
      nodes[from]!.pulse = 1;
      sparks.push({
        from,
        to,
        t: 0,
        speed: (isExpressive ? 0.00095 : 0.00072) + Math.random() * 0.00025,
        hueMix: Math.random(),
      });
    };

    const tick = (now: number) => {
      if (paused) {
        rafId = null;
        return;
      }
      const dt = Math.min(48, Math.max(8, now - lastTs));
      lastTs = now;

      ctx.clearRect(0, 0, width, height);

      // Update nodes gently
      const stepScale = dt / 16.67;
      for (const n of nodes) {
        n.x += n.vx * stepScale;
        n.y += n.vy * stepScale;
        if (n.x < -20) n.x = width + 20;
        if (n.x > width + 20) n.x = -20;
        if (n.y < -20) n.y = height + 20;
        if (n.y > height + 20) n.y = -20;
        n.pulse = Math.max(0, n.pulse - dt * 0.0014);
      }

      const baseLinkAlpha = isDark ? (isExpressive ? 0.16 : 0.11) : isExpressive ? 0.12 : 0.08;
      const baseNodeAlpha = isDark ? (isExpressive ? 0.34 : 0.24) : isExpressive ? 0.26 : 0.19;

      // Draw delicate synaptic links
      ctx.lineWidth = 1;
      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i]!;
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j]!;
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          if (dist >= LINK_DIST) continue;
          const falloff = 1 - dist / LINK_DIST;
          const rgb = lerpRgb(accentA, accentB, (a.hueMix + b.hueMix) * 0.5);
          ctx.strokeStyle = `rgba(${rgb}, ${(falloff * baseLinkAlpha).toFixed(3)})`;
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(b.x, b.y);
          ctx.stroke();
        }
      }

      // Periodically launch an action-potential spark
      nextSparkIn -= dt;
      if (nextSparkIn <= 0) {
        spawnSpark();
        nextSparkIn = isExpressive
          ? 1400 + Math.random() * 1400
          : 2200 + Math.random() * 2000;
      }

      // Draw moving sparks
      for (let i = sparks.length - 1; i >= 0; i--) {
        const s = sparks[i]!;
        s.t += s.speed * dt;
        if (s.t >= 1) {
          nodes[s.to]!.pulse = 1;
          sparks.splice(i, 1);
          continue;
        }
        const a = nodes[s.from]!;
        const b = nodes[s.to]!;
        const sx = a.x + (b.x - a.x) * s.t;
        const sy = a.y + (b.y - a.y) * s.t;
        const tailT = Math.max(0, s.t - 0.18);
        const tx = a.x + (b.x - a.x) * tailT;
        const ty = a.y + (b.y - a.y) * tailT;
        const fade = Math.sin(s.t * Math.PI);
        const rgb = lerpRgb(accentA, accentB, s.hueMix);

        const grad = ctx.createLinearGradient(tx, ty, sx, sy);
        grad.addColorStop(0, `rgba(${rgb}, 0)`);
        grad.addColorStop(1, `rgba(${rgb}, ${(fade * (isDark ? 0.65 : 0.45)).toFixed(3)})`);
        ctx.strokeStyle = grad;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(tx, ty);
        ctx.lineTo(sx, sy);
        ctx.stroke();

        // Spark head glow
        ctx.fillStyle = `rgba(${rgb}, ${(fade * (isDark ? 0.85 : 0.62)).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(sx, sy, 2.2, 0, Math.PI * 2);
        ctx.fill();
      }

      // Draw neuron nodes
      for (const n of nodes) {
        const rgb = lerpRgb(accentA, accentB, n.hueMix);
        const alpha = Math.min(0.85, baseNodeAlpha + n.pulse * 0.48);
        if (n.pulse > 0.04) {
          ctx.fillStyle = `rgba(${rgb}, ${(n.pulse * (isDark ? 0.24 : 0.16)).toFixed(3)})`;
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.r + 4.5 * n.pulse, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.fillStyle = `rgba(${rgb}, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r + n.pulse * 0.8, 0, Math.PI * 2);
        ctx.fill();
      }

      rafId = window.requestAnimationFrame(tick);
    };

    const onVisibility = () => {
      paused = document.hidden;
      if (!paused && rafId === null) {
        lastTs = performance.now();
        rafId = window.requestAnimationFrame(tick);
      }
    };

    document.addEventListener("visibilitychange", onVisibility);
    rafId = window.requestAnimationFrame(tick);

    return () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      ro.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [showSynaptic, isDark, isExpressive, preferences.accent_preset]);

  if (!enabled) return null;

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden"
      style={{ opacity: preferences.surface_style === "liquid" ? 1 : 0.72 }}
    >
      {showWaves && (
        <svg
          className="absolute inset-0 h-full w-full"
          viewBox="0 0 1440 900"
          preserveAspectRatio="none"
          fill="none"
        >
          <path
            d="M-120 340 C180 210, 420 460, 740 310 C1060 160, 1280 410, 1580 270"
            stroke="var(--accent)"
            strokeWidth="1.6"
            strokeOpacity={isDark ? (isExpressive ? 0.16 : 0.11) : isExpressive ? 0.12 : 0.08}
            className="ambient-wave-a"
          />
          <path
            d="M-120 610 C220 730, 460 480, 780 620 C1100 760, 1320 510, 1580 640"
            stroke="var(--accent-2)"
            strokeWidth="1.4"
            strokeOpacity={isDark ? (isExpressive ? 0.14 : 0.09) : isExpressive ? 0.10 : 0.07}
            className="ambient-wave-b"
          />
        </svg>
      )}
      {showSynaptic && (
        <canvas
          ref={canvasRef}
          className="absolute inset-0 h-full w-full"
        />
      )}
    </div>
  );
};
