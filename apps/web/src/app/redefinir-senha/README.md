# app/redefinir-senha: senha nova pelo link do administrador

Rota pública `/redefinir-senha#<token>` (ADR 0010). Abre sem sessão e fora da moldura (`PUBLIC_PATHS` em `components/app-shell.tsx`).

| Arquivo          | Para que serve                                                                                                                                                                                                                                                                                     |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `page.tsx`       | Metadados: título, `noindex` e `referrer: no-referrer` (a URL do link nunca vai adiante).                                                                                                                                                                                                          |
| `reset-view.tsx` | `ResetView`: lê o token do fragmento `#` (o navegador não o envia ao servidor) e o apaga da barra e do histórico; senha nova com confirmação (`newPasswordError`); `POST /auth/password/reset`; ao terminar, avisa que todos os aparelhos saíram e leva a entrar. Sem link, explica como pedir um. |
