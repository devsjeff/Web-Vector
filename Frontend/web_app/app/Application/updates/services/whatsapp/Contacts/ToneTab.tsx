"use client";

import s from "./Contacts.module.css";
import { Segmented, Toggle } from "../ui";
import type { Catalog, ContactConfig, IndianStyle, RelationshipId, Tone } from "../../../../../lib/types";

const GROUPS: { id: Tone["group"]; title: string; hint: string }[] = [
  { id: "desi", title: "Desi", hint: "Hinglish, aap / ji manners, the way people really text in India" },
  { id: "everyday", title: "Everyday", hint: "Neutral and professional voices" },
  { id: "playful", title: "Playful", hint: "Banter, sarcasm and teasing, always kind" },
];

export default function ToneTab({
  draft,
  patch,
  catalog,
  detected,
}: {
  draft: ContactConfig;
  patch: (c: Partial<ContactConfig>) => void;
  catalog: Catalog;
  detected?: string;
}) {
  const detectedLabel = catalog.relationships.find((r) => r.id === detected)?.label;

  return (
    <div className={s.stack}>
      <section>
        <h4 className={s.h4}>How should the assistant sound?</h4>

        <button
          type="button"
          className={`${s.toneCard} ${s.toneAuto} ${draft.toneStyle === "auto" ? s.toneOn : ""}`}
          aria-pressed={draft.toneStyle === "auto"}
          onClick={() => patch({ toneStyle: "auto" })}
        >
          <i aria-hidden="true">✨</i>
          <span>
            <b>Auto (recommended)</b>
            <small>
              Picks the tone from the relationship{detectedLabel && detected !== "normal" ? ` (${detectedLabel} here)` : ""}, the language they write in, and what it has
              learned. Mummy gets caring, a boss gets crisp, a friend gets banter.
            </small>
          </span>
        </button>

        {GROUPS.map((g) => {
          const tones = catalog.tones.filter((t) => t.group === g.id);
          if (!tones.length) return null;
          return (
            <div key={g.id} className={s.toneGroup}>
              <p className={s.groupTitle}>
                <b>{g.title}</b> <span>{g.hint}</span>
              </p>
              <div className={s.toneGrid}>
                {tones.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    className={`${s.toneCard} ${draft.toneStyle === t.id ? s.toneOn : ""}`}
                    aria-pressed={draft.toneStyle === t.id}
                    onClick={() => patch({ toneStyle: t.id })}
                  >
                    <i aria-hidden="true">{t.icon}</i>
                    <span>
                      <b>{t.title}</b>
                      <small>{t.description}</small>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          );
        })}
      </section>

      <section className={s.formGrid}>
        <div className={s.field}>
          <label htmlFor="rel">Relationship</label>
          <select id="rel" className={s.select} value={draft.relationship} onChange={(e) => patch({ relationship: e.target.value as RelationshipId })}>
            <option value="auto">Auto: read it from the saved name{detectedLabel ? ` (now: ${detectedLabel})` : ""}</option>
            {catalog.relationships.map((r) => (
              <option key={r.id} value={r.id}>
                {r.icon} {r.label}
              </option>
            ))}
          </select>
          <small>Decides how respectful or casual it is. Choose it yourself if the saved name does not say it.</small>
        </div>

        <div className={s.field}>
          <span id="indian-label" className={s.fieldLabel}>Indian style</span>
          <Segmented<IndianStyle>
            label="Indian style"
            value={draft.indianStyle}
            onChange={(v) => patch({ indianStyle: v })}
            options={[
              { value: "auto", label: "Auto" },
              { value: "on", label: "On" },
              { value: "off", label: "Off" },
            ]}
          />
          <small>₹ and lakh/crore, DD/MM dates, aap / ji manners and natural Hinglish. Auto turns it on for +91 numbers and Hindi-speaking chats.</small>
        </div>
      </section>

      <Toggle
        checked={draft.learnStyle}
        onChange={(v) => patch({ learnStyle: v })}
        label="Learn how they write"
        hint="The assistant picks up their language, length, emoji and address words, and how you usually answer them. Nothing leaves your server; you can reset it any time."
      />

      <section className={s.formGrid}>
        <div className={s.field}>
          <label htmlFor="task">Special instructions for this chat</label>
          <textarea id="task" className={s.textarea} rows={3} maxLength={3000} value={draft.task} onChange={(e) => patch({ task: e.target.value })} placeholder="e.g. Remind her about the 5 pm doctor visit. Never discuss prices." />
        </div>
        <div className={s.field}>
          <label htmlFor="notes">Notes about them</label>
          <textarea id="notes" className={s.textarea} rows={3} maxLength={3000} value={draft.notes} onChange={(e) => patch({ notes: e.target.value })} placeholder="e.g. Vegetarian. Calls after 7 pm only." />
        </div>
      </section>
    </div>
  );
}
