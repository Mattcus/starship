const SHELL = 'flammington-shell-v6';
self.addEventListener('install', event => { event.waitUntil(caches.open(SHELL).then(cache => cache.addAll(['/','/manifest.webmanifest','/icon.svg','/apple-touch-icon.png']))); self.skipWaiting(); });
self.addEventListener('activate', event => { event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== SHELL).map(key => caches.delete(key)))).then(() => self.clients.claim())); });
// Keep a copy of the app's own files, so it can still open and say the Mac is unreachable when STARSHIP is down.
// Tailscale answers with a 502 when STARSHIP isn't running, so treat server errors like being offline.
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;
  event.respondWith(fetch(event.request).then(response => {
    if (response.status >= 500) throw new Error('server unavailable');
    if (response.ok) { const copy = response.clone(); caches.open(SHELL).then(cache => cache.put(event.request.mode === 'navigate' ? '/' : event.request, copy)); }
    return response;
  }).catch(() => caches.match(event.request.mode === 'navigate' ? '/' : event.request).then(hit => hit || caches.match('/'))));
});
self.addEventListener('push', event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch { data = { body: event.data?.text() || '' }; }
  event.waitUntil(self.registration.showNotification(data.title || 'Flammington Starship', {
    body: data.body || 'There is an update from your crew.',
    icon: '/icon.svg',
    badge: '/icon.svg',
    tag: data.tag || (data.nudgeId ? `starship-nudge-${data.nudgeId}` : 'starship-update'),
    data: { url: data.url || '/?section=Inbox', nudgeId: data.nudgeId },
    actions: Array.isArray(data.actions) ? data.actions : [],
  }));
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const { nudgeId } = event.notification.data || {};
  // A button answers without opening the app, on devices that show notification buttons.
  if (event.action && nudgeId) {
    event.waitUntil(fetch(`/api/nudges/${nudgeId}/quick`, { method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: event.action }) })
      .then(response => { if (!response.ok) throw new Error('rejected'); })
      .catch(() => self.clients.openWindow(`/?section=Inbox&quick=${nudgeId}`)));
    return;
  }
  const target = new URL(event.notification.data?.url || '/?section=Inbox', self.location.origin).href;
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clients => {
    const existing = clients.find(client => new URL(client.url).origin === self.location.origin);
    if (existing) { existing.navigate(target); return existing.focus(); }
    return self.clients.openWindow(target);
  }));
});
