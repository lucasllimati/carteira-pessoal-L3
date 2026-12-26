import { describe, expect, it } from "vitest";

import { COMMON_CATEGORIES, categoryOptions, sameCategory } from "./asset-category";

const items = [{ category: "Tecnologia" }, { category: null }, { category: "dividendos" }, {}];

describe("categorias dos ativos", () => {
  it("lista as da pessoa primeiro e não repete uma comum que ela já usa", () => {
    const options = categoryOptions(items);

    expect(options.slice(0, 2)).toEqual(["dividendos", "Tecnologia"]);
    expect(options).not.toContain("Dividendos");
    expect(options).toHaveLength(COMMON_CATEGORIES.length + 1);
  });

  it("usa o nome que já existe quando só mudam as maiúsculas ou os espaços", () => {
    expect(sameCategory("  tecnologia ", items)).toBe("Tecnologia");
    expect(sameCategory("Reserva  em dólar", items)).toBe("Reserva em dólar");
    expect(sameCategory("", items)).toBe("");
  });
});
