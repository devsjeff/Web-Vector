"use client";

import { useMemo, useState } from "react";
import s from "./Contacts.module.css";
import ContactStudio from "./ContactStudio";
import { Avatar, LearnRing } from "../ui";
import { displayName, timeAgo } from "../../../../../lib/api";
import { useApi } from "../../../../../lib/useApi";
import { useCatalog } from "../../../../../lib/catalog";
import { IconChat, IconPlus, IconSearch } from "../../../../../lib/icons";
import type { Catalog, Contact } from "../../../../../lib/types";

type Filter = "all" | "custom" | "learning";

const REFRESH_MS = 20_000;

function toneChip(contact: Contact, catalog: Catalog | null): { icon: string; text: string; muted: boolean } {
  if (contact.toneStyle === "global" || !contact.hasCustomConfig) return { icon: "", text: "Default", muted: true };
  if (contact.toneStyle === "auto") return { icon: "✨", text: "Auto", muted: false };
  const tone = catalog?.tones.find((t) => t.id === contact.toneStyle);
  return { icon: tone?.icon ?? "🎭", text: tone?.title ?? contact.toneStyle, muted: false };
}

export default function ContactManager() {
  const { catalog } = useCatalog();
  const { data, error, reload } = useApi<{ contacts: Contact[] }>("/App/contacts", REFRESH_MS);
  const contacts = data?.contacts ?? null;
  const [extra, setExtra] = useState<Contact[]>([]); // numbers added by hand that have not written yet
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [selected, setSelected] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newNumber, setNewNumber] = useState("");
  const [addError, setAddError] = useState<string | null>(null);

  const all = useMemo(() => {
    const known = new Set((contacts ?? []).map((c) => c.whatsappNumber));
    return [...(contacts ?? []), ...extra.filter((c) => !known.has(c.whatsappNumber))];
  }, [contacts, extra]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return all.filter((c) => {
      if (filter === "custom" && !c.hasCustomConfig) return false;
      if (filter === "learning" && !(c.learnStyle && c.learnedMessages > 0)) return false;
      if (!q) return true;
      return c.whatsappNumber.includes(q) || (c.contactName ?? "").toLowerCase().includes(q) || (c.lastMessage ?? "").toLowerCase().includes(q);
    });
  }, [all, query, filter]);

  const current = all.find((c) => c.whatsappNumber === selected) ?? null;

  const addNumber = () => {
    const digits = newNumber.replace(/\D/g, "");
    if (digits.length < 8 || digits.length > 15) {
      setAddError("Enter the full number with country code, for example 919876543210.");
      return;
    }
    setAddError(null);
    setExtra((list) => [
      ...list,
      {
        whatsappNumber: digits,
        contactName: "",
        relationship: "normal",
        relationshipLabel: "Standard Contact",
        relationshipAuto: true,
        chatCount: 0,
        memoryCount: 0,
        hasCustomConfig: false,
        toneStyle: "global",
        learnStyle: true,
        learnedMessages: 0,
        learnedConfidence: 0,
        indian: digits.startsWith("91"),
        lastMessage: "",
        updatedAt: null,
      },
    ]);
    setSelected(digits);
    setNewNumber("");
    setAdding(false);
  };

  return (
    <div className={s.split} data-view={current ? "studio" : "list"}>
      {/* ---------------------------------------------------------- chat list */}
      <aside className={s.list} aria-label="Chats">
        <div className={s.listHead}>
          <label className={s.search}>
            <IconSearch />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search name, number or message" aria-label="Search chats" />
          </label>
          <button type="button" className={s.iconBtn} onClick={() => setAdding((v) => !v)} aria-expanded={adding} title="Set up a number before they write">
            <IconPlus />
            <span className={s.srOnly}>Add a number</span>
          </button>
        </div>

        {adding && (
          <form
            className={s.addForm}
            onSubmit={(e) => {
              e.preventDefault();
              addNumber();
            }}
          >
            <input value={newNumber} onChange={(e) => setNewNumber(e.target.value)} placeholder="919876543210" inputMode="tel" aria-label="WhatsApp number with country code" autoFocus />
            <button type="submit" className={s.btnPrimarySm}>Set up</button>
            {addError && <p className={s.fieldError}>{addError}</p>}
          </form>
        )}

        <div className={s.filters} role="group" aria-label="Filter chats">
          {(
            [
              ["all", "All"],
              ["custom", "Customised"],
              ["learning", "Learning"],
            ] as const
          ).map(([id, text]) => (
            <button key={id} type="button" className={filter === id ? s.filterOn : s.filter} onClick={() => setFilter(id)} aria-pressed={filter === id}>
              {text}
            </button>
          ))}
        </div>

        <ul className={s.rows}>
          {error && !contacts && <li className={s.listMsg} role="alert">{error}</li>}
          {!contacts && !error && <li className={s.listMsg}>Loading chats…</li>}
          {contacts && !shown.length && (
            <li className={s.listMsg}>
              {all.length
                ? "No chats match."
                : "No chats yet. People appear here the first time they message your linked number. You can also set one up in advance with +."}
            </li>
          )}
          {shown.map((c) => {
            const chip = toneChip(c, catalog);
            return (
              <li key={c.whatsappNumber}>
                <button type="button" className={`${s.rowBtn} ${c.whatsappNumber === selected ? s.rowOn : ""}`} onClick={() => setSelected(c.whatsappNumber)} aria-current={c.whatsappNumber === selected}>
                  <Avatar name={c.contactName} number={c.whatsappNumber} />
                  <span className={s.rowBody}>
                    <span className={s.rowTop}>
                      <b>{displayName(c.contactName, c.whatsappNumber)}</b>
                      <time>{timeAgo(c.updatedAt)}</time>
                    </span>
                    <span className={s.rowLast}>{c.lastMessage || (c.chatCount ? "…" : "No messages yet")}</span>
                    <span className={s.rowTags}>
                      <span className={chip.muted ? s.tagMuted : s.tag}>
                        {chip.icon && <i aria-hidden="true">{chip.icon}</i>}
                        {chip.text}
                      </span>
                      {c.memoryCount > 0 && <span className={s.tagMuted}>{c.memoryCount} remembered</span>}
                    </span>
                  </span>
                  {c.learnStyle ? <LearnRing value={c.learnedConfidence} /> : <span className={s.offMark} title="Learning is off for this chat">off</span>}
                </button>
              </li>
            );
          })}
        </ul>
      </aside>

      {/* ---------------------------------------------------------- contact studio */}
      <section className={s.detail} aria-label="Chat settings">
        {current && catalog ? (
          <ContactStudio key={current.whatsappNumber} contact={current} catalog={catalog} onBack={() => setSelected(null)} onChanged={reload} />
        ) : (
          <div className={s.placeholder}>
            <span className={s.placeholderIcon}>
              <IconChat />
            </span>
            <h3>Pick a chat</h3>
            <p>
              Choose how the assistant sounds with each person: tone, relationship, Indian style. See what it has learned about how they write, and try a reply before
              it is ever sent.
            </p>
          </div>
        )}
      </section>
    </div>
  );
}
