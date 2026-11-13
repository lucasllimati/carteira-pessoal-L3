import type { Metadata } from "next";

import { ComingSoon } from "@/components/coming-soon";

export const metadata: Metadata = { title: "Finanças" };

export default function FinancasPage() {
  return (
    <ComingSoon
      title="Finanças"
      summary="Contas, cartões e gastos do dia a dia junto com os investimentos."
      features={[
        "Importação de extratos OFX dos bancos",
        "Categorização automática dos gastos, aprendendo com suas correções",
        "Orçamento mensal por categoria e fluxo de caixa",
        "Patrimônio líquido: contas + investimentos − dívidas",
      ]}
      requirement="Vem depois de salvar a carteira e do login."
    />
  );
}
