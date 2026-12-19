# Pendências que dependem do dono (2026-12-07)

Lista viva do que **não** dá para implementar sem material, decisão ou conta do dono.
Tudo o que não depende dele segue sendo implementado em PRs pequenos; ao resolver um
item abaixo, marque-o e registre o PR.

Conferida de novo em 2026-12-18: as decisões D1 a D5 estão tomadas e implementadas; seguem abertos os itens M1 a M9 e as dúvidas fiscais abaixo.

## Decisões

| # | Pendência | Recomendação | Status |
| --- | --- | --- | --- |
| D1 | "Para terceiros (a receber)" fica fora das médias de gasto e da taxa de poupança? | Sim | decidido (implementado) |
| D2 | Item 15: gasto médio contra a cobertura da reserva (depende de D1) | Fazer depois de D1 | decidido (implementado) |
| D3 | Retenção da auditoria | 2 anos | decidido (2 anos) e implementado: `AUDIT_RETENTION_DAYS` (padrão 730) na limpeza periódica; exportação em páginas |
| D4 | Destino da segunda cópia do backup (pasta, disco ou nuvem) | Pasta fora do projeto, opcional e desligada por padrão | decidido e implementado: `BACKUP_COPY_DIR` (arquivo já cifrado, mesma retenção, recusada dentro do repositório) |
| D5 | Item 17: média de proventos do ano ÷ mês atual no número mágico | Não mudar: é regra explícita do dono | decidido (mantido) |

## Material ou conta que só o dono tem

| # | Pendência | Como conseguir | Status |
| --- | --- | --- | --- |
| M1 | IRPF do aluguel (texto oficial 2026) | Perguntão do IRPF da Receita; colar o trecho e o link | aberto |
| M2 | Arquivo "Posição" da B3 anonimizado | Portal do Investidor, Extratos; anonimizar e guardar em `anonimizado` | aberto |
| M3 | CSV de corretora estrangeira anonimizado | Exportar o histórico, remover nome e conta | aberto |
| M4 | Fonte fiscal para os recibos | Norma ou guia da Receita para o tipo de recibo desejado | aberto |
| M5 | Casos reais de IR no exterior | A apuração já existe (aba Exterior, 2026-12-18); falta conferir com um caso seu: dividendos com imposto retido, ganho de capital e REITs | aberto |
| M6 | Domínio e HTTPS no Cloudflare (necessário para notificações push) | Domínio no Cloudflare, túnel `cloudflared`, `TRUST_CLOUDFLARE_IP=true` antes de expor | aberto |
| M7 | Pluggy e consentimento para IA | Chaves do Pluggy só no `.env`; envio a terceiros só com opt-in | aberto |
| M8 | Fonte da série do IFIX | Link público ou arquivo (CSV da B3) | aberto |
| M9 | Nota de aluguel real para conferir o aviso "resumo não bate" | Versão anonimizada | aberto |

## Dúvidas fiscais que esperam a sua resposta

Estão em [`docs/fiscal/duvidas.md`](../fiscal/duvidas.md). Enquanto não houver fonte legal ou decisão sua, o app usa a regra mais conservadora e mostra "para conferir". Abertas em 2026-12-18 (as dúvidas 3, 6, 7, 12, 14 e 26 você decidiu manter como estão; a 10, a 11 (com o resgate parcial pelo custo proporcional), a 18 e a 30 (JCP a receber como lembrete sem código) estão feitas):

| # | Tema | O que falta decidir |
| --- | --- | --- |
| 2 | Proventos | IRRF de 10% sobre dividendos acima de R$ 50 mil/mês e a tributação mínima (Lei 15.270/2025) |
| 5 | Day trade | A ordem dos negócios no mesmo dia e a regra da mesma corretora |
| 13 e 15 | FII e IRRF | Parciais: prejuízo de Fiagro e IRRF com várias corretoras |
| 23 | Aluguel | Regras da remuneração e do reembolso (junto com M1) |
| 31 | Renda fixa | Renovação automática de LCI/LCA antigas depois de 2026 (Lei 15.588/2026) e IOF de LCI/LIG antes de 30 dias; hoje a pessoa escolhe a tributação |
