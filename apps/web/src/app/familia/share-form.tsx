"use client";

import { useState } from "react";

import { useConfirm } from "@/components/confirm-dialog";
import { PasswordInput } from "@/components/password-input";
import { usePortfolio } from "@/components/portfolio-provider";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { CARD } from "@/components/ui";

/** " e os totais de Finanças", " e os totais de Finanças e o relatório do mês" ou nada. */
const joinList = (parts: (string | false)[]) =>
  parts
    .filter(Boolean)
    .map((part) => ` e ${part}`)
    .join("");

/** Dar acesso: qual carteira, para qual conta, com ou sem cotações, e a senha de novo. */
export function ShareForm({ onShared }: { onShared: () => Promise<void> }) {
  const { portfolios } = usePortfolio();
  const confirm = useConfirm();
  const twoFactor = useResource(api.getTwoFactor);
  const askCode = twoFactor.state.kind === "ready" && twoFactor.state.data.enabled;
  const [chosen, setChosen] = useState("");
  const [email, setEmail] = useState("");
  const [quotes, setQuotes] = useState(false);
  const [finance, setFinance] = useState(false);
  const [report, setReport] = useState(false);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const portfolio = portfolios.find((item) => item.id === chosen) ?? portfolios[0];

  const extras = joinList([finance && "os totais de Finanças", report && "o relatório do mês"]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!portfolio) return;
    if (!email.trim() || !password) {
      setMessage({ ok: false, text: "Informe o e-mail da pessoa e a sua senha." });
      return;
    }
    const sure = await confirm(
      `${email.trim()} vai poder ver a carteira “${portfolio.name}”${extras}. Confira o e-mail: um erro de digitação dá acesso a outra pessoa.`,
      { title: "O e-mail está certo?", confirmLabel: "Está certo, compartilhar" },
    );
    if (!sure) return;
    setBusy(true);
    setMessage(null);
    try {
      await api.createShare({
        portfolio_id: portfolio.id,
        email: email.trim(),
        allow_quotes: quotes,
        allow_finance: finance,
        allow_report: report,
        password,
        code: askCode ? code.trim() : undefined,
      });
      setEmail("");
      setFinance(false);
      setReport(false);
      setPassword("");
      setCode("");
      setMessage({
        ok: true,
        text: `Pronto: a pessoa já pode ver “${portfolio.name}”${extras}.`,
      });
      await onShared();
    } catch (err) {
      setMessage({
        ok: false,
        text: err instanceof Error ? err.message : "Não foi possível compartilhar.",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="compartilhar" className={CARD}>
      <div>
        <h2 id="compartilhar" className="font-display text-lg font-semibold">
          Compartilhar uma carteira
        </h2>
        <p className="text-muted text-sm">A pessoa precisa já ter conta neste app.</p>
      </div>
      <form onSubmit={submit} noValidate className="flex max-w-md flex-col gap-3">
        <label className={LABEL}>
          Carteira
          <select
            value={portfolio?.id ?? ""}
            onChange={(event) => setChosen(event.target.value)}
            className={FIELD}
          >
            {portfolios.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          E-mail da conta da pessoa
          <input
            type="email"
            autoComplete="off"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            className={FIELD}
          />
        </label>
        <label className="flex items-start gap-2.5 text-sm">
          <input
            type="checkbox"
            checked={quotes}
            onChange={(event) => setQuotes(event.target.checked)}
            className="accent-brand mt-0.5 size-4"
          />
          <span>
            Permitir que ela veja com cotações{" "}
            <span className="text-muted">
              (os códigos dos seus ativos saem para o provedor de preços quando ela pedir)
            </span>
          </span>
        </label>
        <label className="flex items-start gap-2.5 text-sm">
          <input
            type="checkbox"
            checked={finance}
            onChange={(event) => setFinance(event.target.checked)}
            className="accent-brand mt-0.5 size-4"
          />
          <span>
            Permitir que ela veja os totais de Finanças{" "}
            <span className="text-muted">
              (de todas as suas contas e cartões, não só desta carteira: saldos e, nos últimos 12
              meses, quanto entrou e saiu por categoria. Aparecem os nomes das categorias, até os
              que você criou; os lançamentos e as descrições, não)
            </span>
          </span>
        </label>
        <label className="flex items-start gap-2.5 text-sm">
          <input
            type="checkbox"
            checked={report}
            onChange={(event) => setReport(event.target.checked)}
            className="accent-brand mt-0.5 size-4"
          />
          <span>
            Permitir que ela veja o relatório do mês{" "}
            <span className="text-muted">
              (o seu patrimônio no fim de cada um dos últimos 12 meses, os proventos do mês e as
              suas metas. Contas e gastos só entram se você também permitir os totais de Finanças)
            </span>
          </span>
        </label>
        <label className={LABEL}>
          Sua senha
          <PasswordInput
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            className={FIELD}
          />
        </label>
        {askCode && (
          <label className={LABEL}>
            Código do aplicativo autenticador
            <input
              inputMode="numeric"
              autoComplete="one-time-code"
              value={code}
              onChange={(event) => setCode(event.target.value)}
              className={FIELD}
            />
          </label>
        )}
        {message && (
          <p
            role={message.ok ? "status" : "alert"}
            className={`text-sm ${message.ok ? "" : "text-loss"}`}
          >
            {message.text}
          </p>
        )}
        <button type="submit" disabled={busy || !portfolio} className={`${PRIMARY} self-start`}>
          {busy ? "Compartilhando…" : "Compartilhar"}
        </button>
      </form>
    </section>
  );
}
