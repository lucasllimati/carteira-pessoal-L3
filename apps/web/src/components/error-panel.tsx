import { BTN_PRIMARY, BTN_SECONDARY } from "@/components/ui";

/**
 * Tela de erro de renderização, usada por `app/error.tsx` (dentro da moldura do app) e por
 * `app/global-error.tsx` (quando a própria moldura caiu). Nunca mostra a mensagem do erro:
 * ela pode trazer pedaço de consulta ou de dado. A referência é só um código curto.
 */
export function ErrorPanel({
  reference,
  onRetry,
}: {
  reference: string | null;
  onRetry: () => void;
}) {
  return (
    <section role="alert" className="bg-surface max-w-xl rounded-2xl p-6 sm:p-8">
      <h1 className="font-display text-2xl font-semibold">Esta tela deu erro</h1>
      <p className="text-muted mt-2">
        Seus dados continuam salvos. Tente de novo; se o erro voltar, abra a visão geral e avise
        quem cuida do servidor.
      </p>
      <div className="mt-6 flex flex-wrap gap-3">
        <button type="button" onClick={onRetry} className={BTN_PRIMARY}>
          Tentar de novo
        </button>
        {/* Link comum, de propósito: recarrega o app inteiro sem depender do roteador que falhou. */}
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
        <a href="/" className={BTN_SECONDARY}>
          Abrir a visão geral
        </a>
      </div>
      {reference !== null && (
        <p className="text-muted mt-4 text-xs">
          Referência para quem cuida do servidor: <span className="font-mono">{reference}</span>
        </p>
      )}
    </section>
  );
}
