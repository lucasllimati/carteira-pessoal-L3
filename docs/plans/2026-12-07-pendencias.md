# Pendências que dependem do dono (2026-12-07)

Lista viva do que **não** dá para implementar sem material, decisão ou conta do dono.
Tudo o que não depende dele segue sendo implementado em PRs pequenos; ao resolver um
item abaixo, marque-o e registre o PR.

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
| M5 | Casos reais de IR no exterior | Listar dividendos, ganho de capital e REITs; base Lei 14.754/2023, a confirmar | aberto |
| M6 | Domínio e HTTPS no Cloudflare (necessário para notificações push) | Domínio no Cloudflare, túnel `cloudflared`, `TRUST_CLOUDFLARE_IP=true` antes de expor | aberto |
| M7 | Pluggy e consentimento para IA | Chaves do Pluggy só no `.env`; envio a terceiros só com opt-in | aberto |
| M8 | Fonte da série do IFIX | Link público ou arquivo (CSV da B3) | aberto |
| M9 | Nota de aluguel real para conferir o aviso "resumo não bate" | Versão anonimizada | aberto |
