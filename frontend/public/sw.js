self.addEventListener('install', event => { event.waitUntil(caches.open('flammington-shell-v4').then(cache => cache.addAll(['/','/manifest.webmanifest','/icon.svg']))); self.skipWaiting(); });
self.addEventListener('activate', event => { event.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', event => { if (event.request.method !== 'GET' || new URL(event.request.url).pathname.startsWith('/api/')) return; event.respondWith(fetch(event.request).catch(() => caches.match(event.request).then(hit => hit || caches.match('/')))); });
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
