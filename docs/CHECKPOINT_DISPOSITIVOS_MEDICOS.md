# MSLookup — Checkpoint de Desenvolvimento e Continuidade

**Branch de desenvolvimento:** `feat/medical-devices-conference`
**Objetivo:** Preservar o backend implementado para pesquisa de dispositivos médicos da ANVISA e conferência persistente de propostas licitatórias, permitindo retomada imediata do desenvolvimento (inclusive geração e integração do frontend) em outro ambiente.

---

## 1. Funcionalidades Implementadas

### 1.1 Preservação integral de medicamentos
- Fluxo original de medicamentos mantido intacto: `GET /drugs/`, `Drug`, `DrugEntity`, `DrugsRepository`, `DrugFinderService`, `src/tasks/anvisa_ingestion.py`, `src/tasks/validator.py` e `src/tasks/loader.py`.
- `tests/conftest.py` corrigido para definir `DATABASE_URL = "sqlite:///:memory:"` antes da inicialização do `engine`, evitando alterações acidentais no arquivo `mslookup.db` durante a execução da suíte.

### 1.2 Ingestão independente de dispositivos médicos
- **Validação CSV (`src/tasks/medical_devices_validator.py`)**: valida encoding (`latin-1` / `utf-8`), delimitador `;` e as 12 colunas obrigatórias de `TA_PRODUTO_SAUDE_SITE.csv`.
- **Carga transacional (`src/tasks/medical_devices_loader.py`)**:
  - Preserva todas as relações `(NUMERO_REGISTRO_CADASTRO, NOME_FABRICANTE, NOME_PAIS_FABRIC)`.
  - Trata `VALIDADE_REGISTRO_CADASTRO = "VIGENTE"` como vigência indeterminada (`is_indeterminate_validity=True`, `validity_date=None`) sem marcá-la como expirada.
  - Executa substituição da tabela `medical_devices`, rebuild do índice SQLite FTS5 (`medical_devices_fts`) e atualização de `ingestion_metadata` em transação única (rollback preserva a última base válida em caso de falha).
  - Reconcilia `conference_items` já existentes após re-ingestão, sinalizando itens cuja regularização desapareceu ou sofreu alteração (`base_change_alert` e `review_status = PENDING_REVISION`), sem apagar seleções ou decisões manuais.
- **CLI (`src/tasks/medical_devices_ingestion.py`)**: executa download de `https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv` (ou leitura local com `--skip-download`), validação e carga.
- **Loader incremental de modelos (`src/tasks/medical_device_models_loader.py`)**: suporte opcional para ingestão em chunks de `TA_PRODUTO_SAUDE_MODELO.csv` (`~1,23 GB`), com filtro opcional por conjunto de registros (`filter_registrations`). A base principal opera de forma 100% independente.

### 1.3 Motor de pesquisa de dispositivos médicos
- **Tokenização (`src/utils/device_search_tokens.py`)**: reutiliza `normalize_text`, remove medidas/unidades e palavras genéricas de edital (`ref`, `mod`, `cod`, `nr`, `lote`, etc.) e aplica radicalização básica de plurais em português (ex.: `descartavel` -> `descartave` para alcançar `Descartaveis`).
- **Repositório e serviço (`src/repositories/medical_devices_repository.py`, `src/services/medical_device_search_service.py`)**:
  - Pesquisa por nome comercial, nome técnico, número de regularização, marca, detentor, fabricante, CNPJ do detentor e modelo (quando disponível).
  - Utiliza SQLite FTS5 com fallback automático para `LIKE` SQLAlchemy.
  - Agrupa resultados por `registration_number`, preservando todos os fabricantes/países e modelos associados, com paginação (`total_registrations` vs `total_rows`).
  - Apresenta evidências factuais de correspondência (`match_evidences`), sem scores heurísticos apresentados como probabilidade estatística.
  - Inclui `official_portal_url`, `official_detail_url` e `official_url_verified: false`.

