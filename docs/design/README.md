# Referências aprovadas — MSLookup

A referência visual oficial para a área de conferência passou a ser o conjunto aprovado em [`stitch/`](stitch/mslookup_design_system.md) ([`mslookup_design_system.md`](stitch/mslookup_design_system.md), [`tela_1_rea_principal_de_confer_ncia/code.html`](stitch/tela_1_rea_principal_de_confer_ncia/code.html), [`tela_2_candidato_expandido/code.html`](stitch/tela_2_candidato_expandido/code.html) e [`tela_3_resultados_insuficientes/code.html`](stitch/tela_3_resultados_insuficientes/code.html)), com a preservação obrigatória do **seletor circular à esquerda** dos cartões. A referência anterior em `conferencia-principal/screen.webp` permanece no repositório apenas como histórico visual.

> **Importante — Protótipo Stitch vs Implementação Real:** os arquivos em `docs/design/stitch/` são protótipos estáticos ilustrativos gerados no Google Stitch. A aplicação React/TypeScript em `frontend/src/` preserva integralmente as regras de negócio, contratos HTTP, componentes reutilizáveis, acessibilidade e estados reais da API (nunca reproduzindo dados estáticos, persistência simulada no navegador, alturas mínimas fixas de `1024px` nem carregamento de Tailwind via CDN).

## Precedência

As regras de negócio aprovadas ([`docs/current/01-DOMAIN_RULES.md`](../current/01-DOMAIN_RULES.md)) e os contratos reais da API ([`docs/CONTRATOS_API_FRONTEND.md`](../CONTRATOS_API_FRONTEND.md)) prevalecem. Os tokens visuais de produção estão consolidados em [`frontend/src/index.css`](../../frontend/src/index.css) combinando [`mslookup_design_system.md`](stitch/mslookup_design_system.md) com a identidade cromática funcional aprovada e tipografia local (`@fontsource/inter` e `@fontsource/jetbrains-mono`).

## Identidade Cromática Funcional (Tokens em `frontend/src/index.css`)

| Elemento / Superfície | Token CSS | Cor |
|---|---|---|
| Cabeçalho e navegação | `--color-nav` | `#172F54` |
| Fundo da aplicação | `--color-surface` | `#F1F5F9` |
| Barra lateral | `--color-sidebar` | `#E2E8F0` |
| Produto em conferência | `--color-product-surface` | `#EFF6FF` |
| Cartões de candidatos | `--color-surface-lowest` | `#FFFFFF` |
| Candidato selecionado | `--color-selected-surface` | `#DBEAFE` |
| Botão `Copiar registro` | `--color-copy-surface` / `--color-copy-border` / `--color-copy-text` | `#DBEAFE` / `#93C5FD` / `#1D4ED8` |
| Memória Operacional (histórico) | `--color-memory-surface` / `--color-memory-border` / `--color-memory-accent` | `#F5F3FF` / `#DDD6FE` / `#6D28D9` |
| Informações complementares | `--color-complementary-surface` | `#F8FAFC` |
| Azul primário | `--color-primary` | `#0037B0` |
| Bordas | `--color-outline-variant` | `#CBD5E1` |

- Estados semânticos continuam exclusivamente em verde (`--color-success` / `#DCFCE7`), âmbar (`--color-warning` / `#FEF3C7`) e vermelho (`--color-error` / `#FFDAD6`), sempre acompanhados por texto explícito.
- O acento violeta (`#F5F3FF` / `#6D28D9`) identifica referências históricas da Memória Operacional sem representar aprovação ou regularidade sanitária.
- O botão `Copiar registro` (`CopyRegistrationButton`) fica posicionado próximo ao `Reg. Anvisa:`, exibe `Copiado` após confirmação da área de transferência e `Falha ao copiar` em caso de erro, sem jamais disparar seleção nem alimentar a Memória Operacional.
- Na barra de resultados, a quantidade de candidatos disponibilizados figura como dado principal, mantendo quantidades avaliadas e recuperadas pelo algoritmo recolhidas sob demanda em `Alcance da busca`.

## Diretrizes e Ajustes Obrigatórios da Área de Conferência

- **Layout fluido de conferência (`Tela 1`):** cabeçalho compacto sticky com progresso real e `Exportar planilha Excel` sempre acessível; lista lateral recolhível de itens (`Alternar barra lateral de itens`) com busca e filtros; cartão de produto atual integral seguido imediatamente pelos candidatos; pesquisa complementar recolhida por padrão (`Refinar pesquisa`), expandindo automaticamente quando não há resultados ou há erro/insuficiência comercial.
- **Seletor circular obrigatório + botão explícito (exclusivo do modo conferência):** manter o controle circular à esquerda nos cartões de medicamentos e dispositivos médicos (círculo vazio quando não selecionado; preenchido com check e destaque discreto após confirmação da API), com seleção exclusiva por item, identificação acessível e atalho de teclado, compartilhando o mesmo fluxo canônico do botão `Selecionar registro`. Ações secundárias (`Consultar na Anvisa`, `Copiar registro`, `Ver detalhes`, tabelas/links) nunca selecionam acidentalmente. Na consulta individual (`/lookup`), nenhum controle de seleção dependente de conferência é exibido.
- **Cartões recolhidos, expansão e apresentações (`Tela 1` e `Tela 2`):** no cartão recolhido, cabeçalho com nome, `Reg. Anvisa` em destaque e ações sem comprimir os dados (`Consultar na Anvisa`, `Copiar registro`, `Ver detalhes`, `Selecionar registro`) acima da grade equilibrada de 4 colunas (`Detentor`/`Laboratório`, `Nome técnico` ou `Princípio ativo`, `Fabricante` ou `Concentração e forma`, `Validade e modelos` ou `Apresentação mais relevante`). Em medicamentos com marca/laboratório informada, preservar agrupamento em `Laboratório ou marca correspondente`, `Possíveis correspondências comerciais` e `Outros laboratórios ou marcas` (recolhido por padrão com contador). Na expansão, exibir apresentações CMED sem escolha automática entre registro-base (9 dígitos) e apresentação (13 dígitos).
- **Resultados insuficientes, falhas e estados sem candidatos (`Tela 3`):** diferenciar claramente `Pesquisa ainda não realizada`, `Pesquisa em andamento`, `Pesquisa com falha` (com detalhe técnico e `Repetir busca`), `Pesquisa concluída sem candidatos` (`Nenhum candidato`), candidatos localizados sem correspondência comercial satisfatória e decisão pendente. Nunca utilizar `"Sem registro"` para representar ausência de candidatos na base local.
- **Navegação fiel, memória operacional e contadores:** navegar pelo número original do item (inclusive numeração descontínua ou zeros à esquerda); oferecer acesso direto à Memória Operacional e `Definir manualmente` contextual; distinguir contadores (`disponibilizados`, `avaliados na base local` e `recuperados no recorte inicial`).
- **Diretriz transversal — Revelação Progressiva:** priorizar informações operacionais compreensíveis em `pt-BR` e manter metadados computacionais recolhidos sob demanda, distinguindo atributos compatíveis, divergentes, solicitados sem verificação e não aplicáveis.
