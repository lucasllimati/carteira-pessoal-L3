# docs/: documentação do projeto

Comece por **[fluxos.md](fluxos.md)**: como tudo se conecta (desenvolvimento, Claude Code, dados, segurança, documentação).

| Item | Conteúdo | Atualize quando |
| --- | --- | --- |
| `fluxos.md` | Visão ponta a ponta de todos os fluxos, com diagramas | Mudar processo, pipeline, camada ou ferramenta |
| `roadmap.md` | Fases 0 a 4 e o que entra em cada uma | Concluir ou repriorizar uma fase |
| `adr` | Decisões de arquitetura numeradas (skill `adr`) | Tomar ou rever uma decisão relevante |
| `architecture` | Diagramas de componentes e do fluxo de importação | Mudar camadas, serviços ou integrações |
| `data` | Dicionário de dados e ER por domínio (skill `data-doc`) | Criar/alterar tabela ou coluna |
| `domain` | Glossário PT-BR ↔ nomes no código | Surgir conceito de negócio novo |
| `fiscal` | Regras fiscais, casos de teste documentados e dúvidas em aberto | Mexer no motor de IR |
| `plans` | Planos de implementação de cada feature (`/new-feature`) | Iniciar uma feature |
| `runbooks` | Procedimentos operacionais (backup, restore, rotação de chave) | Mudar infraestrutura ou operação |
| `security` | Threat model (STRIDE) e riscos aceitos | Mudar a superfície de ataque |

Regra do projeto: **toda mudança atualiza a documentação afetada no mesmo commit**. O `scripts/check_docs.py` (no pre-commit e no CI) garante que cada pasta tem README citando seus arquivos.
