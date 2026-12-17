// Hand-drawn marks. They are the only ornament in the product: black ink, round caps, slightly wobbly on purpose.
// Every doodle is decorative (aria-hidden) and takes its colour from `color`, so it can sit on any pop colour.

import type { CSSProperties } from "react";

type Props = { className?: string; style?: CSSProperties };

const base = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2.6,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

/** A line that climbs, stumbles and takes off. */
export function Zigzag({ className, style }: Props) {
  return (
    <svg viewBox="0 0 64 92" className={className} style={style} aria-hidden="true" focusable="false">
      <path {...base} d="M6 88 L13 26 L27 56 L45 8" />
      <path {...base} d="M45 8 L33 15 M45 8 L47 22" />
    </svg>
  );
}

/** Three steps up. */
export function Stairs({ className, style }: Props) {
  return (
    <svg viewBox="0 0 72 84" className={className} style={style} aria-hidden="true" focusable="false">
      <path {...base} d="M5 80 L5 62 L26 63 L26 42 L47 43 L47 21 L68 22 L67 80" />
    </svg>
  );
}

/** Rays popping out of a point. */
export function Burst({ className, style }: Props) {
  return (
    <svg viewBox="0 0 84 64" className={className} style={style} aria-hidden="true" focusable="false">
      <path {...base} d="M42 60 L42 6 M42 60 L20 12 M42 60 L64 12 M42 60 L6 32 M42 60 L78 32" />
    </svg>
  );
}

/** The little scribbled loop that sits in the middle of a divider. */
export function Loop({ className, style }: Props) {
  return (
    <svg viewBox="0 0 70 44" className={className} style={style} aria-hidden="true" focusable="false">
      <path {...base} strokeWidth={3} d="M4 36 C16 6 40 2 38 22 C36 40 12 38 22 18 C30 3 62 4 62 24 C62 36 48 38 44 28" />
    </svg>
  );
}

/** An arrow that swoops and points down. */
export function CurvedArrow({ className, style }: Props) {
  return (
    <svg viewBox="0 0 78 70" className={className} style={style} aria-hidden="true" focusable="false">
      <path {...base} d="M4 8 C44 4 68 12 68 56" />
      <path {...base} d="M68 58 L59 44 M68 58 L77 46" />
    </svg>
  );
}

/** A wavy underline. */
export function Scribble({ className, style }: Props) {
  return (
    <svg viewBox="0 0 120 14" className={className} style={style} aria-hidden="true" focusable="false" preserveAspectRatio="none">
      <path {...base} strokeWidth={3} d="M3 9 C13 2 20 12 30 6 C40 0 47 12 58 6 C68 1 76 11 86 6 C96 2 104 10 117 5" />
    </svg>
  );
}

/** A thin chalky rule that stretches to any width. */
export function RoughRule({ className, style }: Props) {
  return (
    <svg viewBox="0 0 1000 10" className={className} style={style} aria-hidden="true" focusable="false" preserveAspectRatio="none">
      <path
        d="M0 5.5 L60 4.6 L140 5.8 L240 4.9 L330 5.7 L420 4.8 L520 5.9 L610 4.9 L700 5.6 L800 4.7 L900 5.8 L1000 5"
        fill="none"
        stroke="currentColor"
        strokeWidth={3.4}
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

/** A spiral, for corners of cards. */
export function Swirl({ className, style }: Props) {
  return (
    <svg viewBox="0 0 64 64" className={className} style={style} aria-hidden="true" focusable="false">
      <path {...base} d="M32 32 C32 26 38 26 38 32 C38 42 24 42 24 30 C24 16 44 16 46 32 C48 50 22 54 14 36 C8 20 24 6 42 8" />
    </svg>
  );
}

/** A divider: rough rule with the loop in the middle. */
export function Divider({ className }: { className?: string }) {
  return (
    <div className={className} style={{ position: "relative", height: 44, color: "var(--ink)" }} aria-hidden="true">
      <RoughRule style={{ position: "absolute", left: 0, right: 0, top: 20, width: "100%", height: 6 }} />
      <Loop style={{ position: "absolute", left: "50%", top: 0, width: 66, height: 42, transform: "translateX(-50%)", background: "var(--paper)", padding: "0 6px" }} />
    </div>
  );
}
