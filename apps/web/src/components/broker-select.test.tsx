import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TradeItem } from "@/lib/api";

import { BrokerSelect } from "./broker-select";

const trade = (institution: string | null) => ({ institution }) as TradeItem;

function render(props: Partial<React.ComponentProps<typeof BrokerSelect>> = {}) {
  return renderToStaticMarkup(
    <BrokerSelect
      label="Corretora"
      empty="Não informada"
      value=""
      onChange={() => undefined}
      {...props}
    />,
  );
}

describe("BrokerSelect", () => {
  it("as que a pessoa já usa vêm antes das conhecidas, cada uma uma vez", () => {
    const html = render({ trades: [trade("XP"), trade("Corretora da Ana"), trade("XP")] });
    expect(html.indexOf(">XP<")).toBeLessThan(html.indexOf(">Corretora da Ana<"));
    expect(html.indexOf(">Corretora da Ana<")).toBeLessThan(html.indexOf(">Avenue<"));
    expect(html.match(/>XP</g)).toHaveLength(1);
  });

  it("sem corretora, a opção vazia fica escolhida; e sempre dá para pôr outra", () => {
    const html = render();
    expect(html).toContain('<option value="none" selected="">Não informada</option>');
    expect(html).toContain("Outra…");
    expect(html).not.toContain("Que você já usa");
    expect(html).not.toContain("<input");
  });

  it("a corretora salva que não está na lista continua escolhida", () => {
    expect(render({ value: "Banco da Praça" })).toContain(
      '<option value="=Banco da Praça" selected="">',
    );
  });
});