### 1.4 Conferência persistente, pesquisa em lote e enquadramento sanitário
- **Importação e exportação Excel (`src/services/excel_proposal_service.py`)**:
  - Compatível com planilhas `Proposta_SICP` e `Proposta_DigitaGRP` geradas pelo SICP Hub (além de colunas opcionais `Fabricante`, `Modelo`, `Código Comercial`).
  - Identifica itens cotados (`is_quoted`), dados incompletos (`has_incomplete_data`) e seleciona cotados por padrão (`selected_for_search`), permitindo ajuste manual quando a proposta ainda não possui preços.
  - Exporta `.xlsx` com aba `Proposta_Conferida` (uma linha por item original preservado) e aba `Resumo_Conferencia`, protegendo células contra formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`) e gravando números de regularização como texto (`data_type = "s"`).
- **Pesquisa em lote (`src/services/conference_search_service.py`)**:
  - Execução assíncrona em thread dedicada (ou síncrona via `run_async=false`) com progresso persistido em banco (`search_total`, `search_processed`, `search_running`).
  - Cache em memória por assinatura normalizada na execução em lote, mantendo `ConferenceItemCandidateEntity` independentes por item.
  - Nunca confirma candidatos automaticamente nem sobrescreve decisões manuais em re-pesquisas.
- **Decisões sanitárias e autonomia do usuário (`src/services/conference_service.py`)**:
  - Enquadramentos suportados: `REGISTERED`, `NOTIFIED`, `EXEMPT`, `NOT_APPLICABLE`, `OTHER`, `PENDING`.
  - Validações: `REGISTERED` e `NOTIFIED` exigem `registration_number` (manual ou via `candidate_id`, marcando `manual_unverified=True` quando não encontrado na base local); `EXEMPT`, `NOT_APPLICABLE` e `OTHER` exigem `justification` textual (citar RDC isoladamente sem justificativa é rejeitado com HTTP 400).
  - Permite `normative_act`, `normative_article`, `supporting_link`, `notes`, `custom_export_text`, `official_verified` e prévia ao vivo (`export_preview_text`).
  - Finalização (`POST /conferences/{id}/finalize`) bloqueada se houver itens cotados com decisão `PENDING`; itens não cotados não bloqueiam. Exportação parcial sempre permitida e sinalizada como incompleta.

---

## 2. Decisões de Produto Aprovadas

1. O Excel atua apenas como formato de entrada e saída; a conferência item a item ocorre na aplicação web.
2. O usuário pode concluir qualquer item com enquadramento sanitário próprio independentemente da existência ou quantidade de candidatos na base local.
3. Ausência de candidatos (`NOT_FOUND`) jamais é convertida em `EXEMPT` ou `NOT_APPLICABLE` nem interpretada como isenção/irregularidade.
4. Estado da pesquisa automática, candidatos encontrados, decisão sanitária do usuário, verificação no portal oficial e texto de exportação são mantidos estruturalmente independentes.
5. Nenhum candidato é confirmado automaticamente (mesmo quando único).
6. Nenhuma integração direta de código ou banco entre `mslookup` e `sicphub` nesta etapa (intercâmbio via `.xlsx`).

---

## 3. Arquitetura Atual

- **Domínio (`src/core/`)**:
  - `src/core/models/drugs.py`, `src/core/models/medical_devices.py`, `src/core/models/conferences.py`
  - `src/core/errors/domain_errors.py`
- **Infraestrutura e Persistência (`src/infra/db/`)**:
  - `src/infra/db/settings/connection.py` (SQLite com `check_same_thread=False`, `PRAGMA foreign_keys=ON`, `WAL` em disco e `StaticPool` em `:memory:`)
  - `src/infra/db/settings/create_tables.py` (criação de tabelas + índice FTS5 e triggers `ai`/`ad`/`au`)
  - Entidades: `drugs`, `medical_devices`, `medical_device_models`, `ingestion_metadata`, `conferences`, `conference_items`, `conference_item_candidates`
- **Repositórios (`src/repositories/`)**:
  - `drugs_repository.py`, `medical_devices_repository.py`, `conferences_repository.py`
- **Serviços (`src/services/`)**:
  - `drug_finder_service.py`, `medical_device_search_service.py`, `excel_proposal_service.py`, `conference_service.py`, `conference_search_service.py`
- **Tasks (`src/tasks/`)**:
  - `downloader.py`, `anvisa_ingestion.py`, `validator.py`, `loader.py`, `medical_devices_ingestion.py`, `medical_devices_validator.py`, `medical_devices_loader.py`, `medical_device_models_loader.py`
- **Utilitários (`src/utils/`)**:
  - `device_search_tokens.py`, `normalizer.py`, `logging.py`
- **API (`src/api/` e `src/main.py`)**:
  - `drug_routes.py`, `drug_schemas.py`, `medical_device_routes.py`, `medical_device_schemas.py`, `conference_routes.py`, `conference_schemas.py`, `errors/error_handler.py`

---

## 4. Contratos da API

- **Medicamentos (preservado)**:
  - `GET /drugs/`
- **Dispositivos médicos (`/medical-devices`)**:
  - `GET /medical-devices/search` (`q`, `commercial_name`, `technical_name`, `registration_number`, `holder`, `holder_cnpj`, `manufacturer`, `brand`, `model`, `page`, `page_size`)
  - `GET /medical-devices/metadata`
  - `GET /medical-devices/{registration_number}`
- **Conferências (`/conferences`)**:
  - `POST /conferences/import` (multipart: `file` `.xlsx`, `name` opcional) -> `201`
  - `GET /conferences/` -> lista conferências
  - `GET /conferences/{conference_id}` -> detalhes + `summary`
  - `GET /conferences/{conference_id}/progress` -> progresso em lote + contagens
  - `POST /conferences/{conference_id}/search` (`{item_ids, only_selected, run_async}`)
  - `GET /conferences/{conference_id}/items` (`search_status`, `review_status`, `decision_type`, `only_quoted`, `only_selected_for_search`, `pending_only`, `selected_only`, `no_candidates_only`, `q`, `page`, `page_size`)
  - `PATCH /conferences/{conference_id}/items/selection` (`{item_ids, selected_for_search}`)
  - `GET /conferences/{conference_id}/items/{item_id}`
  - `GET /conferences/{conference_id}/items/{item_id}/candidates` (`page`, `page_size`)
  - `POST /conferences/{conference_id}/items/{item_id}/research` (critérios customizados de busca)
  - `PUT /conferences/{conference_id}/items/{item_id}/decision` (registra decisão sanitária e retorna `next_pending_item_id`)
  - `DELETE /conferences/{conference_id}/items/{item_id}/decision` (retorna decisão para `PENDING`)
  - `POST /conferences/{conference_id}/items/{item_id}/mark-pending` (marca `PENDING_REVISION`)
  - `POST /conferences/{conference_id}/finalize` (valida cotados e marca `COMPLETED`)
  - `GET /conferences/{conference_id}/export` (`only_quoted`, `require_complete`) -> `.xlsx`

---

## 5. Comandos de Ambiente e Operação

> **Portabilidade e segurança:** bases brutas (`raw_data/`), bancos SQLite locais (`*.db`), planilhas comerciais, logs e arquivos `.env` não são versionados no Git (`.gitignore`). Em um novo computador, reconstrua o ambiente e baixe novamente os dados com os comandos abaixo.

### 5.0 Clonar e posicionar na branch de desenvolvimento
Requisito: Python `3.12` (`.python-version`) e Poetry instalados.
```bash
git clone https://github.com/MuriloCSeidenstucker/mslookup-ref.git
cd mslookup-ref
git checkout feat/medical-devices-conference
```
Opcionalmente, crie um `.env` local caso queira sobrescrever o padrão `DATABASE_URL=sqlite:///mslookup.db`.

