import { CopyButton } from "@/components/copy-button";
import { NOTICE } from "@/components/ui";

/** Um link de uso único, mostrado só agora: quem o abrir entra no lugar da pessoa. */
export function SecretLink({ url, label, note }: { url: string; label: string; note: string }) {
  return (
    <div role="status" className={`${NOTICE} flex flex-col gap-2`}>
      <p className="font-medium">{note}</p>
      <div className="flex flex-wrap items-center gap-2">
        <code className="min-w-0 flex-1 basis-60 text-xs break-all">{url}</code>
        <CopyButton text={url} label={label} />
      </div>
      <p className="text-muted">
        Ele aparece só agora e usa o endereço em que você está: para abrir no celular, gere pelo
        endereço que o celular usa.
      </p>
    </div>
  );
}

export function Result({ outcome }: { outcome: { kind: string; message?: string } }) {
  return (
    <p
      role="status"
      className={`text-sm empty:hidden ${outcome.kind === "error" ? "text-loss" : "text-gain"}`}
    >
      {outcome.message ?? ""}
    </p>
  );
}
