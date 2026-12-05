"use client";

import { useId, useState } from "react";

import { Modal } from "@/components/modal";
import { PasswordInput } from "@/components/password-input";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";

const BUTTON =
  "border-line bg-surface hover:bg-mist focus-visible:outline-brand rounded-full border px-3.5 py-1.5 text-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed disabled:opacity-60";
const PRIMARY =
  "bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";
const DANGER =
  "border-loss text-loss hover:bg-loss/10 focus-visible:outline-loss rounded-full border px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60";
const INPUT =
  "border-line bg-bg focus-visible:outline-brand w-full rounded-xl border px-3 py-2 text-base focus-visible:outline-2 sm:text-sm";

type Confirm = { kind: "main" | "delete"; portfolio: api.PortfolioInfo } | null;

function assetsLabel(count: number): string {
  if (count === 0) return "Sem ativos";
  return count === 1 ? "1 ativo" : `${count} ativos`;
}

/**
 * Gerenciar carteiras: criar, renomear, usar, tornar principal (muda o imposto) e apagar
 * (a principal não). Toda mudança relê a lista; trocar a principal recarrega as telas.
 */
export function PortfoliosView() {
  const {
    portfolios,
    activePortfolio,
    switchPortfolio,
    refreshPortfolios,
    refresh,
    pinActivePortfolio,
  } = usePortfolio();
  // Apagar pede a senha e, com a verificação em duas etapas ligada, também o código.
  const twoFactor = useResource(api.getTwoFactor);
  const askCode = twoFactor.state.kind === "ready" && twoFactor.state.data.enabled;
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const id = useId();
  const [name, setName] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      setNotice(await action());
      await refreshPortfolios();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível concluir.");
    } finally {
      setBusy(false);
    }
  }

  const create = (event: React.FormEvent) => {
    event.preventDefault();
    if (!name.trim() || busy) return;
    void run(async () => {
      const created = await api.createPortfolio(name);
      setName("");
      return `Carteira "${created.name}" criada.`;
    });
  };

  const rename = (portfolio: api.PortfolioInfo) => {
    if (!draft.trim() || busy) return;
    void run(async () => {
      const renamed = await api.renamePortfolio(portfolio.id, draft);
      setEditing(null);
      return `Carteira renomeada para "${renamed.name}".`;
    });
  };

  const closeConfirm = () => {
    setConfirm(null);
    setPassword("");
    setCode("");
    setConfirmError(null);
  };

  const confirmed = async () => {
    if (!confirm) return;
    const { kind, portfolio } = confirm;
    if (kind === "main") {
      closeConfirm();
      // A carteira em uso fica a mesma: sem o id fixado, "a principal" passaria a ser a nova.
      pinActivePortfolio();
      void run(async () => {
        await api.makeMainPortfolio(portfolio.id);
        await refresh();
        return `"${portfolio.name}" agora é a carteira principal: o imposto passa a ser calculado nela.`;
      });
      return;
    }
    // Apagar: o diálogo só fecha quando a senha (e o código) forem aceitos.
    setBusy(true);
    setConfirmError(null);
    try {
      await api.deletePortfolio(portfolio.id, password, askCode ? code : undefined);
    } catch (err) {
      setConfirmError(err instanceof Error ? err.message : "Não foi possível apagar.");
      setBusy(false);
      return;
    }
    setBusy(false);
    closeConfirm();
    void run(async () => {
      if (portfolio.id === activePortfolio?.id) {
        const main = portfolios.find((item) => item.is_main);
        if (main) await switchPortfolio(main.id);
      }
      return `Carteira "${portfolio.name}" apagada.`;
    });
  };

  return (
    <div className="flex max-w-3xl flex-col gap-5">
      <h1 className="sr-only">Carteiras</h1>
      <section className="bg-surface flex flex-col gap-3 rounded-2xl p-5 sm:p-6">
        <h2 className="text-lg font-semibold">Suas carteiras</h2>
        <p className="text-muted text-sm">
          A <strong className="text-ink">carteira principal</strong> é a do imposto de renda e da
          reserva de emergência. As outras servem para acompanhar e simular: posições, proventos,
          preço teto e metas funcionam em todas. A classe de cada ativo vale para todas as suas
          carteiras.
        </p>
        <p role="status" className="text-gain text-sm empty:hidden">
          {notice}
        </p>
        {error && (
          <p role="alert" className="text-loss text-sm">
            {error}
          </p>
        )}
        <ul className="divide-line flex flex-col divide-y">
          {portfolios.map((portfolio) => {
            const inUse = portfolio.id === activePortfolio?.id;
            const isEditing = editing === portfolio.id;
            return (
              <li
                key={portfolio.id}
                className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center"
              >
                <div className="min-w-0 flex-1">
                  {isEditing ? (
                    <form
                      onSubmit={(event) => {
                        event.preventDefault();
                        rename(portfolio);
                      }}
                      className="flex gap-2"
                    >
                      <label htmlFor={`${id}-${portfolio.id}`} className="sr-only">
                        Novo nome de {portfolio.name}
                      </label>
                      <input
                        id={`${id}-${portfolio.id}`}
                        autoFocus
                        value={draft}
                        maxLength={60}
                        onChange={(event) => setDraft(event.target.value)}
                        className={INPUT}
                      />
                      <button type="submit" className={PRIMARY} disabled={!draft.trim() || busy}>
                        Salvar
                      </button>
                      <button type="button" className={BUTTON} onClick={() => setEditing(null)}>
                        Cancelar
                      </button>
                    </form>
                  ) : (
                    <>
                      <p className="flex flex-wrap items-center gap-2 font-semibold">
                        <span className="truncate">{portfolio.name}</span>
                        {portfolio.is_main && (
                          <span className="bg-accent/20 text-ink rounded-full px-2 py-0.5 text-xs font-medium">
                            Principal · imposto
                          </span>
                        )}
                        {inUse && <span className="text-brand text-xs font-semibold">Em uso</span>}
                      </p>
                      <p className="text-muted text-sm">{assetsLabel(portfolio.assets)}</p>
                    </>
                  )}
                </div>
                {!isEditing && (
                  <div className="flex flex-wrap gap-2">
                    {!inUse && (
                      <button
                        type="button"
                        className={BUTTON}
                        disabled={busy}
                        aria-label={`Usar ${portfolio.name}`}
                        onClick={() => void switchPortfolio(portfolio.id)}
                      >
                        Usar
                      </button>
                    )}
                    <button
                      type="button"
                      className={BUTTON}
                      disabled={busy}
                      aria-label={`Renomear ${portfolio.name}`}
                      onClick={() => {
                        setEditing(portfolio.id);
                        setDraft(portfolio.name);
                      }}
                    >
                      Renomear
                    </button>
                    {!portfolio.is_main && (
                      <>
                        <button
                          type="button"
                          className={BUTTON}
                          disabled={busy}
                          aria-label={`Tornar ${portfolio.name} a principal`}
                          onClick={() => setConfirm({ kind: "main", portfolio })}
                        >
                          Tornar principal
                        </button>
                        <button
                          type="button"
                          className={`${BUTTON} text-loss`}
                          disabled={busy}
                          aria-label={`Apagar ${portfolio.name}`}
                          onClick={() => setConfirm({ kind: "delete", portfolio })}
                        >
                          Apagar
                        </button>
                      </>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        <form onSubmit={create} className="border-line flex flex-col gap-2 border-t pt-4">
          <label htmlFor={`${id}-new`} className="text-sm font-medium">
            Nova carteira
          </label>
          <div className="flex gap-2 sm:max-w-md">
            <input
              id={`${id}-new`}
              value={name}
              maxLength={60}
              placeholder="Ex.: Dividendos, Simulação"
              onChange={(event) => setName(event.target.value)}
              className={INPUT}
            />
            <button type="submit" className={PRIMARY} disabled={!name.trim() || busy}>
              {busy ? "Aguarde…" : "Criar"}
            </button>
          </div>
          <p className="text-muted text-xs">Até 10 carteiras.</p>
        </form>
      </section>

      <Modal
        open={confirm !== null}
        onClose={closeConfirm}
        title={confirm?.kind === "main" ? "Trocar a carteira principal" : "Apagar a carteira"}
      >
        {confirm?.kind === "main" ? (
          <p className="text-sm">
            O imposto de renda (DARF e declaração) e a reserva de emergência passam a ser calculados
            na carteira <strong>{confirm.portfolio.name}</strong>. A principal atual vira uma
            carteira de acompanhamento. Nada é apagado.
          </p>
        ) : (
          <p className="text-sm">
            Apaga a carteira <strong>{confirm?.portfolio.name}</strong> e tudo o que está nela:
            lançamentos, importações, proventos, eventos, renda fixa, metas, preço teto, notas de
            corretagem e de aluguel, e o acesso de quem recebeu essa carteira.{" "}
            <strong>Não dá para desfazer.</strong>
          </p>
        )}
        {confirm?.kind === "delete" && (
          <div className="mt-4 flex flex-col gap-2">
            <label htmlFor={`${id}-confirm-password`} className="text-sm font-medium">
              Senha atual
            </label>
            <PasswordInput
              id={`${id}-confirm-password`}
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className={INPUT}
            />
            {askCode && (
              <>
                <label htmlFor={`${id}-confirm-code`} className="text-sm font-medium">
                  Código do aplicativo (ou de recuperação)
                </label>
                <input
                  id={`${id}-confirm-code`}
                  autoComplete="one-time-code"
                  spellCheck={false}
                  maxLength={11}
                  value={code}
                  onChange={(event) => setCode(event.target.value)}
                  className={`${INPUT} sm:max-w-48`}
                />
              </>
            )}
            {confirmError && (
              <p role="alert" className="text-loss text-sm">
                {confirmError}
              </p>
            )}
          </div>
        )}
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button type="button" className={BUTTON} onClick={closeConfirm}>
            Cancelar
          </button>
          <button
            type="button"
            className={confirm?.kind === "main" ? PRIMARY : DANGER}
            disabled={
              busy || (confirm?.kind === "delete" && (!password || (askCode && !code.trim())))
            }
            onClick={() => void confirmed()}
          >
            {confirm?.kind === "main" ? "Tornar principal" : "Apagar a carteira"}
          </button>
        </div>
      </Modal>
    </div>
  );
}
