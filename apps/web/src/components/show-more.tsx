import { BTN_SECONDARY } from "./ui";
/** Botão para carregar mais itens de uma lista longa (extratos). */
export function ShowMore({ remaining, onClick }: { remaining: number; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className={`${BTN_SECONDARY} self-center`}>
      Mostrar mais ({remaining} {remaining === 1 ? "restante" : "restantes"})
    </button>
  );
}
