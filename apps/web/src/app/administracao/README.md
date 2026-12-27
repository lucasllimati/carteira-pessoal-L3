# apps/web/src/app/administracao: Administração (`/administracao`)

Só aparece no menu de quem administra (`account.admin`, ADR 0033). A API confere tudo de novo em cada pedido.

| Arquivo | Para que serve |
| --- | --- |
| `page.tsx` | Rota e título da página. |
| `admin-view.tsx` | Decide o que mostrar: caminho de volta (quem não administra), ligar o 2FA, `UnlockForm` (senha e código) ou as abas (Saúde, Requisições, Fontes e tarefas, Pessoas e Acessos), com os números lidos de novo a cada 30 s. Tranca sozinha quando os 15 minutos acabam. |
| `admin-view.test.tsx` | Quem não administra não vê nada, o 2FA é pedido antes e cada pessoa só tem as ações que servem para ela. |
| `use-admin-action.ts` | `useAdminAction` e `useAdminResource`: chamadas que voltam ao pedido de senha quando a tela venceu. |
| `people-card.tsx` | Pessoas: como cada uma entra e os botões "Esqueceu a senha", "Perdeu o celular" e "Desconectar aparelhos", com confirmação. |
| `invites-card.tsx` | Convites: criar, ver a situação e cancelar o pendente. |
| `health-card.tsx` | O que está certo e o que falta no servidor, com "Fazer backup agora". |
| `monitor-cards.tsx` | Central (ADR 0050): funcionamento, banco, requisições por hora e por consulta, erros, fontes externas com "Testar agora" e tarefas com "Rodar agora". |
| `audit-card.tsx` | Últimas ações de acesso de todas as contas. |
| `secret-link.tsx` | O link de uso único, mostrado uma vez, com o botão de copiar, e o resultado das ações. |
