"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { count as plural } from "@/lib/plural";

import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "./ui";

/**
 * Cartão padrão. `as="section"` com `labelledBy` dá nome à região para leitor de tela.
 * `className` só para posição na grade (col-span, h-full), nunca para mudar o visual.
 */
export function Card({
  children,
  className = "",
  as: Tag = "section",
  labelledBy,
}: {
  children: ReactNode;
  className?: string;
  as?: "section" | "div" | "article";
  labelledBy?: string;
}) {
  return (
    <Tag aria-labelledby={labelledBy} className={`${CARD} ${className}`}>
      {children}
    </Tag>
  );
}

/** Ação do cabeçalho: link ("Ver tudo") ou botão, sempre no topo à direita. */
export type CardAction = { label: string; href: string } | ReactNode;

function isLinkAction(action: CardAction): action is { label: string; href: string } {
  return typeof action === "object" && action !== null && "href" in action && "label" in action;
}

/** Título (h2) + subtítulo opcional à esquerda e uma ação à direita. */
export function CardHeader({
  id,
  title,
  subtitle,
  action,
}: {
  id?: string;
  title: ReactNode;
  subtitle?: ReactNode;
  action?: CardAction;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
      <div className="flex min-w-0 flex-col gap-1">
        <h2 id={id} className={CARD_TITLE}>
          {title}
        </h2>
        {subtitle && <p className={SUBTITLE}>{subtitle}</p>}
      </div>
      {action &&
        (isLinkAction(action) ? (
          <Link href={action.href} className={BTN_LINK}>
            {action.label}
          </Link>
        ) : (
          action
        ))}
    </div>
  );
}

/**
 * Bloco pulsando no lugar do que carrega: anuncia ao leitor de tela o que está vindo
 * (`role="status"` com o texto escondido) e reserva a altura. `className` dá fundo, altura e canto.
 */
export function Pulse({ label, className }: { label: string; className: string }) {
  return (
    <div role="status" className={`animate-pulse ${className}`}>
      <span className="sr-only">{label}</span>
    </div>
  );
}

/** Esqueleto de cartão: o `Pulse` com o fundo e o canto dos cartões. */
export function Skeleton({ label, className = "h-40" }: { label: string; className?: string }) {
  return <Pulse label={label} className={`bg-surface rounded-2xl ${className}`} />;
}

/** Vazio de cartão: uma frase e, quando houver, a ação que resolve. */
export function EmptyState({
  children,
  action,
}: {
  children: ReactNode;
  action?: { label: string; href: string };
}) {
  return (
    <div className="flex flex-col items-start gap-1">
      <p className="text-muted text-sm">{children}</p>
      {action && (
        <Link href={action.href} className={BTN_LINK}>
          {action.label}
        </Link>
      )}
    </div>
  );
}

/**
 * Pendências em uma linha só. Os avisos decidem sozinhos se aparecem; o bloco observa
 * quantos apareceram (uma regra CSS esconderia, mas não sabe contar). A linha existe desde o
 * começo e não muda de altura, então a tela não pula quando um aviso chega.
 */
export function PendingLine({ urgent, children }: { urgent: string | null; children: ReactNode }) {
  const body = useRef<HTMLDivElement>(null);
  const [count, setCount] = useState(0);
  useEffect(() => {
    const el = body.current;
    if (!el) return;
    const update = () => setCount(el.childElementCount);
    update();
    const observer = new MutationObserver(update);
    observer.observe(el, { childList: true });
    return () => observer.disconnect();
  }, []);
  const box = "rounded-2xl px-5 text-sm sm:px-6";
  return (
    <>
      {count === 0 && (
        <p className={`bg-surface text-muted flex min-h-13 items-center ${box}`}>
          Nenhuma pendência na carteira.
        </p>
      )}
      <details
        className={`${box} ${urgent ? "bg-loss/10" : "bg-surface"} ${count === 0 ? "hidden" : ""}`}
      >
        <summary className="flex min-h-13 cursor-pointer items-center">
          <span className="min-w-0 truncate">
            <span className="font-semibold">{plural(count, "pendência", "pendências")}</span>
            {urgent && <span className="text-loss font-medium"> · {urgent}</span>}
          </span>
        </summary>
        <div ref={body} className="flex flex-col gap-4 pb-4">
          {children}
        </div>
      </details>
    </>
  );
}
