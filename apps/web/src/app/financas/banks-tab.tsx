"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { LoadError } from "@/components/load-error";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  LABEL,
  NOTICE,
  ROW_QUIET,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import { byKindAndName, type KindFilter } from "@/lib/account-kinds";
import * as api from "@/lib/api";
import {
  accountsFor,
  defaultSince,
  CODE_EXAMPLE,
  isCode,
  NOT_A_CODE,
  offerLabel,
  oldestDay,
  syncedText,
} from "@/lib/banks";
import { type CurrencyCode, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";

import { InvestmentsCheck } from "./investments-check";
import { KindChips } from "./kind-filter";
import { LinkPreview } from "./link-preview";
import { LinkedAccount } from "./linked-account";
import type { Run } from "./run";

const SKIP = "skip";
const NEW = "new";

/** Open Finance (ADR 0046): o extrato chega sozinho, com as chaves da Pluggy da própria pessoa. */
export function BanksTab({
  accounts,
  hidden,
  onChanged,
}: {
  accounts: api.FinanceAccount[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const { state, reload } = useResource(api.getBanks);
  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-64 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando os bancos ligados…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <Banks
      data={state.data}
      accounts={accounts}
      hidden={hidden}
      onChanged={async () => {
        await Promise.all([reload(), onChanged()]);
      }}
    />
  );
}

export function Banks({
  data,
  accounts,
  hidden,
  onChanged,
}: {
  data: api.BankOverview;
  accounts: api.FinanceAccount[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const ask = useConfirm();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [kind, setKind] = useState<KindFilter>("all");
  const names = new Map(accounts.map((account) => [account.id, account.name]));
  const linked = data.links
    .map((link) => ({ link, account: accounts.find((a) => a.id === link.account_id) }))
    .sort((a, b) => (a.account && b.account ? byKindAndName(a.account, b.account) : 0));
  // Desligou a última do tipo escolhido: volta para todas.
  const chosen = linked.some(({ account }) => account?.kind === kind) ? kind : "all";
  const shown = linked.filter(({ account }) => chosen === "all" || account?.kind === chosen);

  const run: Run = async (action) => {
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      await action();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      return false;
    } finally {
      setBusy(false);
    }
  };

  const refresh = () =>
    run(async () => {
      const read = await api.syncBanks(false);
      setNotice(syncedText(read));
      await onChanged();
    });

  const unlink = async (link: api.BankLink) => {
    const sure = await ask(
      `${link.bank} para de atualizar ${names.get(link.account_id) ?? "a conta"}. Os lançamentos que já vieram ficam.`,
      { title: "Desligar esta conta?", confirmLabel: "Desligar" },
    );
    if (!sure) return;
    await run(async () => {
      await api.unlinkBank(link.id);
      await onChanged();
    });
  };

  const forget = async () => {
    const sure = await ask(
      "As chaves são apagadas daqui e nenhuma conta atualiza mais. Os lançamentos ficam. Para apagar também os dados guardados na Pluggy, remova as conexões no site dela.",
      { title: "Desligar o Open Finance?", confirmLabel: "Desligar tudo" },
    );
    if (!sure) return;
    await run(async () => {
      await api.forgetBankAccess();
      await onChanged();
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="contents">
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
        <p role="status" className="text-sm empty:hidden">
          {notice}
        </p>
      </div>
      {!data.connected ? (
        <AccessForm
          busy={busy}
          onSave={(clientId, secret) =>
            run(async () => {
              await api.saveBankAccess(clientId, secret);
              await onChanged();
            })
          }
        />
      ) : (
        <>
          {data.links.length > 0 && (
            <section aria-labelledby="bancos-ligados" className={CARD}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 id="bancos-ligados" className={CARD_TITLE}>
                  Contas ligadas
                </h2>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void refresh()}
                  className={BTN_PRIMARY}
                >
                  {busy ? "Aguarde…" : "Atualizar agora"}
                </button>
              </div>
              <KindChips
                accounts={linked.flatMap(({ account }) => account ?? [])}
                value={chosen}
                onChange={setKind}
              />
              <ul className="divide-line divide-y">
                {shown.map(({ link, account }) => (
                  <LinkedAccount
                    key={link.id}
                    link={link}
                    account={account}
                    busy={busy}
                    run={run}
                    onUnlink={() => void unlink(link)}
                    onChanged={onChanged}
                  />
                ))}
              </ul>
              <p className={SUBTITLE}>
                Ao abrir Finanças, o app busca o que é novo se a última leitura tem mais de 12
                horas. A Pluggy lê o banco uma vez por dia.
              </p>
            </section>
          )}
          {data.links.length > 0 && <InvestmentsCheck hidden={hidden} />}
          <LinkBank
            links={data.links}
            accounts={accounts}
            hidden={hidden}
            busy={busy}
            run={run}
            onLinked={async (done) => {
              setNotice(syncedText(done));
              await onChanged();
            }}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => void forget()}
            className={`${ROW_QUIET} self-start`}
          >
            Desligar o Open Finance e apagar as chaves
          </button>
        </>
      )}
    </div>
  );
}

/** As chaves da pessoa na Pluggy e o aceite do envio. */
function AccessForm({
  busy,
  onSave,
}: {
  busy: boolean;
  onSave: (clientId: string, secret: string) => Promise<boolean>;
}) {
  const [clientId, setClientId] = useState("");
  const [secret, setSecret] = useState("");
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!isCode(clientId)) return setError("Cole o Client ID como aparece na Pluggy.");
    if (secret.trim().length < 8) return setError("Cole o Client Secret da Pluggy.");
    if (!agreed) return setError("Para ligar, aceite que o extrato passe pela Pluggy.");
    setError(null);
    void onSave(clientId.trim(), secret.trim());
  }

  return (
    <section aria-labelledby="ligar-bancos" className={CARD}>
      <div>
        <h2 id="ligar-bancos" className={CARD_TITLE}>
          Receber o extrato do banco sozinho
        </h2>
        <p className={SUBTITLE}>
          Pelo Open Finance, com a Pluggy, que é grátis para uso pessoal (até 5 bancos, só no seu
          CPF). O app só lê contas e cartões: não movimenta dinheiro.
        </p>
      </div>
      <ol className="flex max-w-prose list-decimal flex-col gap-2 pl-5 text-sm">
        <li>
          Em <PassportLink />, crie sua conta e conecte seus bancos. Não é o dashboard.pluggy.ai,
          que é para empresas e programadores.
        </li>
        <li>Abra “Acesso via API”, escolha as conexões e crie o acesso.</li>
        <li>Copie o Client ID e o Client Secret para cá. O segredo só aparece uma vez lá.</li>
      </ol>
      <form onSubmit={submit} noValidate className="flex max-w-xl flex-col gap-4">
        <label className={LABEL}>
          Client ID
          <input
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            autoComplete="off"
            spellCheck={false}
            maxLength={60}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Client Secret
          <input
            type="password"
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
            autoComplete="off"
            maxLength={200}
            className={FIELD}
          />
        </label>
        <label className="flex min-h-11 items-start gap-3 text-sm">
          <input
            type="checkbox"
            checked={agreed}
            onChange={(e) => setAgreed(e.target.checked)}
            className="accent-brand mt-0.5 size-4 shrink-0"
          />
          <span>
            Aceito que o extrato dos bancos que eu conectar passe pela Pluggy, que é outra empresa.
            As chaves ficam cifradas aqui, e posso apagá-las quando quiser.
          </span>
        </label>
        <p role="alert" className="text-loss text-sm empty:hidden">
          {error ?? ""}
        </p>
        <button type="submit" disabled={busy} className={`${BTN_PRIMARY} self-start`}>
          {busy ? "Conferindo…" : "Ligar"}
        </button>
      </form>
    </section>
  );
}

/** Uma conexão da Pluggy: o código dela, as contas que traz, para onde vão e desde quando. */
function LinkBank({
  links,
  accounts,
  hidden,
  busy,
  run,
  onLinked,
}: {
  links: api.BankLink[];
  accounts: api.FinanceAccount[];
  hidden: boolean;
  busy: boolean;
  run: Run;
  onLinked: (done: api.BankSynced[]) => Promise<void>;
}) {
  const today = todayIso();
  const [item, setItem] = useState("");
  const [offers, setOffers] = useState<api.BankOffer[] | null>(null);
  const [since, setSince] = useState(() => defaultSince(links, today));
  const [targets, setTargets] = useState<Record<string, string>>({});
  const [newNames, setNewNames] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  function look(event: React.FormEvent) {
    event.preventDefault();
    if (!isCode(item)) return setError(NOT_A_CODE);
    setError(null);
    setFound(null);
    void run(async () => {
      const list = await api.getBankOffers(item.trim());
      setOffers(list);
      setTargets(Object.fromEntries(list.map((offer) => [offer.external_id, NEW])));
    });
  }

  const [found, setFound] = useState<api.BankPreview[] | null>(null);
  const free = offers?.filter((offer) => offer.linked_to === null) ?? [];

  function link(event: React.FormEvent) {
    event.preventDefault();
    const chosen = free.filter((offer) => targets[offer.external_id] !== SKIP);
    const own = chosen.map((offer) => targets[offer.external_id]).filter((id) => id !== NEW);
    if (chosen.length === 0) return setError("Escolha pelo menos uma conta para trazer.");
    if (new Set(own).size !== own.length)
      return setError("Duas contas do banco não podem ir para a mesma conta do app.");
    if (!since || since < oldestDay(today) || since > today)
      return setError("Escolha um dia dos últimos 12 meses, até hoje.");
    setError(null);
    const picked = chosen.map((offer) => {
      const target = targets[offer.external_id];
      const name = newNames[offer.external_id]?.trim();
      return {
        external_id: offer.external_id,
        account_id: target === NEW ? null : target,
        ...(target === NEW && name ? { name } : {}),
      };
    });
    if (found === null) {
      void run(async () => setFound(await api.previewBank(item.trim(), since, picked)));
      return;
    }
    void run(async () => {
      const done = await api.linkBank(item.trim(), since, picked);
      setOffers(null);
      setFound(null);
      setItem("");
      await onLinked(done);
    });
  }

  return (
    <section aria-labelledby="ligar-banco" className={CARD}>
      <div>
        <h2 id="ligar-banco" className={CARD_TITLE}>
          Ligar um banco
        </h2>
        <p className={SUBTITLE}>
          Cada banco conectado na Pluggy tem um código só dele, o Item ID. É por ele que o app sabe
          de onde ler.
        </p>
      </div>
      <ol className="flex max-w-prose list-decimal flex-col gap-2 pl-5 text-sm">
        <li>
          Em <PassportLink />, abra “Acesso via API” e espere o banco ficar “Disponível na API”.
        </li>
        <li>
          Copie o código que fica embaixo do nome do banco. Não é o Client ID nem o Client Secret.
        </li>
      </ol>
      <form onSubmit={look} noValidate className="flex max-w-xl flex-wrap items-end gap-3">
        <label className={`${LABEL} min-w-0 flex-1 basis-64`}>
          Código da conexão (Item ID)
          <input
            value={item}
            onChange={(e) => {
              setItem(e.target.value);
              setOffers(null);
              setFound(null);
            }}
            autoComplete="off"
            spellCheck={false}
            maxLength={60}
            placeholder={`Ex.: ${CODE_EXAMPLE}`}
            className={FIELD}
          />
        </label>
        <button type="submit" disabled={busy} className={BTN_SECONDARY}>
          {busy && offers === null ? "Buscando…" : "Ver as contas"}
        </button>
      </form>
      {offers !== null && free.length === 0 && (
        <p className="text-sm">As contas desta conexão já estão ligadas.</p>
      )}
      {free.length > 0 && (
        <form onSubmit={link} noValidate className="flex flex-col gap-4">
          <ul className="divide-line divide-y">
            {free.map((offer) => (
              <li
                key={offer.external_id}
                className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0"
              >
                <div className="min-w-0 flex-1 basis-48">
                  <h3 className="font-semibold break-words">{offer.bank}</h3>
                  <p className="text-muted text-sm">
                    {offerLabel(offer)}
                    {offer.balance !== null &&
                      ` · saldo ${formatMoney(offer.balance, offer.currency as CurrencyCode, hidden)}`}
                  </p>
                </div>
                <select
                  aria-label={`Onde entra: ${offer.bank}, ${offerLabel(offer)}`}
                  value={targets[offer.external_id]}
                  onChange={(e) => {
                    setTargets((old) => ({ ...old, [offer.external_id]: e.target.value }));
                    setFound(null);
                  }}
                  className={`${FIELD} sm:w-64`}
                >
                  <option value={NEW}>Criar uma conta nova</option>
                  {accountsFor(offer, accounts, links).map((account) => (
                    <option key={account.id} value={account.id}>
                      Usar {account.name}
                    </option>
                  ))}
                  <option value={SKIP}>Não trazer</option>
                </select>
                {targets[offer.external_id] === NEW && (
                  <label className={`${LABEL} w-full sm:max-w-md`}>
                    Nome da conta nova (opcional)
                    <input
                      value={newNames[offer.external_id] ?? ""}
                      onChange={(e) => {
                        setNewNames((old) => ({ ...old, [offer.external_id]: e.target.value }));
                        setFound(null);
                      }}
                      maxLength={60}
                      autoComplete="off"
                      placeholder="Ex.: Conta do dia a dia"
                      className={FIELD}
                    />
                  </label>
                )}
              </li>
            ))}
          </ul>
          <label className={`${LABEL} max-w-56`}>
            Trazer a partir de
            <input
              type="date"
              value={since}
              min={oldestDay(today)}
              max={today}
              onChange={(e) => {
                setSince(e.target.value);
                setFound(null);
              }}
              className={FIELD}
            />
          </label>
          <p className={`${NOTICE} max-w-prose`}>
            Nada antes desse dia é buscado, nem agora nem nas próximas atualizações. Na conta nova,
            o saldo inicial é calculado para fechar com o saldo do banco.
          </p>
          {found !== null && <LinkPreview items={found} hidden={hidden} />}
          <button type="submit" disabled={busy} className={`${BTN_PRIMARY} self-start`}>
            {found === null
              ? busy
                ? "Conferindo…"
                : "Ver o que vai entrar"
              : busy
                ? "Trazendo…"
                : "Ligar e trazer"}
          </button>
        </form>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
    </section>
  );
}

function PassportLink() {
  return (
    <a
      href="https://passport.pluggy.ai"
      target="_blank"
      rel="noreferrer"
      className="text-brand font-semibold hover:underline"
    >
      passport.pluggy.ai<span className="sr-only"> (abre em outra aba)</span>
    </a>
  );
}
