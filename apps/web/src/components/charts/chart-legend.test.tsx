import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ChartLegend, nextOff } from "./chart-legend";

const item = (key: string) => ({ key, name: key, mark: null });
const all = { isOn: () => true, toggle: () => undefined };

describe("nextOff", () => {
  const keys = ["a", "b"];
  it("esconde e mostra de novo", () => {
    const off = nextOff(keys, new Set(), "a");
    expect([...off]).toEqual(["a"]);
    expect([...nextOff(keys, off, "a")]).toEqual([]);
  });
  it("esconder a última traz todas de volta", () => {
    expect([...nextOff(keys, new Set(["a"]), "b")]).toEqual([]);
  });
});

describe("ChartLegend", () => {
  it("com duas séries, cada nome é um botão que diz se está à vista", () => {
    const html = renderToStaticMarkup(
      <ChartLegend
        items={[item("a"), item("b")]}
        legend={{ ...all, isOn: (key) => key === "a" }}
      />,
    );
    expect(html.match(/<button/g)).toHaveLength(2);
    expect(html).toContain('aria-pressed="true"');
    expect(html).toContain('aria-pressed="false"');
  });
  it("com uma série só, não há o que esconder", () => {
    expect(renderToStaticMarkup(<ChartLegend items={[item("a")]} legend={all} />)).not.toContain(
      "<button",
    );
  });
});
