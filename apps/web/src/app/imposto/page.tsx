import type { Metadata } from "next";

import { ComingSoon } from "@/components/coming-soon";

// Só aparece com sessão (a moldura mostra login/indisponível no lugar): validação de
// navegação instantânea do Next não se aplica a páginas protegidas por login.
export const instant = false;

export const metadata: Metadata = { title: "Imposto de renda" };

export default function ImpostoPage() {
  return (
    <ComingSoon
      title="Imposto de renda"
      summary="Apuração mensal das vendas, DARF e relatório anual para a declaração."
      features={[
        "Resultado por categoria: ações, FIIs, ETFs, BDRs e exterior",
        "Isenção de vendas de ações até o limite mensal e prejuízo a compensar",
        "DARF com código, vencimento e valor",
        "Bens e Direitos em 31/12 com a descrição pronta para copiar",
      ]}
      requirement="Cada regra será validada na fonte oficial antes de entrar no cálculo. Sempre confira com um contador."
    />
  );
}
