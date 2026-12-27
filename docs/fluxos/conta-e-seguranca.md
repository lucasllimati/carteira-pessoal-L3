# Conta, família e segurança

Carteiras, família, preferências, LGPD, camadas de proteção e backup. [Todos os fluxos](README.md).

- **Ocultar valores esconde também as proporções:** com os valores ocultos, os gráficos de colunas (proventos por mês, compras e vendas, rendimento da reserva, ganho de capital, número mágico) dão lugar a um aviso, e as barras que comparam valores (ranking, gastos por categoria, proventos por ativo, progresso da reserva) ficam vazias. As barras de alocação continuam, porque só repetem o percentual que segue visível.
- **Instalar como app:** no Chrome/Edge (Android ou computador), **Instalar app** no menu; no iPhone, Safari → Compartilhar → **Adicionar à Tela de Início**. Abre em tela cheia com o ícone e o nome "Carteira". O app instalado é o mesmo site, precisa de conexão com o servidor e não guarda nada offline (o service worker só mostra avisos). No celular, a instalação exige HTTPS (o endereço do túnel com domínio). Em **Conta**, o cartão **Instalar no celular** traz os passos para iPhone, Android e computador e avisa quando a tela foi aberta sem https (revisão 2026-12-23, E5).
- **Avisos neste aparelho (ADR 0038):** em Conta, aba Este aparelho. Desligado de fábrica. Depois das 9h, uma vez por dia, avisa DARF e fatura a 3 dias do vencimento, no dia e logo depois de vencer; se a pessoa marcar, também o ativo acompanhado que chegou ao preço teto ou ao P/VP definido (só então os códigos vão ao Yahoo). Chega com o app fechado e nunca mostra valores. Exige https e o computador do servidor ligado; no iPhone, só com o app na Tela de Início.
- **Folha para a família** (Família → Abrir a folha): onde está cada conta e investimento, para imprimir e guardar. Não tem senhas; os valores só entram se a pessoa marcar.
- **Relatório do mês** (Família → Abrir o relatório, ADR 0047): patrimônio no fim do mês, proventos, metas, entradas e gastos numa página, para ler junto, imprimir ou guardar em PDF. Quem recebeu acesso com essa permissão abre o relatório da outra pessoa na mesma tela, e cada abertura fica registrada.
- **Tela inicial:** na primeira entrada (Visão geral ainda vazia) e em Conta, a pessoa escolhe onde o app abre: Visão geral, Finanças, Patrimônio ou Agenda. Vale ao abrir uma aba ou entrar na conta; depois, o menu funciona normalmente, e um link direto é respeitado. Fica só neste navegador, por pessoa.
- **Só gastos:** na mesma tela, a pessoa pode deixar o menu só com o dia a dia e abrir em Finanças. É preferência deste navegador: nada é apagado, os investimentos continuam em "Ir para…" e, no celular, em "Mais".
- **Privacidade neste navegador (Conta):** "Abrir sempre com os valores ocultos" (a Visão geral abre com `•••••` e o olho revela) e "Sair sozinho depois de ficar parado" (5, 15, 30 min ou 1 h; padrão nunca). A saída por inatividade encerra a sessão no servidor e a tela de entrada explica uma vez. Só neste navegador, por pessoa; nada vai ao servidor.
- **Primeiros passos da carteira:** na Visão geral, uma linha que abre quatro passos (trazer da B3, conferir as posições, definir uma meta, ligar as cotações), o próximo com a dica e o atalho; "Já conferi" marca o segundo, as cotações se ligam no próprio cartão (só os códigos saem) e "Não mostrar mais" o esconde neste navegador. Some quando tudo estiver feito.
- **LGPD:** cada pessoa exporta tudo o que é dela em JSON (`POST /account/export`, que pede a senha e, com 2FA, o código; o download fica na atividade) e pode apagar a conta, com senha e a palavra `APAGAR`; o `ON DELETE CASCADE` leva sessões, importações, lançamentos, eventos, proventos, investimentos por valor, reserva, classes, metas, preço teto, metas por ativo, lista de acompanhamento e auditoria. Também pode sair dos outros dispositivos. Plano: [plans/2026-11-16-lgpd-account.md](../plans/2026-11-16-lgpd-account.md). Entram também as carteiras e os DARFs pagos.

## Várias carteiras (ADR 0009)

