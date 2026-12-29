# 0022. Login com passkeys (WebAuthn)

- **Status:** Aceito
- **Data:** 2026-12-09
- **Decisores:** dono do projeto. O roadmap pedia passkeys em "O que falta"; o ADR 0008 tinha deixado para quando o túnel existisse.

## Contexto

Hoje o login é senha (Argon2id) e, opcionalmente, o código TOTP (ADR 0008). A senha pode ser vazada ou digitada numa página falsa, e o código de 6 dígitos também é "pescável". Uma passkey (WebAuthn/FIDO2) é uma chave guardada no celular ou no computador:

- só assina para o domínio certo, então resiste a phishing;
- a pessoa confirma com a digital, o rosto ou o PIN do aparelho;
- o servidor guarda só a chave pública.

WebAuthn exige um contexto seguro: https, ou `localhost` no uso local. Por isso o domínio e as origens precisam vir da configuração.

## Decisão

- **Biblioteca:** `webauthn` (py_webauthn, da Duo Labs; versão 3.x). É mantida, tipada e cobre registro e autenticação. Antes de adotá-la, o `pip-audit` rodou sobre o lock e não achou vulnerabilidade.
- **Configuração:**
  - `WEBAUTHN_RP_ID` é o domínio da web, sem esquema nem porta (padrão `localhost`).
  - `WEBAUTHN_ORIGINS` traz as URLs exatas da web, separadas por vírgula (padrão `http://localhost:3000`).
  - `WEBAUTHN_RP_NAME` é o nome mostrado pelo aparelho.
  - A API recusa subir com uma origem fora do domínio do RP ID, uma origem com caminho, `http` fora de `localhost` ou um RP ID sem ponto (um sufixo como `com`).
  - Trocar o RP ID invalida as passkeys já cadastradas.
- **Cadastro (logado):**
  - Pede a senha de novo e, com o 2FA ligado, o código. Passa pelo limitador de reautenticação.
  - A API abre um desafio aleatório de 32 bytes, guardado no servidor por 5 minutos. Ele fica ligado ao navegador por um cookie HttpOnly e SameSite=Strict, e o banco guarda só o SHA-256 do token do cookie.
  - O aparelho cria uma credencial descoberta, com verificação do usuário obrigatória e atestação `none` (não confiamos no fabricante, só na chave).
  - O `user.id` do WebAuthn é o UUID interno da pessoa, sem e-mail. As credenciais já cadastradas vão em `excludeCredentials`.
  - Cada pessoa tem no máximo 10 passkeys, com nome curto (sem número de conta).
- **Desafio de uso único:** é apagado no mesmo comando em que é lido (`DELETE ... RETURNING`), dê certo ou não. Desafio vencido ou de outro propósito é recusado. O desafio de cadastro só vale para a pessoa que o abriu. A segunda chamada responde ao erro sem lançar exceção, para a transação gravar o consumo do desafio e a auditoria.
- **Credencial alheia:**
  - O `credential_id` é único no banco inteiro: a mesma credencial nunca vale para duas contas, e a mensagem não diz de quem ela é.
  - No login, o `userHandle` é obrigatório e tem de ser o da dona da credencial. Com a assinatura verdadeira e o `userHandle` de outra conta, a passkey é recusada e a dona vê `passkey.refused` na atividade.
- **Contador de assinaturas:**
  - Se o aparelho conta, o número tem de subir. Senão a passkey é recusada, e `passkey.cloned` vai para a atividade como possível cópia.
  - Passkeys sincronizadas (Apple, Google) mandam sempre 0, o que é aceito.
  - O valor novo é gravado de forma atômica, só se ninguém usou a passkey desde a leitura.
- **Login sem senha:**
  - A tela de entrada mostra **Entrar com chave de acesso** (o texto da tela chama a passkey de "chave de acesso") quando o navegador oferece.
  - A API abre um desafio de login sem pessoa, com limite próprio por IP. O aparelho escolhe a passkey e assina.
  - Com tudo certo, a sessão abre e `passkey.login` vai para a atividade.
- **Convivência com senha e TOTP:**
  - A senha continua valendo como alternativa, com o 2FA de sempre.
  - A passkey já traz dois fatores: o aparelho (algo que a pessoa tem) e a biometria ou o PIN (algo que ela é ou sabe). Por isso vale como fator forte e abre a sessão sem pedir o código do 2FA, mesmo com ele ligado.
- **Senha nova derruba as passkeys.** Trocar a senha ou redefini-la pelo link do administrador apaga as passkeys e os desafios abertos. Uma passkey entra sem a senha: se alguém a cadastrou às escondidas, trocar a senha precisa tirar esse acesso. A pessoa cadastra de novo as suas.
- **Sair dos outros dispositivos** derruba também os desafios de passkey abertos. As passkeys continuam, cada uma com o botão de remover.
- **Remover pede a senha** (e o código, com 2FA). Renomear não pede.
- **Exportação (LGPD):** v30 traz nome, datas e se a passkey está sincronizada. Nunca traz a chave pública nem o id da credencial.

## Alternativas consideradas

- **`fido2` (python-fido2, Yubico):** é completa, mas foca no cliente e no CTAP, e a API do lado do servidor é mais baixa. A py_webauthn é mais direta para um relying party.
- **Implementar a verificação à mão:** CBOR, COSE e as regras do WebAuthn têm muitos detalhes de segurança. Não compensa.
- **Passkey só como segundo fator (depois da senha):** perde o principal ganho, que é entrar sem digitar uma senha que pode ser pescada.
- **Desafio só no cookie assinado, sem banco:** não seria de uso único sem guardar o estado em algum lugar.
- **Exigir atestação do fabricante:** é complexo e não traz ganho para uso familiar, e passkeys sincronizadas não atestam.

## Consequências

- **Positivas:**
  - entrar sem senha, resistente a phishing;
  - o banco não guarda segredo nenhum da passkey;
  - cópia da credencial e credencial de outra conta ficam visíveis na atividade.
- **Negativas:**
  - funciona só em https ou `localhost`, e o RP ID precisa estar certo em cada ambiente;
  - trocar a senha obriga a cadastrar as passkeys de novo;
  - o limite de 10 passkeys não é travado contra cadastros em paralelo (no pior caso passa um pouco de 10; risco aceito);
  - quem tem o aparelho destravado (PIN conhecido) entra sem a senha. É o mesmo risco do gerenciador de senhas do aparelho.
- **A revisar:** passkey como reautenticação nas ações sensíveis, no lugar da senha; aviso das passkeys existentes ao ligar o 2FA.
