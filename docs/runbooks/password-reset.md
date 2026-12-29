# Redefinir a senha de alguém (sem e-mail)

Quem tem a tela **Administração** faz os dois casos por lá: **Esqueceu a senha** e **Perdeu o celular**. Os comandos abaixo valem sempre, e são o único caminho para a conta de quem administra.

Quando uma pessoa da família esquece a senha (ADR 0010). Leva 1 minuto. Nenhum dado se perde: as chaves de cifra não dependem da senha.

## Passos

1. Na máquina do servidor, a partir da raiz do projeto (com o mesmo `.env` da API):

   ```bash
   uv run python -m carteira.admin reset-link pessoa@exemplo.com --base-url http://localhost:3000
   ```

   Use em `--base-url` o endereço que a pessoa abre no navegador (por exemplo, o do Cloudflare Tunnel).

2. O comando mostra um link `…/redefinir-senha#…`. Ele:
   - vale por **30 minutos**;
   - vale **uma vez só**;
   - deixa de valer se você gerar outro.

3. Entregue o link **só para a pessoa**, por um canal de confiança: pessoalmente ou numa mensagem para o celular dela. Não cole em grupo, e-mail compartilhado ou ticket.

4. A pessoa abre o link e escolhe a senha nova. Todos os aparelhos dela saem; ela entra de novo com a senha nova e, se tiver 2FA, com o código do aplicativo, que continua ligado.

## Se algo der errado

| Situação                                                          | O que fazer                                                                                     |
| ----------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| "Nenhuma conta com esse e-mail."                                  | Confira o e-mail da conta (o que a pessoa usa para entrar).                                     |
| "Link inválido ou vencido."                                       | Passaram 30 minutos, o link já foi usado ou outro foi gerado depois. Gere um novo.              |
| A pessoa também perdeu o celular do 2FA                           | Ela entra com um código de recuperação. Sem nenhum, veja "Perdeu o celular e os códigos".       |
| Você não reconhece um `password.reset_link` na atividade da conta | Alguém com acesso ao servidor gerou um link. Troque a senha e revise quem tem acesso à máquina. |

## Perdeu o celular e os códigos

1. Confirme por voz ou pessoalmente que o pedido é mesmo da pessoa. Mensagem escrita não basta: quem tomou a conta de e-mail dela também escreve.
2. Na máquina do servidor:

   ```bash
   uv run python -m carteira.admin disable-2fa pessoa@exemplo.com --yes
   ```

3. Todas as sessões caem. Ela entra com a senha e liga a verificação de novo, no celular novo. Se também esqueceu a senha, gere antes o link acima.

## O que fica registrado

- "Verificação em duas etapas desligada pelo administrador", na atividade da pessoa.

- Na atividade da conta (Conta e privacidade): "Link de redefinição de senha gerado pelo administrador" e "Senha redefinida pelo link do administrador".
- O link em si nunca é gravado: o banco guarda só o hash.
