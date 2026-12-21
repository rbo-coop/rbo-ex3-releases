# RBO EX3 Lobby Directory (Cloudflare Worker)

Runs on Cloudflare's free Workers plan using a single in-memory Durable Object.

## Deploy (3 steps)
1. Run inside this folder:
   ```bash
   npx wrangler login
   npx wrangler deploy
   ```
2. Copy the deployed URL (e.g. `https://rbo-ex3-lobby.<your-subdomain>.workers.dev`).
3. Create `online/lobby.json` in the repo root:
   ```json
   {
     "url": "https://rbo-ex3-lobby.<your-subdomain>.workers.dev"
   }
   ```

*(Optional: run `npx wrangler secret put LOBBY_KEY` and add `"key": "..."` to `online/lobby.json` so only you can create rooms.)*