### 5.1 Instalação das dependências
```bash
poetry install
```

### 5.2 Inicialização do banco de dados
```bash
poetry run python -m src.infra.db.settings.create_tables
```

### 5.3 Ingestão das bases da ANVISA
- **Medicamentos**:
  ```bash
  poetry run python -m src.tasks.anvisa_ingestion
  ```
- **Dispositivos médicos (base principal `TA_PRODUTO_SAUDE_SITE.csv`, ~28 MB)**:
  ```bash
  poetry run python -m src.tasks.medical_devices_ingestion
  ```
  Para reprocessar arquivo já baixado em `raw_data/TA_PRODUTO_SAUDE_SITE.csv`:
  ```bash
  poetry run python -m src.tasks.medical_devices_ingestion --skip-download
  ```
- **Modelos de dispositivos (opcional, apenas se `TA_PRODUTO_SAUDE_MODELO.csv` for baixado localmente)**:
  Utilizar `load_medical_device_models_csv` em `src/tasks/medical_device_models_loader.py` com processamento incremental (`batch_size` configurável e `filter_registrations` opcional).

### 5.4 Iniciar a API
```bash
poetry run python run.py
```
Swagger disponível em `http://localhost:5000/docs`.

---

## 6. Resultados de Testes, Formatação, Benchmarks e Pylint

