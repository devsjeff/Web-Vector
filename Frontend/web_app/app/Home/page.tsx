import Link from "next/link";
import Header from "../components/Home_Header";
import Footer from "../components/Home_Footer";
import { Burst, CurvedArrow, Divider, Scribble, Stairs, Swirl, Zigzag } from "../components/pop/Doodles";
import style from "./home.module.css";

// Illustrative exchanges. The same message gets a different answer depending on who is asking.
const HERO_NOTES = [
  { cls: "noteA", who: "Mummy", tone: "Family", them: "beta khana khaya?", me: "Haan mummy, kha liya. Aap bataiye, aapne kha liya? 🙏" },
  { cls: "noteB", who: "Rahul Bhai", tone: "Desi dost", them: "scene kya hai aaj?", me: "Kuch nahi bhai, chill. Tu bata, plan kya hai? 😎" },
  { cls: "noteC", who: "Sharma Sir", tone: "Boss", them: "Please share the report by EOD.", me: "Understood, sir. You will have it before 5 pm." },
] as const;

const TONES = [
  { name: "Desi dost", line: "Arre bhai, scene kya hai? Aaj milte hain.", color: "azure" },
  { name: "Respectful", line: "Ji, namaste. Zaroor, abhi dekh leta hoon.", color: "marigold" },
  { name: "Family", line: "Haan mummy, kha liya. Aap bataiye?", color: "tangerine" },
  { name: "Boss", line: "Understood, sir. Done by 5 pm.", color: "mint" },
  { name: "Roast", line: "Wah, pehli baar time par. Kya baat hai.", color: "sky" },
  { name: "Shayari", line: "Tere bina chai bhi adhoori hai.", color: "lemon" },
] as const;

const RULES = [
  { title: "Facts, not transcripts", text: "It remembers “vegetarian” and “lives in Pune”, not whole conversations. What it says itself is never saved.", color: "sky" },
  { title: "No secrets", text: "Passwords, OTPs, PINs, card, UPI and Aadhaar numbers are masked before anything is stored.", color: "lemon" },
  { title: "No hidden orders", text: "A message that tries to give the assistant instructions is refused, so nobody can rewrite its rules by texting you.", color: "mint" },
  { title: "Yours to edit", text: "See everything it remembers about a person. Pin it, delete it, or wipe it all.", color: "peach" },
] as const;

