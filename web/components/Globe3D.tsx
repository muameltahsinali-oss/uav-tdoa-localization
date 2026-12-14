"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { EARTH_R, GAL_SPEC, GPS_SPEC, orbitRings, type Sat, type Vec3 } from "@/lib/tdoa";

interface Props {
  sats: Sat[];
  usedIds: Set<string>;
  refId: string | null;
  rx: Vec3;
  t: number;
  galileo: boolean;
  lat: number;
  lon: number;
}

const INK = "#16202c", NAV = "#1f4f8b", AIR = "#9b2d6b", GREY = "#9aa4b0", RULE = "#cdd4dc";
const VIEW_R = 30.5e6; // metres mapped to the half-size of the canvas

export default function Globe3D({ sats, usedIds, refId, rx, t, galileo, lat, lon }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ yaw: (-(lon + 90) + 38) * (Math.PI / 180), pitch: (lat - 62) * (Math.PI / 180) });
  const [size, setSize] = useState({ w: 600, h: 520 });
  const drag = useRef<{ x: number; y: number; yaw: number; pitch: number } | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const w = el.clientWidth;
      setSize({ w, h: Math.max(340, Math.min(560, Math.round(w * 0.82))) });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const draw = useCallback(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    const dpr = window.devicePixelRatio || 1;
    cv.width = size.w * dpr;
    cv.height = size.h * dpr;
    const ctx = cv.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size.w, size.h);

    const cy_ = Math.cos(view.yaw), sy_ = Math.sin(view.yaw), cp = Math.cos(view.pitch), sp = Math.sin(view.pitch);
    const k = (Math.min(size.w, size.h) / 2 - 18) / VIEW_R;
    const cx = size.w / 2, cyy = size.h / 2;
    // rotate about z (yaw), then about x (pitch); viewer looks along +y
    const proj = (p: Vec3) => {
      const x1 = p[0] * cy_ - p[1] * sy_, y1 = p[0] * sy_ + p[1] * cy_, z1 = p[2];
      const y2 = y1 * cp - z1 * sp, z2 = y1 * sp + z1 * cp;
      return { x: cx + x1 * k, y: cyy - z2 * k, depth: y2, rs: Math.hypot(x1, z2) };
    };
    const hidden = (q: { depth: number; rs: number }) => q.depth > 0 && q.rs < EARTH_R;

    const Re = EARTH_R * k;

    // orbit rings, back parts first
    const rings = [...orbitRings(t, GPS_SPEC), ...(galileo ? orbitRings(t, GAL_SPEC) : [])];
    const drawRings = (front: boolean) => {
      rings.forEach((ring, ri) => {
        const isGal = ri >= GPS_SPEC.planes;
        ctx.strokeStyle = isGal ? "rgba(155,45,107,0.28)" : "rgba(31,79,139,0.26)";
        ctx.lineWidth = 0.8;
        ctx.setLineDash(isGal ? [3, 3] : []);
        ctx.beginPath();
        let pen = false;
        for (const p of ring) {
          const q = proj(p);
          const isFront = q.depth <= 0;
          if (isFront !== front) { pen = false; continue; }
          if (!pen) { ctx.moveTo(q.x, q.y); pen = true; } else ctx.lineTo(q.x, q.y);
        }
        ctx.stroke();
      });
      ctx.setLineDash([]);
    };
    drawRings(false);

    // satellites behind the Earth
    const drawSat = (s: Sat) => {
      const q = proj(s.pos);
      const vis = s.el >= 10, used = usedIds.has(s.id);
      const occl = hidden(q);
      ctx.globalAlpha = occl ? 0.25 : 1;
      const r = used ? 4.6 : vis ? 4 : 2.6;
      ctx.beginPath();
      if (s.system === "Galileo") {
        ctx.moveTo(q.x, q.y - r * 1.2); ctx.lineTo(q.x + r * 1.2, q.y); ctx.lineTo(q.x, q.y + r * 1.2); ctx.lineTo(q.x - r * 1.2, q.y); ctx.closePath();
      } else ctx.arc(q.x, q.y, r, 0, 2 * Math.PI);
      if (used) { ctx.fillStyle = NAV; ctx.fill(); }
      else if (vis) { ctx.fillStyle = "#fff"; ctx.fill(); ctx.strokeStyle = NAV; ctx.lineWidth = 1.2; ctx.stroke(); }
      else { ctx.fillStyle = GREY; ctx.fill(); }
      if (s.id === refId) {
        ctx.beginPath(); ctx.arc(q.x, q.y, 9, 0, 2 * Math.PI);
        ctx.strokeStyle = AIR; ctx.lineWidth = 1.8; ctx.stroke();
      }
      if (used && !occl) {
        ctx.fillStyle = INK; ctx.font = "500 11px 'Barlow Semi Condensed', sans-serif";
        ctx.fillText(s.id, q.x + 7, q.y - 6);
      }
      ctx.globalAlpha = 1;
    };
    const sorted = [...sats].map((s) => ({ s, q: proj(s.pos) })).sort((a, b) => b.q.depth - a.q.depth);
    sorted.filter((o) => o.q.depth > 0).forEach((o) => drawSat(o.s));

    // Earth disc and graticule
    const grad = ctx.createRadialGradient(cx - Re * 0.3, cyy - Re * 0.3, Re * 0.1, cx, cyy, Re);
    grad.addColorStop(0, "#f7f9fb");
    grad.addColorStop(1, "#dfe5ec");
    ctx.beginPath(); ctx.arc(cx, cyy, Re, 0, 2 * Math.PI);
    ctx.fillStyle = grad; ctx.fill();
    ctx.strokeStyle = "#aab5c2"; ctx.lineWidth = 1; ctx.stroke();
    ctx.strokeStyle = RULE; ctx.lineWidth = 0.6;
    const gpt = (la: number, lo: number): Vec3 => {
      const a = (la * Math.PI) / 180, b = (lo * Math.PI) / 180;
      return [EARTH_R * Math.cos(a) * Math.cos(b), EARTH_R * Math.cos(a) * Math.sin(b), EARTH_R * Math.sin(a)];
    };
    const line = (pts: Vec3[]) => {
      ctx.beginPath(); let pen = false;
      for (const p of pts) {
        const q = proj(p);
        if (q.depth > 0) { pen = false; continue; }
        if (!pen) { ctx.moveTo(q.x, q.y); pen = true; } else ctx.lineTo(q.x, q.y);
      }
      ctx.stroke();
    };
    for (let la = -60; la <= 60; la += 30) line(Array.from({ length: 73 }, (_, i) => gpt(la, i * 5)));
    for (let lo = 0; lo < 360; lo += 30) line(Array.from({ length: 37 }, (_, i) => gpt(-90 + i * 5, lo)));

    // lines of sight UAV -> used satellites (signals travel satellite -> UAV)
    const u = proj(rx);
    sats.filter((s) => usedIds.has(s.id)).forEach((s) => {
      const q = proj(s.pos);
      ctx.strokeStyle = s.id === refId ? AIR : "rgba(31,79,139,0.75)";
      ctx.lineWidth = s.id === refId ? 1.4 : 0.9;
      ctx.setLineDash(s.id === refId ? [] : [4, 3]);
      ctx.beginPath(); ctx.moveTo(q.x, q.y); ctx.lineTo(u.x, u.y); ctx.stroke();
    });
    ctx.setLineDash([]);
    drawRings(true);
    sorted.filter((o) => o.q.depth <= 0).forEach((o) => drawSat(o.s));

    // UAV marker
    ctx.globalAlpha = u.depth > 0 ? 0.35 : 1;
    ctx.beginPath();
    ctx.moveTo(u.x, u.y - 7); ctx.lineTo(u.x + 6, u.y + 4.5); ctx.lineTo(u.x - 6, u.y + 4.5); ctx.closePath();
    ctx.fillStyle = AIR; ctx.fill(); ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.2; ctx.stroke();
    ctx.fillStyle = AIR; ctx.font = "600 12px 'Barlow Semi Condensed', sans-serif";
    ctx.fillText("UAV", u.x + 9, u.y + 14);
    ctx.globalAlpha = 1;
  }, [sats, usedIds, refId, rx, t, galileo, view, size]);

  useEffect(() => {
    draw();
    if (typeof document !== "undefined" && document.fonts) document.fonts.ready.then(draw);
  }, [draw]);

  const onDown = (e: React.PointerEvent) => {
    (e.target as Element).setPointerCapture(e.pointerId);
    drag.current = { x: e.clientX, y: e.clientY, yaw: view.yaw, pitch: view.pitch };
  };
  const onMove = (e: React.PointerEvent) => {
    if (!drag.current) return;
    const d = drag.current;
    setView({
      yaw: d.yaw + (e.clientX - d.x) * 0.008,
      pitch: Math.max(-1.5, Math.min(1.5, d.pitch + (e.clientY - d.y) * 0.008)),
    });
  };
  const onUp = () => { drag.current = null; };
  const onKey = (e: React.KeyboardEvent) => {
    const step = 0.08;
    if (e.key === "ArrowLeft") setView((v) => ({ ...v, yaw: v.yaw - step }));
    else if (e.key === "ArrowRight") setView((v) => ({ ...v, yaw: v.yaw + step }));
    else if (e.key === "ArrowUp") setView((v) => ({ ...v, pitch: Math.max(-1.5, v.pitch - step) }));
    else if (e.key === "ArrowDown") setView((v) => ({ ...v, pitch: Math.min(1.5, v.pitch + step) }));
    else return;
    e.preventDefault();
  };

  return (
    <div ref={wrapRef} className="relative w-full select-none">
      <canvas
        ref={canvasRef}
        style={{ width: size.w, height: size.h, touchAction: "none", cursor: drag.current ? "grabbing" : "grab" }}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
        onKeyDown={onKey}
        tabIndex={0}
        role="img"
        aria-label={`Earth-centred view of the constellation: ${usedIds.size} satellites in use, reference ${refId ?? "none"}. Drag or use the arrow keys to rotate.`}
      />
      <p className="pointer-events-none absolute bottom-2 left-3 text-[12px] text-ink-3">Drag or use the arrow keys to rotate</p>
    </div>
  );
}