- Cada pessoa tem até 10 carteiras; a **principal** é a do imposto de renda e da reserva, e as outras servem para acompanhar e simular.
- O seletor no topo troca a carteira em uso. A escolha fica no navegador e vai em todo pedido no header `X-Carteira-Portfolio`; o servidor só aceita uma carteira da própria pessoa.
- Lançamentos, importações, proventos, eventos, renda fixa, metas e preço teto são por carteira. Classe do ativo, lista de acompanhamento, meta da reserva e prejuízo inicial do IR são da pessoa.
- `/imposto` e `/reserva` usam sempre a principal. Tornar outra carteira principal (tela **Carteiras**, com confirmação) move o imposto para ela; nada é apagado.

## Visão da família (ADR 0018)

- Na tela **Família**, a pessoa escolhe uma carteira, informa o e-mail de outra conta do app e confirma a senha (e o código, com 2FA). Pode permitir ou não cotações.
- Quem recebe abre em **Compartilhadas com você** e vê posições, renda fixa e outros e proventos, sem alterar nada. Os totais de Finanças só com a permissão própria (abaixo).
- A leitura passa só por `GET /shared/{id}`; as rotas normais continuam respondendo 404 para carteira de outra pessoa.
- Cada abertura aparece na atividade de quem compartilhou. O acesso sai quando essa pessoa tira, quando quem vê sai, ou quando a carteira ou uma das contas é apagada.
- **Investimentos da família** (ADR 0021): com alguma carteira compartilhada com ela, a pessoa clica em **Somar** e vê o total em reais (dólar pela PTAX), por pessoa e por classe: as carteiras dela mais as compartilhadas. Só leitura, por `GET /family/overview`; cada carteira alheia somada aparece na atividade do dono, e um acesso tirado sai da soma na hora.
- **Finanças (ADR 0026):** ao dar o acesso, uma caixa à parte (desligada) deixa a pessoa ver os totais do mês: saldo de contas e cartões, o que entrou e saiu e o total por categoria. Lançamentos e descrições nunca aparecem. Para mudar depois, tirar o acesso e dar de novo.

## Segurança

```mermaid
flowchart TD
  A[Claude: deny de segredos e comandos destrutivos] --> B[pre-commit: gitleaks, ruff S, chave privada, pip-audit]
  B --> C[PR: gitleaks, pip-audit, pnpm audit, semgrep, Trivy]
  C --> D[Semanal: OWASP ZAP baseline]
  D --> E[Revisões: /security-check, security-auditor, /security-review]
  E --> F[Runtime: authz por usuário, Argon2id+TOTP, AES-GCM, redação de PII]
```

