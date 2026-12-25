# ADR 0033: administração pela tela, sem ver os dados de ninguém

- **Status:** Aceito
- **Data:** 2026-12-25
- **Decisores:** dono do projeto, que pediu a tela Administração antes de abrir o app para a família (roadmap P3).

## Contexto

Convidar, gerar link de senha e desligar o 2FA de quem perdeu o celular só se fazia por comando, na máquina do servidor. É seguro, mas o dono precisa estar no computador e lembrar o comando. Uma tela resolve, e abre um caminho novo: quem roubar a sessão do dono poderia tomar a conta de todos.

## Decisão

- **Quem administra é marcado só por comando** (`admin grant-admin <e-mail>`, `users.is_admin`, migração 0073). Nenhuma rota muda a marca. A conta precisa ter a verificação em duas etapas ligada.
- **A tela nasce trancada.** `POST /admin/unlock` pede a senha e o código e libera por 15 minutos, só naquela sessão (`sessions.admin_until`). Todo pedido confere de novo a marca, o 2FA e o prazo.
- **Para os outros, 404** em todas as rotas de `/admin`.
- **Sem dado financeiro:** pessoas (e-mail, como entra, aparelhos), convites, saúde do servidor, backup e as ações de acesso. A auditoria usa uma lista fixa de ações e não mostra o detalhe gravado, que cita ativos.
- **Conta de quem administra fica fora do alcance da tela:** link de senha, 2FA e aparelhos dela só mudam em Conta ou por comando.
- **Tudo fica registrado** na atividade da pessoa afetada e na de quem administra. Esta não guarda o e-mail da outra pessoa.
- **Backup pela tela**, com as mesmas regras do comando. Restaurar continua só por comando.

## Alternativas

- **Continuar só com comandos:** mais seguro, mas obriga o dono a estar no computador.
- **Uma senha de administração à parte:** mais um segredo para perder; a senha com o código já prova quem é.
- **Permitir que a tela dê o acesso a outra pessoa:** uma sessão roubada criaria um administrador permanente.

## Consequências

- Quem administra pode gerar um link e entrar na conta de outra pessoa. Já podia pelo servidor; a pessoa vê o registro em Atividade.
- Perder a senha ou o 2FA de quem administra ainda exige o computador.
- O backup pela tela precisa do comando `docker` na máquina da API.
