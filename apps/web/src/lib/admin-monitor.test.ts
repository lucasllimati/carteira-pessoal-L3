import { describe, expect, it } from "vitest";

import {
  bytes,
  failureText,
  isDown,
  jobText,
  milliseconds,
  monitorChecks,
  sortRoutes,
  sourceName,
  totals,
  uptime,
} from "./admin-monitor";
import type { AdminMonitor, AdminRoute, AdminSource } from "./api";

const NOW = "2026-12-28T12:00:00Z";
const route = (change: Partial<AdminRoute>): AdminRoute => ({
  method: "GET",
  route: "/trades",
  count: 10,
  refused: 0,
  failed: 0,
  typical_ms: 20,
  slow_ms: 40,
  slowest_ms: 60,
  last_at: NOW,
  ...change,
});
const source = (change: Partial<AdminSource>): AdminSource => ({
  host: "sistemaswebb3-listados.b3.com.br",
  ok: 1,
  failed: 0,
  average_ms: 100,
  last_ok_at: "2026-12-28T11:00:00Z",
  last_failure_at: null,
  last_failure: null,
  ...change,
});
const MONITOR: AdminMonitor = {
  now: NOW,
  started_at: "2026-12-28T09:50:00Z",
  python: "3.12.8",
  commit: "abcdef12",
  updated_at: "2026-12-27T12:00:00Z",
  disk_free_bytes: 50 * 1024 ** 3,
  disk_total_bytes: 500 * 1024 ** 3,
  routes: [route({})],
  errors: [],
  hours: [],
  sources: [source({})],
  jobs: [],
  database: { version: "17.2", size_bytes: 1, connections: 5, max_connections: 100, tables: [] },
};

describe("central da Administração", () => {
  it("tamanhos e tempos em português", () => {
    expect(bytes(1536)).toBe("1,5 KB");
    expect(bytes(2.5 * 1024 ** 3)).toBe("2,5 GB");
    expect(milliseconds(1500)).toBe("1,5 s");
    expect(uptime("2026-12-28T09:50:00Z", NOW)).toBe("2 h e 10 min");
    expect(uptime("2026-12-25T12:00:00Z", NOW)).toBe("3 dias");
  });

  it("a fonte está fora só quando a última tentativa falhou", () => {
    const failure = { last_failure: "ReadTimeout", failed: 1 };
    expect(isDown(source({ ...failure, last_failure_at: "2026-12-28T10:00:00Z" }))).toBe(false);
    expect(isDown(source({ ...failure, last_failure_at: "2026-12-28T11:30:00Z" }))).toBe(true);
    expect(isDown(source({ ...failure, last_ok_at: null, last_failure_at: NOW }))).toBe(true);
    expect(failureText("ReadTimeout")).toBe("demorou demais");
    expect(failureText("503")).toBe("erro 503");
  });

  it("o nome vem do fim do endereço, e um parecido não passa por ele", () => {
    expect(sourceName("query1.finance.yahoo.com")).toContain("Yahoo");
    expect(sourceName("falsob3.com.br")).toBe("falsob3.com.br");
  });

  it("tudo certo", () => {
    expect(monitorChecks(MONITOR).filter((check) => !check.ok)).toEqual([]);
  });

  it("aponta erro recente, lentidão repetida, fonte fora, tarefa que falhou e disco cheio", () => {
    const old = { at: "2026-12-26T12:00:00Z", method: "GET", route: "/a", status: 500, kind: null };
    const found = monitorChecks({
      ...MONITOR,
      disk_free_bytes: 1024 ** 3,
      errors: [{ ...old, at: "2026-12-28T11:00:00Z" }, old],
      routes: [route({ slow_ms: 4000 }), route({ route: "/uma", count: 1, slow_ms: 9000 })],
      sources: [source({ last_failure_at: NOW, last_failure: "503" })],
      jobs: [
        {
          name: "backup",
          every_seconds: 1800,
          running: false,
          last_started_at: NOW,
          last_finished_at: NOW,
          failed_with: "OSError",
        },
      ],
    });
    const wrong = found.filter((check) => !check.ok);
    expect(wrong.map((check) => check.label)).toEqual([
      "Erros da API",
      "Velocidade",
      "Fontes externas",
      "Tarefas automáticas",
      "Espaço em disco",
    ]);
    expect(wrong[0].detail).toContain("1 erro ");
    expect(wrong[1].detail).toContain("/trades");
  });

  it("ordena e soma as consultas", () => {
    const routes = [route({ count: 1, failed: 1 }), route({ route: "/b", count: 9, slow_ms: 99 })];
    expect(sortRoutes(routes, "count")[0].route).toBe("/b");
    expect(sortRoutes(routes, "failed")[0].route).toBe("/trades");
    expect(totals({ routes })).toEqual({ count: 10, refused: 0, failed: 1 });
    expect(
      jobText({
        name: "x",
        every_seconds: 1,
        running: false,
        last_started_at: null,
        last_finished_at: null,
        failed_with: null,
      }),
    ).toBe("Ainda não rodou.");
  });
});
