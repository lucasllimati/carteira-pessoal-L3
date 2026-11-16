/**
 * Validação do formulário de entrar/criar conta, antes de chamar a API.
 * Espelha as regras do servidor (que continua sendo a fonte da verdade).
 */
export const MIN_PASSWORD_LENGTH = 12;

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/;

export type CredentialsMode = "signin" | "signup";

export function credentialsError(
  email: string,
  password: string,
  mode: CredentialsMode,
): string | null {
  if (!EMAIL.test(email.trim())) return "Informe um e-mail válido, como nome@exemplo.com.";
  if (!password) return "Informe a senha.";
  if (mode === "signup" && password.length < MIN_PASSWORD_LENGTH) {
    return `A senha precisa ter pelo menos ${MIN_PASSWORD_LENGTH} caracteres.`;
  }
  return null;
}
