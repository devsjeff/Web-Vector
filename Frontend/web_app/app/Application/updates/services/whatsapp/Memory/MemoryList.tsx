"use client";

import type { ReactNode } from "react";
import s from "./Memory.module.css";
import { ConfirmButton } from "../ui";
import { displayName, prettyNumber, agoPhrase } from "../../../../../lib/api";
import { IconPin, IconTrash } from "../../../../../lib/icons";
import type { MemoryItem } from "../../../../../lib/types";

export const KIND_LABEL: Record<string, string> = {
  fact: "Fact",
  identity: "About them",
  relation: "Relation",
  preference: "Preference",
  work: "Work",
  location: "Place",
  health: "Health",
  schedule: "Routine",
  event: "Date",
  commitment: "Reminder",
  episode: "Moment",
  note: "Note",
  turn: "Old chat",
};

const SOURCE_LABEL: Record<string, string> = {
  contact: "said by them",
  owner: "added by you",
  legacy: "from an older version",
};

export function MemoryList({
  items,
  names,
  showContact,
  onTogglePin,
  onDelete,
  empty,
}: {
  items: MemoryItem[];
  names?: Record<string, string>;
  showContact?: boolean;
  onTogglePin: (m: MemoryItem) => void;
  onDelete: (m: MemoryItem) => void;
  empty: ReactNode;
}) {
  if (!items.length) return <div className={s.empty}>{empty}</div>;

  return (
    <ul className={s.list}>
      {items.map((m) => (
        <li key={m.id} className={`${s.row} ${m.kind === "turn" ? s.rowLegacy : ""}`}>
          <div className={s.rowMain}>
            <div className={s.rowTop}>
              <span className={`${s.badge} ${s[`kind_${m.kind}`] ?? ""}`}>{KIND_LABEL[m.kind] ?? m.kind}</span>
              {showContact && <span className={s.who}>{displayName(names?.[m.whatsappNumber], m.whatsappNumber) || prettyNumber(m.whatsappNumber)}</span>}
              {m.alwaysOn && <span className={s.core}>core fact</span>}
              {typeof m.score === "number" && !m.alwaysOn && <span className={s.match}>{Math.round(Math.min(1, m.score) * 100)}% match</span>}
            </div>
            <p className={s.text}>{m.memoryText || "(empty)"}</p>
            <p className={s.meta}>
              {SOURCE_LABEL[m.source] ?? m.source}
              {m.createdAt ? ` · ${agoPhrase(m.createdAt)}` : ""}
              {m.hits > 0 ? ` · used ${m.hits}×` : ""}
              {m.kind === "turn" ? " · never shown to the assistant" : ""}
              {m.expiresAt ? ` · forgotten on ${new Date(m.expiresAt).toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : ""}
            </p>
          </div>

          <div className={s.rowActions}>
            {m.kind !== "turn" && (
              <button
                type="button"
                className={`${s.iconBtn} ${m.pinned ? s.pinned : ""}`}
                onClick={() => onTogglePin(m)}
                aria-pressed={m.pinned}
                title={m.pinned ? "Pinned: always offered to the assistant. Click to unpin." : "Pin: always offer this to the assistant and never auto-delete it."}
              >
                <IconPin />
                <span className={s.srOnly}>{m.pinned ? "Unpin" : "Pin"}</span>
              </button>
            )}
            <ConfirmButton className={s.iconBtn} confirmLabel="Delete" onConfirm={() => onDelete(m)}>
              <IconTrash />
              <span className={s.srOnly}>Delete</span>
            </ConfirmButton>
          </div>
        </li>
      ))}
    </ul>
  );
}
