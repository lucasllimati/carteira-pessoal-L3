import type { Metadata } from "next";

import { ComingSoon } from "@/components/coming-soon";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Proventos" };

export default function ProventosPage() {
  return (
    <ComingSoon
      title="Proventos"
      summary="Dividendos, JCP e rendimentos de FIIs calculados a partir da sua posição na data-com."
      features={[
        "Recebidos e a receber, com data-com e data de pagamento",
        "Média mensal, total em 12 meses e histórico por ano",
        "Bruto, imposto retido e líquido por provento",
        "Yield on cost por ativo",
      ]}
      requirement="Depende de salvar a carteira (banco de dados) e de uma fonte de proventos anunciados."
    />
  );
}
