/**
 * Regras da tela "Conta e privacidade" que não dependem do React.
 * A API confere tudo de novo; aqui só se evita enviar um pedido que vai falhar.
 */
export const DELETE_CONFIRMATION = "APAGAR";

/**
 * O botão de apagar só fica ativo com a senha e a palavra exata digitada; com a
 * verificação em duas etapas ligada (`twoFactor`), também com um código.
 */
export function deleteConfirmationReady(
  password: string,
  typed: string,
  twoFactor?: { code: string },
): boolean {
  const codeOk = twoFactor === undefined || twoFactor.code.trim().length > 0;
  return password.length > 0 && typed === DELETE_CONFIRMATION && codeOk;
}
