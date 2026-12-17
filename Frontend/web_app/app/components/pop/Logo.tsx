import type { CSSProperties } from "react";

/** Web-Vector's own mark: a chat bubble (one big rounded corner, like every shape here) with a V cut into it. */
export function LogoMark({ size = 40, style }: { size?: number; style?: CSSProperties }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" style={style} aria-hidden="true" focusable="false">
      <path d="M4 18 Q4 4 18 4 H44 V34 H27 L15 45 V34 H4 Z" fill="var(--lemon)" />
      <path d="M4 34 H15 V45 Z" fill="var(--tangerine)" />
      <path d="M13 13 L24 30 L35 13" fill="none" stroke="#121212" strokeWidth={5.6} strokeLinejoin="miter" />
    </svg>
  );
}

/** Mark + name. `stacked` puts the two words on two lines (footer); `light` is for the black footer. */
export default function Logo({ stacked = false, light = false, size = 40 }: { stacked?: boolean; light?: boolean; size?: number }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: Math.round(size * 0.28), color: light ? "#fff" : "var(--ink)" }}>
      <LogoMark size={size} />
      <span
        style={{
          fontFamily: "var(--font-display)",
          fontWeight: 800,
          fontSize: size * (stacked ? 0.7 : 0.5),
          lineHeight: 0.95,
          letterSpacing: "-0.03em",
          display: "inline-flex",
          flexDirection: stacked ? "column" : "row",
          gap: stacked ? 0 : "0.02em",
        }}
      >
        <span>Web-</span>
        <span>Vector</span>
      </span>
    </span>
  );
}