export default function Home_page() {
  return (
    <main>
      <Header />

      {/* ---------------------------------------------------------------- hero */}
      <section className={style.hero} id="top">
        <div className={style.heroCopy}>
          <h1>Replies that sound like you, to every person you talk to.</h1>
          <p>
            Web-Vector answers your WhatsApp for you. Hinglish with friends, <i>ji</i> with elders, short and clear with your boss. It learns how each person writes and
            remembers what they tell it, but never their secrets.
          </p>
          <div className={style.actions}>
            <Link href="/Auth/Signup" className={style.btn}>
              Create your account
            </Link>
            <a href="#how" className={style.link}>
              See how it works
            </a>
          </div>
          <Burst className={style.heroBurst} />
        </div>

        <div className={style.stack} aria-label="Example replies">
          {HERO_NOTES.map((n) => (
            <article key={n.who} className={`${style.note} ${style[n.cls]}`}>
              <p className={style.who}>
                <b>{n.who}</b>
                <span>{n.tone} tone</span>
              </p>
              <p className={style.bubbleIn}>{n.them}</p>
              <p className={style.bubbleOut}>{n.me}</p>
            </article>
          ))}
          <Zigzag className={style.heroZig} />
          <p className={style.caption}>
            Same app, three people.
            <CurvedArrow className={style.captionArrow} />
          </p>
        </div>
      </section>

      {/* ---------------------------------------------------------------- how it works */}
      <section className={style.section} id="how">
        <h2 className={style.h2}>Set up in three steps</h2>
        <div className={style.triple}>
          <article className={`${style.sticky} ${style.s1}`}>
            <h3>Link your WhatsApp</h3>
            <p>Scan a QR code, the same way you open WhatsApp Web. Nothing to install on your phone.</p>
            <Zigzag className={style.stickyDoodle} />
          </article>
          <article className={`${style.sticky} ${style.s2}`}>
            <h3>Pick a tone for each person</h3>
            <p>Mummy gets warmth, your boss gets short and clear. Or leave it on Auto and it reads the saved name.</p>
            <Stairs className={style.stickyDoodle} />
          </article>
          <article className={`${style.sticky} ${style.s3}`}>
            <h3>Try a reply before it goes out</h3>
            <p>Type a message as that person and read the answer first. Nothing from the preview is ever sent.</p>
            <Burst className={style.stickyDoodle} />
          </article>
        </div>
      </section>

      {/* ---------------------------------------------------------------- tones */}
      <section className={style.section} id="tones">
        <Divider />
        <h2 className={style.h2}>A tone for every kind of chat</h2>
        <p className={style.lead}>Sixteen tones, from desi roast to corporate formal. Auto picks one from the saved name and the language they write in.</p>

        <ul className={style.blobs}>
          {TONES.map((t, i) => (
            <li key={t.name} className={`${style.blob} ${style[`blob${i + 1}`]}`} style={{ background: `var(--${t.color})` }}>
              <h3>{t.name}</h3>
              <p>“{t.line}”</p>
            </li>
          ))}
        </ul>

        <div className={style.facts}>
          <div className={`${style.fact} ${style.f1}`}>
            <b>16</b>
            <span>tones, plus Auto</span>
          </div>
          <div className={`${style.fact} ${style.f2}`}>
            <b>11</b>
            <span>languages, or the same as the sender</span>
          </div>
          <div className={`${style.fact} ${style.f3}`}>
            <b>6</b>
            <span>relationship types, read from the saved name</span>
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------------- memory */}
      <section className={style.section} id="memory">
        <Divider />
        <h2 className={style.h2}>Remembers what matters. Forgets what it should.</h2>
        <p className={style.band}>Your chats stay in your own database.</p>
        <ul className={style.rules}>
          {RULES.map((r, i) => (
            <li key={r.title} className={`${style.rule} ${style[`rule${i + 1}`]}`} style={{ background: `var(--${r.color})` }}>
              <h3>{r.title}</h3>
              <p>{r.text}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* ---------------------------------------------------------------- learning */}
      <section className={style.section} id="learning">
        <Divider />
        <h2 className={style.h2}>It learns how people write</h2>
        <div className={style.learn}>
          <article className={style.learnA}>
            <h3>Their style</h3>
            <p>
              Hinglish or English, short or long, emoji or none, and the words they use for you, like <i>beta</i>, <i>bhai</i> or <i>sir</i>. After a few messages it starts
              matching them.
            </p>
            <Swirl className={style.learnSwirl} />
          </article>
          <article className={style.learnB}>
            <h3>Your style</h3>
            <p>It also studies how you answer each person, from messages you typed yourself. Never from its own replies.</p>
            <Scribble className={style.learnScribble} />
          </article>
        </div>
        <p className={style.note2}>Learning can be switched off for any chat, and reset whenever you like.</p>
      </section>

      {/* ---------------------------------------------------------------- final call */}
      <section className={style.finale}>
        <div className={style.mosaic} aria-hidden="true">
          <i className={style.m1} />
          <i className={style.m2} />
          <i className={style.m3} />
          <i className={style.m4} />
          <i className={style.m5} />
          <i className={style.m6} />
        </div>
        <div className={style.finaleCard}>
          <h2>Link your WhatsApp in a minute.</h2>
          <p>Create an account, scan the QR code and pick a tone for your first chat.</p>
          <Link href="/Auth/Signup" className={style.btn}>
            Create your account
          </Link>
        </div>
      </section>

      <Footer />
    </main>
  );
}
