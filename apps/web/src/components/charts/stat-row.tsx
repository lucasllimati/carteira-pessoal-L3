/** Os números que resumem um gráfico, escritos acima dele (rótulo, valor e uma nota). */
export type Stat = { label: string; value: React.ReactNode; note?: string };

export function StatRow({ stats }: { stats: Stat[] }) {
  if (stats.length === 0) return null;
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3 lg:grid-cols-4">
      {stats.map((stat) => (
        <div key={stat.label} className="flex min-w-0 flex-col gap-0.5">
          <dt className="text-muted text-sm">{stat.label}</dt>
          <dd className="text-lg font-semibold break-words tabular-nums">{stat.value}</dd>
          {stat.note && <dd className="text-muted text-xs">{stat.note}</dd>}
        </div>
      ))}
    </dl>
  );
}
