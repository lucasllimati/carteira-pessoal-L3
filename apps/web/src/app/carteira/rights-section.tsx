"use client";

import { useState } from "react";

import { Fold } from "@/components/fold";
import { LoadError } from "@/components/load-error";
import { CARD, SECTION_TITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { RightsPosition } from "@/lib/api";
import { formatDate, formatMoney, formatPrice, formatQuantity } from "@/lib/format";
import { pick } from "@/lib/plural";
import { isOpen, rightsKindText, rightsMoveText, rightsOutcome, sortRights } from "@/lib/rights";

const TITLE = "Direitos e recibos de subscrição";
const TOGGLE =
  "text-brand focus-visible:outline-brand inline-flex min-h-11 items-center rounded-sm text-sm font-semibold hover:underline focus-visible:outline-2";

/**
 * Direitos e recibos de subscrição do extrato da B3 (ADR 0030): quantos a pessoa tem e o
 * que aconteceu com eles. Ficam fora da carteira (preço médio, alocação e imposto). Sem
 * nenhum, a seção não aparece. Com `mainTicker` (tela do ativo), só os ligados a esse papel.
 */
export function RightsSection({
  hidden,
  mainTicker = null,
}: {
  hidden: boolean;
  mainTicker?: string | null;
}) {
  const rights = useResource(api.listRights);
  const [showClosed, setShowClosed] = useState(false);

  if (rights.state.kind === "loading") return null;
  if (rights.state.kind === "error") {
    return <LoadError message={rights.state.message} onRetry={rights.reload} />;
  }
  const all = sortRights(
    mainTicker === null
      ? rights.state.data
      : rights.state.data.filter((item) => item.main_ticker === mainTicker),
  );
  if (all.length === 0) return null;
  const open = all.filter(isOpen);
  const closed = all.length - open.length;
  const shown = showClosed ? all : open;

  const count = open.length === 1 ? "1 em aberto" : `${open.length} em aberto`;
  const body = (
    <>
      <p className="text-muted text-sm">
        Vêm do extrato de Movimentação da B3 e ficam à parte: não entram no preço médio nem na
        alocação. A venda de direitos entra no imposto do mês (15%, operações comuns, sem a isenção
        das ações); a de recibos ainda não. Quando o recibo vira cota ou ação, a subscrição aparece
        no papel com o custo a informar em Lançamentos, Eventos.
      </p>
      {shown.length === 0 ? (
        <p className="text-muted text-sm">Nenhum em aberto.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {shown.map((position) => (
            <RightsItem key={position.ticker} position={position} hidden={hidden} />
          ))}
        </ul>
      )}
      {closed > 0 && (
        <button
          type="button"
          onClick={() => setShowClosed((value) => !value)}
          aria-expanded={showClosed}
          className={`${TOGGLE} self-start`}
        >
          {showClosed ? "Mostrar só os em aberto" : `Mostrar também os encerrados (${closed})`}
        </button>
      )}
    </>
  );
  // Em Posições, uma linha que abre; na tela do ativo, aberta.
  if (mainTicker === null) {
    return (
      <Fold id="direitos" title={TITLE} hint={count}>
        {body}
      </Fold>
    );
  }
  return (
    <section aria-labelledby="direitos" className="flex flex-col gap-3">
      <h2 id="direitos" className={`${SECTION_TITLE} flex items-baseline gap-2`}>
        {TITLE}
        <span className="text-muted font-sans text-sm font-normal">{count}</span>
      </h2>
      {body}
    </section>
  );
}

function RightsItem({ position, hidden }: { position: RightsPosition; hidden: boolean }) {
  return (
    <li className={`${CARD} flex flex-col gap-2`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className="font-semibold">
          {position.ticker}{" "}
          <span className="text-muted text-sm font-normal">· {rightsKindText(position)}</span>
        </p>
        <p className="text-sm tabular-nums">
          {isOpen(position) ? (
            <>
              <span className="font-semibold">{formatQuantity(position.quantity, hidden)}</span> em
              carteira
            </>
          ) : (
            <span className="text-muted">{rightsOutcome(position, hidden)}</span>
          )}
        </p>
      </div>
      {(position.bought !== null || position.sold !== null || position.sold_without_price) && (
        <p className="text-muted text-sm">
          {position.bought !== null && (
            <>Pago em compras de direitos: {formatMoney(position.bought, "BRL", hidden)}. </>
          )}
          {position.sold !== null && (
            <>Recebido nas vendas: {formatMoney(position.sold, "BRL", hidden)}. </>
          )}
          {position.sold_without_price &&
            "Há venda sem preço no extrato: sem o valor, ela fica fora do imposto. "}
          {(position.sold !== null || position.sold_without_price) &&
            (position.kind === "right"
              ? "A venda entra no imposto do mês (15%; o direito recebido custa zero)."
              : "A venda de recibos ainda não entra no imposto.")}
        </p>
      )}
      <details className="text-sm">
        <summary className="text-brand cursor-pointer font-semibold">
          Ver {pick(position.moves.length, "o movimento", `os ${position.moves.length} movimentos`)}
        </summary>
        <ul className="mt-2 flex flex-col gap-1">
          {position.moves.map((move, index) => (
            <li
              key={`${move.day}-${move.kind}-${index}`}
              className="flex flex-wrap gap-x-2 tabular-nums"
            >
              <span>{formatDate(move.day)}</span>
              <span>· {rightsMoveText(move)}</span>
              <span>· {formatQuantity(move.quantity, hidden)}</span>
              {move.unit_price !== null && (
                <span>· {hidden ? "••••" : formatPrice(move.unit_price, "BRL")} cada</span>
              )}
            </li>
          ))}
          {position.converted_on && !position.moves.some((m) => m.kind === "converted") && (
            <li className="text-muted">
              Convertido em {position.main_ticker ?? "papel"} em {formatDate(position.converted_on)}
            </li>
          )}
        </ul>
      </details>
    </li>
  );
}
