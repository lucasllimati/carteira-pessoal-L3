"use client";

import { useId, useState, useSyncExternalStore } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_LINK, BTN_PRIMARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  NoticesDeniedError,
  type Support,
  support,
  thisDevice,
  turnOffHere,
  turnOn,
} from "@/lib/phone-notices";

const BLOCKED: Record<Exclude<Support, "ok">, string> = {
  insecure:
    "Esta tela foi aberta por um endereço sem https, e os avisos só funcionam por https. Use o endereço seguro da Carteira.",
  install:
    "No iPhone e no iPad, os avisos só funcionam com a Carteira na Tela de Início. Instale pelo passo a passo abaixo, abra pelo ícone e volte aqui.",
  none: "Este navegador não recebe avisos. Tente pelo Chrome, Edge, Firefox ou Safari.",
};

async function load() {
  const [server, here] = await Promise.all([api.getPhoneNotices(), thisDevice()]);
  return { ...server, here };
}

/** "Avisos no celular": liga e desliga neste aparelho e mostra os outros. */
export function PhoneNoticesCard() {
  const able = useSyncExternalStore(
    () => () => undefined,
    () => support(window),
    () => null,
  );
  if (able === null) return null;
  return (
    <section aria-labelledby="avisos-celular" className={CARD}>
      <div>
        <h2 id="avisos-celular" className={CARD_TITLE}>
          Avisos neste aparelho
        </h2>
        <p className={SUBTITLE}>
          Um aviso por dia, depois das 9h, só quando há DARF ou fatura vencendo (3 dias antes, no
          dia e se passar). Chega com a Carteira fechada e nunca mostra valores. O computador onde
          ela roda precisa estar ligado.
        </p>
      </div>
      {able === "ok" ? (
        <Devices />
      ) : (
        <p role="note" className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
          {BLOCKED[able]}
        </p>
      )}
    </section>
  );
}

function Devices() {
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return (
      <p role="status" className="text-muted text-sm">
        Carregando os avisos…
      </p>
    );
  }
  if (state.kind === "error") {
    return <LoadError message={state.message} onRetry={reload} className="bg-mist" />;
  }
  return <NoticesForm {...state.data} reload={reload} />;
}

export function NoticesForm({
  public_key,
  devices,
  here,
  reload,
}: api.PhoneNotices & { here: string | null; reload: () => Promise<void> }) {
  const id = useId();
  const current = devices.find((device) => device.fingerprint === here);
  const others = devices.filter((device) => device !== current);
  const [prices, setPrices] = useState(current?.prices ?? false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; bad: boolean } | null>(null);

  async function run(work: () => Promise<string>) {
    setBusy(true);
    setMessage(null);
    try {
      const text = await work();
      await reload();
      setMessage({ text, bad: false });
    } catch (error) {
      const text =
        error instanceof NoticesDeniedError
          ? "O navegador não deixou. Libere as notificações deste site nas configurações dele e tente de novo."
          : error instanceof api.ApiError
            ? error.message
            : "Não deu para ligar os avisos neste navegador. Tente de novo mais tarde.";
      setMessage({ text, bad: true });
    } finally {
      setBusy(false);
    }
  }

  const save = (wanted: boolean) =>
    run(async () => {
      if (await turnOn(public_key, wanted)) return "Pronto. Um aviso de teste chega em instantes.";
      return "Ligado, mas o aviso de teste não saiu. Veja se o servidor está com internet e teste de novo.";
    });

  const remove = (device: api.PhoneDevice) =>
    run(async () => {
      if (device === current) await turnOffHere();
      await api.removePhoneDevice(device.id);
      return "Avisos desligados.";
    });

  return (
    <div className="flex flex-col gap-4">
      <label className="flex min-h-11 cursor-pointer items-start gap-3 text-sm">
        <input
          type="checkbox"
          checked={prices}
          disabled={busy}
          aria-describedby={`${id}-prices`}
          onChange={(event) => {
            setPrices(event.target.checked);
            if (current) void save(event.target.checked);
          }}
          className="accent-brand mt-0.5 size-4 shrink-0"
        />
        <span>
          <span className="block font-medium">Avisar também sobre preços</span>
          <span id={`${id}-prices`} className="text-muted block text-xs">
            Quando um ativo da lista Acompanhar chegar ao preço teto ou ao P/VP que você definiu,
            uma vez por mês cada. Uma vez por dia, só os códigos desses ativos vão ao Yahoo.
          </span>
        </span>
      </label>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => void save(prices)}
          className={current ? BTN_LINK : BTN_PRIMARY}
        >
          {current ? "Mandar um aviso de teste" : "Ligar os avisos"}
        </button>
        {current && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void remove(current)}
            className={BTN_LINK}
          >
            Desligar neste aparelho
          </button>
        )}
      </div>
      <p
        role={message?.bad ? "alert" : "status"}
        className={`text-sm empty:hidden ${message?.bad ? "text-loss" : ""}`}
      >
        {busy ? "Só um instante…" : message?.text}
      </p>
      {others.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold">Outros aparelhos com avisos</h3>
          <ul className="divide-line divide-y text-sm">
            {others.map((device) => (
              <li key={device.id} className="flex items-center justify-between gap-3 py-2">
                {device.label ?? "Aparelho sem nome"}
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void remove(device)}
                  aria-label={`Desligar os avisos em ${device.label ?? "aparelho sem nome"}`}
                  className={BTN_LINK}
                >
                  Desligar
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
