import { Hint } from "@/components/term-hint";

/**
 * O alto de todo gráfico: a legenda à esquerda e, à direita, o "?" com "como ler". O texto
 * nasce do próprio gráfico (o que é cada coluna, cor e traço), então não fica velho quando a
 * tela muda; `lines` são frases prontas.
 */
export function ChartHead({ lines, children }: { lines: string[]; children?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">{children}</div>
      <ChartHelp lines={lines} />
    </div>
  );
}

export function ChartHelp({ lines }: { lines: string[] }) {
  return (
    <Hint label="Como ler este gráfico" className="text-muted shrink-0 print:hidden">
      <span className="font-semibold">Como ler</span>
      {lines.map((line) => (
        <span key={line} className="mt-1.5 block">
          {line}
        </span>
      ))}
    </Hint>
  );
}

const POINT = "Toque ou passe o mouse para ver os valores; no teclado, use as setas.";
const PICK = "Toque num nome da legenda para esconder ou mostrar.";

type Series = { name: string; kind?: "bar" | "mark" };

export function columnHelp({
  columnName,
  series,
  diverging,
  stacked,
  signed = false,
  peak,
}: {
  columnName: string;
  series: Series[];
  diverging: boolean;
  stacked: boolean;
  signed?: boolean;
  /** A coluna mais alta, já escrita ("nov/26: R$ 120,00"). */
  peak: string | null;
}): string[] {
  const bars = series.filter((s) => s.kind !== "mark");
  const mark = series.find((s) => s.kind === "mark");
  return [
    signed
      ? `Cada coluna é um ${columnName.toLowerCase()}: acima da linha, ganho; abaixo, perda.`
      : `Cada coluna é um ${columnName.toLowerCase()}: quanto mais alta, maior o valor.`,
    ...(diverging && bars.length > 1
      ? [`${bars[0].name} sobe acima da linha; ${bars[1].name} desce abaixo dela.`]
      : []),
    ...(stacked && bars.length > 1 ? ["Cada cor é uma parte; juntas, dão o total."] : []),
    ...(mark ? [`O traço marca: ${mark.name}.`] : []),
    ...(peak ? [`Maior coluna: ${peak}.`] : []),
    ...(series.length > 1 ? [PICK] : []),
    POINT,
  ];
}

export const valueHelp = (names: { market: string; invested: string }): string[] => [
  `Uma linha é ${lower(names.market)}; a outra é ${lower(names.invested)}.`,
  "A faixa entre elas é a diferença: a primeira acima é ganho; abaixo, perda.",
  PICK,
  POINT,
];

export const investedHelp = (name: string): string[] => [`A linha é ${lower(name)}.`, POINT];

export const indexHelp = (percent: boolean, main: string | undefined): string[] => [
  percent
    ? "Todas as linhas começam em 0%: a mais alta no fim foi a que mais rendeu no período."
    : "Cada linha é um cenário, em dinheiro.",
  ...(main ? [`A linha mais grossa é: ${main}.`] : []),
  PICK,
  POINT,
];

export const curveHelp = (names: { curve: string; real: string }): string[] => [
  `A linha é ${lower(names.curve)}; as bolinhas são ${lower(names.real)}.`,
  "O eixo não começa no zero, para a diferença aparecer.",
  PICK,
  POINT,
];

export const TREEMAP_HELP = [
  "Cada bloco é um ativo: quanto maior o bloco, maior o peso na carteira.",
  "A cor é a classe. Os blocos pequenos demais para o nome estão na tabela embaixo.",
];

export const DAY_MAP_HELP = [
  "Cada bloco é um ativo: quanto maior o bloco, maior o peso na carteira.",
  "Verde subiu hoje e vermelho caiu; a cor fica mais forte até 3%. Cinza: parado ou sem cotação.",
];

export const DONUT_HELP = [
  "Cada fatia é uma parte do total, na mesma cor da lista ao lado.",
  "Toque ou passe o mouse numa fatia ou na lista para ver a parte no centro.",
];

/** "Valor de mercado" no meio da frase; siglas (CDI) ficam como estão. */
function lower(name: string): string {
  return /^[A-ZÀ-Ü][a-zà-ü]/.test(name) ? name[0].toLowerCase() + name.slice(1) : name;
}

/**
 * Quanto a coluna mudou contra a anterior ("+12,5%"). `null` quando não há base para comparar:
 * uma das duas zerada, ou o mês ou ano ainda em curso, que está pela metade.
 */
export function changeFrom(
  before: { size: number } | undefined,
  now: { key: string; size: number },
  today: string,
): string | null {
  if (!before || before.size <= 0 || now.size <= 0) return null;
  if (/^\d{4}(-\d{2})?$/.test(now.key) && today.startsWith(now.key)) return null;
  const pct = (now.size / before.size - 1) * 100;
  const text = new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
    signDisplay: "exceptZero",
  }).format(pct);
  return `${text}%`;
}
