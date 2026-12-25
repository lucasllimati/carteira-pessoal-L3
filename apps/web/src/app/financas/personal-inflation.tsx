import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { PersonalInflation } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatMoney, formatMonthLong, isNegative, toChartNumber } from "@/lib/format";

const SHOWN = 6;

/** "7,8%" sem sinal, para dizer "subiu" ou "caiu" em palavras. */
const size = (pct: string) => `${pct.replace("-", "").replace(".", ",")}%`;
const isZero = (pct: string) => toChartNumber(pct) === 0;

/** Quanto o gasto mudou, em uma frase, e como ficou perto da inflação oficial. */
export function inflationText(pct: string, ipca: string | null): string {
  const own = isZero(pct)
    ? "Seu gasto ficou igual"
    : `Seu gasto ${isNegative(pct) ? "caiu" : "subiu"} ${size(pct)}`;
  if (ipca === null) return `${own}.`;
  const prices = isZero(ipca)
    ? "os preços do país ficaram iguais"
    : `os preços do país ${isNegative(ipca) ? "caíram" : "subiram"} ${size(ipca)}`;
  return `${own}; ${prices} (IPCA).`;
}

/**
 * Inflação pessoal (ideia B5): o gasto dos últimos 12 meses contra os 12 anteriores, no total e
 * por categoria, com o IPCA na mesma conta. Oculto, nem as porcentagens aparecem.
 */
export function PersonalInflationCard({
  data,
  categories,
  hidden,
}: {
  data: PersonalInflation | null;
  categories: FinanceCategory[];
  hidden: boolean;
}) {
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby="fin-inflation" className={CARD}>
      <div>
        <h2 id="fin-inflation" className={CARD_TITLE}>
          Sua inflação
        </h2>
        <p className={SUBTITLE}>
          {data
            ? `Gasto de ${formatMonthLong(data.first)} a ${formatMonthLong(data.last)}, contra os 12 meses anteriores.`
            : "Seu gasto subiu mais do que os preços do país?"}
        </p>
      </div>
      {!data ? (
        <p className="text-muted text-sm">
          Para comparar, são precisos 24 meses seguidos com gastos lançados. Importar extratos
          antigos resolve.
        </p>
      ) : (
        <>
          {!hidden && <p className="font-medium">{inflationText(data.pct, data.ipca_pct)}</p>}
          <table className="w-full text-sm tabular-nums">
            <caption className="sr-only">Gasto por categoria em cada período, em reais</caption>
            <thead className="text-muted">
              <tr>
                <td />
                <th scope="col" className="py-1 pl-2 text-right font-medium">
                  Antes
                </th>
                <th scope="col" className="py-1 pl-2 text-right font-medium">
                  Agora
                </th>
                <th scope="col" className="py-1 pl-2 text-right font-medium">
                  Mudou
                </th>
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {[
                { key: "total", name: "Total", ...data },
                ...data.categories.slice(0, SHOWN).map((c) => ({
                  key: c.category_id ?? "none",
                  name:
                    c.category_id === null
                      ? "Sem categoria"
                      : (names.get(c.category_id) ?? "Categoria"),
                  before: c.before,
                  now: c.now,
                  pct: c.pct,
                })),
              ].map((row) => (
                <tr key={row.key} className={row.key === "total" ? "font-semibold" : ""}>
                  <th scope="row" className="py-2 text-left font-medium">
                    {row.name}
                  </th>
                  <td className="py-2 pl-2 text-right">{money(row.before)}</td>
                  <td className="py-2 pl-2 text-right">{money(row.now)}</td>
                  <td className="py-2 pl-2 text-right whitespace-nowrap">
                    {hidden ? "•••" : row.pct === null ? "novo" : changeOf(row.pct)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.categories.length > SHOWN && (
            <p className="text-muted text-xs">
              As {SHOWN} categorias que mais mudaram em dinheiro.
            </p>
          )}
          <details className="text-muted text-sm">
            <summary className="cursor-pointer font-medium">Como é calculado</summary>
            <p className="mt-2 max-w-prose">
              É a mudança do seu gasto, não só dos preços: comprar mais também aumenta. O IPCA aqui
              compara a média dos preços nos mesmos dois períodos; por isso difere do &ldquo;IPCA de
              12 meses&rdquo; das notícias.
            </p>
          </details>
        </>
      )}
    </section>
  );
}

function changeOf(pct: string): string {
  if (isZero(pct)) return "igual";
  return `${isNegative(pct) ? "▼ −" : "▲ +"}${size(pct)}`;
}
