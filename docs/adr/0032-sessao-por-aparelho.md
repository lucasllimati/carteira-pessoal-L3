# ADR 0032: sessão por aparelho, renovada pelo uso

- **Status:** Aceito
- **Data:** 2026-12-24
- **Decisores:** dono do projeto, que pediu "Aparelhos conectados" (N5); os prazos seguem a revisão de 2026-12-23 (E4b, R2 e R3).

## Contexto

A sessão valia 30 dias fixos, com uso ou sem. A pessoa não via onde a conta estava aberta, e só podia derrubar todos os outros aparelhos de uma vez. Antes de abrir o app para a família pela internet, um cookie roubado precisa durar menos e ser fácil de achar e encerrar.

## Decisão

- **Prazo:** 14 dias sem uso. Usar renova, até 90 dias depois do login; aí é preciso entrar de novo.
- **Uso anotado no máximo uma vez por hora**, numa transação própria e curta, para não gravar a cada clique nem prender a linha durante um pedido lento. Usa um pool próprio e mínimo; se não der para anotar, o pedido segue e o próximo tenta de novo.
- **Lista em Conta:** nome do aparelho, último uso e quando entrou. Desconectar pede a senha (e o código, com o 2FA), como "sair dos outros": só o cookie não basta para expulsar o dono.
- **Nome do aparelho** sai de uma lista fixa ("Chrome no Windows"). O `User-Agent` inteiro e o IP não são guardados.
- **`sessions.id`** nomeia a sessão na API. O hash do token continua sem sair do servidor.
- **Cookies `__Host-` em produção:** um middleware põe o prefixo na saída e tira na entrada; o nome curto vindo de fora é descartado, comparado como o Starlette o lê (sem brancos Unicode). No local, em `http`, o prefixo não funciona e o nome segue curto.

## Alternativas

- **Guardar IP e cidade:** ajuda a reconhecer, mas é dado pessoal a mais e a cidade exigiria um serviço externo.
- **Trocar o token a cada renovação:** limita mais um cookie roubado, mas pedidos simultâneos derrubariam a própria pessoa.
- **Trocar o nome do cookie em cada rota:** espalha a regra; no middleware ela fica num lugar só.

## Consequências

- O nome do aparelho é um apoio, não uma prova: quem rouba o cookie pode imitar o cabeçalho.
- "Último uso" pode atrasar até uma hora.
- Sessões abertas antes da migração 0067 aparecem como "Aparelho não identificado" até o próximo login e mantêm o prazo antigo até serem usadas.
