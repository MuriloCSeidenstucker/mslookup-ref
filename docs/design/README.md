# Referências aprovadas — MSLookup

A referência principal é `conferencia-principal/screen.webp`. As quatro outras pastas representam estados da mesma área de trabalho, não layouts independentes. Os HTMLs e screenshots são exportações originais do Stitch, exclusivamente para referência visual. Dados, identificadores, RDCs, datas, links e versões exibidos são ilustrativos e não devem ser usados como dados oficiais.

## Precedência

As regras de negócio aprovadas ([`docs/current/01-DOMAIN_RULES.md`](../current/01-DOMAIN_RULES.md)) e os contratos reais da API ([`docs/CONTRATOS_API_FRONTEND.md`](../CONTRATOS_API_FRONTEND.md)) prevalecem. O arquivo [`DESIGN.md`](DESIGN.md) foi atualizado para refletir os tokens visuais e o fluxo aprovado em `conferencia-principal/screen.webp`.

## Ajustes obrigatórios

- Uma tarefa por vez: coluna central, largura consistente, sem barra lateral permanente. Descrição integral e marca em destaque; metadados secundários sob demanda.
- Candidatos recolhidos por padrão, sem numeração, scores ou afirmações de conformidade automática. Expandir não seleciona. Dentro dos detalhes, consultar Anvisa em nova aba, copiar número e selecionar; oferecer alternativa pelo portal oficial quando o link individual não estiver validado.
- Um único acesso a Definir manualmente abaixo dos resultados, inclusive quando não houver candidatos; formulário contextual com campos condicionais, sem normas ou justificativas predefinidas. Permitir registro, notificação, isenção/dispensa fundamentada, não aplicável, outra condição e pendente.
- Uma única ação de pular item. Progresso real das decisões concluídas, separado do número/posição do item. Não inventar CATMAT, lotes, hospitais, matrícula técnica, versão ou dados ausentes.
- Salvar e avançar somente com decisão válida e confirmação da API; pular não conclui. Manter decisões persistidas e permitir correção. Modal acessível, com rolagem e botões sempre alcançáveis.
- Usar os tokens visuais da referência principal; preservar a simplicidade em todas as telas. Não copiar scripts de demonstração nem dependências CDN para produção.

O pacote não contém os protótipos iniciais rejeitados. A implementação e a homologação funcional continuam pendentes.
