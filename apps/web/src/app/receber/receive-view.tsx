"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Pulse } from "@/components/card";
import { BTN_LINK, BTN_PRIMARY, BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { formatBytes } from "@/lib/receipts";
import {
  type Destination,
  destinations,
  holdFile,
  prepareSharing,
  takeSharedFile,
} from "@/lib/shared-file";

const TARGET: Record<Destination, { label: string; href: string }> = {
  investimentos: { label: "Investimentos (B3 ou planilha)", href: "/importar" },
  financas: { label: "Finanças (banco ou cartão)", href: "/financas?aba=importar" },
};

// Uma leitura por carga da página: o arquivo é entregue uma vez, e o React pode montar duas.
let reading: Promise<File | null> | null = null;

/** O arquivo que veio do "Compartilhar" de outro app: a pessoa escolhe para onde ele vai. */
export function ReceiveView() {
  const [file, setFile] = useState<File | null | "reading">("reading");
  useEffect(() => {
    let here = true;
    reading ??= takeSharedFile();
    void reading.then((found) => {
      if (here) setFile(found);
      reading = null;
      if (!found) void prepareSharing();
    });
    return () => {
      here = false;
    };
  }, []);
  if (file === "reading") {
    return <Pulse label="Abrindo o arquivo…" className="bg-surface h-40 rounded-2xl" />;
  }
  return <Received file={file} />;
}

export function Received({ file }: { file: File | null }) {
  const router = useRouter();
  const options = file ? destinations(file.name) : [];
  return (
    <section aria-labelledby="recebido" className={`${CARD} max-w-2xl`}>
      <h1 id="recebido" className={CARD_TITLE}>
        {file ? "Para onde vai este arquivo?" : "Nenhum arquivo chegou"}
      </h1>
      {file ? (
        <p className="text-sm break-words">
          <strong>{file.name}</strong> ({formatBytes(file.size)})
        </p>
      ) : (
        <p className={SUBTITLE}>
          O app já está pronto para receber. Volte ao app do banco e compartilhe de novo. O arquivo
          pode ter até 2 MB.
        </p>
      )}
      {file && options.length === 0 && (
        <p className={SUBTITLE}>
          A Carteira lê extratos em OFX, CSV ou Excel. Exporte de novo num desses formatos.
        </p>
      )}
      {file && options.length > 0 && (
        <>
          <p className={SUBTITLE}>Nada foi gravado ainda: você confere na próxima tela.</p>
          <div className="flex flex-wrap gap-3">
            {options.map((to, index) => (
              <button
                key={to}
                type="button"
                onClick={() => {
                  holdFile(to, file);
                  router.push(TARGET[to].href);
                }}
                className={index === 0 ? BTN_PRIMARY : BTN_SECONDARY}
              >
                {TARGET[to].label}
              </button>
            ))}
          </div>
        </>
      )}
      {options.length === 0 && (
        <Link href="/importar" className={`${BTN_LINK} self-start`}>
          Escolher o arquivo pela tela de importar
        </Link>
      )}
    </section>
  );
}
