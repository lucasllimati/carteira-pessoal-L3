/**
 * Regras da tela "Conta e privacidade" que não dependem do React.
 * A API confere tudo de novo; aqui só se evita enviar um pedido que vai falhar.
 */
export const DELETE_CONFIRMATION = "APAGAR";

/** O botão de apagar só fica ativo com a senha e a palavra exata digitada. */
export function deleteConfirmationReady(password: string, typed: string): boolean {
  return password.length > 0 && typed === DELETE_CONFIRMATION;
}
