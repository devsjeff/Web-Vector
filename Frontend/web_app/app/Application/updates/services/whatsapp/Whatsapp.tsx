"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import style from "./Whatsapp.module.css";
import ConfigCard from "./Settings/settings";
import ContactManager from "./Contacts/ContactManager";
import VectorMemoryExplorer from "./Memory/VectorMemoryExplorer";
import { errorText, node, prettyNumber, py } from "../../../../lib/api";
import type { Health } from "../../../../lib/types";
import { IconBrain, IconChat, IconLink, IconLogout, IconShield, IconSliders, IconSpark, IconWarn } from "../../../../lib/icons";

const POLL_QR = 2_000;
const POLL_IDLE = 5_000;
const POLL_CONNECTED = 30_000;
const POLL_HIDDEN = 60_000;
const QR_TTL = 16_000;
const HEALTH_EVERY = 30_000;

type SessionState = "checking" | "not_started" | "connecting" | "qr" | "open" | "closed";
type StatusData = { state?: string; whatsappNumber?: string | null };
type Tab = "chats" | "memory" | "assistant";
type GlobalConfig = {
  language?: { mode: string; customText?: string };
  roleIdentity?: { mode: string; customText?: string };
  responseStyle?: { mode: string; customText?: string };
  task?: string;
};

const STATUS_LABELS: Record<SessionState, string> = {
  checking: "Checking…",
  not_started: "Not linked",
  connecting: "Connecting…",
  qr: "Waiting for scan",
  open: "Connected",
  closed: "Disconnected",
};

const KNOWN_STATES: readonly SessionState[] = ["not_started", "connecting", "qr", "open", "closed"];

function normalizeState(raw: string | undefined): SessionState {
  return KNOWN_STATES.includes(raw as SessionState) ? (raw as SessionState) : "closed";
}

const label = (f?: { mode: string; customText?: string }) =>
  f ? (f.mode === "custom" ? (f.customText || "Custom").slice(0, 60) : f.mode.replace(/_/g, " ")) : "default";

