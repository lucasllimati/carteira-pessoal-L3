# LGPD: exportar dados, apagar conta e sair dos outros dispositivos

**Status:** concluído (PR #21, 2026-11-16).

## Por quê

O threat model marca como **obrigatório antes de liberar para a família**:

- a pessoa poder levar e apagar todos os seus dados (LGPD, art. 18, incisos V e VI);
- revogar sessões de um aparelho perdido ou emprestado.

Hoje só existe o logout da sessão atual.

## Objetivos

1. **Exportar meus dados.** Um arquivo JSON com a conta, as importações, os lançamentos e as sessões ativas, legível por máquina e completo.
2. **Sair dos outros dispositivos.** Encerra todas as sessões, menos a atual.
3. **Apagar minha conta.** Remove definitivamente o usuário e tudo o que é dele, e encerra a sessão.

## Não objetivos (agora)

- **Log de auditoria das mutações:** fica para a próxima etapa do roadmap, com tabela própria.
- **Período de carência** ou conta "desativada" antes de apagar.
- Troca de senha e 2FA.

## Antiobjetivos

- Apagar por um clique acidental ou por CSRF.
- Exportar dados de outra pessoa.
- Exportar segredos: hash de senha e hash de token de sessão **nunca** vão para o arquivo.
- Usar o endpoint de apagar como oráculo para adivinhar a senha.

## Abordagens consideradas

| Abordagem                                                                       | Prós                                                                         | Contras                                                                                 |
| ------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| **A. Endpoints novos em `/account` + página "Conta e privacidade" (escolhida)** | Separa privacidade de autenticação; uma página só para tudo o que é da conta | Mais uma rota no proxy do Next                                                          |
| B. Tudo dentro de `/auth`                                                       | Nenhum proxy novo                                                            | Mistura login com exportação de dados; `/auth` cresce sem coesão                        |
| C. Exclusão "suave" (`deleted_at`) com expurgo depois                           | Permite desfazer                                                             | Dado continua no banco; contraria "apagar"; exige filtrar `deleted_at` em toda consulta |

## Design (decisões padrão, reversíveis: avise se quiser outra)

### API (`api/routes/account.py`, caso de uso `application/account.py`)

| Rota                                                                                               | O que faz                                                                                                                                                                                                                                                                            |
| -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `GET /account/export` (desde 2026-12-23 é `POST /account/export` com a senha e, com 2FA, o código) | JSON `carteira-export-AAAA-MM-DD.json` (`Content-Disposition: attachment`, `Cache-Control: no-store`). Exige o header anti-CSRF, para que outro site não dispare o download por navegação.                                                                                           |
| `POST /account/sessions/revoke-others`                                                             | Corpo `{password}`. Apaga as sessões do usuário, menos a do cookie atual. Devolve `{"revoked": n}`. A senha foi incluída depois da auditoria de segurança: só o cookie roubado não pode expulsar o dono em loop.                                                                     |
| `POST /account/delete`                                                                             | Corpo `{password, confirmation: "APAGAR"}`. Exige a senha de novo. As duas rotas com senha somam 5 tentativas por usuário em 15 min, num limitador separado do login. Apaga o `users` (o `ON DELETE CASCADE` leva sessões, importações e lançamentos), apaga o cookie e devolve 204. |

Regras comuns às três rotas:

- Todas exigem login (`CurrentUserId`) e o header `X-Carteira-Client`.
- O `user_id` vem só da sessão; não há id na URL, então não há recurso alheio para acessar.

**Formato do export (versão 1):**

```json
{
  "format": "carteira-export",
  "version": 1,
  "exported_at": "2026-11-16T22:00:00+00:00",
  "account": { "email": "...", "created_at": "..." },
  "sessions": [{ "created_at": "...", "expires_at": "...", "current": true }],
  "imports": [
    {
      "id": "...",
      "source": "...",
      "file_name": "...",
      "file_sha256": "...",
      "trades_read": 2,
      "trades_inserted": 2,
      "created_at": "..."
    }
  ],
  "trades": [
    {
      "id": "...",
      "import_id": "...",
      "trade_date": "2026-01-10",
      "ticker": "ITSA4",
      "side": "buy",
      "quantity": "100",
      "unit_price": "10",
      "fees": "0.00",
      "currency": "BRL",
      "created_at": "..."
    }
  ]
}
```

- Valores vão como **string decimal sem expoente** (quantidade e preço normalizados, como `"0.0000001"` e `"0"`; custos com 2 casas), como em toda a API. Instantes em ISO 8601 UTC; o nome do arquivo usa a data UTC.
- O `dedupe_key` fica de fora: é derivado e interno.

### Web

- Página **`/conta`** ("Conta e privacidade"), acessível pelo e-mail no topo da tela e pelo menu **Mais**, com três blocos:
  1. **Exportar meus dados:** um botão que baixa o JSON (`fetch` + `Blob`, com o mesmo cliente da API).
  2. **Sair dos outros dispositivos:** um botão que confirma com o número de sessões encerradas.
  3. **Apagar minha conta:** zona de perigo. Recomenda exportar antes, pede a senha e a digitação de `APAGAR`, e o botão só fica ativo com as duas. No sucesso, volta para a tela de login sem nada da conta na memória.
- O proxy do Next ganha `account` na lista de rotas repassadas.

## Testes (TDD, banco real)

- O export contém exatamente as importações e os lançamentos do usuário, sem hash de senha, hash de token nem `dedupe_key`.
- **Isolamento:** o export da Bia não traz nada da Ana; o revoke da Ana não derruba a sessão da Bia; o delete da Ana não apaga nada da Bia.
- O revoke mantém a sessão atual e derruba as outras (outro "aparelho" recebe 401).
- O delete recusa senha errada (403), confirmação errada (422) e excesso de tentativas (429). No sucesso, a sessão morre (401), o login volta a falhar e as linhas de `imports` e `trades` somem.
- As três rotas exigem login (401) e o header anti-CSRF (403).
- Web: `deleteConfirmationReady(password, typed)` no Vitest.

## Documentação

- Os READMEs de `routes/`, `application/`, `app/`, `app/conta/`, `components/` e `lib/`.
- `docs/fluxos.md`, ganhando a seção "Conta e privacidade".
- `docs/security/threat-model.md`: a pendência de LGPD é resolvida e o risco de exclusão acidental ou maliciosa é registrado.
- O dicionário de dados, se mudar algo. Não muda: não há tabela nova.
