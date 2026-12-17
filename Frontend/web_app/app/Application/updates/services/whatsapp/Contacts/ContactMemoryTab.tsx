"use client";

import { useState } from "react";
import s from "./Contacts.module.css";
import { MemoryList } from "../Memory/MemoryList";
import { ConfirmButton } from "../ui";
import { errorText, py, qs } from "../../../../../lib/api";
import { useApi } from "../../../../../lib/useApi";
import { IconPlus } from "../../../../../lib/icons";
import type { MemoryItem } from "../../../../../lib/types";

export default function ContactMemoryTab({
  number,
  name,
  onToast,
  onChanged,
}: {
  number: string;
  name: string;
  onToast: (text: string, tone?: "ok" | "error") => void;
  onChanged: () => void;
}) {
  const { data, error, reload, setData } = useApi<{ memories: MemoryItem[] }>(`/App/memories${qs({ number, limit: 100 })}`);
  const items = data?.memories ?? null;
  const [note, setNote] = useState("");
  const [pinned, setPinned] = useState(false);
  const [busy, setBusy] = useState(false);

  const add = async () => {
    setBusy(true);
    try {
      const r = await py.post<{ result: string; redacted: string[] }>("/App/memories", { whatsappNumber: number, memoryText: note.trim(), pinned });
      onToast(r.redacted.length ? `Saved. Masked: ${r.redacted.join(", ")}.` : r.result === "inserted" ? "Remembered." : "It already knew that.");
      setNote("");
      setPinned(false);
      reload();
      onChanged();
    } catch (e) {
      onToast(errorText(e), "error");
    } finally {
      setBusy(false);
    }
  };

  const togglePin = async (m: MemoryItem) => {
    try {
      await py.patch(`/App/memories/${m.id}`, { pinned: !m.pinned });
      setData((d) => d && { memories: d.memories.map((x) => (x.id === m.id ? { ...x, pinned: !m.pinned } : x)) });
    } catch (e) {
      onToast(errorText(e), "error");
    }
  };

  const remove = async (m: MemoryItem) => {
    try {
      await py.del(`/App/memories/${m.id}`);
      setData((d) => d && { memories: d.memories.filter((x) => x.id !== m.id) });
      onChanged();
    } catch (e) {
      onToast(errorText(e), "error");
    }
  };

  const forgetAll = async () => {
    try {
      const r = await py.del<{ deletedCount: number }>(`/App/contact_memories${qs({ number })}`);
      onToast(`Forgot ${r.deletedCount} item${r.deletedCount === 1 ? "" : "s"}.`);
      reload();
      onChanged();
    } catch (e) {
      onToast(errorText(e), "error");
    }
  };

  if (error) return <p className={s.inlineError} role="alert">{error}</p>;

  return (
    <div className={s.stack}>
      <p className={s.lead}>
        What the assistant knows about {name || "this person"}. It keeps only facts they tell it (name, diet, birthday…), never secrets, and brings back only what
        matters to the message it is answering.
      </p>

      <form
        className={s.noteForm}
        onSubmit={(e) => {
          e.preventDefault();
          void add();
        }}
      >
        <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Tell it something to remember, e.g. Prefers morning calls" maxLength={500} aria-label="New note" />
        <label className={s.check}>
          <input type="checkbox" checked={pinned} onChange={(e) => setPinned(e.target.checked)} /> Pin
        </label>
        <button type="submit" className={s.btnPrimarySm} disabled={busy || !note.trim()}>
          <IconPlus /> Remember
        </button>
      </form>

      {items === null ? (
        <p className={s.muted}>Loading…</p>
      ) : (
        <MemoryList items={items} onTogglePin={togglePin} onDelete={remove} empty="Nothing remembered about them yet." />
      )}

      {items !== null && items.length > 0 && (
        <div className={s.rowEnd}>
          <ConfirmButton confirmLabel="Yes, forget everything" onConfirm={() => void forgetAll()}>
            Forget everything about them
          </ConfirmButton>
        </div>
      )}
    </div>
  );
}
