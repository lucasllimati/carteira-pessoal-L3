# 0047. Relatório do mês para a família: uma página, com permissão própria

- **Status:** Aceito (amplia a 0018 e a 0026)
- **Data:** 2026-12-27
- **Decisores:** dono do projeto

## Contexto

O dono pediu uma página do mês com patrimônio, proventos, metas e gastos, para mostrar a quem só vê. A ADR 0018 deixou metas, aportes e a evolução do patrimônio fora do compartilhamento: o custo mês a mês mostra quanto a pessoa aportou.

## Decisão

- **Permissão separada** em cada acesso: `portfolio_shares.allow_report` (migração 0096, exportação v74), desligada por padrão. Os acessos que já existiam não mudam; para liberar, o dono tira e dá de novo, com a senha, como na ADR 0026.
- **Contas e gastos continuam atrás de `allow_finance`.** Sem ela, o relatório mostra só investimentos, proventos e metas, e diz que falta o resto.
- **Duas rotas só de leitura:** `GET /family/report?month=` (o da própria pessoa, para ler junto, imprimir ou guardar em PDF) e `GET /shared/{id}/report?month=`, com as defesas da `/shared/{id}`: 404 sem permissão, anti-CSRF, `no-store`, uma leitura por vez, abertura gravada na auditoria do dono antes da leitura, tetos diários somados e últimos 12 meses.
- **Só somas:** patrimônio no fim do mês e do anterior, proventos do mês por moeda, metas de patrimônio e de renda passiva e os totais da ADR 0026. Nada de códigos, quantidades, contas, lançamentos ou objetivos com nome.
- **Evolução** (2026-12-27): o relatório traz também o patrimônio, os proventos e, com `allow_finance`, entradas e gastos mês a mês. São as mesmas somas que abrir cada mês já mostrava, só dos últimos 12 meses. O patrimônio aparece dividido em bolsa e renda fixa.
- **Sem cotação:** a bolsa entra pelo custo, porque o app não guarda o valor de mercado de cada mês e buscar preço mandaria os códigos do dono a um terceiro. O patrimônio é em reais; o dólar fica fora e a tela avisa. Nesse caso, e sem as contas, a meta aparece sem barra: o progresso pareceria menor do que é.

## Alternativas consideradas

| Alternativa                        | Por que não                                                                   |
| ---------------------------------- | ----------------------------------------------------------------------------- |
| Liberar para quem já vê a carteira | Mostraria a evolução e as metas sem o dono escolher.                          |
| Mandar por e-mail todo mês         | O app não envia e-mail, e o relatório sairia do controle do dono.             |
| Guardar cada relatório pronto      | Tirar o acesso teria de apagar cópias; calcular na hora garante que ele some. |

## Consequências

- **Positivas:** uma página só para conversar sobre o mês, que também serve impressa.
- **Negativas / custos:** corrigir um lançamento antigo muda o relatório daquele mês.
- **Revisar quando:** a família pedir os objetivos com nome ou o valor de mercado do mês.
