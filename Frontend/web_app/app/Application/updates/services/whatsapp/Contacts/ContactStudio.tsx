"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import s from "./Contacts.module.css";
import ToneTab from "./ToneTab";
import LearnedTab from "./LearnedTab";
import ContactMemoryTab from "./ContactMemoryTab";
import TryItTab from "./TryItTab";
import { Avatar, ConfirmButton, useToast } from "../ui";
import { errorText, prettyNumber, py, qs } from "../../../../../lib/api";
import { IconBack, IconBrain, IconCheck, IconSend, IconSpark, IconSliders } from "../../../../../lib/icons";
import type { Catalog, Contact, ContactConfig } from "../../../../../lib/types";

type TabId = "tone" | "learned" | "memory" | "try";

const TABS: { id: TabId; label: string; icon: React.ReactNode }[] = [
  { id: "tone", label: "Tone", icon: <IconSliders /> },
  { id: "learned", label: "Learned style", icon: <IconSpark /> },
  { id: "memory", label: "Memory", icon: <IconBrain /> },
  { id: "try", label: "Try it", icon: <IconSend /> },
];

export function defaultConfig(contact: Contact): ContactConfig {
  return {
    whatsappNumber: contact.whatsappNumber,
    contactName: contact.contactName ?? "",
    enabled: true,
    toneStyle: "auto",
    relationship: "auto",
    learnStyle: true,
    indianStyle: "auto",
    task: "",
    notes: "",
  };
}

export default function ContactStudio({
  contact,
  catalog,
  onBack,
  onChanged,
}: {
  contact: Contact;
  catalog: Catalog;
  onBack: () => void;
  onChanged: () => void;
}) {
  const number = contact.whatsappNumber;
  const [tab, setTab] = useState<TabId>("tone");
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [hasSaved, setHasSaved] = useState(contact.hasCustomConfig);
  const [baseline, setBaseline] = useState<ContactConfig>(() => defaultConfig(contact));
  const [draft, setDraft] = useState<ContactConfig>(() => defaultConfig(contact));
  const [saving, setSaving] = useState(false);
  const [hint, setHint] = useState<{ category: string; label: string; icon: string } | null>(null);
  const toast = useToast();

  // The component is re-created for every contact (key={number}), so this runs once per contact.
  useEffect(() => {
    let alive = true;
    py.get<{ hasCustomConfig: boolean; config: ContactConfig | null }>(`/App/contact_config${qs({ number })}`)
      .then((d) => {
        if (!alive) return;
        const base = d.config ? { ...defaultConfig(contact), ...d.config, whatsappNumber: number } : defaultConfig(contact);
        if (!base.contactName) base.contactName = contact.contactName ?? "";
        setBaseline(base);
        setDraft(base);
        setHasSaved(d.hasCustomConfig);
        setLoaded(true);
      })
      .catch((e) => {
        if (!alive) return;
        setLoadError(errorText(e));
        setLoaded(true);
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [number]);

  // What the assistant would guess from the saved name, shown live while typing it.
  const hintTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (hintTimer.current) clearTimeout(hintTimer.current);
    hintTimer.current = setTimeout(() => {
      py.get<{ category: string; label: string; icon: string }>(`/App/relationship${qs({ name: draft.contactName })}`)
        .then(setHint)
        .catch(() => setHint(null));
    }, 250);
    return () => {
      if (hintTimer.current) clearTimeout(hintTimer.current);
    };
  }, [draft.contactName]);

  const dirty = useMemo(() => JSON.stringify(draft) !== JSON.stringify(baseline), [draft, baseline]);
  const patch = (changes: Partial<ContactConfig>) => setDraft((d) => ({ ...d, ...changes }));

  const save = async () => {
    setSaving(true);
    try {
      const name = draft.contactName.trim();
      if (name !== (baseline.contactName ?? "").trim()) {
        await py.post("/App/contact_name", { whatsappNumber: number, contactName: name });
      }
      await py.post("/App/contact_config", { ...draft, whatsappNumber: number, contactName: name, enabled: true });
      setBaseline({ ...draft, contactName: name, enabled: true });
      setHasSaved(true);
      toast.show("Saved. It applies from the next message.");
      onChanged();
    } catch (e) {
      toast.show(errorText(e), "error");
    } finally {
      setSaving(false);
    }
  };

  const resetToDefault = async () => {
    try {
      await py.del(`/App/contact_config${qs({ number })}`);
      const fresh = { ...defaultConfig(contact), contactName: draft.contactName };
      setBaseline(fresh);
      setDraft(fresh);
      setHasSaved(false);
      toast.show("This chat now uses your default settings.");
      onChanged();
    } catch (e) {
      toast.show(errorText(e), "error");
    }
  };

  const detected = catalog.relationships.find((r) => r.id === (draft.relationship !== "auto" ? draft.relationship : hint?.category));

  return (
    <div className={s.studio}>
      <header className={s.studioHead}>
        <button type="button" className={s.backBtn} onClick={onBack} aria-label="Back to chats">
          <IconBack />
        </button>
        <Avatar name={draft.contactName || contact.contactName} number={number} size={48} />
        <div className={s.studioWho}>
          <input
            className={s.nameInput}
            value={draft.contactName}
            onChange={(e) => patch({ contactName: e.target.value })}
            placeholder="Add a name (e.g. Mummy, Rahul Bhai, Sharma Sir)"
            maxLength={100}
            aria-label="Contact name"
          />
          <span className={s.studioSub}>
            {prettyNumber(number)}
            {detected && (
              <span className={s.relChip} title={detected.description}>
                <i aria-hidden="true">{detected.icon}</i> {draft.relationship === "auto" ? `Reads as ${detected.label}` : detected.label}
              </span>
            )}
            {contact.chatCount > 0 && <span className={s.subMuted}>{contact.chatCount} messages</span>}
          </span>
        </div>
      </header>

      <div className={s.studioTabs} role="tablist" aria-label="Chat settings">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} className={tab === t.id ? s.stabOn : s.stab} onClick={() => setTab(t.id)}>
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      <div className={s.studioBody}>
        {!loaded ? (
          <p className={s.muted}>Loading…</p>
        ) : (
          <>
            {loadError && <p className={s.inlineError} role="alert">{loadError}</p>}
            {tab === "tone" && <ToneTab draft={draft} patch={patch} catalog={catalog} detected={hint?.category} />}
            {tab === "learned" && <LearnedTab number={number} learnOn={draft.learnStyle} onToast={toast.show} onChanged={onChanged} />}
            {tab === "memory" && <ContactMemoryTab number={number} name={draft.contactName} onToast={toast.show} onChanged={onChanged} />}
            {tab === "try" && <TryItTab number={number} draft={draft} catalog={catalog} />}
          </>
        )}
      </div>

      {(tab === "tone" || dirty) && loaded && (
        <footer className={s.saveBar}>
          <span className={s.saveState} data-dirty={dirty}>
            {dirty ? "Unsaved changes" : hasSaved ? (
              <>
                <IconCheck /> Saved for this chat
              </>
            ) : (
              "Using your default settings"
            )}
          </span>
          <span className={s.saveActions}>
            {hasSaved && (
              <ConfirmButton confirmLabel="Yes, use defaults" onConfirm={() => void resetToDefault()}>
                Use defaults
              </ConfirmButton>
            )}
            <button type="button" className={s.btnPrimary} onClick={() => void save()} disabled={!dirty || saving}>
              {saving ? "Saving…" : "Save"}
            </button>
          </span>
        </footer>
      )}

      {toast.node}
    </div>
  );
}
