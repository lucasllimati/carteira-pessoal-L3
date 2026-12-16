import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Limits } from "@/lib/concentration";

import { RiskProfilePicker } from "./risk-profile-picker";

const html = (limits: Limits, previous: Limits | null = null) =>
  renderToStaticMarkup(
    <RiskProfilePicker limits={limits} previous={previous} onChoose={() => {}} onUndo={() => {}} />,
  );

describe("RiskProfilePicker", () => {
  it("mostra os três perfis com os limites de cada um e nenhum marcado sem limite", () => {
    const page = html({ asset: null, class: null });

    for (const text of ["Conservador", "Moderado", "Arrojado", "5% por ativo", "70% por classe"])
      expect(page).toContain(text);
    expect(page).not.toContain('aria-pressed="true"');
    expect(page).not.toContain("Desfazer");
  });

  it("diz que é ponto de partida e não recomendação", () => {
    expect(html({ asset: null, class: null })).toContain("não uma recomendação");
  });

  it("marca o perfil em uso e oferece desfazer depois da troca", () => {
    const page = html({ asset: "10", class: "50" }, { asset: "12", class: null });

    expect(page.match(/aria-pressed="true"/g)).toHaveLength(1);
    expect(page).toContain("Desfazer");
  });
});
