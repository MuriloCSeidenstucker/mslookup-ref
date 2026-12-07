# Referências aprovadas — MSLookup

A referência principal é `conferencia-principal/screen.webp`. As quatro outras pastas representam estados da mesma área de trabalho, não layouts independentes. Os HTMLs e screenshots são exportações originais do Stitch, exclusivamente para referência visual. Dados, identificadores, RDCs, datas, links e versões exibidos são ilustrativos e não devem ser usados como dados oficiais.

## Precedência

As regras de negócio aprovadas ([`docs/current/01-DOMAIN_RULES.md`](../current/01-DOMAIN_RULES.md)) e os contratos reais da API ([`docs/CONTRATOS_API_FRONTEND.md`](../CONTRATOS_API_FRONTEND.md)) prevalecem. O arquivo [`DESIGN.md`](DESIGN.md) foi atualizado para refletir os tokens visuais e o fluxo aprovado em `conferencia-principal/screen.webp`.

## Ajustes obrigatórios

- Uma tarefa por vez: coluna central, largura consistente, sem barra lateral permanente. Descrição integral e marca em destaque; metadados secundários sob demanda.
- Candidatos recolhidos por padrão, sem numeração, scores ou afirmações de conformidade automática. Expandir não seleciona. Na barra de ações visível já no cartão recolhido, oferecer **`Consultar na Anvisa`** (nova aba, preservando o portal oficial como alternativa quando o link individual não estiver validado), **`Copiar registro`**, **`Ver detalhes`** e, exclusivamente dentro de conferências, **`Selecionar registro`**.
- **Resumo operacional nos cartões de medicamentos e agrupamento comercial:** quando recolhido, o cartão farmacêutico exibe apenas os atributos efetivamente disponíveis (`Categoria`, `Princípio ativo`, `Concentração`, `Forma` e resumo da apresentação individual mais relevante, sinalizando empate de relevância sem escolher arbitrariamente entre alternativas). Quando houver marca ou laboratório informado, os resultados de medicamentos são organizados em `Laboratório ou marca correspondente`, `Possíveis correspondências comerciais` (ambíguos ou aliases herdados pendentes de validação) e `Outros laboratórios ou marcas` (recolhido por padrão com contador e alternância explícita).
- Um único acesso a Definir manualmente abaixo dos resultados, inclusive quando não houver candidatos; formulário contextual com campos condicionais, sem normas ou justificativas predefinidas. Permitir registro, notificação, isenção/dispensa fundamentada, não aplicável, outra condição e pendente.
- Uma única ação de pular item. Progresso real das decisões concluídas, separado do número/posição do item. Não inventar CATMAT, lotes, hospitais, matrícula técnica, versão ou dados ausentes.
- Salvar e avançar somente com decisão válida e confirmação da API; pular não conclui. Manter decisões persistidas e permitir correção. Modal acessível, com rolagem e botões sempre alcançáveis.
- Usar os tokens visuais da referência principal; preservar a simplicidade em todas as telas. Não copiar scripts de demonstração nem dependências CDN para produção.
- **Diretriz transversal — Revelação Progressiva (Progressive Disclosure) e prioridade operacional:** priorizar sempre informações operacionais compreensíveis em português natural (nome, registro em destaque, detentor/fabricante, atributos disponíveis, situação na base local, alertas críticos e ações explícitas `Consultar na Anvisa`, `Copiar registro`, `Ver detalhes` e, exclusivamente dentro de conferências, `Selecionar registro` + `Exportar planilha Excel`), mantendo metadados computacionais (versões de algoritmo, fingerprints, identificadores internos, códigos GGREM, evidências brutas e classificações internas brutas) recolhidos sob demanda em seções secundárias opcionais e distinguindo atributos compatíveis, divergentes, solicitados sem verificação, adicionais do candidato e não aplicáveis (nunca como defeito do candidato).

O pacote não contém os protótipos iniciais rejeitados. A implementação e a homologação funcional continuam pendentes.
