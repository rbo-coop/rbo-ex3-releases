/**
 * RBO EX3 Lobby Directory — Cloudflare Worker + Durable Object (free tier).
 * Stores active rooms in-memory inside a single strongly consistent DO.
 * Never returns room invite URLs in GET /api/rooms; only hands them out
 * from POST /api/join after checking lock, capacity, and password.
 */

const PINGGY_RE = /^https:\/\/[a-z0-9-]+\.(?:free\.pinggy\.net|trycloudflare\.com)\/\?room=[A-Za-z0-9_-]{24}$/;
const CODE_RE = /^[A-HJ-NP-Z2-9]{5}$/;
const ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const ROOM_TTL_MS = 45_000;
const MAX_ROOMS = 50;
const MAX_BODY = 2048;

const SEC_HEADERS = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cache-Control': 'no-store',
  'Content-Security-Policy':
    "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
};

function json(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8', ...SEC_HEADERS },
  });
}

function randomHex(bytes) {
  const buf = new Uint8Array(bytes);
  crypto.getRandomValues(buf);
  return [...buf].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function randomCode(existing) {
  for (let attempt = 0; attempt < 40; attempt++) {
    const buf = new Uint8Array(5);
    crypto.getRandomValues(buf);
    const code = [...buf].map((b) => ALPHABET[b % ALPHABET.length]).join('');
    if (!existing.has(code)) return code;
  }
  return null;
}

async function sha256Hex(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function timingSafeEqual(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function cleanText(val, maxLen) {
  return String(val ?? '')
    .replace(/[\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2066-\u2069]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, maxLen);
}

async function readJson(request) {
  const text = await request.text();
  if (text.length > MAX_BODY) return null;
  try {
    const parsed = JSON.parse(text);
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function haversineKm(lat1, lon1, lat2, lon2) {
  const rad = Math.PI / 180;
  const dLat = (lat2 - lat1) * rad;
  const dLon = (lon2 - lon1) * rad;
  const a = Math.sin(dLat / 2) ** 2
    + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLon / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function estimateP2pMs(room, cEdge, cColo, cLat, cLon, cIpHash) {
  const ce = Number.isFinite(cEdge) && cEdge > 0 ? Math.min(cEdge, 1500) : 12;
  const he = Number.isFinite(room.hostEdgeMs) && room.hostEdgeMs > 0 ? Math.min(room.hostEdgeMs, 1500) : 10;
  if (cIpHash && room.hostIpHash && cIpHash === room.hostIpHash) {
    return Math.max(2, Math.round(Math.min(ce, he) * 0.7));
  }
  if (cColo && room.hostColo && cColo === room.hostColo) {
    return Math.max(4, Math.round(ce + he));
  }
  if (Number.isFinite(cLat) && Number.isFinite(cLon) && Number.isFinite(room.hostLat) && Number.isFinite(room.hostLon)) {
    const km = haversineKm(cLat, cLon, room.hostLat, room.hostLon);
    const fiberMs = km < 50 ? 0 : (km / 75);
    return Math.max(5, Math.round(ce + he + fiberMs));
  }
  return Math.max(8, Math.round(ce + he + 20));
}

export class LobbyDirectory {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    this.rooms = new Map();
    this.createHits = new Map();
    this.joinFailsIp = new Map();
    this.joinFailsRoom = new Map();
    this.lockstep = new Map();
  }

  prune(now) {
    for (const [code, room] of this.rooms) {
      if (now - room.lastSeen > ROOM_TTL_MS) this.rooms.delete(code);
    }
    for (const map of [this.createHits, this.joinFailsIp, this.joinFailsRoom]) {
      for (const [k, arr] of map) {
        const kept = arr.filter((t) => now - t < 60_000);
        if (kept.length) map.set(k, kept);
        else map.delete(k);
      }
    }
  }

  hitCount(map, key, now) {
    return (map.get(key) || []).filter((t) => now - t < 60_000).length;
  }

  recordHit(map, key, now) {
    const arr = (map.get(key) || []).filter((t) => now - t < 60_000);
    arr.push(now);
    map.set(key, arr);
  }

  async fetch(request) {
    const url = new URL(request.url);
    const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
    const now = Date.now();
    this.prune(now);

    if (request.method === 'GET' && url.pathname === '/api/rooms') {
      const cEdgeParam = Number(url.searchParams.get('edgeMs'));
      const cEdge = Number.isFinite(cEdgeParam) && cEdgeParam > 0 ? cEdgeParam : NaN;
      const cColo = request.headers.get('X-RBO-Colo') || '';
      const cLat = Number(request.headers.get('X-RBO-Lat'));
      const cLon = Number(request.headers.get('X-RBO-Lon'));
      const cIpHash = request.headers.get('X-RBO-IpHash') || '';
      const list = [];
      for (const r of this.rooms.values()) {
        if (!r.isPublic) continue;
        const item = {
          code: r.code,
          name: r.name,
          players: r.players,
          max: 3,
          phase: r.phase,
          locked: r.locked,
          hasPassword: Boolean(r.passwordHash),
        };
        if (Number.isFinite(cEdge) || cColo || Number.isFinite(cLat)) {
          item.pingMs = estimateP2pMs(r, cEdge, cColo, cLat, cLon, cIpHash);
        }
        list.push(item);
      }
      list.sort((a, b) => Number(a.locked) - Number(b.locked) || a.name.localeCompare(b.name));
      return json({ rooms: list });
    }

    if (request.method === 'POST' && url.pathname === '/api/rooms') {
      if (this.env.LOBBY_KEY) {
        const given = request.headers.get('X-Lobby-Key') || '';
        if (!timingSafeEqual(given, this.env.LOBBY_KEY)) return json({ error: 'Unauthorized' }, 401);
      }
      if (this.hitCount(this.createHits, ip, now) >= 5) {
        return json({ error: 'Too many rooms created. Wait a minute.' }, 429);
      }
      if (this.rooms.size >= MAX_ROOMS) {
        return json({ error: 'Lobby directory is full.' }, 503);
      }
      const body = await readJson(request);
      if (!body) return json({ error: 'Invalid request' }, 400);
      const roomUrl = String(body.url || '').trim();
      if (!PINGGY_RE.test(roomUrl)) return json({ error: 'Invalid room URL' }, 400);
      const name = cleanText(body.name, 24) || 'EX3 Room';
      const password = typeof body.password === 'string' ? body.password.slice(0, 32) : '';
      const isPublic = body.isPublic !== false;
      const phase = cleanText(body.phase, 20) || 'Waiting';
      const players = Math.max(1, Math.min(3, Number(body.players) || 1));
      const code = randomCode(this.rooms);
      if (!code) return json({ error: 'Could not allocate code' }, 503);
      const salt = password ? randomHex(16) : '';
      const passwordHash = password ? await sha256Hex(`${salt}:${password}`) : '';
      const hostSecret = randomHex(24);
      const hostEdgeRaw = Number(body.hostEdgeMs);
      const hostEdgeMs = Number.isFinite(hostEdgeRaw) && hostEdgeRaw > 0 ? Math.min(Math.round(hostEdgeRaw), 1500) : 0;
      const hostColo = request.headers.get('X-RBO-Colo') || '';
      const hostLat = Number(request.headers.get('X-RBO-Lat'));
      const hostLon = Number(request.headers.get('X-RBO-Lon'));
      const hostIpHash = request.headers.get('X-RBO-IpHash') || '';
      this.rooms.set(code, {
        code,
        name,
        url: roomUrl,
        salt,
        passwordHash,
        isPublic,
        phase,
        players,
        locked: false,
        hostSecret,
        hostEdgeMs,
        hostColo,
        hostLat: Number.isFinite(hostLat) ? hostLat : NaN,
        hostLon: Number.isFinite(hostLon) ? hostLon : NaN,
        hostIpHash,
        lastSeen: now,
      });
      this.recordHit(this.createHits, ip, now);
      return json({ code, hostSecret }, 201);
    }

    const roomMatch = url.pathname.match(/^\/api\/rooms\/([A-HJ-NP-Z2-9]{5})$/);
    if (roomMatch && (request.method === 'PATCH' || request.method === 'DELETE')) {
      const code = roomMatch[1];
      const room = this.rooms.get(code);
      if (!room) return json({ error: 'Not found' }, 404);
      const auth = request.headers.get('Authorization') || '';
      const secret = auth.startsWith('Bearer ') ? auth.slice(7) : '';
      if (!timingSafeEqual(secret, room.hostSecret)) return json({ error: 'Forbidden' }, 403);
      if (request.method === 'DELETE') {
        this.rooms.delete(code);
        return json({ ok: true });
      }
      const body = await readJson(request);
      if (!body) return json({ error: 'Invalid request' }, 400);
      if (typeof body.players === 'number') room.players = Math.max(1, Math.min(3, Math.floor(body.players)));
      if (typeof body.phase === 'string') room.phase = cleanText(body.phase, 20) || 'Waiting';
      if (typeof body.locked === 'boolean') room.locked = body.locked;
      if (typeof body.isPublic === 'boolean') room.isPublic = body.isPublic;
      room.lastSeen = now;
      return json({ ok: true });
    }

    if (request.method === 'POST' && url.pathname === '/api/join') {
      if (this.hitCount(this.joinFailsIp, ip, now) >= 5) {
        return json({ error: 'Too many attempts. Wait a minute.' }, 429);
      }
      const body = await readJson(request);
      if (!body) return json({ error: 'Invalid request' }, 400);
      const code = String(body.code || '').trim().toUpperCase();
      if (!CODE_RE.test(code)) return json({ error: 'Invalid room code' }, 400);
      const room = this.rooms.get(code);
      if (!room) return json({ error: 'Room not found or closed.' }, 404);
      if (this.hitCount(this.joinFailsRoom, code, now) >= 10) {
        return json({ error: 'Too many failed attempts on this room.' }, 429);
      }
      if (room.locked) return json({ error: 'Room is locked.' }, 403);
      if (room.players >= 3) return json({ error: 'Room is full.' }, 409);
      if (room.passwordHash) {
        const pw = typeof body.password === 'string' ? body.password.slice(0, 32) : '';
        const hashed = await sha256Hex(`${room.salt}:${pw}`);
        if (!timingSafeEqual(hashed, room.passwordHash)) {
          this.recordHit(this.joinFailsIp, ip, now);
          this.recordHit(this.joinFailsRoom, code, now);
          return json({ error: 'Wrong password.' }, 403);
        }
      }
      const tok = new URL(room.url).searchParams.get('room') || '';
      return json({ url: `/r/${code}/?room=${tok}` });
    }

    const originMatch = url.pathname.match(/^\/_internal\/origin\/([A-HJ-NP-Z2-9]{5})$/);
    if (request.method === 'GET' && originMatch) {
      const room = this.rooms.get(originMatch[1]);
      if (!room) return json({ error: 'Not found' }, 404);
      return json({ origin: new URL(room.url).origin });
    }

    const lsMatch = url.pathname.match(/^\/ws\/lockstep\/([A-HJ-NP-Z2-9]{5})$/);
    if (lsMatch && (request.headers.get('Upgrade') || '').toLowerCase() === 'websocket') {
      const code = lsMatch[1];
      if (!this.lockstep.has(code) && this.lockstep.size >= MAX_ROOMS) {
        return json({ error: 'Relay is full.' }, 503);
      }
      const role = url.searchParams.get('role') === 'host' ? 'host' : 'guest';
      let peers = this.lockstep.get(code);
      if (!peers) {
        peers = new Map();
        this.lockstep.set(code, peers);
      }
      let slot = -1;
      if (role === 'host') {
        if (!peers.has(0)) slot = 0;
      } else {
        for (const cand of [1, 2]) {
          if (!peers.has(cand)) { slot = cand; break; }
        }
      }
      if (slot < 0) {
        if (peers.size === 0) this.lockstep.delete(code);
        return json({ error: role === 'host' ? 'Host slot already taken.' : 'Room is full.' }, 409);
      }
      const pair = new WebSocketPair();
      const [client, server] = [pair[0], pair[1]];
      server.accept();
      peers.set(slot, server);
      const broadcastPeers = () => {
        const slots = [...peers.keys()].sort((a, b) => a - b);
        for (const [s, ws] of peers) {
          try {
            ws.send(JSON.stringify({ type: 'peers', slot: s, count: slots.length, slots }));
          } catch {}
        }
      };
      broadcastPeers();
      server.addEventListener('message', (ev) => {
        const data = ev.data;
        if (typeof data === 'string' && data.length > 65536) return;
        if (data instanceof ArrayBuffer && data.byteLength > 65536) return;
        for (const [s, ws] of peers) {
          if (s === slot) continue;
          try { ws.send(data); } catch {}
        }
      });
      const cleanup = () => {
        if (peers.get(slot) === server) {
          peers.delete(slot);
          if (peers.size === 0) this.lockstep.delete(code);
          else broadcastPeers();
        }
      };
      server.addEventListener('close', cleanup);
      server.addEventListener('error', cleanup);
      return new Response(null, { status: 101, webSocket: client });
    }

    return json({ error: 'Not found' }, 404);
  }
}

const INDEX_HTML = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>RBO EX3 — Lobbies</title>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; min-height: 100vh; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
         background: #14111a; color: #f3ead8; display: grid; place-items: start center; padding: 36px 16px; }
  main { width: 100%; max-width: 560px; background: #1e1926; border: 1px solid #6b532b; border-radius: 10px; padding: 20px; }
  h1 { margin: 0 0 14px; font-size: 20px; color: #f2c464; letter-spacing: 0.04em; display: flex; justify-content: space-between; align-items: center; }
  .row { display: flex; gap: 8px; margin-bottom: 14px; }
  input { flex: 1; background: #120f18; border: 1px solid #4d3d22; border-radius: 6px; padding: 9px 12px; color: #f3ead8; font-size: 14px; }
  button { background: #f2c464; color: #16111c; border: 0; border-radius: 6px; padding: 9px 14px; font-weight: 600; cursor: pointer; font-size: 14px; }
  button.sec { background: #2c2438; color: #f3ead8; border: 1px solid #4d3d22; }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  .list { display: flex; flex-direction: column; gap: 8px; }
  .room { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 11px 12px;
          background: #16121e; border: 1px solid #3c3020; border-radius: 8px; }
  .name { font-weight: 600; font-size: 15px; }
  .meta { font-size: 12px; color: #b9ae98; margin-top: 2px; }
  .ping { font-size: 12px; font-weight: 600; min-width: 54px; text-align: right; color: #9c917d; }
  .ping.good { color: #7ae582; }
  .ping.mid { color: #f2c464; }
  .ping.bad { color: #ff6b6b; }
  .empty { text-align: center; color: #9c917d; padding: 28px 0; font-size: 14px; }
  #msg { min-height: 18px; font-size: 13px; color: #f2c464; margin: 10px 0 0; }
</style>
</head>
<body>
<main>
  <h1>RBO EX3 Lobbies <button class="sec" id="refresh">Refresh</button></h1>
  <div class="row">
    <input id="code" maxlength="5" placeholder="Room code" autocomplete="off" style="text-transform:uppercase">
    <button id="joinCode">Join</button>
  </div>
  <div class="list" id="list"><div class="empty">Loading…</div></div>
  <div id="msg"></div>
</main>
<script>
const list = document.getElementById('list');
const msg = document.getElementById('msg');
const codeInput = document.getElementById('code');
async function join(code, needsPw) {
  msg.textContent = '';
  let password = '';
  if (needsPw) {
    password = prompt('Enter room password:') ?? '';
    if (!password) return;
  }
  const r = await fetch('/api/join', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ code: code.trim().toUpperCase(), password }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok || !d.url) {
    if (r.status === 403 && d.error === 'Wrong password.' && !needsPw) return join(code, true);
    msg.textContent = d.error || 'Could not join room.';
    return;
  }
  let pk = '';
  try {
    pk = localStorage.getItem('ex3.profile') || '';
    if (!/^[0-9a-f]{48}$/.test(pk)) {
      pk = Array.from(crypto.getRandomValues(new Uint8Array(24)), n => n.toString(16).padStart(2, '0')).join('');
      localStorage.setItem('ex3.profile', pk);
    }
  } catch {}
  location.href = pk ? (d.url + '#key=' + pk) : d.url;
}
let cachedEdgeMs = 0, edgeMeasuredAt = 0;
async function getEdgeMs() {
  const now = performance.now();
  if (cachedEdgeMs > 0 && now - edgeMeasuredAt < 20000) return cachedEdgeMs;
  try {
    if (!cachedEdgeMs) await fetch('/api/edge-ping', { cache: 'no-store' });
    let best = 0;
    for (let i = 0; i < 2; i++) {
      const t0 = performance.now();
      const pr = await fetch('/api/edge-ping', { cache: 'no-store' });
      if (pr.ok) {
        const dt = Math.max(1, Math.round(performance.now() - t0));
        if (!best || dt < best) best = dt;
      }
    }
    if (best > 0) { cachedEdgeMs = best; edgeMeasuredAt = now; }
  } catch {}
  return cachedEdgeMs;
}
async function load() {
  try {
    const edgeMs = await getEdgeMs();
    const qs = edgeMs > 0 ? ('?edgeMs=' + edgeMs) : '';
    const r = await fetch('/api/rooms' + qs, { cache: 'no-store' });
    const d = await r.json();
    const rooms = d.rooms || [];
    list.textContent = '';
    if (!rooms.length) {
      const e = document.createElement('div');
      e.className = 'empty'; e.textContent = 'No open rooms right now.';
      list.appendChild(e); return;
    }
    for (const rm of rooms) {
      const card = document.createElement('div'); card.className = 'room';
      const info = document.createElement('div');
      const nm = document.createElement('div'); nm.className = 'name';
      nm.textContent = rm.name + (rm.hasPassword ? ' [PW]' : '');
      const mt = document.createElement('div'); mt.className = 'meta';
      mt.textContent = rm.players + '/' + rm.max + ' · ' + rm.phase + (rm.locked ? ' · Locked' : '');
      info.append(nm, mt);
      const pg = document.createElement('div'); pg.className = 'ping';
      if (typeof rm.pingMs === 'number' && rm.pingMs > 0) {
        pg.textContent = '~' + rm.pingMs + ' ms';
        pg.title = 'Estimated direct P2P ping';
        pg.className = 'ping ' + (rm.pingMs <= 80 ? 'good' : rm.pingMs <= 180 ? 'mid' : 'bad');
      } else {
        pg.textContent = '…';
        (async () => {
          const t0 = performance.now();
          try {
            const pr = await fetch('/r/' + rm.code + '/ping', { cache: 'no-store' });
            if (pr.status === 200 || pr.status === 204 || pr.status === 404) {
              const ms = Math.max(1, Math.round(performance.now() - t0));
              pg.textContent = ms + ' ms';
              pg.className = 'ping ' + (ms <= 80 ? 'good' : ms <= 180 ? 'mid' : 'bad');
            } else { pg.textContent = '--'; }
          } catch { pg.textContent = '--'; }
        })();
      }
      const btn = document.createElement('button');
      btn.textContent = rm.locked ? 'Locked' : (rm.players >= rm.max ? 'Full' : 'Join');
      btn.disabled = rm.locked || rm.players >= rm.max;
      btn.onclick = () => join(rm.code, rm.hasPassword);
      card.append(info, pg, btn);
      list.appendChild(card);
    }
  } catch {
    msg.textContent = 'Could not reach lobby server.';
  }
}
document.getElementById('refresh').onclick = load;
document.getElementById('joinCode').onclick = () => { if (codeInput.value.trim()) join(codeInput.value, false); };
codeInput.onkeydown = (e) => { if (e.key === 'Enter' && codeInput.value.trim()) join(codeInput.value, false); };
load();
setInterval(load, 5000);
</script>
</body>
</html>`;

const originCache = new Map();

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'GET' && url.pathname === '/api/edge-ping') {
      return new Response(null, { status: 204, headers: SEC_HEADERS });
    }
    if (request.method === 'GET' && url.pathname === '/') {
      return new Response(INDEX_HTML, {
        headers: { 'Content-Type': 'text/html; charset=utf-8', ...SEC_HEADERS },
      });
    }
    if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/ws/lockstep/')) {
      const id = env.LOBBY.idFromName('global');
      if (url.pathname === '/api/rooms') {
        const cf = request.cf || {};
        const hdrs = new Headers(request.headers);
        if (cf.colo) hdrs.set('X-RBO-Colo', String(cf.colo));
        if (cf.latitude !== undefined) hdrs.set('X-RBO-Lat', String(cf.latitude));
        if (cf.longitude !== undefined) hdrs.set('X-RBO-Lon', String(cf.longitude));
        const rawIp = request.headers.get('CF-Connecting-IP') || '';
        if (rawIp) {
          const h = await sha256Hex('rbo-ip:' + rawIp);
          hdrs.set('X-RBO-IpHash', h.slice(0, 16));
        }
        return env.LOBBY.get(id).fetch(new Request(request, { headers: hdrs }));
      }
      return env.LOBBY.get(id).fetch(request);
    }
    const proxyMatch = url.pathname.match(/^\/r\/([A-HJ-NP-Z2-9]{5})(\/.*)?$/);
    if (proxyMatch) {
      const code = proxyMatch[1];
      const rest = proxyMatch[2];
      if (!rest) {
        return Response.redirect(`${url.origin}/r/${code}/${url.search}`, 302);
      }
      const nowMs = Date.now();
      let cached = originCache.get(code);
      let upstreamOrigin = (cached && nowMs - cached.ts < 30000) ? cached.origin : '';
      if (!upstreamOrigin) {
        const id = env.LOBBY.idFromName('global');
        const lookup = await env.LOBBY.get(id).fetch(`https://internal/_internal/origin/${code}`);
        if (!lookup.ok) {
          originCache.delete(code);
          return new Response('Room not found or closed.', { status: 404, headers: SEC_HEADERS });
        }
        ({ origin: upstreamOrigin } = await lookup.json());
        originCache.set(code, { origin: upstreamOrigin, ts: nowMs });
      }
      const targetUrl = upstreamOrigin + rest + url.search;
      const hdrs = new Headers(request.headers);
      hdrs.delete('host');
      hdrs.set('X-Pinggy-No-Screen', '1');
      if (hdrs.get('Origin') === url.origin) {
        hdrs.set('Origin', upstreamOrigin);
      }
      const init = {
        method: request.method,
        headers: hdrs,
        redirect: 'manual',
      };
      if (request.method !== 'GET' && request.method !== 'HEAD') {
        init.body = request.body;
      }
      return fetch(targetUrl, init);
    }
    return new Response('Not found', { status: 404, headers: SEC_HEADERS });
  },
};
