import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TradeItem } from "@/lib/api";
import { assetBrokers } from "@/lib/brokers";

import { BrokerField } from "./asset-profile-form";

const trades = (...names: (string | null)[]) =>
  names.map((institution, at) => ({ id: `t${at}`, ticker: "MXRF11", institution }) as TradeItem);

function render(
  saved: TradeItem[],
  props: Partial<React.ComponentProps<typeof BrokerField>> = {},
): string {
  return renderToStaticMarkup(
    <BrokerField
      ticker="MXRF11"
      own={assetBrokers(saved, "MXRF11")}
      trades={saved}
      broker={null}
      onBroker={() => undefined}
      onlyMissing={false}
      onOnlyMissing={() => undefined}
      {...props}
    />,
  );
}

describe("Corretora no cadastro do ativo", () => {
  it("todos na mesma: ela aparece escolhida e nada muda ao salvar", () => {
    const html = render(trades("XP", "XP"));
    expect(html).toContain('<option value="=XP" selected="">');
    expect(html).toContain("Vale para todas as compras e vendas deste ativo");
    expect(html).not.toContain("Ao salvar");
  });

  it("sem corretora nenhuma, a escolhida vai para todos, sem aviso de troca", () => {
    const html = render(trades(null, null, null), { broker: "Inter" });
    expect(html).toContain("Ao salvar, Inter vai para 3 lançamentos de MXRF11.");
    expect(html).not.toContain("no lugar de");
    expect(html).not.toContain("checkbox");
  });

  it("com corretoras diferentes, começa sem mexer e diz quais são", () => {
    const html = render(trades("XP", "Inter", null));
    expect(html).toMatch(/selected="">Manter como está \(Inter, XP e sem corretora\)/);
  });

  it("avisa o que será trocado e deixa preencher só os vazios", () => {
    const saved = trades("XP", "Inter", null);
    const all = render(saved, { broker: "Inter" });
    expect(all).toContain("Ao salvar, Inter vai para 3 lançamentos de MXRF11, no lugar de XP.");
    expect(all).toContain("Só nos que estão sem corretora (1)");

    const some = render(saved, { broker: "Inter", onlyMissing: true });
    expect(some).toContain("Ao salvar, Inter vai para 1 lançamento de MXRF11.");
  });
});
