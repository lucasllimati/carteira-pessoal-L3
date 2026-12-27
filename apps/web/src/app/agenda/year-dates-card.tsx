import Link from "next/link";

import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { YearDates } from "@/lib/api";
import { formatDate } from "@/lib/format";

const LINK = "text-brand font-medium underline-offset-4 hover:underline";

/** As datas do ano que não são contas: informes, declaração, PGBL e os impostos locais. */
export function YearDatesCard({ dates }: { dates: YearDates }) {
  const { window, previous } = dates;
  return (
    <section aria-labelledby="agenda-ano" className={CARD}>
      <div>
        <h2 id="agenda-ano" className={CARD_TITLE}>
          Datas do ano
        </h2>
        <p className={SUBTITLE}>
          Os prazos do imposto de renda e o que vale rever uma vez por ano.
        </p>
      </div>
      <dl className="divide-line divide-y text-sm">
        <Row name="Informes de rendimentos">
          Bancos, corretoras e empresas entregam até <Day iso={dates.statements_due} />.
        </Row>
        <Row name={`Declaração do IRPF ${dates.return_year}`}>
          {window ? (
            <>
              De <Day iso={window.start} /> a <Day iso={window.end} />.
            </>
          ) : (
            <>
              A Receita ainda não divulgou o período.
              {previous && (
                <>
                  {" "}
                  Em {previous.year}, foi de {formatDate(previous.start)} a{" "}
                  {formatDate(previous.end)}.
                </>
              )}
            </>
          )}
        </Row>
        <Row name="Aporte em PGBL para abater">
          Até <Day iso={dates.pension_last_day} />, o último dia útil do ano. O banco pode fechar
          antes.{" "}
          <Link href="/renda-fixa" className={LINK}>
            Ver em Renda fixa
          </Link>
        </Row>
        <Row name="IPVA, IPTU e seguros">
          A data muda em cada estado e cidade.{" "}
          <Link href="/financas?aba=previsao" className={LINK}>
            Pôr como gasto previsto
          </Link>
        </Row>
        <Row name="Premissas do simulador">
          Em janeiro, confira o retorno, a inflação e o aporte.{" "}
          <Link href="/analise/simulador" className={LINK}>
            Abrir o simulador
          </Link>
        </Row>
      </dl>
      <p className="text-muted text-xs">
        Fonte:{" "}
        {dates.sources.map((source) => (
          <a
            key={source.citation}
            href={source.url}
            target="_blank"
            rel="noreferrer"
            className="text-brand underline"
          >
            {source.citation}
          </a>
        ))}
        . Confira no site da Receita; os prazos podem mudar.
      </p>
    </section>
  );
}

const Day = ({ iso }: { iso: string }) => (
  <strong className="tabular-nums">{formatDate(iso)}</strong>
);

function Row({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-x-4 gap-y-0.5 py-2.5 sm:flex-row">
      <dt className="shrink-0 font-semibold sm:w-56">{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}
