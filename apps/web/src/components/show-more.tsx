/** Botão para carregar mais itens de uma lista longa (extratos). */
export function ShowMore({ remaining, onClick }: { remaining: number; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="border-line hover:bg-mist focus-visible:outline-brand self-center rounded-full border px-5 py-2 text-sm font-semibold focus-visible:outline-2"
    >
      Mostrar mais ({remaining} {remaining === 1 ? "restante" : "restantes"})
    </button>
  );
}
