# 0008. Verificação em duas etapas (TOTP) e chave de dados por pessoa

- **Status:** Aceito
- **Data:** 2026-11-21
- **Decisores:** dono do projeto. Pediu: "segurança antes de abrir para a família: login em dois fatores, dados pessoais cifrados, limite de requisições e tempo máximo por consulta".

## Contexto

O app vai ser aberto para a família e, depois, pela internet via Cloudflare Tunnel. Até aqui o login era só a senha (Argon2id, com limite de tentativas). A regra `security.md` pede três coisas:

- 2FA TOTP com o segredo cifrado;
- cifra campo a campo com chave por usuário para PII, tokens e o segredo TOTP;
- limite de requisições.

Havia ainda duas pendências no threat model: `statement_timeout` e o índice `(user_id, ticker)`.

## Decisão

- **TOTP (RFC 6238)** pelo `cryptography`, sem dependência nova para o código:
  - 6 dígitos a cada 30 s, aceitando o passo vizinho de cada lado;
  - um passo já aceito nunca entra de novo (`last_step`, gravado de forma atômica);
  - o QR é gerado no servidor com `segno` (Python puro) e vai como SVG em data URI, uma imagem sem script.
- **Login em duas etapas.** Com o 2FA ligado, a senha certa não abre sessão: abre um desafio aleatório num cookie HttpOnly e SameSite=Strict, que vence em 5 minutos e admite até 5 tentativas, reservadas de forma atômica antes de conferir o código. O banco guarda só o SHA-256 do desafio. O código certo troca o desafio por uma sessão. Erro de código responde 401 sem exceção, para a tentativa e a falha ficarem gravadas.
- **Limite por pessoa.** Cada login abre um desafio novo, então os códigos errados também contam por pessoa, somando os desafios: até 10 por hora e 30 por dia (429). A contagem é a própria auditoria (`2fa.code_failed`), no banco: vale com vários processos e depois de reiniciar, e a pessoa vê na atividade que alguém acertou a senha dela.
- **Códigos de recuperação.** São 10 códigos de 10 caracteres (cerca de 50 bits cada), mostrados uma vez. O banco guarda só o HMAC-SHA256 com uma chave derivada da `APP_MASTER_KEY` (HKDF): ~50 bits em SHA-256 puro cairiam em horas numa GPU a partir de um dump. Cada um vale uma vez, e o uso vai para a auditoria. Gerar novos ou desligar o 2FA pede a senha e um código.
- **Ações sensíveis com o 2FA ligado:** sair dos outros dispositivos e apagar a conta pedem a senha e também um código.
- **Ligar o 2FA** encerra as outras sessões, para que uma sessão roubada não continue valendo sem o código.
- **Chave de dados por pessoa (envelope).** Cada pessoa tem uma DEK aleatória de 256 bits, gravada embrulhada (AES-GCM, com a pessoa no contexto) pela `APP_MASTER_KEY`, que só existe no ambiente.
  - Cada campo é cifrado com a DEK, um nonce aleatório e um contexto (coluna + pessoa).
  - O primeiro campo cifrado é o segredo TOTP.
  - CPF e número de conta não são guardados: os textos livres recusam esse formato (`looks_like_account`).
- **Limite de alterações:** POST, PUT, PATCH e DELETE contam ao mesmo tempo por IP (até 600 por minuto, 30 importações) e por sessão (até 120, 10 importações), tudo ou nada, com 429 imediato. A tabela em memória nunca descarta o contador de quem está usando.
- **`statement_timeout` de 15 s** em toda conexão (a migração desliga para si), com mensagem própria quando estoura, e o índice `ix_trades__user_id_ticker`.

## Alternativas consideradas

- **WebAuthn/passkeys:** são melhores contra phishing, mas exigem https e um domínio fixo, que ainda não existem no uso local. Ficam para quando o túnel estiver de pé.
- **Biblioteca `pyotp`:** seria uma dependência a mais sem ganho, porque o `cryptography` já tem TOTP.
- **Limite no proxy (Cloudflare):** vai somar quando o túnel existir. O limite no app vale também no uso local.

## Consequências

- **Positivas:**
  - roubar a senha já não basta;
  - o segredo TOTP no banco não abre sem a chave mestra;
  - uma sessão, ou um IP, não consegue mais derrubar o app com alterações em massa;
  - uma consulta lenta não segura uma conexão para sempre.
- **Negativas:**
  - perder o celular e os códigos de recuperação tranca a conta, e não existe recuperação por e-mail;
  - os limitadores ficam em memória de um só processo (se houver vários, cada um conta à parte);
  - trocar a `APP_MASTER_KEY` exige reembrulhar as DEKs e invalida os códigos de recuperação, porque não há rotação automática;
  - quem tem a senha consegue bloquear a segunda etapa da pessoa por até uma hora, gastando o limite de erros (a pessoa vê na atividade; falta a troca de senha).
- **A revisar:** passkeys com o túnel; rotação da chave mestra; limite também no Cloudflare.
