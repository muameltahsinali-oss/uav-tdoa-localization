"use client";

import type { Sat } from "@/lib/tdoa";

interface Props {
  sats: Sat[]; // visible satellites
  usedIds: Set<string>;
  refId: string | null;
  mask: number;
  onPickRef: (id: string) => void;
}

const S = 300, C = S / 2, R = 122;

export default function SkyPlot({ sats, usedIds, refId, mask, onPickRef }: Props) {
  const pos = (az: number, el: number) => {
    const r = ((90 - el) / 90) * R, a = (az * Math.PI) / 180;
    return { x: C + r * Math.sin(a), y: C - r * Math.cos(a) };
  };
  const maskR = ((90 - mask) / 90) * R;
  return (
    <svg viewBox={`0 0 ${S} ${S}`} className="w-full max-w-[320px]" role="group" aria-label="Sky plot seen from the UAV. Select a satellite in use to make it the reference.">
      <circle cx={C} cy={C} r={R} fill="#e3e8ee" />
      <circle cx={C} cy={C} r={maskR} fill="#fff" />
      {[30, 60].map((el) => (
        <circle key={el} cx={C} cy={C} r={((90 - el) / 90) * R} fill="none" stroke="#cdd4dc" strokeWidth={0.8} />
      ))}
      <line x1={C - R} y1={C} x2={C + R} y2={C} stroke="#cdd4dc" strokeWidth={0.8} />
      <line x1={C} y1={C - R} x2={C} y2={C + R} stroke="#cdd4dc" strokeWidth={0.8} />
      <circle cx={C} cy={C} r={R} fill="none" stroke="#16202c" strokeWidth={1} />
      {[["N", 0], ["E", 90], ["S", 180], ["W", 270]].map(([l, a]) => {
        const p = pos(a as number, -11);
        return (
          <text key={l} x={p.x} y={p.y + 4} textAnchor="middle" fontSize={12} fill="#16202c" fontWeight={500}>{l}</text>
        );
      })}
      <text x={C + 4} y={C - ((90 - 30) / 90) * R - 3} fontSize={10} fill="#6f7a87">30°</text>
      <text x={C + 4} y={C - ((90 - 60) / 90) * R - 3} fontSize={10} fill="#6f7a87">60°</text>
      {sats.map((s) => {
        const p = pos(s.az, s.el);
        const used = usedIds.has(s.id);
        const isRef = s.id === refId;
        const r = 5.5;
        const shape = s.system === "Galileo"
          ? <rect x={p.x - r * 0.85} y={p.y - r * 0.85} width={r * 1.7} height={r * 1.7} transform={`rotate(45 ${p.x} ${p.y})`} />
          : <circle cx={p.x} cy={p.y} r={r} />;
        return (
          <g
            key={s.id}
            role={used ? "button" : undefined}
            tabIndex={used ? 0 : -1}
            aria-label={used ? `${s.id}, elevation ${s.el.toFixed(0)} degrees${isRef ? ", reference" : ""}. Make reference.` : undefined}
            onClick={() => used && onPickRef(s.id)}
            onKeyDown={(e) => { if (used && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); onPickRef(s.id); } }}
            style={{ cursor: used ? "pointer" : "default" }}
            fill={used ? "#1f4f8b" : "#fff"}
            stroke="#1f4f8b"
            strokeWidth={used ? 0 : 1.3}
          >
            {isRef && <circle cx={p.x} cy={p.y} r={11} fill="none" stroke="#9b2d6b" strokeWidth={2} />}
            {shape}
            <text x={p.x + 8} y={p.y - 7} fontSize={11} fill={used ? "#16202c" : "#6f7a87"} stroke="none" fontWeight={used ? 500 : 400}>{s.id}</text>
          </g>
        );
      })}
    </svg>
  );
}
