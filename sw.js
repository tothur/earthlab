// The offline copy.  The page and its two small tables come from the network first, so a new version shows at once; everything else carries its
// version in the address (?v=...), so a copy once kept stays right.  Files without ?v (the sky) must get a new name if they ever change.
const CORE = 'earthlab-core', TILES = 'earthlab-tiles', MOST = 1500;       // map tiles kept, the oldest go first
const HOME = new URL('./', self.location).href, HOSTS = ['cdn.jsdelivr.net', 'fonts.googleapis.com', 'fonts.gstatic.com'];
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

const kind = u => {                                                        // which rule a file falls under; null: not ours, leave it alone
  if (HOSTS.includes(u.hostname)) return 'core';
  if (!u.href.startsWith(HOME) || u.pathname.endsWith('/sw.js')) return null;
  if (/\/data\/(meta|future)\.json$|\.webmanifest$/.test(u.pathname)) return 'fresh';
  return /\/data\/[a-z]\/\d+\//.test(u.pathname) ? 'tile' : /\/(data|icons)\/|\.js$/.test(u.pathname) ? 'core' : null;
};
let puts = 0;
async function keep(req, res, tile) {
  try {
    const c = await caches.open(tile ? TILES : CORE), u = new URL(req.url || req);
    if (!tile && u.search && u.href.startsWith(HOME)) for (const k of await c.keys(u.href, { ignoreSearch: true })) if (k.url !== u.href) await c.delete(k);      // the version before
    await c.put(req, res);
    if (tile && ++puts % 60 === 0) { const ks = await c.keys(); for (const k of ks.slice(0, Math.max(0, ks.length - MOST))) await c.delete(k); }
  } catch (_) { /* no room: it works without a copy */ }
}
async function kept(e, tile) {
  const c = await caches.open(tile ? TILES : CORE), hit = await c.match(e.request.url); if (hit) return hit;
  const res = await fetch(e.request); if (res.ok) e.waitUntil(keep(e.request.url, res.clone(), tile)); return res;
}
async function fresh(e, key) {
  const c = await caches.open(CORE), net = fetch(e.request).then(res => { if (res.ok) e.waitUntil(keep(key, res.clone(), false)); return res; });
  const hit = await c.match(key); if (!hit) return net;
  return Promise.race([net.catch(() => hit), new Promise(r => setTimeout(r, 4000, hit))]);                   // offline, or as good as
}
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return; const u = new URL(e.request.url);
  if (e.request.mode === 'navigate') { if (u.href.split(/[?#]/)[0].replace(/index\.html$/, '') === HOME) e.respondWith(fresh(e, HOME)); return; }
  const k = kind(u); if (k) e.respondWith(k === 'fresh' ? fresh(e, u.href) : kept(e, k === 'tile'));
});
self.addEventListener('message', e => {                                    // what the first visit loaded before this worker was there
  if (!Array.isArray(e.data?.keep)) return;
  e.waitUntil((async () => {
    const todo = [...new Set(e.data.keep)].map(s => new URL(s)).filter(u => u.href === HOME || kind(u));
    const one = async () => { for (let u; (u = todo.pop());) { const tile = kind(u) === 'tile', c = await caches.open(tile ? TILES : CORE); if (await c.match(u.href)) continue; try { const res = await fetch(u.href, { mode: 'cors', credentials: 'omit' }); if (res.ok) await keep(u.href, res, tile); } catch (_) { /* next time */ } } };
    await Promise.all([one(), one(), one(), one()]);
  })());
});