export default function Whatsapp() {
  const [status, setStatus] = useState<SessionState>("checking");
  const [whatsappNumber, setWhatsappNumber] = useState<string | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [qrBusy, setQrBusy] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [tab, setTab] = useState<Tab>("chats");
  const [health, setHealth] = useState<Health | null>(null);
  const [globalConfig, setGlobalConfig] = useState<GlobalConfig | null | undefined>(undefined);

  const forceRefreshRef = useRef<() => void>(() => {});
  const qrRef = useRef<string | null>(null);

  useEffect(() => {
    qrRef.current = qr;
  }, [qr]);

  // The settings dialog locks page scroll while it is open.
  useEffect(() => {
    if (!settingsOpen) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setSettingsOpen(false);
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener("keydown", onKey);
    };
  }, [settingsOpen]);

  const loadConfig = useCallback(() => {
    py.get<{ configured: boolean; config: GlobalConfig | null }>("/App/whatsapp_config")
      .then((d) => setGlobalConfig(d.configured ? d.config : null))
      .catch(() => setGlobalConfig(undefined));
  }, []);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  // Is the backend healthy? The most common first-run problem is a missing LLM key, so it is shown up front.
  useEffect(() => {
    let alive = true;
    const check = () =>
      py
        .get<Health>("/health")
        .then((h) => alive && setHealth(h))
        .catch(() => alive && setHealth(null));
    void check();
    const id = setInterval(check, HEALTH_EVERY);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, []);

  const fetchQr = useCallback(async (silent = false) => {
    if (!silent) {
      setQrBusy(true);
      setActionError(null);
    }
    try {
      const data = await node.get<{ status?: string; qr?: string; message?: string }>("/whatsapp/qr");
      if (data?.status === "qr" && data.qr) {
        setQr(data.qr);
      } else {
        setQr(null);
        if (!silent && data?.message) setActionError(data.message);
      }
    } catch (err) {
      if (!silent || !qrRef.current) setActionError(errorText(err, "Could not load the QR code"));
    } finally {
      if (!silent) setQrBusy(false);
    }
  }, []);

  const handleLogout = useCallback(async () => {
    setLoggingOut(true);
    setActionError(null);
    try {
      await node.del("/whatsapp/logout");
      setQr(null);
      setWhatsappNumber(null);
      setStatus("not_started");
      forceRefreshRef.current();
    } catch (err) {
      setActionError(errorText(err, "Could not log out"));
    } finally {
      setLoggingOut(false);
    }
  }, []);

  // Poll the session: fast while a QR is on screen, slow once connected, slower still when the tab is hidden.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let lastState: SessionState = "checking";

    const schedule = (ms: number) => {
      if (timer) clearTimeout(timer);
      timer = setTimeout(run, ms);
    };

    const run = async () => {
      try {
        const data = await node.get<StatusData>("/whatsapp/status");
        if (cancelled) return;
        lastState = normalizeState(data.state);
        setStatus(lastState);
        setWhatsappNumber(data.whatsappNumber ?? null);
        setConnectionError(null);
        if (lastState === "open") {
          setQr(null);
          setActionError(null);
        }
      } catch (err) {
        if (cancelled) return;
        setConnectionError(errorText(err, "Lost connection to the WhatsApp service."));
      }
      if (cancelled) return;
      const base = lastState === "open" ? POLL_CONNECTED : lastState === "qr" ? POLL_QR : POLL_IDLE;
      schedule(document.hidden ? Math.max(base, POLL_HIDDEN) : base);
    };

    forceRefreshRef.current = () => {
      if (timer) clearTimeout(timer);
      void run();
    };
    const onVisibility = () => {
      if (!document.hidden) {
        if (timer) clearTimeout(timer);
        void run();
      }
    };

    void run();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  // While waiting for a scan, keep the QR fresh (WhatsApp rotates it about every 20 s).
  useEffect(() => {
    if (status !== "qr") return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const tick = async () => {
      await fetchQr(true);
      if (!cancelled) timer = setTimeout(tick, QR_TTL);
    };
    void tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [status, fetchQr]);

  const isConnected = status === "open";
  const canConnect = status === "not_started" || status === "closed";
  const canCancel = status === "connecting" || status === "qr";
  const showLinkPanel = !isConnected && status !== "checking";
  const error = connectionError || actionError;

  return (
    <section className={style.root}>
      {/* ---------------------------------------------------------- connection bar */}
      <header className={style.bar}>
        <div className={style.brand}>
          <span className={style.brandMark} aria-hidden="true">
            <IconChat />
          </span>
          <div className={style.brandText}>
            <strong>WhatsApp</strong>
            <span className={style.statusLine}>
              <i className={`${style.dot} ${style[`dot_${status}`]}`} />
              {STATUS_LABELS[status]}
              {isConnected && whatsappNumber ? ` · ${prettyNumber(whatsappNumber)}` : ""}
            </span>
          </div>
        </div>

        <div className={style.barActions}>
          <button type="button" className={style.btnGhost} onClick={() => setSettingsOpen(true)}>
            <IconSliders /> <span>Assistant settings</span>
          </button>
          {(isConnected || canCancel) && (
            <button type="button" className={style.btnGhostDanger} onClick={() => void handleLogout()} disabled={loggingOut}>
              <IconLogout /> <span>{loggingOut ? "Working…" : isConnected ? "Log out" : "Cancel"}</span>
            </button>
          )}
        </div>
      </header>

      {error && (
        <div className={style.notice} data-tone="danger" role="alert">
          <IconWarn />
          <span>{error}</span>
        </div>
      )}

      {health && !health.database && (
        <div className={style.notice} data-tone="danger" role="alert">
          <IconWarn />
          <span>
            The database is not reachable, so settings, contacts and memory will not load. Start it with <code>docker compose up -d</code> (or run{" "}
            <code>npm start</code>, which does it for you).
          </span>
        </div>
      )}
      {health && health.database && !health.llm && (
        <div className={style.notice} data-tone="warn">
          <IconWarn />
          <span>
            No <code>LLM_API_KEY</code> is set in <code>Backend/.env</code>. Messages are received and remembered, but no replies are sent until you add a key
            (a free one works: openrouter.ai/keys). Then restart with <code>npm start</code>.
          </span>
        </div>
      )}

      {/* ---------------------------------------------------------- link a device */}
      {showLinkPanel && (
        <section className={style.link}>
          <div className={style.linkCopy}>
            <h2>Link your WhatsApp</h2>
            <p>The assistant replies from your own number, the same way WhatsApp Web does. Nothing is installed on your phone.</p>
            <ol className={style.steps}>
              <li>Open WhatsApp on your phone</li>
              <li>
                Tap <b>Linked devices</b> → <b>Link a device</b>
              </li>
              <li>Point your phone at the QR code</li>
            </ol>
            <div className={style.linkActions}>
              {(canConnect || status === "qr") && (
                <button type="button" className={style.btnPrimary} onClick={() => void fetchQr(false)} disabled={qrBusy}>
                  <IconLink /> {qrBusy ? "Starting…" : status === "qr" ? "Refresh QR" : "Show QR code"}
                </button>
              )}
              <span className={style.fine}>
                <IconShield /> Your chats stay on your own server.
              </span>
            </div>
          </div>

          <div className={style.qrTile} aria-live="polite">
            {qr ? (
              <QRCodeSVG value={qr} size={236} level="M" marginSize={1} bgColor="#ffffff" fgColor="#121212" />
            ) : status === "qr" || qrBusy || status === "connecting" ? (
              <div className={style.qrWait}>
                <span className={style.spinner} />
                <span>Preparing QR…</span>
              </div>
            ) : (
              <div className={style.qrWait}>
                <IconLink className={style.qrIdle} />
                <span>Press “Show QR code”</span>
              </div>
            )}
          </div>
        </section>
      )}

      {/* ---------------------------------------------------------- tabs */}
      <nav className={style.tabs} role="tablist" aria-label="WhatsApp workspace">
        {(
          [
            ["chats", "Chats", <IconChat key="c" />],
            ["memory", "Memory", <IconBrain key="m" />],
            ["assistant", "Assistant", <IconSpark key="a" />],
          ] as const
        ).map(([id, text, icon]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            className={`${style.tab} ${tab === id ? style.tabActive : ""}`}
            onClick={() => setTab(id)}
          >
            {icon}
            <span>{text}</span>
          </button>
        ))}
      </nav>

      <div className={style.panel}>
        {tab === "chats" && <ContactManager />}
        {tab === "memory" && <VectorMemoryExplorer />}
        {tab === "assistant" && (
          <AssistantPanel config={globalConfig} health={health} isConnected={isConnected} onEdit={() => setSettingsOpen(true)} />
        )}
      </div>

      {settingsOpen && (
        <div
          className={style.backdrop}
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setSettingsOpen(false);
          }}
        >
          <div className={style.modal} role="dialog" aria-modal="true" aria-label="Assistant settings">
            <ConfigCard
              onUpdate={() => {
                loadConfig();
                setSettingsOpen(false);
              }}
              onClose={() => setSettingsOpen(false)}
            />
          </div>
        </div>
      )}
    </section>
  );
}

