/**
 * Passkeys (WebAuthn) no navegador: converte as opções JSON da API (base64url) para o que
 * `navigator.credentials` espera e a resposta do aparelho de volta para JSON (ADR 0022).
 *
 * A API decide tudo (desafio, RP ID, verificação do usuário); aqui só há tradução de
 * formato e mensagens em pt-BR para o cancelamento e a falta de suporte.
 */

type Json = Record<string, unknown>;

export function bytesToBase64url(buffer: ArrayBuffer | ArrayBufferView): string {
  const bytes =
    buffer instanceof ArrayBuffer
      ? new Uint8Array(buffer)
      : new Uint8Array(buffer.buffer, buffer.byteOffset, buffer.byteLength);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function base64urlToBytes(value: string): Uint8Array<ArrayBuffer> {
  const base64 = value.replace(/-/g, "+").replace(/_/g, "/");
  const binary = atob(base64 + "=".repeat((4 - (base64.length % 4)) % 4));
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

type Descriptor = { id: string; type: "public-key"; transports?: AuthenticatorTransport[] };

function descriptors(list: unknown): PublicKeyCredentialDescriptor[] | undefined {
  if (!Array.isArray(list)) return undefined;
  return (list as Descriptor[]).map((item) => ({ ...item, id: base64urlToBytes(item.id) }));
}

/** `publicKey` do cadastro, vindo de `POST /account/passkeys/options`. */
export function creationOptionsFromJson(json: Json): PublicKeyCredentialCreationOptions {
  const user = json.user as { id: string; name: string; displayName: string };
  return {
    ...(json as unknown as PublicKeyCredentialCreationOptions),
    challenge: base64urlToBytes(json.challenge as string),
    user: { ...user, id: base64urlToBytes(user.id) },
    excludeCredentials: descriptors(json.excludeCredentials),
  };
}

/** `publicKey` do login, vindo de `POST /auth/passkey/options`. */
export function requestOptionsFromJson(json: Json): PublicKeyCredentialRequestOptions {
  return {
    ...(json as unknown as PublicKeyCredentialRequestOptions),
    challenge: base64urlToBytes(json.challenge as string),
    allowCredentials: descriptors(json.allowCredentials),
  };
}

function base(credential: PublicKeyCredential): Json {
  return {
    id: credential.id,
    rawId: bytesToBase64url(credential.rawId),
    type: credential.type,
    authenticatorAttachment: credential.authenticatorAttachment ?? undefined,
    clientExtensionResults: credential.getClientExtensionResults(),
  };
}

export function registrationToJson(credential: PublicKeyCredential): Json {
  const response = credential.response as AuthenticatorAttestationResponse;
  return {
    ...base(credential),
    response: {
      clientDataJSON: bytesToBase64url(response.clientDataJSON),
      attestationObject: bytesToBase64url(response.attestationObject),
      transports: response.getTransports?.() ?? [],
    },
  };
}

export function assertionToJson(credential: PublicKeyCredential): Json {
  const response = credential.response as AuthenticatorAssertionResponse;
  return {
    ...base(credential),
    response: {
      clientDataJSON: bytesToBase64url(response.clientDataJSON),
      authenticatorData: bytesToBase64url(response.authenticatorData),
      signature: bytesToBase64url(response.signature),
      userHandle: response.userHandle ? bytesToBase64url(response.userHandle) : null,
    },
  };
}

/** O navegador sabe usar passkeys (contexto seguro: https ou localhost). */
export function passkeysSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    window.isSecureContext &&
    typeof window.PublicKeyCredential !== "undefined" &&
    typeof navigator.credentials?.create === "function"
  );
}

/** Erro do navegador em pt-BR; cancelar (ou o tempo acabar) não é tratado como falha grave. */
export function passkeyErrorMessage(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "AbortError") {
    return "A chave de acesso foi cancelada ou o tempo acabou. Tente de novo.";
  }
  if (name === "InvalidStateError") return "Este aparelho já tem uma chave de acesso desta conta.";
  if (name === "SecurityError") {
    return "Este endereço não aceita chaves de acesso. Abra a Carteira pelo endereço oficial; se já abriu, avise quem cuida do app, porque o endereço não está configurado para elas.";
  }
  return error instanceof Error ? error.message : "Não foi possível usar a chave de acesso.";
}

/** Pede ao aparelho uma passkey nova (biometria ou PIN) e devolve a resposta em JSON. */
export async function createPasskey(publicKey: Json): Promise<Json> {
  const credential = (await navigator.credentials.create({
    publicKey: creationOptionsFromJson(publicKey),
  })) as PublicKeyCredential | null;
  if (!credential) throw new Error("O aparelho não criou a chave de acesso.");
  return registrationToJson(credential);
}

/** Pede ao aparelho para assinar o desafio do login e devolve a resposta em JSON. */
export async function signWithPasskey(publicKey: Json): Promise<Json> {
  const credential = (await navigator.credentials.get({
    publicKey: requestOptionsFromJson(publicKey),
  })) as PublicKeyCredential | null;
  if (!credential) throw new Error("Nenhuma chave de acesso escolhida.");
  return assertionToJson(credential);
}
