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

## Se der errado

- "Convite inválido ou vencido": gere outro (o anterior não precisa ser cancelado; ele vence sozinho).
- A pessoa esqueceu a senha depois: veja [password-reset](password-reset.md).
