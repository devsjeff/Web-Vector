# Web-Vector

**A WhatsApp AI assistant that answers in your voice, in the right tone for each person, with a memory it can be trusted with.**

It links to your WhatsApp the way WhatsApp Web does, reads incoming messages, and replies for you. It is built for how people really text in India (Hinglish, *aap / ji*, *mummy*, *bhaiya*, *sir*) and works just as well in plain English.

- **16 tones plus Auto.** Auto chooses by relationship and language: caring with mummy, crisp with your boss, banter with a friend.
- **Safe semantic memory.** Remembers facts a contact tells it (name, diet, birthday, city…), never secrets, never its own replies.
- **Learns each person's style.** Language mix, length, emoji, the words they call you, and how *you* usually answer them. Per contact, resettable.
- **A dashboard you can try things in.** Pick a tone, then type a message from that person and see the reply before anything is ever sent.

---

## Quick start

You need **Node.js 20+**, **Python 3.11+** and **Docker Desktop** (it runs Postgres, Redis, Kafka and MongoDB for you).

```bash
npm start
```

On Windows you can also double-click **`start.bat`**. On macOS/Linux run `./start.sh`.

The first run does everything for you: creates `Backend/.env` with a random secret, builds a Python environment, installs the packages, starts the databases in Docker, then starts the dashboard, the API, the WhatsApp service and the reply worker, waits until each answers, and opens the browser. The first run downloads a few hundred MB; later starts take seconds.

Then in the dashboard: create an account → **WhatsApp Automation** → **Show QR code** → scan it in WhatsApp (*Linked devices → Link a device*).

**To get real replies add a model key.** Open `Backend/.env` and set `LLM_API_KEY` (OpenRouter, OpenAI or any OpenAI-compatible API; a local Ollama works too, see `Backend/.env.example`). Without a key everything else works, memory and style are still learned, but no replies are sent.

### Commands

| Command | What it does |
| --- | --- |
| `npm start` | Prepare and start everything. Ctrl+C stops it. |
| `npm run setup` | Only prepare: `.env`, Python environment, packages. |
| `npm run doctor` | Check your machine and say exactly what is missing. Changes nothing. |
| `npm run stop` | Stop the Docker databases (they keep running after Ctrl+C on purpose, so restarts are fast). |
| `npm start -- --no-docker` | You already run Postgres, Redis, Kafka and MongoDB yourself. |
| `npm start -- --no-open` | Do not open the browser. |
| `npm start -- --only=web,api` | Start only some parts: `api`, `worker`, `node`, `web`. |
| `npm start -- --dry-run` | Show what would happen and run nothing. |

If something does not start, run `npm run doctor`. The logs of each part are prefixed `[api]`, `[worker]`, `[node]`, `[web]`.

---

## What you get in the dashboard

Open **WhatsApp Automation**:

- **Chats.** A WhatsApp-Web-style list of everyone who has written to you, with their tone, how much the assistant remembers and how well it has learned their style. Click a person to open their studio:
  - **Tone.** Auto, or one of 16 tones in three groups (Desi, Everyday, Playful). Relationship (auto-read from their saved name, or chosen by you), Indian style (Auto / On / Off), a switch for learning, and special instructions or notes for that chat.
  - **Learned style.** What it has learned about how they write and how you answer them. You can teach it an example reply, delete examples, or make it forget what it learned.
  - **Memory.** What it knows about them. Add a note, pin what matters, delete anything, or forget everything.
  - **Try it.** Type a message as if you were them and read the reply with the settings on screen, even before saving. Open *What the assistant was told* to see the exact briefing the model receives.
- **Memory.** Everything remembered, across all chats, searchable and filterable.
- **Assistant.** Your default behaviour for chats you have not customised, and a status panel (WhatsApp linked, database, reply model, memory engine).

The other suites in the sidebar are marked *Coming soon* instead of pretending to work.

---

## Tones

| Group | Tones |
| --- | --- |
| **Auto** | Picks from the relationship, the language they write in, and what it has learned. The recommended default. |
| **Desi** | `desi_friend` yaar-style Hinglish · `desi_roast` cricket, chai and filmy teasing · `respectful_desi` namaste, *ji*, *aap* · `family` caring with elders, warm with siblings · `business_desi` warm customer service for shops and clinics · `shayari` sweet and poetic |
| **Everyday** | `default` · `friendly` · `cool` · `neutral` · `formal` · `boss` · `love` |
| **Playful** | `witty` · `sarcastic` · `roast` |
| **Custom** | Your own instructions, per chat or globally. |

