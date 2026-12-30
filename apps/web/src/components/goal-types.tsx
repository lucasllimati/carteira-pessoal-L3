import Link from "next/link";

const TYPES = [
  {
    name: "Patrimônio líquido",
    href: "/patrimonio",
    use: "Quanto você quer ter no total, somando contas e investimentos.",
    example: "chegar a R$ 100.000,00 até dezembro de 2030.",
  },
  {
    name: "Renda passiva por mês",
    href: "/patrimonio",
    use: "Quanto você quer receber de proventos por mês, em média.",
    example: "receber R$ 500,00 por mês.",
  },
  {
    name: "Objetivo com nome",
    href: "/objetivos",
    use: "Dinheiro separado para uma coisa só, com prazo.",
    example: "juntar R$ 12.000,00 para uma viagem em 12 meses: R$ 1.000,00 por mês.",
  },
  {
    name: "Limite de gasto",
    href: "/objetivos",
    use: "Quanto você quer gastar por mês, em média, numa categoria.",
    example: "gastar até R$ 600,00 por mês com restaurante.",
  },
  {
    name: "Meta de um ativo",
    href: "/metas",
    use: "Quantas cotas (ou quanto em dinheiro) você quer ter de um ativo.",
    example:
      "o número mágico. Se a cota custa R$ 100,00 e paga R$ 1,00 por mês, com 100 cotas o rendimento do mês compra mais uma.",
  },
];

/** "Qual meta usar?": os tipos de meta, cada um com um exemplo (valores inventados). */
export function GoalTypes() {
  return (
    <details className="text-sm">
      <summary className="text-brand focus-visible:outline-brand cursor-pointer rounded-sm font-medium focus-visible:outline-2 focus-visible:outline-offset-2">
        Qual meta usar?
      </summary>
      <dl className="bg-mist mt-2 grid gap-4 rounded-2xl p-4 sm:grid-cols-2">
        {TYPES.map((type) => (
          <div key={type.name}>
            <dt className="font-semibold">
              <Link href={type.href} className="text-brand hover:underline">
                {type.name}
              </Link>
            </dt>
            <dd className="text-muted">
              {type.use} Exemplo: {type.example}
            </dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
