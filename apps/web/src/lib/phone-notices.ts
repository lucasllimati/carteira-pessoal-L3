/** Ligar e desligar os avisos no celular neste navegador (ADR 0038). */
import * as api from "./api";

export type Support = "ok" | "insecure" | "install" | "none";

/** O que este navegador permite. No iPhone, os avisos só existem com o app instalado. */
export function support(win: Window & typeof globalThis): Support {
  if (!win.isSecureContext) return "insecure";
  if ("serviceWorker" in win.navigator && "PushManager" in win && "Notification" in win) {
    return "ok";
  }
  return /iPhone|iPad|Macintosh.*Mobile/.test(win.navigator.userAgent) ? "install" : "none";
}

/** Base64url para bytes, como o navegador pede a chave. */
export function keyBytes(text: string): Uint8Array<ArrayBuffer> {
  const raw = atob(text.replaceAll("-", "+").replaceAll("_", "/"));
  return Uint8Array.from(raw, (char) => char.charCodeAt(0));
}

/** SHA-256 em hexadecimal: compara com o que a API devolve, que nunca traz o endereço. */
export async function fingerprint(endpoint: string): Promise<string> {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(endpoint));
  return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function subscription(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.getRegistration("/");
  return registration ? registration.pushManager.getSubscription() : null;
}

/** A impressão deste navegador; nula com os avisos desligados. */
export async function thisDevice(): Promise<string | null> {
  const current = await subscription();
  return current ? fingerprint(current.endpoint) : null;
}

export class NoticesDeniedError extends Error {}

const SUBSCRIBE_MS = 30_000;

/** Numa rede que bloqueia o serviço de avisos, o navegador espera para sempre. */
function inTime<T>(work: Promise<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("sem resposta")), SUBSCRIBE_MS);
    work.then(resolve, reject).finally(() => clearTimeout(timer));
  });
}

const sameKey = (current: PushSubscription, key: Uint8Array) => {
  const used = current.options.applicationServerKey;
  return used !== null && new Uint8Array(used).join() === key.join();
};

/** Pede a permissão, liga e manda um aviso de teste. Precisa vir de um toque da pessoa. */
export async function turnOn(publicKey: string, prices: boolean): Promise<boolean> {
  if ((await Notification.requestPermission()) !== "granted") throw new NoticesDeniedError();
  await navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" });
  const { pushManager } = await navigator.serviceWorker.ready;
  const key = keyBytes(publicKey);
  let current = await pushManager.getSubscription();
  // A chave do servidor mudou: o endereço antigo não recebe mais nada.
  if (current && !sameKey(current, key)) {
    await current.unsubscribe();
    current = null;
  }
  current ??= await inTime(
    pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }),
  );
  return (await api.savePhoneDevice(current.endpoint, prices)).delivered;
}

export async function turnOffHere(): Promise<void> {
  await (await subscription())?.unsubscribe();
}
