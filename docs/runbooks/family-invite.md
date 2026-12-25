# Convidar alguém da família

Fora do computador local o cadastro é fechado: só entra quem recebe um convite seu. Leva 1 minuto.

Com a tela **Administração** liberada para a sua conta, dá para convidar por lá, em **Convites**. Para liberar, ligue antes a verificação em duas etapas em Conta e rode uma vez: `uv run python -m carteira.admin grant-admin seu-email@exemplo.com`.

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

3. Entregue o link **só para a pessoa**, por um canal de confiança. Não cole em grupo nem em ticket. Use a [mensagem pronta](#mensagem-pronta-para-enviar) abaixo: ela já explica a senha, a proteção da conta e como instalar no celular.

4. A pessoa abre o link, escolhe e-mail e senha e já entra. Se a senha for fraca ou o e-mail já existir, o convite continua valendo para a próxima tentativa.

5. Para a pessoa poder entrar com chave de acesso (passkey, ADR 0022) por esse endereço, o `.env` da API precisa de `WEBAUTHN_RP_ID` igual ao domínio (ex.: `carteira.exemplo.com`) e `WEBAUTHN_ORIGINS` com a URL exata (ex.: `https://carteira.exemplo.com`). Sem isso, a chave de acesso só funciona em `localhost` (e a tela pede à pessoa que avise quem cuida do app). Trocar o domínio depois invalida as passkeys cadastradas.

## Mensagem pronta para enviar

Troque o que está entre colchetes e mande **só para a pessoa**. Ajuste o último parágrafo ao que você realmente faz com o acesso.

```text
Oi, [nome]! Montei um app para a gente acompanhar os investimentos e as finanças. Cada pessoa tem a própria conta, e os dados de uma não aparecem para a outra (só se você escolher compartilhar).

Para entrar:
1. Abra este link. Ele vale 7 dias e serve para uma conta só: [LINK]
2. Escolha seu e-mail e uma senha de 12 ou mais caracteres (uma frase serve). Não use a senha de outro lugar.
3. Depois de entrar, abra "Conta e privacidade" (no celular, o círculo com a sua inicial no topo) e ligue a verificação em duas etapas (2 minutos): sem ela, só a senha protege seus dados. Se quiser, cadastre também uma chave de acesso (digital, rosto ou PIN) para entrar sem digitar a senha.
4. Para ter o app no celular, use "Conta e privacidade" > "Instalar no celular" (no iPhone, pelo Safari).

Esqueceu a senha ou deu algum erro? Me chame. Quem cuida do app (eu) guarda a chave de criptografia e, tecnicamente, consegue abrir os dados; [uso isso só para manutenção e backup].
```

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
