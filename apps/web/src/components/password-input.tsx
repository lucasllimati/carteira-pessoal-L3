"use client";

import { useState } from "react";

import { EyeIcon, EyeOffIcon } from "./icons";

type Props = Omit<React.InputHTMLAttributes<HTMLInputElement>, "type"> & {
  ref?: React.Ref<HTMLInputElement>;
};

/**
 * Campo de senha com o "olho" para mostrar/ocultar o que foi digitado e aviso de Caps
 * Lock ligado: as duas causas mais comuns de "senha incorreta". O botão não envia o
 * formulário e diz o próprio estado (`aria-pressed`) para leitores de tela.
 */
export function PasswordInput({ className = "", onKeyUp, onBlur, ...props }: Props) {
  const [visible, setVisible] = useState(false);
  const [capsLock, setCapsLock] = useState(false);

  return (
    <span className="flex flex-col gap-1">
      <span className="relative block">
        <input
          {...props}
          type={visible ? "text" : "password"}
          autoCapitalize="off"
          autoCorrect="off"
          spellCheck={false}
          onKeyUp={(event) => {
            setCapsLock(event.getModifierState("CapsLock"));
            onKeyUp?.(event);
          }}
          onBlur={(event) => {
            setCapsLock(false);
            onBlur?.(event);
          }}
          className={`${className} w-full pr-12`}
        />
        <button
          type="button"
          onClick={() => setVisible((current) => !current)}
          aria-label={visible ? "Ocultar senha" : "Mostrar senha"}
          aria-pressed={visible}
          className="text-muted hover:bg-mist hover:text-ink focus-visible:outline-brand absolute top-1/2 right-1.5 -translate-y-1/2 rounded-full p-2 focus-visible:outline-2"
        >
          {visible ? <EyeOffIcon className="size-5" /> : <EyeIcon className="size-5" />}
        </button>
      </span>
      {capsLock && (
        <span role="status" className="text-warn-ink text-xs font-normal">
          Caps Lock ligado.
        </span>
      )}
    </span>
  );
}
