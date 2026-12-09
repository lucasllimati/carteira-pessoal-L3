# Convidar alguém da família

Fora do computador local o cadastro é fechado: só entra quem recebe um convite seu. Leva 1 minuto.

## Passos

1. Na máquina do servidor, a partir da raiz do projeto (com o mesmo `.env` da API):

   ```bash
   uv run python -m carteira.admin invite --base-url https://carteira.exemplo.com
   ```

   Use em `--base-url` o endereço que a pessoa abre no navegador (por exemplo, o do Cloudflare Tunnel).

2. O comando mostra um link `…/#convite=…`. Ele:
   - vale **7 dias**;
   - vale **uma conta só**: depois do cadastro não abre outra;
   - não fica gravado em claro (o banco guarda só o hash) nem em log.

3. Entregue o link **só para a pessoa**, por um canal de confiança. Não cole em grupo nem em ticket.

4. A pessoa abre o link, escolhe e-mail e senha e já entra. Se a senha for fraca ou o e-mail já existir, o convite continua valendo para a próxima tentativa.

5. Para a pessoa poder entrar com passkey (ADR 0021) por esse endereço, o `.env` da API precisa de `WEBAUTHN_RP_ID` igual ao domínio (ex.: `carteira.exemplo.com`) e `WEBAUTHN_ORIGINS` com a URL exata (ex.: `https://carteira.exemplo.com`). Sem isso, a passkey só funciona em `localhost`. Trocar o domínio depois invalida as passkeys cadastradas.

## Ver e cancelar convites

```bash
uv run python -m carteira.admin invite-list
uv run python -m carteira.admin invite-revoke <código>
```

A lista mostra o código curto de cada convite, quando foi emitido, quando vence e se está pendente, usado ou vencido. Para cancelar um pendente (link enviado para a pessoa errada), use o código com 6 ou mais caracteres. Quando alguém usa um convite, a conta nova registra "Conta aberta com convite" na própria auditoria.

## Se der errado

- "Convite inválido ou vencido": gere outro (o anterior não precisa ser cancelado; ele vence sozinho).
- A pessoa esqueceu a senha depois: veja [password-reset](password-reset.md).

## Limpeza periódica

A API apaga sozinha, ao subir e depois a cada hora, as sessões, os desafios do 2FA e os links de redefinição vencidos e os convites vencidos ou usados há mais de 30 dias. Os convites recentes continuam visíveis em `invite-list`. O intervalo vem de `AUTH_CLEANUP_INTERVAL_MINUTES` no `.env` (em minutos; `0` desliga).

Para rodar na hora, sem esperar: `python -m carteira.admin cleanup`. É seguro repetir.