- **Suíte automatizada**: `poetry run pytest -vv` -> **73 passed in 9.23s** (57 testes originais preservados + 16 novos testes unitários e de integração; 1 aviso local de permissão em `.pytest_cache`).
- **Formatação e imports**: `poetry run black --check src tests` e `poetry run isort --check src tests` aprovados (`78 files would be left unchanged`).
- **Verificação de whitespace/diff**: `git diff --check` aprovado sem ocorrências.
- **Benchmark com base real (`TA_PRODUTO_SAUDE_SITE.csv`)**:
  - Ingestão completa: `116.958` linhas / `101.471` registros distintos (`DT_ATUALIZACAO_DADO`: `11/30/2026 19:00:00`, contagens confirmadas em `ingestion_metadata`; duração reportada na carga: `12,97 s`).
  - Lote de `831` itens simulados (sem repetição de descrição): `10,90 s` (`13,11 ms/item`, conforme relatório do backend).
- **Avisos remanescentes do Pylint** (execução `pylint -rn -sn --rcfile=.pylintrc --load-plugins=pylint.extensions.docparams src tests`, mantidos sem refatoração nesta etapa):
  - `E1102 (not-callable)` em `func.now` / `func.count`: `src/infra/db/entities/conference_entity.py`, `src/infra/db/entities/medical_device_entity.py`, `src/repositories/conferences_repository.py`, `src/repositories/medical_devices_repository.py`.
  - Complexidade/tamanho de funções (`R0911`, `R0912`, `R0914`, `R0915`): `src/repositories/conferences_repository.py`, `src/repositories/medical_devices_repository.py`, `src/services/conference_search_service.py`, `src/services/conference_service.py`, `src/services/excel_proposal_service.py`, `src/tasks/medical_devices_loader.py`, `tests/integration/api/conference_routes_test.py`.
  - `C0413 (wrong-import-position)` em `tests/conftest.py` (decorrente da definição intencional de `DATABASE_URL = "sqlite:///:memory:"` antes de importar `connection`).
  - `R0801 (duplicate-code)` entre schemas/loaders/testes similares.

---

## 7. Limitações Conhecidas

1. **Links oficiais da ANVISA**: o portal `https://consultas.anvisa.gov.br/` apresentou desafio anti-bot Cloudflare (`Executando verificação de segurança`) durante tentativa automatizada de validação em navegador headless. Por integridade regulatória, `official_url_verified` permanece `false`, fornecendo o endereço de pesquisa oficial (`https://consultas.anvisa.gov.br/#/saude/`), a URL candidata construída por processo/registro e a cópia do identificador para confirmação humana no navegador.
2. **Base de modelos (`1,23 GB`)**: não ingerida por padrão; variações existentes apenas em `DS_MODELO_PRODUTO_MEDICO` (ex.: `dente de rato`) não aparecem na base principal e dependem de busca por termo-núcleo, filtro de marca ou carga opcional da tabela de modelos.
3. **Avisos de Pylint e `requirements.txt`**: `poetry.lock` e `pyproject.toml` foram atualizados com `openpyxl`, mas `requirements.txt` não foi reexportado porque o plugin `poetry-export` não está instalado neste ambiente; os avisos de Pylint listados na seção 6 permanecem para limpeza pontual antes de merge futuro na `main`.

---

## 8. Prompt Completo para o Google Stitch