- **Aparelhos conectados** (Conta, ADR 0032): lista onde a conta está aberta, com o último uso, e desconecta um ou todos os outros com a senha (e o código do 2FA). A sessão acaba com 14 dias sem uso; usada, vale até 90 dias do login. Rotas `GET /account/sessions` e `POST /account/sessions/{id}/revoke`.
- **Login com verificação em duas etapas** (opcional por pessoa, ADR 0008): senha certa → desafio de 5 min em cookie HttpOnly → código do aplicativo (ou de recuperação) → sessão. Até 5 tentativas por desafio e 10 códigos errados por hora (30 por dia) por pessoa; cada erro aparece na atividade da conta. Com o 2FA ligado, sair dos outros dispositivos e apagar a conta pedem também o código.
- **Login com chave de acesso (passkey)** (ADR 0022): em Conta, a pessoa confirma a senha (e o código, com 2FA) e cadastra uma chave de acesso no aparelho (digital, rosto ou PIN). Na entrada, **Entrar com chave de acesso** pede um desafio de uso único (5 min, cookie HttpOnly), o aparelho assina e a sessão abre sem senha e sem código do 2FA (a verificação do usuário já é obrigatória). A senha continua valendo. Trocar ou redefinir a senha apaga as chaves de acesso. Domínio e origens vêm de `WEBAUTHN_RP_ID` e `WEBAUTHN_ORIGINS` (https fora de `localhost`); se faltarem, a tela manda avisar quem cuida do app, em vez de culpar o navegador.
- **Proteja sua conta (2 min):** enquanto a verificação em duas etapas está desligada, uma faixa aparece em qualquer tela, menos Conta, e leva a `/conta?aba=seguranca`, que fica no topo de Conta. A chave de acesso não apaga a faixa: ela deixa entrar sem digitar a senha, mas a senha continua valendo, e só o 2FA barra quem a descobrir. "Agora não" esconde por 7 dias neste navegador (preferência por pessoa, só a data do clique). A tela de entrada e Conta dizem a verdade sobre quem vê os dados: quem cuida do app guarda a chave e, tecnicamente, consegue abrir (E9, E10).
- **Administração** (`/administracao`, ADR 0033): só para a conta marcada com `python -m carteira.admin grant-admin <e-mail>` (precisa do 2FA ligado). Pede a senha e o código e fica aberta por 15 minutos: pessoas e aparelhos, link de senha, desligar o 2FA de quem perdeu o celular, convites, saúde do servidor, backup e últimos acessos. A central ([ADR 0050](../adr/0050-central-da-administracao.md)) mostra pedidos, erros, lentidão, fontes externas, tarefas automáticas, banco e disco. Não mostra dado financeiro de ninguém.
- **Convite para a família:** fora do computador local o cadastro é fechado. Quem administra o servidor roda `python -m carteira.admin invite --base-url <endereço>` e entrega o link `<endereço>/#convite=...` à pessoa; ele vale uma conta e 7 dias. Ao abrir o link, a tela já vem no "Criar conta"; o token fica depois do `#` (não vai ao servidor até o cadastro) e é apagado da barra de endereço. Se o cadastro falhar (e-mail já em uso, senha fraca), o convite continua valendo. Runbook: [convite-familia](../runbooks/family-invite.md).
- **Trocar e redefinir a senha** (ADR 0010): em Conta e privacidade, a troca pede a senha atual (e o código, com 2FA), encerra os outros aparelhos e troca o cookie deste. Quem esqueceu pede a quem administra o servidor, que roda `python -m carteira.admin reset-link <e-mail>` e entrega o link (uso único, 30 min, token depois do `#`); a página `/redefinir-senha` grava a senha nova, encerra todas as sessões e mantém o 2FA. Passo a passo em `docs/runbooks/password-reset.md`.
- **Limpeza periódica:** sessões, desafios do 2FA e das passkeys e links de redefinição vencidos, convites vencidos ou usados há mais de 30 dias e a auditoria com mais de `AUDIT_RETENTION_DAYS` dias (padrão 730, decisão D3), são apagados por uma tarefa da própria API a cada `AUTH_CLEANUP_INTERVAL_MINUTES` (padrão 60; 0 desliga) e por `python -m carteira.admin cleanup`.
- **Erro numa tela:** se uma tela falhar ao desenhar, o app mostra "Esta tela deu erro" dentro da moldura (menu e cabeçalho continuam), com "Tentar de novo" e um link para a visão geral; se a falha for na própria moldura, a página inteira é trocada pela mesma mensagem. A mensagem técnica nunca aparece: só uma referência curta (`digest`) que quem cuida do servidor acha no log. O aviso de backup atrasado, que toda a família vê, não traz o comando do administrador. Revisão 2026-12-23 (E1 e E6).
- **Repositório público** (desde 06/12/2026): secret scanning e push protection do GitHub, gitleaks no PR e no push, `main` protegida contra force push e exclusão, `.gitignore` que barra PDFs, planilhas, exportações e dumps; nunca commitar dado real.
- **Limites de uso:** alterações por IP e por sessão por minuto (429), `statement_timeout` de 15 s em toda consulta ("a operação demorou demais"), limitadores próprios para login, cadastro e reautenticação.
- **Cifra campo a campo:** segredo TOTP com a chave de dados da pessoa (AES-256-GCM, embrulhada pela `APP_MASTER_KEY`); códigos de recuperação só como HMAC.
- Achado **crítico/alto bloqueia o merge**.
- Toda mudança de superfície de ataque atualiza o [threat model](../security/threat-model.md), que também guarda o histórico das revisões.
- Detalhes em [security/README.md](../security/README.md).

## Aviso de backup atrasado

Com `BACKUP_DIR` configurado, a Visão geral avisa quando o último backup passou de 7 dias ou não há nenhum na pasta (`GET /account/backup-status`: só a data, pelo nome do arquivo; nunca o caminho). O app não roda o backup sozinho. Com `BACKUP_COPY_DIR` (D4, opcional), o `admin backup` copia o mesmo arquivo cifrado para essa pasta fora do repositório, com a mesma retenção (runbook `backup-restore.md`). A chave mestra é trocada com `admin rotate-master-key` (runbook `key-rotation.md`).
