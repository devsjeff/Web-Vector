"use client";

// Small building blocks shared by the Chats and Memory screens. Styled by ui.module.css, inside the .root palette.
import { useEffect, useRef, useState, type ReactNode } from "react";
import s from "./ui.module.css";
import { avatarHue, initials } from "../../../../lib/api";

// A contact keeps the same colour between visits: the number picks one of the product's pop colours.
const AVATAR_COLORS = ["var(--sky)", "var(--mint)", "var(--lemon)", "var(--peach)", "var(--azure)", "var(--emerald)", "var(--marigold)"];

export function Avatar({ name, number, size = 44 }: { name?: string | null; number: string; size?: number }) {
  const color = AVATAR_COLORS[Math.floor((avatarHue(number) / 360) * AVATAR_COLORS.length) % AVATAR_COLORS.length];
  return (
    <span className={s.avatar} style={{ width: size, height: size, fontSize: size * 0.36, background: color }} aria-hidden="true">
      {initials(name, number)}
    </span>
  );
}

export function Toggle({
  checked,
  onChange,
  label,
  hint,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  hint?: string;
  disabled?: boolean;
}) {
  return (
    <label className={s.toggleRow}>
      <span className={s.toggleText}>
        <b>{label}</b>
        {hint && <small>{hint}</small>}
      </span>
      <input type="checkbox" role="switch" className={s.switch} checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
    </label>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div className={s.segmented} role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} className={value === o.value ? s.segOn : s.seg} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** A destructive button that asks "Sure?" first, so nothing is deleted by a stray click. */
export function ConfirmButton({
  children,
  confirmLabel = "Yes, do it",
  onConfirm,
  className,
  disabled,
}: {
  children: ReactNode;
  confirmLabel?: string;
  onConfirm: () => void;
  className?: string;
  disabled?: boolean;
}) {
  const [armed, setArmed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => void (timer.current && clearTimeout(timer.current)), []);

  if (!armed) {
    return (
      <button
        type="button"
        className={className ?? s.btnDanger}
        disabled={disabled}
        onClick={() => {
          setArmed(true);
          timer.current = setTimeout(() => setArmed(false), 4000);
        }}
      >
        {children}
      </button>
    );
  }
  return (
    <span className={s.confirm}>
      <button
        type="button"
        className={s.btnDangerSolid}
        onClick={() => {
          setArmed(false);
          onConfirm();
        }}
      >
        {confirmLabel}
      </button>
      <button type="button" className={s.btnQuiet} onClick={() => setArmed(false)}>
        Keep
      </button>
    </span>
  );
}

export function Meter({ value, label }: { value: number; label?: string }) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <span className={s.meter} role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} aria-label={label}>
      <i style={{ width: `${pct}%` }} />
    </span>
  );
}

/** Ring that shows how much has been learned about a contact (0..1). */
export function LearnRing({ value, size = 22 }: { value: number; size?: number }) {
  const r = (size - 4) / 2;
  const c = 2 * Math.PI * r;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className={s.ring} role="img" aria-label={`Learned ${Math.round(value * 100)} percent`}>
      <circle cx={size / 2} cy={size / 2} r={r} className={s.ringBg} />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        className={s.ringFg}
        strokeDasharray={c}
        strokeDashoffset={c * (1 - Math.max(0, Math.min(1, value)))}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
    </svg>
  );
}

export function useToast() {
  const [toast, setToast] = useState<{ text: string; tone: "ok" | "error" } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => void (timer.current && clearTimeout(timer.current)), []);
  const show = (text: string, tone: "ok" | "error" = "ok") => {
    setToast({ text, tone });
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setToast(null), tone === "error" ? 6000 : 2600);
  };
  const node = toast ? (
    <div className={s.toast} data-tone={toast.tone} role={toast.tone === "error" ? "alert" : "status"}>
      {toast.text}
    </div>
  ) : null;
  return { show, node };
}
