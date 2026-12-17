"use client";

import { useEffect, useRef, useState } from "react";
import s from "./Contacts.module.css";
import { errorText, py } from "../../../../../lib/api";
import { IconSend } from "../../../../../lib/icons";
import type { Catalog, ContactConfig, PreviewResult } from "../../../../../lib/types";

type Bubble = { id: number; from: "them" | "me" | "note"; text: string };

const SUGGESTIONS = ["kya kar rahe ho?", "Can we meet tomorrow evening?", "Beta khana khaya?", "Please share the report by EOD", "bhai scene kya hai aaj?"];

export default function TryItTab({ number, draft, catalog }: { number: string; draft: ContactConfig; catalog: Catalog }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [bubbles, setBubbles] = useState<Bubble[]>([]);
  const [last, setLast] = useState<PreviewResult | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const nextId = useRef(1);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest" });
  }, [bubbles, busy]);

  const add = (from: Bubble["from"], t: string) => setBubbles((b) => [...b, { id: nextId.current++, from, text: t }]);

  const send = async (message: string) => {
    const m = message.trim();
    if (!m || busy) return;
    setText("");
    add("them", m);
    setBusy(true);
    try {
      // Uses what is on screen right now, saved or not, so a tone can be tried before it is kept.
      const r = await py.post<PreviewResult>("/App/preview_reply", {
        message: m,
        whatsappNumber: number,
        contactName: draft.contactName,
        toneStyle: draft.toneStyle,
        relationship: draft.relationship,
        indianStyle: draft.indianStyle,
      });
      setLast(r);
      if (r.reply) add("me", r.reply);
      else add("note", r.error ?? "No reply was produced.");
    } catch (e) {
      add("note", errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const tone = last && catalog.tones.find((t) => t.id === last.tone);

  return (
    <div className={s.tryWrap}>
      <p className={s.lead}>
        Type what they might send and see how the assistant would answer with the settings on the <b>Tone</b> tab, even before you save them. Nothing is sent on WhatsApp.
      </p>

      <div className={s.chat} aria-live="polite">
        {!bubbles.length && (
          <div className={s.chatEmpty}>
            <span>Try one:</span>
            <div className={s.suggest}>
              {SUGGESTIONS.map((q) => (
                <button key={q} type="button" onClick={() => void send(q)}>
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}
        {bubbles.map((b) => (
          <div key={b.id} className={`${s.bubble} ${b.from === "them" ? s.bIn : b.from === "me" ? s.bOut : s.bNote}`}>
            {b.text}
          </div>
        ))}
        {busy && (
          <div className={`${s.bubble} ${s.bOut} ${s.typing}`} aria-label="Writing a reply">
            <i /><i /><i />
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form
        className={s.composer}
        onSubmit={(e) => {
          e.preventDefault();
          void send(text);
        }}
      >
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message from them" maxLength={500} aria-label="Message from the contact" />
        <button type="submit" className={s.sendBtn} disabled={busy || !text.trim()}>
          <IconSend />
          <span className={s.srOnly}>Send</span>
        </button>
      </form>

      {last && (
        <div className={s.explain}>
          <div className={s.explainChips}>
            <span>
              Tone <b>{tone ? `${tone.icon} ${tone.title}` : last.tone}</b>
            </span>
            <span>
              Reads as <b>{last.relationshipLabel}</b>
            </span>
            <span>
              Indian style <b>{last.indian ? "on" : "off"}</b>
            </span>
            <span>
              Briefing <b>{last.promptChars.toLocaleString()} chars</b>
            </span>
          </div>
          {!last.llm && <p className={s.warnText}>No reply model is configured, so only the briefing is shown. Add LLM_API_KEY to Backend/.env to see real replies.</p>}
          <details className={s.prompt}>
            <summary>What the assistant was told</summary>
            <pre>{last.prompt}</pre>
          </details>
        </div>
      )}
    </div>
  );
}
