"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { usePortfolio } from "@/components/portfolio-provider";
import { BTN_LINK, BTN_PRIMARY, BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import {
  chooseInbox,
  forgetInbox,
  type InboxState,
  markSeen,
  readInbox,
  unlockInbox,
} from "@/lib/inbox-folder";
import { count } from "@/lib/plural";
import { destinations, holdFile } from "@/lib/shared-file";

const SHOWN = 8;
const when = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });

/** Arquivos novos da pasta escolhida (só no Chrome e no Edge do computador). */
export function FolderCard(props: {
  onImport: (file: File) => void;
  onNote: (file: File) => void;
}) {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : null;
  return email === null ? null : <Folder key={email} email={email} {...props} />;
}

function Folder({
  email,
  onImport,
  onNote,
}: {
  email: string;
  onImport: (file: File) => void;
  onNote: (file: File) => void;
}) {
  const router = useRouter();
  const [state, setState] = useState<InboxState | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    readInbox(email).then(
      (found) => current && setState(found),
      () => current && setState({ kind: "none" }),
    );
    return () => {
      current = false;
    };
  }, [email]);

  const attempt = async (work: () => Promise<InboxState>) => {
    setError("");
    try {
      setState(await work());
    } catch (reason) {
      // Fechou a janela de escolha: não é erro.
      if (reason instanceof DOMException && reason.name === "AbortError") return;
      setError("Não deu para ler a pasta. Escolha de novo.");
    }
  };
  const seen = (files: File[]) => {
    setState((now) =>
      now?.kind === "open"
        ? { ...now, files: now.files.filter((file) => !files.includes(file)) }
        : now,
    );
    void markSeen(email, files).catch(() => undefined);
  };
  const take = (file: File) => {
    seen([file]);
    if (/\.pdf$/i.test(file.name)) return onNote(file);
    if (destinations(file.name)[0] === "investimentos") return onImport(file);
    holdFile("financas", file);
    router.push("/financas?aba=importar");
  };
  const toFinances = (file: File) => {
    seen([file]);
    holdFile("financas", file);
    router.push("/financas?aba=importar");
  };

  if (state === null || state.kind === "unsupported") return null;
  return (
    <FolderContent
      state={state}
      error={error}
      onChoose={() => void attempt(() => chooseInbox(email))}
      onUnlock={() => void attempt(() => unlockInbox(email))}
      onForget={() => void attempt(async () => (await forgetInbox(email), { kind: "none" }))}
      onTake={take}
      onFinances={toFinances}
      onSkip={seen}
    />
  );
}

export function FolderContent({
  state,
  error,
  onChoose,
  onUnlock,
  onForget,
  onTake,
  onFinances,
  onSkip,
}: {
  state: Exclude<InboxState, { kind: "unsupported" }>;
  error: string;
  onChoose: () => void;
  onUnlock: () => void;
  onForget: () => void;
  onTake: (file: File) => void;
  onFinances: (file: File) => void;
  onSkip: (files: File[]) => void;
}) {
  return (
    <section aria-labelledby="pasta" className={CARD}>
      <div>
        <h2 id="pasta" className={CARD_TITLE}>
          Pasta de notas e extratos
        </h2>
        <p className={SUBTITLE}>
          {state.kind === "none"
            ? "Escolha uma pasta do computador, como a de Downloads. O app mostra aqui os arquivos novos dela, e nada é enviado antes de você importar."
            : `Pasta “${state.name}”. Nada é enviado antes de você importar.`}
        </p>
      </div>
      {state.kind === "none" && (
        <button type="button" onClick={onChoose} className={`${BTN_SECONDARY} self-start`}>
          Escolher a pasta
        </button>
      )}
      {state.kind === "locked" && (
        <button type="button" onClick={onUnlock} className={`${BTN_PRIMARY} self-start`}>
          Ver os arquivos novos
        </button>
      )}
      {state.kind === "open" && state.files.length === 0 && (
        <p className="text-muted text-sm">Nenhum arquivo novo.</p>
      )}
      {state.kind === "open" && state.files.length > 0 && (
        <>
          <ul className="divide-line divide-y text-sm">
            {state.files.slice(0, SHOWN).map((file) => (
              <li
                key={`${file.name}-${file.lastModified}`}
                className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2"
              >
                <span className="min-w-0 flex-1 basis-48 break-words">
                  {file.name}{" "}
                  <span className="text-muted">{when.format(new Date(file.lastModified))}</span>
                </span>
                <button
                  type="button"
                  onClick={() => onTake(file)}
                  aria-label={`${action(file.name)}: ${file.name}`}
                  className={BTN_LINK}
                >
                  {action(file.name)}
                </button>
                {destinations(file.name).length > 1 && (
                  <button
                    type="button"
                    onClick={() => onFinances(file)}
                    aria-label={`É de Finanças: ${file.name}`}
                    className={BTN_LINK}
                  >
                    É de Finanças
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onSkip([file])}
                  aria-label={`Ignorar: ${file.name}`}
                  className={BTN_LINK}
                >
                  Ignorar
                </button>
              </li>
            ))}
          </ul>
          <button
            type="button"
            onClick={() => onSkip(state.files)}
            className={`${BTN_SECONDARY} self-start`}
          >
            Ignorar {count(state.files.length, "arquivo", "arquivos")}
          </button>
        </>
      )}
      {state.kind !== "none" && (
        <p className="flex flex-wrap gap-x-5 text-sm">
          <button type="button" onClick={onChoose} className={BTN_LINK}>
            Trocar de pasta
          </button>
          <button type="button" onClick={onForget} className={BTN_LINK}>
            Parar de olhar a pasta
          </button>
        </p>
      )}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error}
      </p>
    </section>
  );
}

function action(name: string): string {
  if (/\.pdf$/i.test(name)) return "Ler a nota";
  return /\.ofx$/i.test(name) ? "Abrir em Finanças" : "Importar";
}
