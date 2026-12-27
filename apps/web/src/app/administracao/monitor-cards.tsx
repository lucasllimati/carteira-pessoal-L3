"use client";

import { useState } from "react";

import { Card, CardHeader } from "@/components/card";
import { ColumnChart } from "@/components/charts/column-chart";
import { BTN_SECONDARY, KPI_2, KPI_LABEL, TILE } from "@/components/ui";
import { when } from "@/lib/admin";
import {
  bytes,
  failureText,
  isDown,
  JOB_NAMES,
  jobText,
  milliseconds,
  monitorChecks,
  type RouteOrder,
  sortRoutes,
  sourceName,
  totals,
  uptime,
} from "@/lib/admin-monitor";
import * as api from "@/lib/api";
import { count } from "@/lib/plural";

import { CheckList } from "./health-card";
import { Result } from "./secret-link";
import { useAdminAction } from "./use-admin-action";

const FIRST = 15;
const hour = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" });
const integer = new Intl.NumberFormat("pt-BR");
type Props = { monitor: api.AdminMonitor };
type ActionProps = Props & { onLocked: () => void; onChanged: () => Promise<void> };

/** Funcionamento agora: o que está certo, há quanto tempo o app está aberto e a versão. */
export function StatusCard({ monitor }: Props) {
  return (
    <Card labelledBy="funcionamento">
      <CardHeader
        id="funcionamento"
        title="Funcionamento"
        subtitle={`Aberto há ${uptime(monitor.started_at, monitor.now)}. Os números contam desde então: fechar o app zera.`}
      />
      <CheckList checks={monitorChecks(monitor)} />
      <p className="text-muted text-xs">
        {monitor.commit &&
          `Versão do código ${monitor.commit}${monitor.updated_at ? `, atualizada em ${when(monitor.updated_at)}` : ""} · `}
        Python {monitor.python} · PostgreSQL {monitor.database.version}
      </p>
    </Card>
  );
}

