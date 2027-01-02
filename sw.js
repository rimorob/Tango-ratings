// Network-first: always fresh pages/API; cache only as offline fallback for the shell.
const CACHE='jj-shell-v2';
self.addEventListener('install',e=>{self.skipWaiting();
 e.waitUntil(caches.open(CACHE).then(c=>c.addAll(['admin.html','index.html','display.html','app.css','common.js','dancer.js','operator.js','projector.js','report.js','pairing.js','estimator.js','vendor/preact-htm.js','vendor/qrcode.js','icon-192.png','icon-512.png'])));});
self.addEventListener('activate',e=>e.waitUntil(clients.claim()));
self.addEventListener('fetch',e=>{
 if(e.request.method!=='GET'||!e.request.url.startsWith(self.location.origin))return;
 e.respondWith(fetch(e.request).then(r=>{
   if(r.ok){const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy));}return r;
 }).catch(()=>caches.match(e.request)));});
