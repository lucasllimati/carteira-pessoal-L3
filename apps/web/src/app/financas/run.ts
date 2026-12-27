/** Roda a ação e relê a tela; `true` quando deu certo. */
export type Run = (action: () => Promise<unknown>) => Promise<boolean>;
