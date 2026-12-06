// Minimal service worker: makes the app installable (needed for the Android share target).
// No offline caching — printing needs the server anyway.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
