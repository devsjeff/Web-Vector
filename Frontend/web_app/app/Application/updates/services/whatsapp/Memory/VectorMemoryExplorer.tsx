"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import s from "./Memory.module.css";
import { MemoryList, KIND_LABEL } from "./MemoryList";
import { ConfirmButton, useToast } from "../ui";
import { displayName, errorText, py, qs } from "../../../../../lib/api";
import { IconPlus, IconSearch, IconShield } from "../../../../../lib/icons";
import type { Contact, MemoryItem, MemoryStats } from "../../../../../lib/types";

const KINDS = ["fact", "event", "commitment", "note", "episode", "turn"] as const;

export default function VectorMemoryExplorer() {
  const [items, setItems] = useState<MemoryItem[]>([]);
  const [stats, setStats] = useState<MemoryStats | null>(null);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [number, setNumber] = useState("");
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<string>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [noteNumber, setNoteNumber] = useState("");
  const [noteText, setNoteText] = useState("");
  const [notePinned, setNotePinned] = useState(false);
  const toast = useToast();

  const names = useMemo(() => Object.fromEntries(contacts.map((c) => [c.whatsappNumber, c.contactName])), [contacts]);

  const loadStats = useCallback(() => {
    py.get<MemoryStats>("/App/memory_stats").then(setStats).catch(() => setStats(null));
  }, []);

  useEffect(() => {
    loadStats();
    py.get<{ contacts: Contact[] }>("/App/contacts")
      .then((d) => setContacts(d.contacts))
      .catch(() => setContacts([]));
  }, [loadStats]);

  // Search 250 ms after typing stops. With a contact picked the backend ranks by meaning + keywords like the assistant does.
  useEffect(() => {
    let alive = true;
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const d = await py.get<{ memories: MemoryItem[] }>(`/App/memories${qs({ number, query: query.trim(), limit: 100 })}`);
        if (alive) {
          setItems(d.memories);
          setError(null);
        }
      } catch (e) {
        if (alive) setError(errorText(e));
      } finally {
        if (alive) setLoading(false);
      }
    }, query ? 250 : 0);
    return () => {
      alive = false;
      clearTimeout(t);
    };
  }, [number, query]);

  const refresh = useCallback(async () => {
    const d = await py.get<{ memories: MemoryItem[] }>(`/App/memories${qs({ number, query: query.trim(), limit: 100 })}`);
    setItems(d.memories);
    loadStats();
  }, [number, query, loadStats]);

  const visible = kind === "all" ? items : items.filter((m) => m.kind === kind);

  const togglePin = async (m: MemoryItem) => {
    try {
      await py.patch(`/App/memories/${m.id}`, { pinned: !m.pinned });
      setItems((list) => list.map((x) => (x.id === m.id ? { ...x, pinned: !m.pinned } : x)));
      loadStats();
    } catch (e) {
      toast.show(errorText(e), "error");
    }
  };

  const remove = async (m: MemoryItem) => {
    try {
      await py.del(`/App/memories/${m.id}`);
      setItems((list) => list.filter((x) => x.id !== m.id));
      loadStats();
    } catch (e) {
      toast.show(errorText(e), "error");
    }
  };

  const purgeLegacy = async () => {
    try {
      const d = await py.get<{ memories: MemoryItem[] }>(`/App/memories${qs({ kind: "turn", limit: 100 })}`);
      const numbers = [...new Set(d.memories.map((m) => m.whatsappNumber))];
      let removed = 0;
      for (const n of numbers) {
        const r = await py.del<{ deletedCount: number }>(`/App/contact_memories${qs({ number: n, kind: "turn" })}`);
        removed += r.deletedCount;
      }
      toast.show(removed ? `Removed ${removed} old chat lines.` : "Nothing to remove.");
      await refresh();
    } catch (e) {
      toast.show(errorText(e), "error");
    }
  };

  const addNote = async () => {
    const target = noteNumber || number;
    if (!target || !noteText.trim()) return;
    setAdding(true);
    try {
      const r = await py.post<{ result: string; redacted: string[] }>("/App/memories", { whatsappNumber: target, memoryText: noteText.trim(), pinned: notePinned });
      toast.show(r.redacted.length ? `Saved. Masked: ${r.redacted.join(", ")}.` : r.result === "inserted" ? "Saved." : "Already remembered.");
      setNoteText("");
      setNotePinned(false);
      await refresh();
    } catch (e) {
      toast.show(errorText(e), "error");
    } finally {
      setAdding(false);
    }
  };

  return (
    <div className={s.explorer}>
      <section className={s.stats} aria-label="Memory summary">
        <div><b>{stats?.total ?? "–"}</b><span>memories</span></div>
        <div><b>{stats?.contacts ?? "–"}</b><span>people</span></div>
        <div><b>{stats?.pinned ?? "–"}</b><span>pinned</span></div>
        <div className={s.statWide}>
          <b>{stats ? (stats.engine.neural ? "Neural" : "Built-in") : "–"}</b>
          <span>{stats ? (stats.engine.neural ? stats.engine.source : "keyword + topic search, works offline") : "search engine"}</span>
        </div>
      </section>

      <p className={s.safe}>
        <IconShield /> Only facts a contact tells the assistant are kept. Passwords, OTPs, card and Aadhaar numbers are masked, instructions hidden in a message are
        refused, and the assistant never stores its own replies.
      </p>

      {stats && stats.legacyTurns > 0 && (
        <div className={s.legacy}>
          <span>
            <b>{stats.legacyTurns}</b> old chat lines from before the safe-memory update are still stored. The assistant never reads them.
          </span>
          <ConfirmButton confirmLabel="Delete them" onConfirm={() => void purgeLegacy()}>
            Clear old chat lines
          </ConfirmButton>
        </div>
      )}

      <div className={s.toolbar}>
        <label className={s.search}>
          <IconSearch />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search what the assistant remembers…" aria-label="Search memories" />
        </label>
        <select className={s.select} value={number} onChange={(e) => setNumber(e.target.value)} aria-label="Contact">
          <option value="">Everyone</option>
          {contacts.map((c) => (
            <option key={c.whatsappNumber} value={c.whatsappNumber}>
              {displayName(c.contactName, c.whatsappNumber)}
            </option>
          ))}
        </select>
      </div>

      <div className={s.chips} role="group" aria-label="Filter by kind">
        {["all", ...KINDS].map((k) => (
          <button key={k} type="button" className={kind === k ? s.chipOn : s.chip} onClick={() => setKind(k)} aria-pressed={kind === k}>
            {k === "all" ? "All" : KIND_LABEL[k]}
            {stats && k !== "all" && stats.byKind[k] ? <i>{stats.byKind[k]}</i> : null}
          </button>
        ))}
      </div>

      <form
        className={s.add}
        onSubmit={(e) => {
          e.preventDefault();
          void addNote();
        }}
      >
        <select className={s.select} value={noteNumber || number} onChange={(e) => setNoteNumber(e.target.value)} aria-label="Remember this about" required>
          <option value="" disabled>Remember something about…</option>
          {contacts.map((c) => (
            <option key={c.whatsappNumber} value={c.whatsappNumber}>
              {displayName(c.contactName, c.whatsappNumber)}
            </option>
          ))}
        </select>
        <input
          className={s.input}
          value={noteText}
          onChange={(e) => setNoteText(e.target.value)}
          placeholder="e.g. Prefers calls after 6 pm"
          maxLength={500}
          aria-label="New note"
        />
        <label className={s.pinCheck}>
          <input type="checkbox" checked={notePinned} onChange={(e) => setNotePinned(e.target.checked)} /> Pin
        </label>
        <button type="submit" className={s.addBtn} disabled={adding || !(noteNumber || number) || !noteText.trim()}>
          <IconPlus /> {adding ? "Saving…" : "Remember"}
        </button>
      </form>

      {error && <div className={s.error} role="alert">{error}</div>}

      <div className={s.scroll}>
        {loading && !items.length ? (
          <div className={s.empty}>Loading memories…</div>
        ) : (
          <MemoryList
            items={visible}
            names={names}
            showContact={!number}
            onTogglePin={togglePin}
            onDelete={remove}
            empty={query ? "Nothing matches that search." : "Nothing remembered yet. Facts appear here when a contact tells the assistant something about themselves."}
          />
        )}
      </div>

      {toast.node}
    </div>
  );
}
