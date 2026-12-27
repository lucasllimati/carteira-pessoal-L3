# Revisão geral e novas melhorias (2026-12-27)

Pedido do dono em 2026-12-27: fazer o que falta, revisar o projeto inteiro de novo e listar melhorias. Nada do plano anterior ficou por programar: o que resta está nas [pendências](2026-12-07-pendencias.md) (só o dono faz) ou espera a Receita (período do IRPF 2027).

## O que foi revisado

- As 38 telas em 1366 e 390 px, com a carteira de demonstração: tempo, erros, acessibilidade (axe), rolagem lateral, saltos e alvos de toque. Sem erro de tela, sem violação do axe e sem rolagem lateral. Os 429 vistos vieram do próprio teste, que abre cinco telas ao mesmo tempo.
- Open Finance: a Pluggy de verdade respondeu e recusou chaves inventadas, com a mensagem certa. A leitura com um banco real ainda depende do dono.
- Dependências: nada novo no `pip-audit` (Pillow segue aceito até 2027-01-21); só o TypeScript 7 tem versão mais nova.

## Corrigido nesta revisão

| Onde                                      | O que era                                                           | Agora                                                     |
| ----------------------------------------- | ------------------------------------------------------------------- | --------------------------------------------------------- |
| Finanças → Bancos                         | "Item ID" sem dizer o que é nem onde fica                           | Passos, exemplo do formato e a diferença para o Client ID |
| Fechamento                                | As partes chegavam aos poucos e empurravam as de baixo (salto 0,18) | Abre de uma vez (0,005)                                   |
| Compras e vendas, no celular              | 0,147                                                               | 0,03                                                      |
| Conta, no celular                         | 0,104                                                               | 0,002                                                     |
| Análise → Ações, no celular               | 0,108                                                               | 0                                                         |
| Ativo                                     | 0,059                                                               | 0,016                                                     |
| Códigos dos ativos e "Editar" do Cadastro | 20 px de altura para clicar                                         | 24 px                                                     |

Abaixo de 0,1 o salto é considerado bom. FIIs no celular fica em 0,09: os avisos dos fundos só aparecem quando há algum.

## Novas melhorias

Escolhidas todas pelo dono em 2026-12-27. Conferidas no código uma a uma: K7 existia em parte (tarifas e IOF, sem os juros) e K8 também (soma por etiqueta, sem teto). **Esforço:** P (até meio dia), M (um PR), G (vários PRs).

| #   | Ideia                                        | O que resolve                                                                                                                         | Esf. |
| --- | -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| K1  | **Prévia antes de ligar o banco**            | Quantos lançamentos vêm, quais já estão no app e o saldo que vai ficar, antes de gravar. Hoje "Ligar" já grava                        | M    |
| K2  | **Aviso de banco para renovar**              | No celular, quando a autorização vence ou a leitura falha há dias. Hoje só aparece ao abrir Finanças                                  | P    |
| K3  | **Tudo em dia?**                             | Um lugar com a última leitura de cada fonte: bancos, cotações, proventos da B3, CVM e backup, e o que fazer com a que parou           | M    |
| K4  | **Lixeira de 30 dias**                       | Recuperar um lançamento, uma compra ou um investimento apagado sem querer                                                             | M    |
| K5  | **Cota dos fundos e da previdência sozinha** | O saldo de fundo, PGBL e VGBL pelo CNPJ, com a cota diária que a CVM publica. Hoje é digitado                                         | M    |
| K6  | **Qual investimento resgatar primeiro**      | Precisa de R$ X: compara imposto, IOF, vencimento e taxa de cada título                                                               | M    |
| K7  | **Quanto paguei de juros e tarifas**         | Juros do cartão, cheque especial, anuidade e tarifas somados no ano, com o que mais pesou                                             | P    |
| K8  | **Viagem ou projeto com teto**               | Uma etiqueta com valor máximo e datas: quanto já foi e quanto resta                                                                   | P    |
| K9  | **FGTS**                                     | Saldo e rendimento, à parte do patrimônio livre                                                                                       | P    |
| K10 | **Aviso do dólar**                           | Aviso quando o dólar chega ao valor escolhido, para quem investe fora                                                                 | P    |
| K11 | **Telas longas no celular**                  | Proventos (12 mil px), Posições (11 mil), Risco e Compras e vendas (9 mil): resumo primeiro e o resto recolhido                       | M    |
| K12 | **Conferir investimentos pelo Open Finance** | Comparar a posição da corretora com a do app e mostrar só a diferença. Antes, ver se o acesso pessoal da Pluggy entrega investimentos | G    |

**Por dentro (o dono não vê, mas evita erro):**

| #   | Ideia                                                                        | Por quê                                               | Esf. |
| --- | ---------------------------------------------------------------------------- | ----------------------------------------------------- | ---- |
| Q1  | Teste que compara os tipos de `lib/api.ts` com a API                         | São escritos à mão: campo renomeado só quebra na tela | M    |
| Q2  | Dividir `lib/api.ts` (4,8 mil linhas) e `repositories.py` (4,1 mil) por área | Cada mudança mexe nos mesmos arquivos e gera conflito | M    |
| Q3  | Reprovar tela com salto acima de 0,1                                         | `screens.py` já mede; hoje ninguém é avisado          | P    |
| Q4  | TypeScript 7                                                                 | Conferir antes se o ESLint e o Next já aceitam        | P    |

**Situação em 2026-12-27:** K1 a K12 e Q3 feitos (o Q3 no `screens.py`, que agora falha acima de 0,1). Q4 espera: o `typescript-eslint` 8.77 só aceita TypeScript abaixo da 6.1. Q1 e Q2 feitos: o teste da web compara cada chamada com o retrato dos formatos da API, e os dois arquivos grandes viraram pastas por área. Do K12 falta testar com um banco de verdade.

## Ordem sugerida

1. K1, K2 e K7: o dono está ligando os bancos agora.
2. K3 e K4: confiança no dia a dia.
3. K5, Q1 e K11.
4. O resto, conforme o uso.
