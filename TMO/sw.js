// sw.js — Service Worker для Сэр Жирар PWA
const CACHE_NAME = 'sir-gerard-v1';
const STATIC_ASSETS = [
  '/',
  '/index.html',
  '/manifest.json',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// Network-first для API запросов, cache-first для статики
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  if (url.pathname.startsWith('/api/')) {
    // API всегда идёт в сеть — баланс и история не должны быть устаревшими
    event.respondWith(
      fetch(event.request).catch(() =>
        new Response(JSON.stringify({ error: 'offline' }), {
          headers: { 'Content-Type': 'application/json' },
        })
      )
    );
    return;
  }

  event.respondWith(
    caches.match(event.request).then((cached) => {
      if (cached) return cached;
      return fetch(event.request).then((response) => {
        if (response.ok && event.request.method === 'GET') {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
        }
        return response;
      });
    })
  );
});

// Periodic background sync для обновления данных виджета (где поддерживается)
self.addEventListener('periodicsync', (event) => {
  if (event.tag === 'update-widgets') {
    event.waitUntil(updateWidgetData());
  }
});

async function updateWidgetData() {
  try {
    const res = await fetch('/api/init');
    const data = await res.json();
    // В реальной реализации здесь вызывается widgets.updateByTag() через Widget API
    // На момент написания поддержка ограничена Android Chrome + TWA
    console.log('Widget data refreshed', data.balance);
  } catch (e) {
    console.log('Widget update failed, will retry later');
  }
}
