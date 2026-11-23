# 0010. Troca de senha e redefinição por link do administrador, sem e-mail

- **Status:** Aceito
- **Data:** 2026-11-23
- **Decisores:** dono do projeto, ao aprovar a lista de melhorias ("Sim, implemente tudo"), item 13: troca e redefinição de senha antes de liberar o app para a família.

## Contexto

- O roadmap marcava "troca e redefinição de senha" como pendente desde o ADR 0008.
- O ADR 0008 já apontava o risco: quem tem a senha bloqueia o 2FA da pessoa por uma hora, e não havia como trocá-la.
- O app roda num computador da casa (depois, atrás do Cloudflare Tunnel) e não envia e-mail. Enviar exigiria:
  - um serviço de terceiros (SMTP ou API);
  - um segredo a mais;
  - dados de contato saindo da máquina.
- A chave de dados de cada pessoa é embrulhada pela `APP_MASTER_KEY`, não pela senha (ADR 0008). Trocar ou redefinir a senha não perde nada cifrado.

## Decisão

- **Troca (logado), `POST /account/password`:**
  - pede a senha atual (limitador de reautenticação), o código do 2FA se estiver ligado e a senha nova, que segue a política do cadastro e precisa ser diferente da atual;
  - encerra **todas** as sessões, inclusive a do cookie usado no pedido, e devolve um cookie novo para este aparelho. Quem copiou o cookie antigo perde o acesso;
  - a senha nova é conferida **antes** da atual: senha fraca não gasta o limitador de reautenticação, que é o mesmo de sair dos outros aparelhos, apagar a conta e mexer no 2FA.
- **Senha nova derruba todo acesso da antiga** (troca ou redefinição): sessões, desafios do 2FA abertos com a senha antiga e links de redefinição pendentes.
- **Redefinição por link do administrador:**
  - quem roda o servidor executa `python -m carteira.admin reset-link <e-mail>` e entrega o link à pessoa por um canal de confiança;
  - o token tem 256 bits aleatórios e vai depois do `#` (`/redefinir-senha#token`): o navegador não manda o fragmento ao servidor, então ele fica fora de logs e do `Referer`. A página apaga o fragmento da barra de endereço assim que o lê;
  - o banco guarda só o SHA-256 do token (`password_reset_tokens`), com vencimento de 30 minutos. Gerar um link novo apaga os anteriores da pessoa;
  - o uso é um `UPDATE ... RETURNING` atômico: o mesmo link não vale duas vezes, nem em pedidos simultâneos;
  - a senha nova é validada antes de gastar o link;
  - link inexistente, vencido ou usado recebe a mesma mensagem (400). Há limite por IP;
  - a redefinição encerra todas as sessões, **não** abre sessão nova e **não** desliga o 2FA;
  - auditoria: `password.reset_link` ao gerar, `password.reset` ao usar.

## Alternativas consideradas

- **E-mail com link:** o padrão da web. Fica para depois, se o app sair de casa; o token e a rota já servem para isso.
- **Redefinir só com um código de recuperação do 2FA:** só atende quem ligou o 2FA, e um único código passaria a trocar a senha sozinho.
- **Senha temporária com troca obrigatória:** exigiria bloquear todas as rotas até a troca e manda uma senha em claro pelo canal. O link não mostra senha nenhuma.

## Consequências

- Quem administra o servidor consegue redefinir a senha de qualquer conta. Não é poder novo: ele já tem o banco e a `APP_MASTER_KEY`. Com o 2FA ligado, o link sozinho não abre a conta.
- O link precisa chegar à pessoa por um canal de confiança (pessoalmente, mensagem para o próprio celular). Está no runbook.
- Fica pendente: passkeys e rotação da chave mestra (roadmap).