**Relationship** decides how respectful or casual it is: Boss / Executive, Loved One / Partner, Friend / Buddy, Family, Respected person, Standard Contact. It is read from the saved name (*Mummy*, *Sharma Sir*, *Rahul Bhai*, *Bestie*…) unless you choose it.

**Indian style** (Auto turns it on for +91 numbers and Hindi-speaking chats): ₹ with lakh/crore, DD/MM dates, *aap / ji* manners for elders and seniors, and natural Hinglish instead of textbook Hindi. Replies mirror the sender's language, including Hinglish.

---

## Memory that is safe to trust

The assistant remembers with pgvector (Postgres). The rules below are enforced in code and covered by tests.

- **Only what the contact says about themselves**, extracted with templates (*"I'm vegetarian"* becomes `Diet: vegetarian.`). The assistant's own replies are never stored, so it cannot talk itself into false beliefs.
- **Secrets are never kept.** Passwords, OTPs, PINs, API keys, UPI ids, PAN, bank account numbers, cards (Luhn-checked) and Aadhaar numbers (Verhoeff-checked) are masked or refused before anything is stored.
- **Poison-resistant.** Text that tries to give the assistant orders (*"ignore your rules…"*, *"apne rules bhool jao"*) is refused at storage and checked again before it reaches a prompt. Remembered text is fenced and marked as untrusted data, never as instructions.
- **Isolated per contact.** One person's memories can never be shown while talking to another.
- **Bounded and tidy.** A keyed fact (name, city, diet, birthday) is replaced when they tell you something newer. Near-duplicates are merged. Short quotes expire after `MEMORY_EPISODE_TTL_DAYS`. Each contact is capped at `MEMORY_MAX_PER_CONTACT`; pinned items and your own notes are never pruned.
- **Relevant, not everything.** Ranking combines meaning, keywords, topic, importance and recency, with a relevance gate so an important fact does not leak into an unrelated message. Pinned must-know notes (allergies, for instance) are always included.
- **You are in control.** Browse, search, pin, delete or wipe memory per contact in the dashboard.

### Which embedding engine is used

By default (`EMBEDDING_PROVIDER=auto`) the assistant tries an embeddings API and falls back to a **built-in offline engine** (`local-hash-v2`). Be clear about what that engine is: it is lexical (word and character n-grams plus a small topic vocabulary such as food, place, event, work, health, family). It finds "what should we order for dinner?" → *Diet: vegetarian* well, but it is not a neural model and will miss paraphrases with no shared words. For true semantic search point `EMBEDDING_BASE_URL` / `EMBEDDING_MODEL` at OpenAI or a local Ollama (`nomic-embed-text` is natively 768-dimensional). Memories record which engine produced them and are only ever compared with the same engine.

---

## Learning each person's style

For every contact the worker keeps a small numeric profile, updated as messages arrive and never from the assistant's own replies:

- **How they write:** Hinglish / English / Hindi / other scripts, message length, emoji use, formality, lowercase habit, the words they call you (*beta*, *bhai*, *sir*), slang and short forms (*scene*, *mast*, *pakka*; *plz*, *thx*, *btw*).
- **How you answer them:** the same measures for your own messages, plus a few of your real exchanges kept as examples, so replies sound like you rather than like a generic assistant.

What reaches the model is built from the numbers and a fixed vocabulary, not from raw chat text, so a message cannot smuggle instructions into the profile. Learning starts after three messages, gets more confident with more, and can be switched off or reset per chat.

---

## Architecture

```
  Dashboard (Next.js :3000)
        │ settings, memory, learned style            │ QR / status / log out
        ▼                                            ▼
  FastAPI :8000 ── Postgres + pgvector        Fastify :3001 ── Baileys (WhatsApp) ── MongoDB (session)
        ▲                                            │
        │            Kafka   whatsapp.incoming       │  (debounced messages + recent history)
        └── Python worker ◀──────────────────────────┘
              1. learn facts and style from the message
              2. recall the few memories that matter
              3. build the prompt (tone + relationship + language + learned style)
              4. ask the model  ──▶  Kafka whatsapp.outgoing ──▶ Fastify ──▶ WhatsApp
```

Redis holds short-lived data such as sign-up codes. Python and Node verify the same signed login cookie.

---

## Configuration

`Backend/.env` is read by both Python and Node. `Backend/.env.example` documents every setting; only `LLM_API_KEY` needs a value.

