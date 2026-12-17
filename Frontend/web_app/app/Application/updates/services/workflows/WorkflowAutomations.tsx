import styles from "./WorkflowAutomations.module.css";

// A read-only explanation of what happens to every incoming message. This is the real order of steps in the
// worker; nothing on this page is a counter or a switch, because there is nothing here to switch.
const STEPS = [
  {
    title: "A message arrives",
    text: "Someone writes to your linked WhatsApp. If the assistant is off for that chat, nothing else happens.",
    color: "sky",
  },
  {
    title: "It works out who is writing",
    text: "It reads the saved name and the relationship you set, then uses the tone you picked for that person. On Auto it chooses a tone from those clues.",
    color: "lemon",
  },
  {
    title: "It recalls what matters",
    text: "It looks through the facts saved about this person and keeps only the ones that fit this message. Text in a message that tries to give the assistant orders is ignored.",
    color: "mint",
  },
  {
    title: "It matches their style",
    text: "It adds what it has learned about how they write, and how you usually answer them: language mix, length, emoji and the words you use for each other.",
    color: "peach",
  },
  {
    title: "It writes the reply",
    text: "The model you connected writes the answer in that tone, and the reply is sent from your WhatsApp.",
    color: "azure",
  },
  {
    title: "It saves what is worth keeping",
    text: "Short facts are saved, with passwords, OTPs, card and ID numbers masked first. Style notes are updated from their messages and yours, never from what the assistant said itself.",
    color: "marigold",
  },
] as const;

export default function HowRepliesWork() {
  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <h1 className={styles.title}>How replies are made</h1>
        <p className={styles.description}>
          The same six steps run for every message. You control them from the Chats and Memory tabs of WhatsApp: tone per person, what is remembered, and what is
          learned.
        </p>
      </header>

      <ol className={styles.steps}>
        {STEPS.map((step, i) => (
          <li key={step.title} className={styles.step}>
            <span className={styles.number} style={{ background: `var(--${step.color})` }} aria-hidden="true">
              {i + 1}
            </span>
            <div>
              <h2>{step.title}</h2>
              <p>{step.text}</p>
            </div>
          </li>
        ))}
      </ol>

      <p className={styles.planned}>Not built yet: webhooks to other systems, and scheduled messages. They are listed under “Coming soon” on the left.</p>
    </div>
  );
}
