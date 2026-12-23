/**
 * Aviso curto das listas de "o que comprar": elas só repetem os números da própria pessoa
 * (metas, preço teto e limites), então não são uma recomendação de compra (revisão
 * 2026-12-23, E7).
 */
export function NotAdvice({ className = "" }: { className?: string }) {
  return (
    <p className={`text-muted text-xs ${className}`.trim()}>
      Não é recomendação de compra: a lista só repete os seus números (metas, preço teto e limites).
      Quem decide é você.
    </p>
  );
}
