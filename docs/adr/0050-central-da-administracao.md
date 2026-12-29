# 0050. Central da Administração: números em memória, sem dado de ninguém

- **Status:** Aceito (amplia a 0033)
- **Data:** 2026-12-27
- **Decisores:** dono do projeto, que pediu uma tela para controlar tudo: API, saúde e requisições.

## Contexto

A Administração mostrava contas, convites, backup e acessos, mas não dizia se a API falha, o que está lento, se a B3 caiu ou se uma tarefa automática parou. Para isso era preciso ler o log no computador.

## Decisão

- A mesma tela (`/administracao`), com as mesmas travas (404, 2FA e 15 minutos), ganha abas: Saúde, Requisições, Fontes e tarefas, Pessoas e Acessos.
- `core/telemetry.py` conta **na memória do processo**: pedidos por rota, situação, tempo e hora; os 50 últimos erros; as fontes externas; as tarefas automáticas.
- Entra só o **modelo da rota** (`/assets/{ticker}`), nunca o endereço pedido, a consulta, a pessoa, o IP, o corpo ou a mensagem do erro. Endereço que não existe vai para um balde só. Das fontes, só o servidor.
- Do banco: versão, tamanho, conexões e as maiores tabelas (nome e tamanho).
- Ações: testar as fontes (endereços fixos, sem dado nenhum) e rodar agora a limpeza ou os avisos. O backup já tinha botão.

## Alternativas consideradas

| Alternativa                                 | Por que não                                                                                      |
| ------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Prometheus e Grafana, ou um serviço de fora | Mais programas ligados no computador, ou dados indo para terceiros, para um app de uso familiar. |
| Guardar cada pedido no banco                | Vira um histórico de uso de cada pessoa e cresce sem parar.                                      |
| Mostrar o log na tela                       | O texto do log pode trazer mais do que se quer mostrar.                                          |

## Consequências

- **Positivas:** dá para saber o que parou sem abrir o log, e nada pessoal fica guardado.
- **Negativas / custos:** fechar o app zera os números. Com mais de um processo, cada um conta os seus.
- **Revisar quando:** o app rodar em mais de um processo ou for preciso comparar semanas.
