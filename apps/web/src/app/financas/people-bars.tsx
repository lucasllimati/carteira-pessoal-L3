import { toChartNumber } from "@/lib/format";

export type PersonBar = { who: string; text: string; brl: string; action?: React.ReactNode };

/** Total por pessoa, do maior para o menor, igual no que te devem e no que você deve. */
export function PeopleBars({ people, hidden }: { people: PersonBar[]; hidden: boolean }) {
  const biggest = Math.max(...people.map((p) => toChartNumber(p.brl)), 0);
  return (
    <ul aria-label="Total por pessoa" className="flex flex-col gap-3 text-sm">
      {people.map((person) => (
        <li key={person.who} className="flex flex-col gap-1">
          <span className="flex items-center justify-between gap-4">
            <span className="min-w-0 flex-1 break-words">{person.who}</span>
            {person.action}
            <strong className="shrink-0 font-semibold tabular-nums">{person.text}</strong>
          </span>
          {!hidden && biggest > 0 && (
            <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
              <span
                className="bg-series-1 block h-full rounded-full"
                style={{ width: `${(toChartNumber(person.brl) / biggest) * 100}%` }}
              />
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}
