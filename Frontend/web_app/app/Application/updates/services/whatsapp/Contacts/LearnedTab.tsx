"use client";

import { useState } from "react";
import s from "./Contacts.module.css";
import { ConfirmButton, Meter } from "../ui";
import { errorText, py, qs } from "../../../../../lib/api";
import { useApi } from "../../../../../lib/useApi";
import { IconPlus, IconTrash } from "../../../../../lib/icons";
import type { SideStyle, StyleExample, StyleProfile } from "../../../../../lib/types";

const LANG: Record<string, string> = {
  hinglish: "Hinglish",
  english: "English",
  devanagari: "Hindi (Devanagari)",
  other_indic: "Other Indian script",
};

function Bars({ mix }: { mix: Record<string, number> }) {
  const rows = Object.entries(mix)
    .filter(([, v]) => v > 0.01)
    .sort((a, b) => b[1] - a[1]);
  if (!rows.length) return null;
  return (
    <div className={s.bars}>
      {rows.map(([k, v]) => (
        <div key={k} className={s.barRow}>
          <span>{LANG[k] ?? k}</span>
          <Meter value={v} label={LANG[k] ?? k} />
          <em>{Math.round(v * 100)}%</em>
        </div>
      ))}
    </div>
  );
}

function Chips({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div className={s.chipRow}>
      <span>{title}</span>
      {items.map((x) => (
        <b key={x} className={s.chipWord}>{x}</b>
      ))}
    </div>
  );
}

function describeOwner(o: SideStyle): string {
  const bits = [`about ${Math.max(1, Math.round(o.avgWords))} words`];
  if (o.topEmojis.length) bits.push(`likes ${o.topEmojis.slice(0, 2).join(" ")}`);
  if (o.addressTerms.length) bits.push(`says ${o.addressTerms.slice(0, 2).join("/")}`);
  if (o.lowercase) bits.push("mostly lowercase");
  return bits.join(", ");
}

export default function LearnedTab({
  number,
  learnOn,
  onToast,
  onChanged,
}: {
  number: string;
  learnOn: boolean;
  onToast: (text: string, tone?: "ok" | "error") => void;
  onChanged: () => void;
}) {
  const { data, error, reload, setData } = useApi<{ learned: boolean; profile: StyleProfile | null; examples: StyleExample[] }>(
    `/App/contact_style${qs({ number })}`,
  );
  const [says, setSays] = useState("");
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);

  const teach = async () => {
    setBusy(true);
    try {
      const r = await py.post<{ redacted: string[] }>("/App/style_examples", { whatsappNumber: number, contactSays: says.trim(), youReply: reply.trim() });
      onToast(r.redacted.length ? `Taught. Masked: ${r.redacted.join(", ")}.` : "Taught. It will use this as a model of your voice.");
      setSays("");
      setReply("");
      reload();
    } catch (e) {
      onToast(errorText(e), "error");
    } finally {
      setBusy(false);
    }
  };

  const removeExample = async (id: number) => {
    try {
      await py.del(`/App/style_examples${qs({ id })}`);
      setData((d) => (d ? { ...d, examples: d.examples.filter((x) => x.id !== id) } : d));
    } catch (e) {
      onToast(errorText(e), "error");
    }
  };

  const reset = async () => {
    try {
      await py.del(`/App/contact_style${qs({ number })}`);
      onToast("Forgot what it learned about this chat.");
      reload();
      onChanged();
    } catch (e) {
      onToast(errorText(e), "error");
    }
  };

  if (error) return <p className={s.inlineError} role="alert">{error}</p>;
  if (!data) return <p className={s.muted}>Loading…</p>;

  const p = data.profile;
  const auto = data.examples.filter((e) => e.source === "auto");
  const taught = data.examples.filter((e) => e.source === "taught");

  return (
    <div className={s.stack}>
      {!learnOn && <p className={s.banner}>Learning is switched off for this chat (Tone tab). Nothing new is learned, and nothing learned is used.</p>}

      <section className={s.card}>
        <h4 className={s.h4}>How they write</h4>
        {p && p.messageCount > 0 ? (
          <>
            <p className={s.lead}>{p.summary || `Learned from ${p.messageCount} messages.`}</p>
            <div className={s.confidence}>
              <Meter value={p.confidence} label="How sure the assistant is" />
              <span>
                {p.messageCount < 3
                  ? `${p.messageCount} message${p.messageCount === 1 ? "" : "s"} so far. It starts using this after 3.`
                  : p.confidence >= 0.95
                    ? "Confident"
                    : `${Math.round(p.confidence * 100)}% sure. It gets better with every chat.`}
              </span>
            </div>
            <Bars mix={p.languageMix} />
            <div className={s.statRow}>
              <div><b>{Math.round(p.avgWords)}</b><span>words / message</span></div>
              <div><b>{Math.round(p.emojiRate * 100)}%</b><span>use emoji</span></div>
              <div><b>{p.formality < 0.35 ? "Casual" : p.formality > 0.65 ? "Formal" : "Balanced"}</b><span>formality</span></div>
              <div><b>{p.lowercase ? "lowercase" : "Normal"}</b><span>casing</span></div>
            </div>
            <Chips title="Calls you" items={p.addressTerms} />
            <Chips title="Slang" items={p.slangTerms} />
            <Chips title="Short forms" items={p.shortForms} />
            <Chips title="Emoji" items={p.topEmojis} />
          </>
        ) : (
          <p className={s.muted}>Nothing learned yet. After a few messages the assistant starts matching their language, length and emoji.</p>
        )}
      </section>

      <section className={s.card}>
        <h4 className={s.h4}>How you answer them</h4>
        {p && p.ownerStyle.messageCount > 0 ? (
          <p className={s.lead}>You write {describeOwner(p.ownerStyle)}. Replies you type yourself teach this. The assistant&apos;s own replies never do.</p>
        ) : (
          <p className={s.muted}>The assistant learns your voice from messages you type to them yourself. Its own replies are never counted.</p>
        )}

        {[...taught, ...auto].length > 0 && (
          <ul className={s.examples}>
            {[...taught, ...auto].map((e) => (
              <li key={e.id}>
                <div>
                  <span className={s.exSays}>{e.contactSays}</span>
                  <span className={s.exReply}>{e.youReply}</span>
                </div>
                <span className={s.exMeta}>{e.source === "taught" ? "taught" : "learned"}</span>
                <button type="button" className={s.iconBtn} onClick={() => void removeExample(e.id)} title="Remove this example">
                  <IconTrash />
                  <span className={s.srOnly}>Remove</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        <form
          className={s.teach}
          onSubmit={(e) => {
            e.preventDefault();
            void teach();
          }}
        >
          <p className={s.teachTitle}>Teach it a reply</p>
          <div className={s.teachRow}>
            <input value={says} onChange={(e) => setSays(e.target.value)} placeholder="They say… e.g. kya haal hai?" maxLength={160} aria-label="What they say" />
            <input value={reply} onChange={(e) => setReply(e.target.value)} placeholder="You answer… e.g. badhiya bhai, tu bata" maxLength={160} aria-label="How you answer" />
            <button type="submit" className={s.btnPrimarySm} disabled={busy || !says.trim() || !reply.trim()}>
              <IconPlus /> Teach
            </button>
          </div>
        </form>
      </section>

      <div className={s.rowEnd}>
        <ConfirmButton confirmLabel="Yes, forget it" onConfirm={() => void reset()} disabled={!p && !auto.length}>
          Forget what it learned
        </ConfirmButton>
        <span className={s.fine}>Examples you taught are kept.</span>
      </div>
    </div>
  );
}
