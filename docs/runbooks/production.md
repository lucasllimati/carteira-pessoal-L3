# Modo de produção e abertura para a família

O `pnpm start:all` é o modo de desenvolvimento: recarrega ao editar, mostra `/docs` e aceita código menos restrito na página. Para usar de verdade, e obrigatoriamente antes de abrir para outra pessoa, use o modo de produção. Nada aqui é automático: quem liga, agenda e publica é você.

| | `pnpm start:all` | `pnpm start:prod` |
| --- | --- | --- |
| Web | `next dev` | `next build` + `next start` (mais rápido) |
| API | recarrega ao editar | fixa; religa sozinha se cair (até 5 vezes por serviço) |
| `/docs` e prévia sem login | ligados | desligados |
| Cookie da sessão | sem `Secure` no `http` local | sempre `Secure` |
| Verificação em duas etapas | opcional | obrigatória |
| Conta nova | primeira livre; depois, `ALLOW_REGISTRATION` | só com convite |
| Chaves do `.env` | não confere | recusa subir com chave fraca ou senha do banco vazia |

Nos dois modos, API, web e banco só escutam neste computador (`127.0.0.1`).

## Usar no seu computador

1. Deixe a pasta na `main` atualizada (`pnpm sync`) e feche o `pnpm start:all`.
2. Rode, na raiz do projeto:

   ```bash
   pnpm start:prod
   ```

   Ele confere as chaves do `.env`, monta o web, sobe o banco, faz o backup se houver migração nova, migra, sobe a API e o web e abre http://localhost:3000. Ctrl+C encerra a API e o web.

3. Mudou o código (depois de um `pnpm sync`)? Feche e rode de novo: em produção nada recarrega sozinho.

Use Chrome, Edge ou Firefox em `localhost`: o Safari não guarda cookie `Secure` em `http`.

**Se a API não subir** com `insecure configuration for prod`, a mensagem diz o que falta no `.env`: `APP_MASTER_KEY` (32 bytes em base64), `APP_SESSION_SECRET` (32 caracteres ou mais) ou `POSTGRES_PASSWORD`. **Não troque uma `APP_MASTER_KEY` que já tem dados:** siga [key-rotation.md](key-rotation.md).

## Ligar junto com o Windows (opcional)

No PowerShell, troque o caminho e rode uma vez:

```powershell
$acao = New-ScheduledTaskAction -Execute "cmd.exe" `
  -Argument '/c pnpm start:prod --no-browser > "%LOCALAPPDATA%\carteira-app.log" 2>&1' `
  -WorkingDirectory "C:\caminho\do\carteira-pessoal-L3"
$quando = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$regras = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "Carteira - app" -Action $acao -Trigger $quando -Settings $regras
```

- Roda quando **você entra** no Windows, porque o Docker Desktop precisa da sua sessão.
- O log recomeça a cada partida. Ele tem os endereços pedidos, nunca valores nem senhas.
- Havendo migração nova sem backup configurado, ele **para sem migrar**: não há quem responda "sim". Rode à mão.
- Para desfazer: `Unregister-ScheduledTask -TaskName "Carteira - app"`.

## Papel do banco sem superusuário

Sem isto, a API entra no banco como dono: uma falha nela alcançaria tudo, inclusive arquivos do contêiner. Com isto, ela só lê e grava linhas. Obrigatório antes de publicar.

1. Gere uma senha: `uv run python -c "import secrets;print(secrets.token_urlsafe(32))"`.
2. No `.env` (você mesmo edita), preencha `POSTGRES_APP_USER=carteira_app` e `POSTGRES_APP_PASSWORD=` com ela.
3. Reinicie o `pnpm start:prod`: ele cria o papel depois das migrações. À mão: `uv run python -m carteira.admin db-role`.

Para voltar atrás, esvazie as duas linhas e reinicie. Depois de restaurar um backup num banco novo, o `start:prod` recria o papel sozinho.

## Registros

O `pnpm start:prod` grava também em `logs/api.log` (até 5 MB, com 5 cópias antigas; CPF e números longos mascarados). Para ver tentativas de entrar:

