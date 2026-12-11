# Hosting the web chat on asus

https://nlp.danylopatiuk.com: the presentation at `/`, the web chat at `/chat`.

- **Route** → Cloudflare Tunnel `asus` (cloudflared service on asus), public hostname `nlp.danylopatiuk.com` → `http://localhost:3004`. No open ports.
- **Files on asus** → `~/nlp-chat/` (this repo without .git), `~/nlp-chat/deck/` (the presentation, not in this repo), `~/nlp-chat/.env` (mode 600: `GROQ_API_KEY`, `GROQ_MODEL`, `DAILY_TOKENS`, `DECK_KEY`).
- **Presenting** → open `https://nlp.danylopatiuk.com/?present=<DECK_KEY>` once on the presenting laptop (the key is remembered there and removed from the address bar). Everyone else who opens the link follows that laptop's slide and step, and can't move on their own, until the "Ask it anything" frame: the chat opens for them and from then on they are free. Open the title slide before people join.
- **Start or update** → `cd ~/nlp-chat && docker compose -f deploy/compose.yml -p nlp-chat up -d --build`.
- **Public mode** (`PUBLIC=1` in the Dockerfile):
  - every visitor's pantry is saved in their own folder (volume `nlp-chat_visitors`), named by a cookie;
  - questions wait in line for the one Groq key, until 4K tokens of the 8K a minute are free;
  - after `DAILY_TOKENS` the page says the demo is done for today.
