import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PhoneDevice } from "@/lib/api";

import { NoticesForm } from "./phone-notices-card";

const device = (id: string, label: string): PhoneDevice => ({
  id,
  label,
  prices: false,
  created_at: "2026-12-26T12:00:00Z",
  fingerprint: `print-${id}`,
});
const html = (devices: PhoneDevice[], here: string | null) =>
  renderToStaticMarkup(
    <NoticesForm
      public_key="k"
      details={false}
      dollar_below={null}
      devices={devices}
      here={here}
      reload={async () => {}}
    />,
  );

describe("NoticesForm", () => {
  it("desligado, oferece ligar e diz o que sai do computador", () => {
    const text = html([], null);
    expect(text).toContain("Ligar os avisos");
    expect(text).toContain("só os códigos dos seus ativos e dos acompanhados vão à B3 e ao Yahoo");
    expect(text).not.toContain("Desligar");
  });

  it("ligado aqui, separa este aparelho dos outros", () => {
    const text = html(
      [device("1", "Chrome no Android"), device("2", "Edge no Windows")],
      "print-1",
    );
    expect(text).toContain("Desligar neste aparelho");
    expect(text).toContain("Desligar os avisos em Edge no Windows");
    expect(text).not.toContain("Chrome no Android");
  });
});
