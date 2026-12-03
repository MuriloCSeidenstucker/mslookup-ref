---
name: MSLookup Conferência Sanitária
colors:
  surface: '#f8f9ff'
  surface-dim: '#cbdbf5'
  surface-bright: '#f8f9ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#eff4ff'
  surface-container: '#e5eeff'
  surface-container-high: '#dce9ff'
  surface-container-highest: '#d3e4fe'
  on-surface: '#0b1c30'
  on-surface-variant: '#444653'
  inverse-surface: '#213145'
  inverse-on-surface: '#eaf1ff'
  outline: '#757684'
  outline-variant: '#c4c5d5'
  surface-tint: '#3755c3'
  primary: '#00288e'
  on-primary: '#ffffff'
  primary-container: '#1e40af'
  on-primary-container: '#a8b8ff'
  inverse-primary: '#b8c4ff'
  secondary: '#0051d5'
  on-secondary: '#ffffff'
  secondary-container: '#316bf3'
  on-secondary-container: '#fefcff'
  tertiary: '#003d28'
  on-tertiary: '#ffffff'
  tertiary-container: '#00563a'
  on-tertiary-container: '#5bcf9e'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#dde1ff'
  primary-fixed-dim: '#b8c4ff'
  on-primary-fixed: '#001453'
  on-primary-fixed-variant: '#173bab'
  secondary-fixed: '#dbe1ff'
  secondary-fixed-dim: '#b4c5ff'
  on-secondary-fixed: '#00174b'
  on-secondary-fixed-variant: '#003ea8'
  tertiary-fixed: '#85f8c4'
  tertiary-fixed-dim: '#68dba9'
  on-tertiary-fixed: '#002114'
  on-tertiary-fixed-variant: '#005137'
  background: '#f8f9ff'
  on-background: '#0b1c30'
  surface-variant: '#d3e4fe'
typography:
  headline-lg:
    fontFamily: Inter
    fontSize: 1.75rem
    fontWeight: '600'
    lineHeight: 2.25rem
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Inter
    fontSize: 1.25rem
    fontWeight: '600'
    lineHeight: 1.75rem
    letterSpacing: -0.01em
  headline-sm:
    fontFamily: Inter
    fontSize: 1rem
    fontWeight: '600'
    lineHeight: 1.5rem
    letterSpacing: 0em
  body-lg:
    fontFamily: Inter
    fontSize: 0.9375rem
    fontWeight: '400'
    lineHeight: 1.375rem
  body-md:
    fontFamily: Inter
    fontSize: 0.875rem
    fontWeight: '400'
    lineHeight: 1.25rem
  body-sm:
    fontFamily: Inter
    fontSize: 0.8125rem
    fontWeight: '400'
    lineHeight: 1.125rem
  data-mono:
    fontFamily: JetBrains Mono
    fontSize: 0.8125rem
    fontWeight: '500'
    lineHeight: 1.125rem
    letterSpacing: -0.02em
  data-mono-dense:
    fontFamily: JetBrains Mono
    fontSize: 0.75rem
    fontWeight: '500'
    lineHeight: 1rem
    letterSpacing: -0.01em
  label-md:
    fontFamily: Inter
    fontSize: 0.75rem
    fontWeight: '600'
    lineHeight: 1rem
    letterSpacing: 0.04em
  label-sm:
    fontFamily: Inter
    fontSize: 0.6875rem
    fontWeight: '600'
    lineHeight: 0.875rem
    letterSpacing: 0.05em
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  gutter: 0.75rem
  gutter-desktop: 1rem
  margin: 1rem
  margin-desktop: 1.5rem
  space-xs: 0.25rem
  space-sm: 0.375rem
  space-md: 0.5rem
  space-lg: 0.75rem
  space-xl: 1.25rem
---

## Brand & Style
O sistema visual é projetado para conferência sanitária sequencial de propostas licitatórias, com foco em **uma tarefa por vez**, baixa carga cognitiva e clareza regulatória.

A linguagem adota o **Minimalismo Utilitário Institucional**:
- **Personalidade:** Rigorosa, neutra, transparente, clara e confiável.
- **Princípios de Estilo:** Fundo claro (`#f8f9ff`), cartões limpos em `#ffffff`, azul institucional (`#00288e` / `#1e40af` / `#0051d5`), coluna principal centralizada, divulgação progressiva de informações e eliminação de painéis laterais permanentes, dashboards decorativos ou ruído visual.

## Colors
A paleta prioriza conforto visual em jornadas contínuas de conferência:

- **Primária (`#00288e` / `#1e40af`) & Secundária (`#0051d5`):** Azul institucional para foco, ações principais (`Salvar e avançar`, `Selecionar registro`, `Iniciar pesquisa`) e links de consulta oficial.
- **Superfícies e Neutros:** Fundo da aplicação `#f8f9ff`, cartões principais `#ffffff`, superfícies contextuais `#eff4ff` / `#e5eeff` / `#dce9ff`, bordas estruturais `#c4c5d5` / `#dce9ff` e tipografia `#0b1c30` / `#444653` / `#757684`.
- **Semântica Funcional:**
  - **Registrado / Notificado / Verificado (`#003d28` / bg: `#85f8c4` ou `#dcfce7`):** Verde sutil apenas para sinalizar escolha humana ou verificação oficial declarada (nunca conformidade automática).
  - **Pendente / Revisão (`#92400e` / bg: `#fef3c7`):** Âmbar discreto para itens pendentes de revisão.
  - **Erro / Bloqueio (`#ba1a1a` / bg: `#ffdad6`):** Vermelho restrito para erros de validação ou falha de salvamento.
  - **Isento / Não aplicável / Neutro (`#444653` / bg: `#eff4ff`):** Ardósia neutro para enquadramentos sem registro vinculado.

