/**
 * Marca da Carteira: um ipê (círculo amarelo) sobre o verde-mata do painel.
 * Decorativa: o nome "Carteira" ao lado é o texto acessível.
 */
export function BrandMark({ className = "size-8" }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`bg-panel grid shrink-0 place-items-center rounded-xl ${className}`}
    >
      <span className="bg-accent size-[38%] rounded-full" />
    </span>
  );
}

export function Wordmark({ className = "" }: { className?: string }) {
  return (
    <span className={`flex items-center gap-2.5 ${className}`}>
      <BrandMark />
      <span className="font-display text-xl font-semibold">Carteira</span>
    </span>
  );
}