export function DatabaseCard({ monitor }: Props) {
  const { database } = monitor;
  return (
    <Card labelledBy="banco">
      <CardHeader
        id="banco"
        title="Banco de dados"
        subtitle={`${bytes(database.size_bytes)} ao todo. As maiores tabelas:`}
      />
      <ul className="divide-line flex flex-col divide-y text-sm">
        {database.tables.map((table) => (
          <li key={table.name} className="flex justify-between gap-4 py-2">
            <span className="min-w-0 break-all">{table.name}</span>
            <span className="text-muted shrink-0 tabular-nums">{bytes(table.bytes)}</span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

/** Os pedidos por hora, com os erros empilhados na outra cor. */
function HoursChart({ hours }: { hours: api.AdminMonitor["hours"] }) {
  return (
    <ColumnChart
      heightClass="h-40"
      stacked
      columnName="Hora"
      ariaLabel="Pedidos por hora nas últimas 24 horas"
      series={[
        { name: "Pedidos sem erro", colorClass: "bg-series-1" },
        { name: "Erros", colorClass: "bg-loss" },
      ]}
      formatTick={(value) => integer.format(Math.round(value))}
      columns={hours.map((h) => ({
        key: h.start,
        label: hour.format(new Date(h.start)),
        title: when(h.start),
        values: [h.count - h.failed, h.failed],
        texts: [integer.format(h.count - h.failed), integer.format(h.failed)],
      }))}
    />
  );
}

const ORDERS: { value: RouteOrder; label: string }[] = [
  { value: "count", label: "Mais usadas" },
  { value: "slow", label: "Mais lentas" },
  { value: "failed", label: "Com mais erros" },
];

export function RequestsCard({ monitor }: Props) {
  const [order, setOrder] = useState<RouteOrder>("count");
  const [all, setAll] = useState(false);
  const sum = totals(monitor);
  const sorted = sortRoutes(monitor.routes, order);
  return (
    <Card labelledBy="requisicoes">
      <CardHeader
        id="requisicoes"
        title="Requisições"
        subtitle="Cada tela faz vários pedidos à API. Recusado é resposta normal, como senha errada; erro é defeito do servidor."
      />
      <dl className="grid gap-3 sm:grid-cols-3">
        {[
          ["Pedidos", sum.count],
          ["Recusados", sum.refused],
          ["Erros", sum.failed],
        ].map(([label, value]) => (
          <div key={label} className={`${TILE} bg-mist`}>
            <dt className={KPI_LABEL}>{label}</dt>
            <dd className={KPI_2}>{integer.format(Number(value))}</dd>
          </div>
        ))}
      </dl>
      {monitor.hours.length > 0 && <HoursChart hours={monitor.hours} />}
      <div role="group" aria-label="Ordenar as consultas" className="flex flex-wrap gap-2">
        {ORDERS.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={order === option.value}
            onClick={() => setOrder(option.value)}
            className={`${BTN_SECONDARY} ${order === option.value ? "bg-mist" : ""}`}
          >
            {option.label}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Consultas da API">
        <table className="w-full min-w-[36rem] text-left text-sm">
          <thead className="text-muted">
            <tr>
              <th scope="col" className="py-2 pr-4 font-medium">
                Consulta
              </th>
              {["Pedidos", "Recusados", "Erros", "Tempo comum", "Tempo lento"].map((title) => (
                <th key={title} scope="col" className="py-2 pl-4 text-right font-medium">
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y tabular-nums">
            {(all ? sorted : sorted.slice(0, FIRST)).map((r) => (
              <tr key={`${r.method} ${r.route}`}>
                <th scope="row" className="py-2 pr-4 font-normal break-all">
                  <span className="text-muted">{r.method}</span> {r.route}
                </th>
                <td className="py-2 pl-4 text-right">{integer.format(r.count)}</td>
                <td className="py-2 pl-4 text-right">{integer.format(r.refused)}</td>
                <td className={`py-2 pl-4 text-right ${r.failed > 0 ? "text-loss" : ""}`}>
                  {integer.format(r.failed)}
                </td>
                <td className="py-2 pl-4 text-right">{milliseconds(r.typical_ms)}</td>
                <td className="py-2 pl-4 text-right">{milliseconds(r.slow_ms)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-muted text-xs">
        Tempo comum: metade dos pedidos foi mais rápida. Tempo lento: 95% foram mais rápidos.
      </p>
      {sorted.length > FIRST && !all && (
        <button
          type="button"
          onClick={() => setAll(true)}
          className={`${BTN_SECONDARY} self-start`}
        >
          Mostrar as {sorted.length}
        </button>
      )}
    </Card>
  );
}

export function ErrorsCard({ monitor }: Props) {
  return (
    <Card labelledBy="erros">
      <CardHeader
        id="erros"
        title="Últimos erros"
        subtitle="Só o endereço e o tipo do erro, sem dado de ninguém."
      />
      {monitor.errors.length === 0 ? (
        <p className="text-muted text-sm">Nenhum erro desde que o app abriu.</p>
      ) : (
        <ul className="divide-line flex flex-col divide-y text-sm">
          {monitor.errors.map((error, index) => (
            <li
              key={`${error.at}-${index}`}
              className="flex flex-wrap items-baseline justify-between gap-x-4 py-2.5"
            >
              <span className="min-w-0 break-all">
                <span className="text-loss font-medium">{error.status}</span> {error.method}{" "}
                {error.route}
                {error.kind && <span className="text-muted block">{error.kind}</span>}
              </span>
              <time dateTime={error.at} className="text-muted tabular-nums">
                {when(error.at)}
              </time>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

const PILL = "mt-0.5 w-20 shrink-0 rounded-full px-2 py-0.5 text-center text-xs font-semibold";

export function SourcesCard({ monitor, onLocked, onChanged }: ActionProps) {
  const { outcome, run, busy } = useAdminAction(onLocked);
  return (
    <Card labelledBy="fontes">
      <CardHeader
        id="fontes"
        title="Fontes externas"
        subtitle="De onde vêm cotações, proventos e bancos, e se responderam desde que o app abriu."
        action={
          <button
            type="button"
            disabled={busy}
            className={BTN_SECONDARY}
            onClick={() =>
              run(async () => {
                await api.adminCheckSources();
                await onChanged();
                return "Teste feito.";
              })
            }
          >
            {busy ? "Testando…" : "Testar agora"}
          </button>
        }
      />
      <Result outcome={outcome} />
      {monitor.sources.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhuma consultada ainda. O teste só pergunta se cada uma está no ar, sem enviar nada seu.
        </p>
      ) : (
        <ul className="divide-line flex flex-col divide-y text-sm">
          {monitor.sources.map((source) => {
            const down = isDown(source);
            return (
              <li key={source.host} className="flex items-start gap-3 py-2.5">
                <span
                  className={`${PILL} ${down ? "bg-warn-bg text-warn-ink" : "bg-mist text-gain"}`}
                >
                  {down ? "Fora" : "No ar"}
                </span>
                <span className="min-w-0">
                  <span className="font-medium break-words">{sourceName(source.host)}</span>
                  <span className="text-muted block">
                    {count(source.ok + source.failed, "consulta")}, {count(source.failed, "falha")},
                    média de {milliseconds(source.average_ms)}.
                    {source.last_failure_at &&
                      ` Última falha em ${when(source.last_failure_at)}: ${failureText(source.last_failure)}.`}
                  </span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

export function JobsCard({ monitor, onLocked, onChanged }: ActionProps) {
  const { outcome, run, busy } = useAdminAction(onLocked);
  return (
    <Card labelledBy="tarefas">
      <CardHeader
        id="tarefas"
        title="Tarefas automáticas"
        subtitle="O que o app faz sozinho enquanto está aberto."
      />
      <Result outcome={outcome} />
      {monitor.jobs.length === 0 && (
        <p className="text-muted text-sm">As tarefas automáticas estão desligadas no servidor.</p>
      )}
      <ul className="divide-line flex flex-col divide-y text-sm">
        {monitor.jobs.map((job) => {
          const name = JOB_NAMES[job.name] ?? job.name;
          return (
            <li key={job.name} className="flex flex-wrap items-center gap-3 py-2.5">
              <span className="min-w-0 flex-1 basis-56">
                <span className="font-medium">{name}</span>
                <span className={`block ${job.failed_with ? "text-loss" : "text-muted"}`}>
                  {jobText(job)} De {Math.round(job.every_seconds / 60)} em{" "}
                  {Math.round(job.every_seconds / 60)} min.
                </span>
              </span>
              {job.name !== "backup" && (
                <button
                  type="button"
                  disabled={busy || job.running}
                  aria-label={`Rodar agora: ${name}`}
                  className={BTN_SECONDARY}
                  onClick={() =>
                    run(async () => {
                      try {
                        await api.adminRunJob(job.name);
                      } finally {
                        await onChanged();
                      }
                      return `${name}: feito.`;
                    })
                  }
                >
                  Rodar agora
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
