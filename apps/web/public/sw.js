// Os avisos no celular (ADR 0038) e o arquivo que vem do "Compartilhar" de outro app. Sem cache:
// nada da carteira fica guardado no aparelho. O aviso chega vazio; o texto é pedido à própria
// Carteira, com a sessão da pessoa.
const FALLBACK = { title: "Há algo para olhar na Carteira", url: "/" };

async function latest() {
  try {
    const response = await fetch("/api/phone-notices/latest", {
      headers: { "x-carteira-client": "web" },
      credentials: "same-origin",
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    // Sessão encerrada ou servidor fora do ar: o aviso sai sem dizer o que é.
    return response.ok ? await response.json() : [];
  } catch {
    return [];
  }
}

async function show() {
  const [first = FALLBACK, ...others] = await latest();
  const more = others.length;
  await self.registration.showNotification("Carteira", {
    body: more === 0 ? first.title : `${first.title} (e mais ${more})`,
    icon: "/icons/icon-192.png",
    lang: "pt-BR",
    tag: "carteira",
    data: { url: more === 0 ? first.url : "/" },
  });
}

async function open(url) {
  const target = new URL(url, self.location.origin);
  const safe = target.origin === self.location.origin ? target.href : self.location.origin;
  const [tab] = await self.clients.matchAll({ type: "window" });
  if (!tab) return self.clients.openWindow(safe);
  await tab.focus();
  return tab.navigate(safe);
}

self.addEventListener("push", (event) => event.waitUntil(show()));
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(open(event.notification.data?.url ?? "/"));
});

// O arquivo compartilhado espera só na memória até a tela pedir, uma vez. Não vai ao servidor
// daqui: quem envia é a pessoa, depois de escolher o destino.
const SHARE_PATH = "/receber/arquivo";
const MAX_BYTES = 2 * 1024 * 1024;
let shared = null;

async function receive(request) {
  shared = null;
  try {
    const file = (await request.formData()).get("arquivo");
    if (file && typeof file !== "string" && file.size > 0 && file.size <= MAX_BYTES) shared = file;
  } catch {
    // Envio cortado no meio: a tela pede para compartilhar de novo.
  }
  return Response.redirect(new URL("/receber", self.location.origin).href, 303);
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method === "POST" && new URL(request.url).pathname === SHARE_PATH) {
    event.respondWith(receive(request));
  }
});
self.addEventListener("message", (event) => {
  if (event.data !== "shared-file") return;
  event.ports[0].postMessage(shared);
  shared = null;
});
