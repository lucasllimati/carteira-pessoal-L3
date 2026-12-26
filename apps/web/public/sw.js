// Só os avisos no celular (ADR 0038). Sem `fetch` nem cache: nada da carteira fica guardado no
// aparelho. O aviso chega vazio; o texto é pedido à própria Carteira, com a sessão da pessoa.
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
