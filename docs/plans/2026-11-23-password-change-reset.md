# Troca e redefinição de senha: plano

Item 13 da lista aprovada pelo dono em 23/11 ("Sim, implemente tudo"): antes de liberar o app para a família, a pessoa precisa poder trocar a senha e recuperar o acesso se esquecer. O roadmap marcava como pendente desde o ADR 0008.

## Decisões

- **Troca de senha (logado), `POST /account/password`:**
  - pede a senha atual (limitador de reautenticação), o código do 2FA se estiver ligado e a senha nova, que segue a mesma política do cadastro e não pode ser igual à atual;
  - depois de trocar, encerra as sessões dos outros aparelhos e **troca o cookie da sessão atual** (quem tinha o cookie antigo perde o acesso);
  - vai para a auditoria (`password.changed`).
- **Redefinição sem e-mail (escolha minha).** O app não manda e-mail: isso exigiria um serviço de terceiros e um segredo de SMTP. Quem administra o servidor roda:

  ```bash
  uv run python -m carteira.admin reset-link pessoa@exemplo.com --base-url http://localhost:3000
  ```

  e recebe um link de uso único, válido por 30 minutos, para mandar à pessoa por um canal de confiança.
  - O token tem 256 bits aleatórios e vai **depois do `#`** (`/redefinir-senha#token`): não aparece em log de servidor nem no `Referer`.
  - O banco guarda só o SHA-256 do token (`password_reset_tokens`). Gerar um link novo invalida os anteriores da pessoa.
  - `POST /auth/password/reset` troca a senha com o token. O uso é atômico, então o mesmo link não vale duas vezes. Link inválido, usado ou vencido recebe uma mensagem única. Há limite de tentativas por IP.
  - A redefinição **encerra todas as sessões** e **não desliga o 2FA**: quem pegar o link ainda precisa do segundo fator para entrar. Não abre sessão sozinha; a pessoa entra com a senha nova. Vai para a auditoria (`password.reset`).
  - E-mail desconhecido no comando: erro no terminal. É o administrador quem roda, então não há enumeração pela internet.

- **Quem administra pode redefinir a senha de qualquer conta.** Não é poder novo: o dono do servidor já tem o banco e a `APP_MASTER_KEY`. Fica registrado no ADR e no threat model.
- **A chave de dados de cada pessoa não depende da senha** (ADR 0008: embrulhada pela chave mestra), então redefinir não perde nada cifrado.

## Tarefas

1. Modelo `PasswordResetTokenRow` e migração 0014 (`password_reset_tokens`: pessoa com `ON DELETE CASCADE`, hash único, vencimento, uso).
2. Repositórios:
   - `UserRepository.set_password_hash`;
   - `SessionRepository.remove_all`;
   - `PasswordResetRepository`: `replace` (invalida os anteriores) e `consume` (`UPDATE ... RETURNING`, atômico).
3. `application/passwords.py`: `change_password`, `create_reset_token`, `reset_password`, com testes.
4. Rotas `POST /account/password` e `POST /auth/password/reset`, com testes: sucesso, senha atual errada, 2FA, mesma senha, senha fraca, link usado, vencido ou inválido, sessões encerradas, isolamento e login.
5. Comando `carteira.admin reset-link`, com teste.
6. Web:
   - "Trocar senha" em Conta e privacidade;
   - página `/redefinir-senha`;
   - "Esqueci a senha" no login explicando o caminho.
7. Docs:
   - ADR 0010;
   - threat model;
   - runbook de redefinição;
   - dicionário de dados;
   - fluxos, roadmap e READMEs.
