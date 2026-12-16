// camwatch service worker: shows push alerts and opens the event when tapped.
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data.json(); } catch (_) { d = {title: 'camwatch', body: e.data && e.data.text()}; }
  e.waitUntil(self.registration.showNotification(d.title || 'camwatch', {
    body: d.body || '', icon: '/icon-192.png', badge: '/icon-192.png', image: d.image,
    tag: d.tag, renotify: true, data: {url: d.url || '/'},
  }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = e.notification.data && e.notification.data.url || '/';
  e.waitUntil(clients.matchAll({type: 'window', includeUncontrolled: true}).then(list => {
    for (const c of list) { if ('focus' in c) { c.navigate(url); return c.focus(); } }
    return clients.openWindow(url);
  }));
});