## Typography
A tipografia apoia-se em **Inter** para títulos, descrições e controles, e **JetBrains Mono** para precisão tabular de identificadores:

- Números de regularização, processos, CNPJ e contadores usam `JetBrains Mono` (`tabular-nums`).
- Na área de conferência individual, a **descrição integral do produto** é o elemento visual predominante (`headline-lg` / `headline-md`), acompanhada da **marca ofertada** em destaque.
- Quantidade, unidade, preço e metadados complementares da planilha permanecem secundários ou acessíveis sob demanda.

## Layout & Spacing
O layout é **centralizado e padronizado** (`max-w-[780px] mx-auto`), otimizado para resoluções desktop de `1366 × 768` a `1920 × 1080`, com rolagem natural para descrições extensas e candidatos expandidos:

- **Cabeçalho compacto:** Identidade `MSLookup`, nome da conferência, progresso efetivo das decisões concluídas (separado do número original do item e da posição na sequência) e acesso sob demanda à `Lista de itens` e `Revisão e exportação`.
- **Sem barras laterais permanentes:** A lista de itens abre sob demanda em modal/drawer temporário.
- **Consistência entre estados:** Itens com candidatos, itens sem candidatos, candidatos expandidos e seleções ativas mantêm exatamente a mesma largura e estrutura central.

## Elevation & Depth
Separação limpa por contraste tonal entre `#f8f9ff` e `#ffffff` + bordas sutis (`1px solid #c4c5d5` com baixa opacidade ou `#dce9ff`). Modais (`Definir manualmente`, `Lista de itens`) utilizam backdrop discreto, largura confortável e rolagem interna (`max-h-[90vh]`) para manter botões sempre alcançáveis em `1366 × 768`.

## Components

### 1. Cartão do Item em Análise
- Eyebrow com destaque para o identificador licitatório original (`Item [item_number]`), mantendo a posição ordinal na fila (`A / B`) apenas como referência secundária, além de badge cotado/não cotado e estado da decisão.
- Descrição integral do edital em destaque + Marca ofertada (preservando indicação quando divergente/atualizada por importação externa).
- Metadados secundários (unidade, quantidade, preço unitário, fabricante/modelo/código comercial extras) discretos ou recolhíveis, exibindo apenas dados realmente presentes.
- Navegação de sequência (`Item anterior`, `Próximo item`, salto exato em `Ir ao item` e abertura sob demanda da `Lista de itens`) sem alterar estados de revisão ou decisão, além de **uma única ação explícita de pular / marcar para revisão**.

### 2. Registros Candidatos e Seleção Direta
- Título objetivo: `"N registros encontrados para este produto"`, exibindo inicialmente os `5` primeiros registros ordenados por relevância e mantendo controle progressivo (`Carregar mais registros`), sem numeração ordinal de candidatos e sem scores percentuais.
- **Recolhido por padrão com seleção direta:** exibe nome comercial, número de regularização (`JetBrains Mono`), detentor/fabricante e indicador circular interativo para seleção imediata permanecendo no item atual. Expandir detalhes ou copiar o número jamais seleciona o candidato.
- **Expandido sob demanda:** exibe nome técnico, detentor, CNPJ, fabricantes e países, classe de risco, validade informada, modelos (quando disponíveis), evidências textuais e data/origem da base; contém ações independentes `Consultar na Anvisa` (nova aba, sem marcar verificação automática), `Copiar número` e `Selecionar registro`.
- **Pesquisa complementar sempre visível:** campos editáveis para termos/marca e fabricante/modelo separados, sem sobrescrever decisões já salvas.
- **Estado sem candidatos:** preserva a mesma coluna central com mensagem `"Nenhum candidato encontrado."`, esclarecendo que ausência de candidato não implica isenção ou irregularidade sanitária, e mantendo pesquisa complementar, consulta oficial à Anvisa, definição manual e pular item.

### 3. Definir Manualmente (Ponto de Acesso Único)
- Um único acesso `"Definir manualmente"` posicionado abaixo dos candidatos (inclusive no estado sem candidatos).
- Modal contextual e acessível exibindo apenas os campos pertinentes ao enquadramento escolhido (`REGISTERED`, `NOTIFIED`, `NUMBER_PROVIDED`, `EXEMPT`, `NOT_APPLICABLE`, `OTHER`, `PENDING`), sem normas ou justificativas predefinidas: `OTHER` exige texto descritivo para relatório; `EXEMPT` e `NOT_APPLICABLE` permitem gravação direta ou fundamentada; registros manuais preservam zero à esquerda e consultam bases locais sem inferir verificação oficial automática.

### 4. Revisão, Importação Externa e Exportação
- Tela `Revisão e exportação` (`/conferences/:conferenceId/review`) e menu contextual na página inicial oferecem `Importar resultados` (`ExternalImportModal`) para associação exata por `item_number`, prévia resumida com comparação lado a lado e resolução explícita de divergências de marca/descrição, além de exportação `.xlsx` livre (inclusive parcial).