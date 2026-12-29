# docs/: documentação do projeto

Comece por **[CONTEXTO-RAPIDO.md](CONTEXTO-RAPIDO.md)**: o que é, onde está cada coisa e as regras que mais pegam.

| Item | Conteúdo | Atualize quando |
| --- | --- | --- |
| `CONTEXTO-RAPIDO.md` | Uma página para começar qualquer tarefa; no máximo 100 linhas | Mudar contrato, regra geral ou comando |
| `telas.md` | Guia das telas: menus, abas e o que cada tela faz, em linguagem de quem usa | Criar ou mudar uma tela, aba ou função (o teste `screens-doc.test.ts` cobra as telas e abas) |
| `categorias.md` | Quando usar cada categoria e subcategoria, com os casos de pessoas e investimentos | Criar categoria ou subcategoria pronta (`tests/domain/finance/test_guide.py` cobra; o texto vem de `domain/finance/guide.py`) |
| `fluxos` | Como cada área funciona de ponta a ponta, um arquivo por área | Mudar processo, pipeline, camada ou ferramenta |
| `roadmap.md` | A lista única do que falta, em ordem | Concluir ou repriorizar uma entrega |
| `entregas.md` | Histórico do que foi entregue por fase, até 2026-12-24 | Não atualizar: daí em diante, `CHANGELOG.md` |
| `adr` | Decisões de arquitetura numeradas (skill `adr`) | Tomar ou rever uma decisão relevante |
| `architecture` | Diagramas de componentes e do fluxo de importação, dicionário de dados com o ER (`modelo-de-dados.md`, skill `data-doc`) e identidade visual | Mudar camadas, integrações, tabela ou coluna |
| `domain` | Glossário PT-BR ↔ nomes no código | Surgir conceito de negócio novo |
| `fiscal` | Regras fiscais, casos de teste documentados e dúvidas em aberto | Mexer no motor de IR |
| `plans` | Planos de implementação de cada feature (`/new-feature`) | Iniciar uma feature |
| `runbooks` | Procedimentos operacionais (backup e restauração, convite da família, redefinição de senha, cache de preços) | Mudar infraestrutura ou operação |
| `security` | Threat model (STRIDE) e riscos aceitos | Mudar a superfície de ataque |

Regra do projeto: **toda mudança atualiza a documentação afetada no mesmo commit**. O `scripts/check_docs.py` (no pre-commit e no CI) garante que cada pasta tem README citando seus arquivos.
