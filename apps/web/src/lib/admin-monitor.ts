/** Textos e contas da central da Administração (ADR 0050). Sem chamada à API: testável. */
import type { AdminJob, AdminMonitor, AdminRoute, AdminSource } from "./api";
import { type Check, when } from "./admin";
import { count } from "./plural";

const decimal = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const HOUR = 60 * 60 * 1000;
const SLOW_MS = 3000;
const MIN_SAMPLES = 5; // um pedido lento sozinho (o primeiro do dia) não é um padrão
const LOW_DISK = 5 * 1024 ** 3;

export function bytes(value: number): string {
  if (value >= 1024 ** 3) return `${decimal.format(value / 1024 ** 3)} GB`;
  if (value >= 1024 ** 2) return `${decimal.format(value / 1024 ** 2)} MB`;
  return `${decimal.format(value / 1024)} KB`;
}

export const milliseconds = (value: number): string =>
  value >= 1000 ? `${decimal.format(value / 1000)} s` : `${value} ms`;

/** "3 dias e 4 h", "2 h e 10 min", "5 min". */
export function uptime(startedAt: string, now: string): string {
  const minutes = Math.max(0, Math.floor((Date.parse(now) - Date.parse(startedAt)) / 60_000));
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  if (days > 0) return hours > 0 ? `${count(days, "dia")} e ${hours} h` : count(days, "dia");
  return hours > 0 ? `${hours} h e ${minutes % 60} min` : `${minutes} min`;
}

const SOURCE_NAMES: [suffix: string, name: string][] = [
  ["b3.com.br", "B3 (proventos, eventos e cadastro)"],
  ["finance.yahoo.com", "Yahoo Finance (cotações)"],
  ["bcb.gov.br", "Banco Central (CDI, IPCA e dólar)"],
  ["cvm.gov.br", "CVM (fundos e balanços)"],
  ["tesourotransparente.gov.br", "Tesouro (preços dos títulos)"],
  ["pluggy.ai", "Pluggy (Open Finance)"],
  ["googleapis.com", "Avisos no celular (Google)"],
  ["push.apple.com", "Avisos no celular (Apple)"],
  ["push.services.mozilla.com", "Avisos no celular (Firefox)"],
];
export const sourceName = (host: string): string =>
  SOURCE_NAMES.find(([suffix]) => host === suffix || host.endsWith(`.${suffix}`))?.[1] ?? host;

/** Está fora quando a última tentativa falhou. */
export const isDown = (source: AdminSource): boolean =>
  source.last_failure_at !== null &&
  (source.last_ok_at === null || source.last_failure_at > source.last_ok_at);

const FAILURES: Record<string, string> = {
  ReadTimeout: "demorou demais",
  ConnectTimeout: "demorou demais",
  PoolTimeout: "muitos pedidos ao mesmo tempo",
  ConnectError: "sem conexão",
  RemoteProtocolError: "a conexão caiu",
  ReadError: "a conexão caiu",
  "401": "acesso recusado",
  "403": "acesso recusado",
  "429": "pedidos demais, espere um pouco",
};
export const failureText = (failure: string | null): string =>
  failure === null ? "" : (FAILURES[failure] ?? `erro ${failure}`);

export const JOB_NAMES: Record<string, string> = {
  cleanup: "Limpeza de acessos vencidos e da lixeira",
  notices: "Avisos no celular",
  backup: "Backup do dia",
};

export function jobText(job: AdminJob): string {
  if (job.running) return "Rodando agora.";
  if (!job.last_finished_at) return "Ainda não rodou.";
  const at = when(job.last_finished_at);
  return job.failed_with ? `Falhou em ${at} (${job.failed_with}).` : `Conferida em ${at}.`;
}

export type RouteOrder = "count" | "slow" | "failed";
const ORDER: Record<RouteOrder, (r: AdminRoute) => number> = {
  count: (r) => r.count,
  slow: (r) => r.slow_ms,
  failed: (r) => r.failed * 1_000_000 + r.refused,
};
export const sortRoutes = (routes: readonly AdminRoute[], by: RouteOrder): AdminRoute[] =>
  [...routes].sort((a, b) => ORDER[by](b) - ORDER[by](a) || a.route.localeCompare(b.route));

export function totals(monitor: Pick<AdminMonitor, "routes">) {
  const sum = (pick: (r: AdminRoute) => number) =>
    monitor.routes.reduce((total, route) => total + pick(route), 0);
  return {
    count: sum((r) => r.count),
    refused: sum((r) => r.refused),
    failed: sum((r) => r.failed),
  };
}

/** O funcionamento como itens certos ou a resolver, no mesmo formato da saúde do servidor. */
export function monitorChecks(monitor: AdminMonitor): Check[] {
  const now = Date.parse(monitor.now);
  const errors = monitor.errors.filter((e) => now - Date.parse(e.at) < 24 * HOUR).length;
  const down = monitor.sources.filter(isDown);
  const jobs = monitor.jobs.filter((job) => job.failed_with !== null);
  const slow = sortRoutes(monitor.routes, "slow").filter(
    (r) => r.count >= MIN_SAMPLES && r.slow_ms >= SLOW_MS,
  );
  const { database: db } = monitor;
  return [
    {
      label: "Erros da API",
      ok: errors === 0,
      detail:
        errors === 0
          ? "Nenhum nas últimas 24 horas."
          : `${count(errors, "erro")} nas últimas 24 horas. Veja em Requisições.`,
    },
    {
      label: "Velocidade",
      ok: slow.length === 0,
      detail:
        slow.length === 0
          ? "Nenhuma consulta lenta com frequência."
          : `${count(slow.length, "consulta lenta", "consultas lentas")}. A pior: ${slow[0].route} (${milliseconds(slow[0].slow_ms)}).`,
    },
    {
      label: "Fontes externas",
      ok: down.length === 0,
      detail:
        monitor.sources.length === 0
          ? "Nenhuma consultada desde que o app abriu."
          : down.length === 0
            ? "Todas responderam na última consulta."
            : `Sem resposta: ${down.map((s) => sourceName(s.host)).join(", ")}.`,
    },
    {
      label: "Tarefas automáticas",
      ok: jobs.length === 0,
      detail:
        jobs.length === 0
          ? "Sem falhas."
          : `Falhou: ${jobs.map((job) => JOB_NAMES[job.name] ?? job.name).join(", ")}.`,
    },
    {
      label: "Espaço em disco",
      ok: monitor.disk_free_bytes >= LOW_DISK,
      detail: `${bytes(monitor.disk_free_bytes)} livres de ${bytes(monitor.disk_total_bytes)}.`,
    },
    {
      label: "Conexões do banco",
      ok: db.connections < db.max_connections * 0.8,
      detail: `${db.connections} de ${db.max_connections} em uso.`,
    },
  ];
}