// ---------------------------------------------------------------- Assistant tab

function AssistantPanel({
  config,
  health,
  isConnected,
  onEdit,
}: {
  config: GlobalConfig | null | undefined;
  health: Health | null;
  isConnected: boolean;
  onEdit: () => void;
}) {
  const engine = health?.embeddings;
  return (
    <div className={style.assistant}>
      <article className={style.card}>
        <header>
          <h3>Default behaviour</h3>
          <button type="button" className={style.btnGhost} onClick={onEdit}>
            <IconSliders /> <span>Edit</span>
          </button>
        </header>
        {config === undefined ? (
          <p className={style.muted}>Could not load the saved settings.</p>
        ) : config === null ? (
          <p className={style.muted}>
            Nothing saved yet, so the assistant uses a careful default: friendly, short, never inventing facts. Open <b>Edit</b> to set your language, role and style.
          </p>
        ) : (
          <dl className={style.facts}>
            <div><dt>Language</dt><dd>{label(config.language)}</dd></div>
            <div><dt>Role</dt><dd>{label(config.roleIdentity)}</dd></div>
            <div><dt>Style</dt><dd>{label(config.responseStyle)}</dd></div>
            <div className={style.factWide}><dt>Main task</dt><dd>{config.task || "—"}</dd></div>
          </dl>
        )}
        <p className={style.note}>
          Applies to every chat unless you customise a contact under <b>Chats</b>.
        </p>
      </article>

      <article className={style.card}>
        <header>
          <h3>How the assistant decides</h3>
        </header>
        <ul className={style.how}>
          <li><b>Tone</b> follows the relationship it reads from the saved name (mummy → caring, “Sir” → respectful, bhai → desi dost) unless you choose one.</li>
          <li><b>Language</b> mirrors the sender, including Hinglish, with aap / ji manners for elders.</li>
          <li><b>Memory</b> keeps only facts a contact tells it (name, diet, birthday…), never passwords or OTPs, and never its own replies.</li>
          <li><b>Learning</b> picks up how each contact writes and how <i>you</i> answer them, per contact, and you can reset it.</li>
        </ul>
      </article>

      <article className={style.card}>
        <header>
          <h3>Status</h3>
        </header>
        <ul className={style.checks}>
          <li data-ok={isConnected}>WhatsApp {isConnected ? "linked" : "not linked yet"}</li>
          <li data-ok={Boolean(health?.database)}>Database {health?.database ? "reachable" : "not reachable"}</li>
          <li data-ok={Boolean(health?.llm)}>Reply model {health?.llm ? "configured" : "needs LLM_API_KEY"}</li>
          <li data-ok={Boolean(engine)}>
            Memory search: {engine ? (engine.neural ? "neural embeddings" : "built-in keyword engine (works offline)") : "unknown"}
          </li>
        </ul>
      </article>
    </div>
  );
}