```text
Crie o protótipo de uma aplicação web desktop (1280px+), em português brasileiro (pt-BR), chamada "MSLookup — Conferência Sanitária", voltada à preparação de propostas comerciais de licitações hospitalares a partir de planilhas Excel exportadas pelo SICP Hub (SICP / DigitaGRP) e dados públicos da ANVISA.

Diretrizes visuais e de usabilidade:
- Interface desktop limpa, baixa densidade visual, alto contraste e foco operacional (sem dashboards decorativos, gráficos de vaidade, telas de login/cadastro ou animações distrativas).
- Tipografia legível com números tabulares para códigos de registro (10-11 dígitos), CNPJ e valores monetários.
- Divulgação progressiva de informações: exibir primeiro o essencial e expandir detalhes técnicos ou campos específicos somente quando necessário.
- Integridade regulatória visível: deixar claro que a pesquisa local apoia a conferência e não substitui a confirmação no portal oficial da ANVISA; nunca apresentar scores numéricos probabilísticos.

Fluxo e telas obrigatórias:

1. Tela Inicial de Conferências e Importação:
- Lista simples de conferências salvas com: nome da licitação/processo, arquivo de origem, sistema (SICP / DigitaGRP), data de importação, progresso de revisão (ex.: "142 / 831 cotados concluídos"), status ("Importada", "Pesquisando", "Em conferência", "Finalizada") e ações "Continuar conferência" e "Exportar Excel".
- Painel/modal de importação de planilha `.xlsx`: campo para nome da conferência, upload do arquivo Excel do SICP Hub e exibição imediata do resumo pós-importação (total de itens, itens cotados selecionados por padrão, itens não cotados e itens com dados incompletos), além de opção para selecionar manualmente itens para pesquisa caso a proposta ainda não tenha preços preenchidos e botão "Iniciar pesquisa na base ANVISA".

2. Barra de Progresso da Pesquisa em Lote:
- Barra não bloqueante no topo da área de trabalho mostrando itens pesquisados vs pendentes (ex.: "Pesquisando: 320 / 831"), permitindo que o usuário já comece a conferir os itens já processados enquanto o lote termina em segundo plano.

3. Área de Trabalho Item por Item (tela principal):
Layout de duas colunas (navegação lateral esquerda + área principal à direita):

- Coluna Lateral Esquerda (Navegação e Filtros):
  - Campo de busca rápida por número do item, descrição, marca ou registro.
  - Filtros claros em pílulas: "Todos", "Pendentes", "Concluídos", "Sem candidatos", "Pendente de revisão", "Apenas cotados".
  - Lista compacta exibindo nº do item, trecho da descrição, marca ofertada e dois indicadores visuais distintos:
    (a) Estado da pesquisa automática ("Candidatos", "Corresp. insuficiente", "Não encontrado", "Aguardando").
    (b) Decisão sanitária humana ("Pendente", "Registrado", "Notificado", "Isento", "Não aplicável", "Outra", "Verificado oficial").

- Área Principal Direita (1 item por vez):
  - Cabeçalho do Item: número do item, descrição integral do edital, unidade, quantidade, marca ofertada, valor unitário e botões de navegação "Anterior", "Pular (Marcar pendente de revisão)" e "Próximo pendente".
  - Bloco 1 — Decisão Sanitária do Usuário (sempre visível e independente do resultado da pesquisa, permitindo concluir qualquer item mesmo sem candidatos):
    - Seletor objetivo do tipo de enquadramento:
      1. Registrado na ANVISA (`REGISTERED`)
      2. Notificado na ANVISA (`NOTIFIED`)
      3. Isento / Dispensado (`EXEMPT`)
      4. Não aplicável (`NOT_APPLICABLE`)
      5. Outra condição regulatória (`OTHER`)
      6. Pendente (`PENDING`)
    - Divulgação progressiva dos campos conforme o enquadramento escolhido:
      - Para Registrado / Notificado: número de regularização (preenchido ao clicar em um candidato OU digitado manualmente, sinalizando quando for entrada manual não verificada na base local) e modelo/referência.
      - Para Isento / Não aplicável / Outra: campo obrigatório de justificativa textual, além de campos opcionais para ato normativo (RDC / IN), artigo/inciso/anexo e link comprobatório (deixando claro que citar uma RDC isoladamente não substitui a justificativa).
    - Campos opcionais comuns recolhíveis ("Mais detalhes para exportação"): observações internas, texto personalizado para a coluna "Informação Anvisa" no Excel, e prévia ao vivo do texto que será exportado.
    - Checkbox explícito: "Consulta confirmada no portal oficial da ANVISA pelo usuário".
    - Botões: "Salvar e avançar para próximo pendente", "Salvar" e "Limpar decisão". Indicação discreta de salvamento automático e atalho para editar decisões anteriores.

  - Bloco 2 — Candidatos Encontrados e Pesquisa Complementar:
    - Resumo da pesquisa automática: termos usados, data de atualização da base ANVISA e contagem ("Exibindo 20 de 56 registros encontrados").
    - Barra de pesquisa complementar recolhível/rápida para pesquisar novamente este item por termos personalizados, marca, fabricante, detentor, CNPJ, modelo ou número de regularização manual.
    - Lista de cartões recolhíveis (accordion) — recolhidos por padrão, um por número de regularização distinto:
      - Cabeçalho do cartão: Nome comercial, Nome técnico, Nº de regularização (com botão "Copiar número"), Classe de risco, Validade (`VIGENTE` ou data), Evidências de correspondência (etiquetas claras como "Marca em detentor", "Frase exata no nome comercial").
      - Corpo expandido sob demanda: Detentor + CNPJ, lista completa de fabricantes e países de fabricação, modelos associados (quando disponíveis), botão "Consultar no portal oficial da ANVISA" (abrindo o endereço oficial em nova aba com aviso de que a abertura não confirma regularidade) e botão principal "Selecionar este candidato".
    - Representar claramente os estados: item com candidatos selecionáveis, item sem candidatos (com destaque imediato para definição manual de registro/notificação ou declaração de isenção/não aplicabilidade) e alerta de alteração após atualização da base ANVISA.

4. Tela/Modal de Revisão Final e Exportação Excel:
- Resumo claro de pendências: itens cotados concluídos por tipo de enquadramento, itens cotados ainda pendentes e itens com verificação oficial confirmada.
- Dois modos explícitos de exportação para `.xlsx` (sem alterar a planilha original):
  - "Exportar parcial (com pendências identificadas)" — sempre disponível.
  - "Finalizar e exportar proposta completa" — habilitado apenas quando todos os itens cotados possuírem decisão válida preenchida (itens não cotados não bloqueiam a finalização).
```