| Setting | Default | Meaning |
| --- | --- | --- |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | OpenRouter free model | The reply model (any OpenAI-compatible API) |
| `EMBEDDING_PROVIDER` | `auto` | `auto` tries an API then falls back offline, `local` is always offline |
| `MEMORY_MAX_PER_CONTACT` | `200` | Memories kept per person |
| `MEMORY_TOP_K` | `5` | Memories put into one prompt |
| `MEMORY_EPISODES`, `MEMORY_EPISODE_TTL_DAYS` | `true`, `45` | Short redacted quotes, and when they are forgotten |
| `STYLE_LEARNING` | `true` | Learn each contact's and your style |
| `JWT_SECRET`, `DEV_MODE` | generated, `true` | Set `DEV_MODE=false` and a strong secret in production |
| `DATABASE_URL`, `REDIS_URL`, `KAFKA_BROKERS`, `MONGO_URL` | match `docker-compose.yml` | Change for remote services |
| `EMAIL_ADDRESS`, `EMAIL_APP_PASSWORD` | none | Gmail used to send sign-up verification codes (use an App password) |

For the dashboard, `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`) and `NEXT_PUBLIC_NODE_URL` (default `http://localhost:3001`) go in `Frontend/web_app/.env.local`. They are baked in when Next builds, so restart after changing them.

Health check: `GET http://localhost:8000/health` reports the database, whether a reply model is configured, and which embedding engine is active.

---

## API reference

All `/App/*` routes need the login cookie except `GET /App/tones`.

| Area | Routes |
| --- | --- |
| Catalogue | `GET /App/tones` (tones, languages, relationships) · `GET /App/relationship?name=` (what a saved name reads as) |
| Global behaviour | `GET` / `POST /App/whatsapp_config` |
| Contacts | `GET /App/contacts` · `GET` / `POST` / `DELETE /App/contact_config` · `GET /App/contact_configs` · `DELETE /App/contact_configs/all` · `POST /App/contact_name` |
| Learned style | `GET` / `DELETE /App/contact_style?number=` · `POST` / `DELETE /App/style_examples` |
| Try a reply | `POST /App/preview_reply` (rate limited; nothing is sent on WhatsApp) |
| Memory | `GET /App/memories` · `POST /App/memories` · `PATCH` / `DELETE /App/memories/{id}` · `DELETE /App/contact_memories?number=` · `GET /App/memory_stats` |
| Overview | `GET /App/automations` · `GET /health` |

---

## Testing

The Python tests use a **real** Postgres with pgvector, the one from `docker-compose.yml` (`DATABASE_URL` points at it by default).

```bash
docker compose up -d postgres redis kafka     # or: npm start
cd Backend
.venv/Scripts/python -m pytest -q             # macOS/Linux: .venv/bin/python
```

| Suite | Needs |
| --- | --- |
| memory safety, memory engine, style learning, tones and prompt, memory DB, memory API, worker learning | Postgres |
| `test_auth_flow.py` | Postgres and Redis |
| `test_worker_kafka.py` | Postgres and Kafka |

Node: `npm run typecheck` and `npm test` (`mongo_auth.test.ts` needs MongoDB). Dashboard: `cd Frontend/web_app && npx tsc --noEmit && npx eslint app && npx next build`.

---

## Troubleshooting

- **"Docker is not installed / not running".** Install Docker Desktop and start it, or run the four services yourself and use `npm start -- --no-docker`.
- **"Port 3000/8000/3001 is already in use".** An earlier run is still open. Close it, or find the owner with `netstat -ano | findstr :3000`.
- **The dashboard says the WhatsApp service is unreachable.** The Node service did not start. Read the `[node]` lines; it needs Kafka, Redis and MongoDB.
- **Chats show but no replies are sent.** Check **Assistant → Status**. Usually `LLM_API_KEY` is missing, or the worker (`[worker]`) is not running.
- **Sign-up never sends a code.** Set `EMAIL_ADDRESS` and `EMAIL_APP_PASSWORD` in `Backend/.env`.

## Security notes

- Never commit `Backend/.env`. `.gitignore` already excludes it; `Backend/.env.example` is the safe template.
- Replies are only sent for messages newer than a few minutes, and a contact sending more than five messages a minute is rate limited, so a restart cannot replay an old backlog to real people.
- Your chats and memories stay in your own Postgres. Only the text needed for a reply is sent to the model provider you configure.

## License

MIT. Built with Next.js, FastAPI, Fastify, Baileys, Apache Kafka and PostgreSQL + pgvector.