```powershell
Select-String -Path logs\api.log* -Pattern "login (failed|blocked)|second step blocked"
```

Cada pessoa vê as próprias em Conta, na atividade: "Muitas senhas erradas seguidas no login".

## Abrir para a família (Cloudflare Tunnel)

### Antes, confira tudo

- [ ] `pnpm start:prod` funciona neste computador.
- [ ] BitLocker ligado, com a chave de recuperação guardada fora do computador.
- [ ] Backup diário com cópia fora da máquina e um teste de restauração feito ([backup-restore.md](backup-restore.md)).
- [ ] Papel do banco sem superusuário criado (acima).
- [ ] 2FA (código do aplicativo) ligado na sua conta. Em produção ele é obrigatório: quem não o ligou cai numa tela para ligar e não vê mais nada. Só a passkey não basta: a de `localhost` deixa de valer no passo 3.
- [ ] Firewall do Windows sem regra de entrada para as portas 3000, 8000 e 5432.

### Passos

1. No painel da Cloudflare, proteja **primeiro** o endereço (ex.: `carteira.exemplo.com`) com o Access: aplicação *self-hosted* e uma política *Allow*, com o e-mail de cada pessoa em **Include**. Se usar o código por e-mail (*One-time PIN*), ele vai em **Require**. Em Include, ele deixaria entrar qualquer pessoa.
2. Se o app instalado no celular ficar sem ícone, crie um *Bypass* **só** para `/manifest.webmanifest`, `/icons/*` e `/apple-icon.png`. Nunca para o site inteiro.
3. No `.env` (você mesmo edita):

   ```dotenv
   TRUST_CLOUDFLARE_IP=true
   WEBAUTHN_RP_ID=carteira.exemplo.com
   WEBAUTHN_ORIGINS=https://carteira.exemplo.com
   ```

   Sem a primeira linha, todas as pessoas dividem o mesmo limite de tentativas. As outras duas ligam a passkey nesse endereço e **invalidam** as cadastradas em `localhost`: cadastre de novo pelo endereço novo.

4. Reinicie o `pnpm start:prod`.
5. Crie o túnel no painel da Cloudflare (Networking, Tunnels), instale o `cloudflared` com o comando que ele mostra e publique o endereço apontando para `http://localhost:3000`. **Nunca** aponte para a porta 8000. O comando tem um token: trate-o como senha. Se o painel oferecer validar o token do Access no túnel, ligue e confira se os ícones do passo 2 ainda abrem: assim, um endereço que perca a política não expõe o app.
6. Convide cada pessoa: [family-invite.md](family-invite.md).

### Conferir, de um celular fora do Wi-Fi

- [ ] O endereço pede o login da Cloudflare **antes** de mostrar o app, e recusa um e-mail fora da lista.
- [ ] `https://carteira.exemplo.com/docs` não mostra a documentação da API.
- [ ] O login funciona e continua valendo ao recarregar.
- [ ] Todo endereço publicado no túnel tem uma política no Access.
- [ ] Errar a senha 5 vezes no celular e, logo depois, entrar no computador com o **mesmo e-mail** funciona. Se o computador também ficar bloqueado, o IP real não está chegando: desligue o túnel e confira o `TRUST_CLOUDFLARE_IP`.

### Fechar o acesso

No PowerShell, como administrador:

```powershell
Stop-Service cloudflared
Set-Service cloudflared -StartupType Disabled
```

Sem a segunda linha, o túnel **volta sozinho** quando o computador reinicia. Para reabrir: `Set-Service cloudflared -StartupType Automatic` e `Start-Service cloudflared`. O app continua em `localhost`.

Com o túnel ligado, use só o `pnpm start:prod`. O `pnpm start:all` se recusa a subir, mas não percebe um túnel ligado **depois** dele.

## O que ainda não foi testado

O túnel de verdade, o repasse do IP por ele e a tarefa agendada. Anote aqui a data da primeira vez que funcionar.