---

## 9. Próximas Etapas para Implementação do Frontend

1. Configurar CORS em `src/main.py` para a origem do frontend local quando iniciar a UI.
2. Gerar e revisar o protótipo no Google Stitch com o prompt da seção 8.
3. Implementar a aplicação frontend (ex.: React/Vite ou Next.js em diretório dedicado) consumindo os endpoints `/conferences/*` e `/medical-devices/*`.
4. Tratar os avisos remanescentes do Pylint e atualizar `requirements.txt` antes da revisão final para merge na `main`.

---

## 10. Procedimento de Homologação

1. Executar `poetry install`, criar as tabelas (`poetry run python -m src.infra.db.settings.create_tables`) e rodar as ingestões (`anvisa_ingestion` e `medical_devices_ingestion`).
2. Validar preservação de medicamentos via `GET /drugs/?product_name=DIPIRONA`.
3. Importar uma planilha `.xlsx` real do SICP Hub via `POST /conferences/import`, conferir contagens de itens cotados e incompletos e disparar `POST /conferences/{id}/search`.
4. Acompanhar `GET /conferences/{id}/progress`, navegar pelos itens, testar:
   - seleção de candidato com link oficial e verificação manual no navegador;
   - preenchimento manual de registro/notificação;
   - preenchimento de `EXEMPT`/`NOT_APPLICABLE` com justificativa e fundamentação normativa;
   - tentativa de finalização com pendências (deve bloquear) e exportação parcial (deve marcar pendências);
   - finalização completa e conferência da planilha exportada (zeros à esquerda preservados e ausência de fórmulas indevidas).
5. Reiniciar a API (`run.py`) e validar que todas as conferências, decisões e observações permanecem intactas via `GET /conferences/{id}/items`.
