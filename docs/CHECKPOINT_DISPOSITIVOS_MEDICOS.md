# MSLookup — Checkpoint Integrado e Continuidade

**Branch de desenvolvimento:** `feat/medical-devices-conference`

**Status atual:** Fase 2 concluída — importação externa (`EXTERNAL_SPREADSHEET`), enquadramento `NUMBER_PROVIDED`, correções de usabilidade `MS-01` a `MS-06` e suítes completas validadas em ambiente isolado (`84` testes backend, `13` unitários frontend, build Vite OK, `6` E2E Playwright). Pronto para homologação manual pelo usuário e preparação da Fase 3 (motor de pesquisa).

---

## 1. Funcionalidades Implementadas

### 1.1 Medicamentos (preservado e corrigido para dados reais da ANVISA)
- Fluxo preservado: `GET /drugs/`, `Drug`, `DrugEntity`, `DrugsRepository`, `DrugFinderService`, `src/tasks/anvisa_ingestion.py`, `src/tasks/validator.py` e `src/tasks/loader.py`.
- Corrigido `ResponseValidationError` em `GET /drugs/` com a base real da ANVISA (`207.374` registros em `mslookup.db`):
  - `active_ingredient` vazio (`""`, presente em `10.713` registros) é normalizado para `null` (`None`) na saída (`DrugAttributesSchema` e `DrugFinderService`) e em futuras ingestões (`loader.py`), sem inventar princípios ativos nem excluir registros.
  - `DrugAttributesSchema` ajustado apenas na serialização de resposta para aceitar princípios ativos multicomponentes até `500` caracteres (`1.373` registros > 200 chars, máx. `380`) e números históricos de registro entre `1` e `20` caracteres (`56` registros < 9 dígitos), mantendo validações estritas de entrada em `DrugQuerySchema`.

### 1.2 Ingestão independente de dispositivos médicos
- **Validação CSV (`src/tasks/medical_devices_validator.py`)**: valida encoding (`latin-1` / `utf-8`), delimitador `;` e as 12 colunas obrigatórias de `TA_PRODUTO_SAUDE_SITE.csv`.
- **Carga transacional (`src/tasks/medical_devices_loader.py`)**:
  - Preserva todas as relações `(NUMERO_REGISTRO_CADASTRO, NOME_FABRICANTE, NOME_PAIS_FABRIC)`.
  - Trata `VALIDADE_REGISTRO_CADASTRO = "VIGENTE"` como vigência indeterminada (`is_indeterminate_validity=True`, `validity_date=None`).
  - Substitui `medical_devices`, reconstrói o índice SQLite FTS5 (`medical_devices_fts`) e atualiza `ingestion_metadata` em transação única (rollback preserva a última base válida em caso de falha).
  - Reconcilia `conference_items` existentes após re-ingestão, sinalizando alterações (`base_change_alert` e `review_status = PENDING_REVISION`) sem apagar seleções ou decisões humanas.
- **CLI (`src/tasks/medical_devices_ingestion.py`)**: download de `https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv` (ou `--skip-download`).
- **Loader incremental de modelos (`src/tasks/medical_device_models_loader.py`)**: suporte opcional para `TA_PRODUTO_SAUDE_MODELO.csv` (`~1,23 GB`); a base principal opera 100% independente.

### 1.3 Motor de pesquisa de dispositivos médicos
- **Tokenização (`src/utils/device_search_tokens.py`)**: reutiliza `normalize_text`, remove medidas/unidades e termos genéricos de edital e aplica radicalização básica de plurais em português.
- **Repositório e serviço (`src/repositories/medical_devices_repository.py`, `src/services/medical_device_search_service.py`)**:
  - SQLite FTS5 com fallback automático para `LIKE` SQLAlchemy.
  - Agrupamento por `registration_number`, preservando fabricantes/países e modelos, paginação (`total_registrations` vs `total_rows`), evidências factuais (`match_evidences`, sem scores probabilísticos) e links `official_portal_url`, `official_detail_url` e `official_url_verified: false`.

### 1.4 Conferência persistente, pesquisa em lote e enquadramento sanitário
- **Importação e exportação Excel (`src/services/excel_proposal_service.py`)**:
  - Compatível com `Proposta_SICP`, `Proposta_DigitaGRP` e planilhas equivalentes (além de colunas opcionais `Fabricante`, `Modelo`, `Código Comercial`).
  - Diferencia itens cotados (`is_quoted`), dados incompletos (`has_incomplete_data`) e seleciona cotados por padrão (`selected_for_search`), permitindo ajuste manual quando ainda não há preços.
  - Exporta `.xlsx` (`Proposta_Conferida` e `Resumo_Conferencia`), protegendo contra formula injection e gravando números de regularização como texto (`data_type = "s"`).
- **Pesquisa em lote (`src/services/conference_search_service.py`)**: execução assíncrona em thread dedicada (ou síncrona via `run_async=false`) com progresso persistido em banco (`search_total`, `search_processed`, `search_running`), suporte a retomada incremental (`only_unsearched=true`), sem confirmar candidatos automaticamente e sem sobrescrever decisões humanas.
- **Importação externa (`src/services/external_import_service.py`)**: prévia e aplicação transacional/idempotente de planilhas externas (`.xlsx`) por `item_number` (`EXTERNAL_SPREADSHEET`), preservando números como texto, removendo apenas espaços/caracteres invisíveis, detectando armazenamento numérico no Excel e registrando rastreabilidade completa no histórico append-only sem gerar eventos artificiais de pesquisa.
- **Decisões sanitárias e histórico (`src/services/conference_service.py`, `src/infra/db/entities/conference_entity.py`)**:
  - Enquadramentos: `REGISTERED`, `NOTIFIED`, `NUMBER_PROVIDED`, `EXEMPT`, `NOT_APPLICABLE`, `OTHER`, `PENDING`.
  - `REGISTERED`/`NOTIFIED`/`NUMBER_PROVIDED` exigem `registration_number` (candidato, manual ou externo; `manual_unverified=True` se ausente nas bases locais), aceitando opcionalmente `manufacturer_name` e `holder_name`.
  - `EXEMPT`/`NOT_APPLICABLE` permitem gravação direta ou com referência normativa; `OTHER` exige texto descritivo/justificativa.
  - Histórico persistente de buscas (`conference_search_events`), decisões (`conference_decision_events`) e lotes externos (`conference_external_imports`) consultável via `GET /conferences/{id}/items/{item_id}/history`.
  - Gerenciamento de conferências: renomeação (`PATCH /conferences/{id}`) e exclusão (`DELETE /conferences/{id}`).
  - Finalização (`POST /conferences/{id}/finalize`) bloqueada se houver itens cotados `PENDING`; itens não cotados não bloqueiam. Exportação parcial sempre permitida.

### 1.5 Frontend Web (`frontend/`)
- Implementado em **React 19 + TypeScript + Vite + Tailwind CSS v4**, com fontes locais `Inter` e `JetBrains Mono` (`@fontsource`, sem dependência de CDN) e suporte opcional a rede local via `VITE_DEV_HOST` e proxy `/api` em `frontend/vite.config.ts`.
- Fluxo de conferência sequencial centralizado (**uma tarefa por vez**, coluna `max-w-[780px]`, sem barra lateral permanente e sem dashboards decorativos):
  - `/` (`HomePage`): lista de conferências salvas com resumo de pendências de pesquisa/decisão, botão direto `Iniciar pesquisa` / `Retomar pesquisa`, menu contextual (`Abrir`, `Importar resultados`, `Renomear`, `Excluir`).
  - `/conferences/new` (`NewConferencePage`): importação `.xlsx` (SICP / DigitaGRP), resumo imediato, seleção opcional de itens antes dos preços e disparo da pesquisa em lote.
  - `/conferences/:conferenceId` (`ConferenceWorkspacePage`): retomada de pesquisa em lote (`only_unsearched`), navegação direta (`Item anterior` / `Próximo item`) sem alterar decisões nem gerar `MARK_PENDING_REVISION`, salto exato por `item_number` (`Ir ao item`), destaque do `Item [número original]` com posição secundária, seleção direta via indicador circular ou card recolhido (salvamento imediato permanecendo no item atual, cópia sem seleção implícita e expansão sob demanda), pesquisa complementar sempre visível com termos/marca editáveis e fabricante/modelo separados, ponto único `Definir manualmente`, e `Ver lista de itens` (priorizando correspondência exata por número).
  - `/conferences/:conferenceId/review` (`ReviewExportPage`): contadores reais, ação `Importar resultados` (`ExternalImportModal`), atalho para itens cotados pendentes e exportação `.xlsx`.
  - `/lookup` (`LookupPage`): consulta individual independente para dispositivos médicos e medicamentos.

---

## 2. Decisões de Produto Consolidadas

1. O Excel atua apenas como entrada e saída; a conferência item a item ocorre na aplicação web.
2. O usuário pode concluir qualquer item com enquadramento sanitário próprio independentemente de candidatos na base local.
3. Ausência de candidatos (`NOT_FOUND`) jamais é convertida em `EXEMPT` ou `NOT_APPLICABLE` nem interpretada como isenção ou irregularidade.
4. Estado da pesquisa automática, candidatos, decisão humana, verificação oficial no portal ANVISA e texto de exportação são independentes.
5. Nenhum candidato é confirmado automaticamente (mesmo quando único), nem expandi-lo o seleciona.
6. Nenhuma integração direta de código ou banco entre `mslookup` e `sicphub` nesta etapa (intercâmbio via `.xlsx`).

---

## 3. Identidade Visual Aprovada e Referências de Design

- Referências aprovadas preservadas em `docs/design/` (`README.md`, `DESIGN.md` consolidado e os 5 estados de referência visual do Stitch: `conferencia-principal`, `registro-expandido`, `registro-selecionado`, `definicao-manual`, `sem-candidatos`).
- Tema claro (`#f8f9ff`), cards `#ffffff`, superfícies contextuais `#eff4ff`/`#e5eeff`, azul institucional (`#00288e` / `#1e40af` / `#0051d5`), texto `#0b1c30`/`#444653`, `Inter` para interface/descrições e `JetBrains Mono` (`tabular-nums`) para registros, processos, CNPJ e contadores.
- Proibidos: barras laterais permanentes, numeração ordinal de candidatos, scores percentuais, botões duplicados de definição manual, CATMAT/lotes/matrícula técnica inventados e ações automáticas de print/autenticação.

---

## 4. Estrutura do Projeto (Backend e Frontend)

### Backend (`src/`)
- **Domínio (`src/core/`)**: `models/drugs.py`, `models/medical_devices.py`, `models/conferences.py`, `errors/domain_errors.py`.
- **Infraestrutura (`src/infra/db/`)**: `settings/connection.py` (SQLite com `PRAGMA foreign_keys=ON`, `WAL` em disco, `StaticPool` em `:memory:`), `settings/create_tables.py` (tabelas + FTS5 + triggers), entidades `drugs`, `medical_devices`, `medical_device_models`, `ingestion_metadata`, `conferences`, `conference_items`, `conference_item_candidates`.
- **Repositórios (`src/repositories/`)**: `drugs_repository.py`, `medical_devices_repository.py`, `conferences_repository.py`.
- **Serviços (`src/services/`)**: `drug_finder_service.py`, `medical_device_search_service.py`, `excel_proposal_service.py`, `conference_service.py`, `conference_search_service.py`.
- **Tasks (`src/tasks/`)**: `downloader.py`, `anvisa_ingestion.py`, `validator.py`, `loader.py`, `medical_devices_ingestion.py`, `medical_devices_validator.py`, `medical_devices_loader.py`, `medical_device_models_loader.py`.
- **Utilitários (`src/utils/`)**: `device_search_tokens.py`, `normalizer.py`, `logging.py`.
- **API (`src/api/`, `src/main.py`, `run.py`)**: `drug_routes.py`, `drug_schemas.py`, `medical_device_routes.py`, `medical_device_schemas.py`, `conference_routes.py`, `conference_schemas.py`, `errors/error_handler.py`, `CORSMiddleware` parametrizado e bind padrão em `127.0.0.1:5000`.

### Frontend (`frontend/`)
- **Configuração**: `package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig.json`, `index.html`, `.env.example`, `playwright.config.ts`, `src/vite-env.d.ts`, `src/index.css`.
- **Cliente API e utilitários (`frontend/src/api/`, `frontend/src/utils/`)**: `client.ts`, `types.ts`, `conferences.ts`, `medicalDevices.ts`, `drugs.ts`, `sanitary.ts`.
- **Componentes (`frontend/src/components/`)**: `AppHeader.tsx`, `CandidateCard.tsx`, `ComplementarySearchBox.tsx`, `ManualDecisionModal.tsx`, `ItemListModal.tsx`.
- **Páginas (`frontend/src/pages/`)**: `HomePage.tsx`, `NewConferencePage.tsx`, `ConferenceWorkspacePage.tsx`, `ReviewExportPage.tsx`, `LookupPage.tsx`.
- **Testes (`frontend/src/**/*.test.*` e `frontend/e2e/`)**: `sanitary.test.ts`, `CandidateAndManual.test.tsx`, `e2e_backend.py` (servidor isolado com SQLite temporário e fixtures sintéticas), `mslookup.spec.ts`.

---

## 5. Rotas e Contratos da API

Referência técnica completa e exemplos JSON em [`docs/CONTRATOS_API_FRONTEND.md`](CONTRATOS_API_FRONTEND.md) (fonte canônica em `GET /openapi.json` e Swagger `GET /docs`):

- **Medicamentos**: `GET /drugs/`
- **Dispositivos médicos (`/medical-devices`)**: `GET /medical-devices/search`, `GET /medical-devices/metadata`, `GET /medical-devices/{registration_number}`
- **Conferências (`/conferences`)**:
  - `POST /conferences/import` (`multipart/form-data`, `201`)
  - `GET /conferences/`, `GET /conferences/{conference_id}`, `PATCH /conferences/{conference_id}`, `DELETE /conferences/{conference_id}`, `GET /conferences/{conference_id}/progress`
  - `POST /conferences/{conference_id}/search`, `PATCH /conferences/{conference_id}/items/selection`
  - `GET /conferences/{conference_id}/items`, `GET /conferences/{conference_id}/items/{item_id}`, `GET /conferences/{conference_id}/items/{item_id}/history`
  - `GET /conferences/{conference_id}/items/{item_id}/candidates`, `POST /conferences/{conference_id}/items/{item_id}/research`
  - `PUT /conferences/{conference_id}/items/{item_id}/decision`, `DELETE /conferences/{conference_id}/items/{item_id}/decision`, `POST /conferences/{conference_id}/items/{item_id}/mark-pending`
  - `POST /conferences/{conference_id}/finalize`, `GET /conferences/{conference_id}/export` (`only_quoted`, `require_complete`)

---

## 6. Reconstrução do Ambiente em Outro Computador

> **Portabilidade e segurança:** bases brutas (`raw_data/`), bancos SQLite locais (`*.db`, `*.db-wal`, `*.db-shm`), planilhas comerciais reais, arquivos `.env` privados, `node_modules/`, `dist/`, logs e relatórios temporários ficam fora do Git (`.gitignore`).

### 6.1 Clonar e posicionar na branch
Pré-requisitos: Python `3.12` (`.python-version`), Poetry, Node.js (`>= 20`, testado com `v24.19.0`) e npm.
```bash
git clone https://github.com/MuriloCSeidenstucker/mslookup-ref.git
cd mslookup-ref
git checkout feat/medical-devices-conference
```

### 6.2 Instalar dependências do backend e inicializar o banco
```bash
poetry install
poetry run python -m src.infra.db.settings.create_tables
```
*(Alternativa fora do Poetry: `pip install -r requirements.txt`.)*

### 6.3 Ingestão das bases da ANVISA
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
- **Modelos (`TA_PRODUTO_SAUDE_MODELO.csv`, ~1,23 GB — opcional, não baixar por padrão)**: usar `load_medical_device_models_csv` em `src/tasks/medical_device_models_loader.py` se necessário no futuro.

### 6.4 Instalar dependências do frontend
```bash
cd frontend
npm ci
```
*(No Windows PowerShell, se a política de execução bloquear `npm.ps1`, utilize `npm.cmd ci` e `npx.cmd`.)*

### 6.5 Configuração de CORS, host e `VITE_API_BASE_URL`
- **Backend (`src/main.py` e `run.py`)**:
  - Bind padrão em `127.0.0.1:5000` (configurável por `API_HOST` e `API_PORT`, evitando exposição desnecessária à rede externa).
  - `CORS_ALLOWED_ORIGINS` aceita lista separada por vírgulas (padrão: `http://localhost:5173,http://127.0.0.1:5173`), rejeitando wildcard `*` e expondo `Content-Disposition` para downloads `.xlsx`.
- **Frontend (`frontend/.env.example`)**:
  - `VITE_API_BASE_URL` define a URL base da API (padrão: `http://127.0.0.1:5000`). Copie `frontend/.env.example` para `frontend/.env.local` apenas se precisar alterar a URL.
- **Usar porta alternativa caso a `5173` esteja ocupada** (ex.: por outro projeto local como o BalanceHub, sem fixar porta alternativa no código):
  - Inicie o backend incluindo a porta escolhida em `CORS_ALLOWED_ORIGINS` (exemplo com `5175`):
    - PowerShell: `$env:CORS_ALLOWED_ORIGINS="http://localhost:5173,http://127.0.0.1:5173,http://localhost:5175,http://127.0.0.1:5175"; poetry run python run.py`
    - Bash: `CORS_ALLOWED_ORIGINS="http://localhost:5173,http://127.0.0.1:5173,http://localhost:5175,http://127.0.0.1:5175" poetry run python run.py`
  - Inicie o frontend na porta alternativa: `npx vite --host 127.0.0.1 --port 5175` (ou `npx.cmd` no PowerShell).

### 6.6 Iniciar backend e frontend (porta padrão `5173`)
Terminal 1 (raiz do repositório):
```bash
poetry run python run.py
```
Terminal 2 (`frontend/`):
```bash
npm run dev
```
- API / Swagger: `http://127.0.0.1:5000/docs`
- Frontend: `http://127.0.0.1:5173`

---

## 7. Resultados de Testes, Formatação, Build e Pylint

- **Backend (`poetry run pytest -vv`)**: **84 passed** (`testpaths = ["src", "tests"]` em `pyproject.toml`).
- **Formatação Python (`poetry run black --check src tests run.py` e `poetry run isort --check src tests run.py`)**: aprovados (`82 files would be left unchanged`).
- **Frontend unitário (`npm test` / `npm.cmd test` em `frontend/`)**: **3 arquivos / 13 testes aprovados** (Vitest + Testing Library).
- **Build do frontend (`npm run build` / `npm.cmd run build`)**: aprovado (`tsc -b && vite build`).
- **Testes E2E (`npx playwright test` em `frontend/`, com banco SQLite temporário isolado em `frontend/e2e/.tmp/`)**: **6 passed** (`desktop-1366x768` e `desktop-1920x1080`). Caso o navegador Chromium do Playwright ainda não esteja instalado no novo computador, execute `npx playwright install chromium` dentro de `frontend/`.
- **Benchmark com base real (`TA_PRODUTO_SAUDE_SITE.csv`)**: `116.958` linhas / `101.471` registros distintos (`DT_ATUALIZACAO_DADO`: `11/30/2026 19:00:00`), e `207.374` registros em `drugs`.
- **Avisos conhecidos do Pylint** (`poetry run pylint -rn -sn --rcfile=.pylintrc --load-plugins=pylint.extensions.docparams src tests`, mantidos sem refatorações adicionais):
  - `R0914 (too-many-locals)` em `src/repositories/conferences_repository.py:134` (`16/15`), `src/services/conference_search_service.py:102` (`18/15`) e `src/services/excel_proposal_service.py:424` (`16/15`), decorrentes das assinaturas amplas de filtros/exportação.
  - `R0914`/`R0915` em `tests/integration/api/conference_routes_test.py:107`.
  - `R0801 (duplicate-code)` estrutural entre schemas (`conference_schemas.py` / `medical_device_schemas.py` / `conference_service.py`), validadores (`validator.py` / `medical_devices_validator.py`), loaders (`medical_devices_loader.py` / `medical_device_models_loader.py`) e fixtures de teste.

---

## 8. Procedimento de Homologação Manual (Próxima Etapa)

**A próxima etapa é exclusivamente a homologação prática pelo usuário** com uma planilha real do SICP Hub (sem iniciar nova investigação, auditoria ou implementação geral antecipadamente):

1. Subir backend (`poetry run python run.py`) e frontend (`npm run dev` em `frontend/`).
2. Acessar `http://127.0.0.1:5173/conferences/new`, importar uma planilha real do SICP Hub (SICP ou DigitaGRP) e confirmar contagens de cotados, não cotados e incompletos.
3. Iniciar a pesquisa na base ANVISA e validar o progresso real não bloqueante.
4. Na área de conferência item a item, testar:
   - leitura da descrição integral e marca ofertada;
   - expansão de candidato, cópia do número e abertura do portal oficial da ANVISA em nova aba;
   - seleção de candidato (`REGISTERED` / `NOTIFIED`), marcação manual de verificação oficial e `Salvar e avançar`;
   - pesquisa complementar e `Definir manualmente` (registro manual, isenção fundamentada com justificativa, não aplicável);
   - ação única `Pular item` e retomada após recarregar a página;
   - `Ver lista de itens` para filtrar pendentes e navegar diretamente.
5. Em `Revisão e exportação`, testar exportação parcial `.xlsx`, tentativa de finalização com pendências cotadas (deve bloquear), finalização completa e conferência da planilha exportada (zeros à esquerda preservados e ausência de fórmulas indevidas).
6. Validar consulta individual em `/lookup` (dispositivos médicos e medicamentos como `DIPIRONA`, `PARACETAMOL` e `METRONIDAZOL`).

---

## 9. Limitações Remanescentes

1. **Links oficiais da ANVISA**: o portal `https://consultas.anvisa.gov.br/` apresenta desafio anti-bot Cloudflare em automação headless; `official_url_verified` permanece `false` e a confirmação ocorre manualmente pelo usuário no navegador.
2. **Base auxiliar de modelos (`1,23 GB`)**: não ingerida por padrão; variações exclusivas de `DS_MODELO_PRODUTO_MEDICO` exigem busca por termo-núcleo, filtro de marca ou carga opcional da tabela de modelos.
3. **Avisos pontuais do Pylint**: os avisos `R0914`/`R0915`/`R0801` restantes permanecem para eventual limpeza antes de merge futuro na `main`.
4. **Sem autenticação**: aplicação destinada a execução local (`127.0.0.1`) até eventual etapa futura de autenticação.

---

## 10. Preparação da Fase 3 — Problemas do Motor de Pesquisa e Linha de Base

O algoritmo atual de pesquisa (`src/utils/device_search_tokens.py`, `src/repositories/medical_devices_repository.py`, `src/services/conference_search_service.py`) foi preservado sem modificações na Fase 2. Os seguintes problemas estruturais ficam mapeados para correção na Fase 3:

1. **Expressões administrativas contaminando os termos (`device_search_tokens.py`)**: tokens como `exclusivo` e `me` (em `80` itens numerados com prefixo `(Exclusivo ME) -`, `0/80` hits), `descartavel` (apenas o plural `descartaveis` estava na lista de ruído), `desc`, além de termos genéricos de edital (`embalagem`, `validade`, `fabricacao`, `lotes`, `conjunto`, `kit`).
2. **Normalização inadequada de marcas**: separação estrita por tokens alfanuméricos impede correspondência entre grafias juntas/hifenizadas/separadas (`SOFTAID` vs `SOFT+AID`, `GTECH` vs `G-TECH`) e pequenas variações ortográficas (`MYKATOS`/`MIKATOS`, `DELAMED`/`DELLAMED`, `MEDLEWENSON`/`MEDLEVENSOHN`, `TERCHNOFIO`/`TECHNOFIO`).
3. **Abandono prematuro da marca (`ConferenceSearchService._build_auto_search_attempts`)**: `211/559` (`37.7%`) itens com marca ofertada descartaram a marca (`sem_marca_produto` / `nucleo_sem_marca`), causando `121` falhas em itens presentes em `medical_devices`.
4. **Consultas excessivamente genéricas**: fallback para `nucleo_sem_marca` com `1` termo amplo (`kit`, `conjunto`, `eletrodo`, `coletor`, `luvas`) gerou `86` itens com `>= 50` candidatos (máximo `10.697`).
5. **Limitação alfabética anterior ao ranqueamento (`MedicalDevicesRepository.search`)**: o SQL aplica `ORDER BY MIN(commercial_name_normalized), registration_number LIMIT page_size` antes de `_rank_group` em Python, descartando candidatos relevantes quando há mais de `50` registros.
6. **Ausência de `query_tokens_override` no cálculo de relevância (`_rank_group`)**: `_rank_group` consulta apenas `criteria.query_text` (que é `None` na busca automática via `query_tokens_override`), mantendo todos os candidatos no mesmo `tier=4` (ordem alfabética).

### Linha de Base Preservada (`raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json`)

- **Recorte completo (`559` itens com número informado, excluindo `45` `ISENTO` e `227` vazios):** `Hit@1=37.39%` (`209/559`), `Hit@5=50.27%` (`281/559`), `Hit@10=53.31%` (`298/559`), `Hit@50=54.20%` (`303/559`), `MRR@50=0.4284`, média `129.17` encontrados (`12.75` armazenados).
- **Recorte presente em `medical_devices` (`495` itens; `64` ausentes sendo `53` fora das bases e `11` em `drugs`):** `Hit@1=42.22%` (`209/495`), `Hit@5=56.77%` (`281/495`), `Hit@10=60.20%` (`298/495`), `Hit@50=61.21%` (`303/495`), `MRR@50=0.4838`, média `90.13` encontrados (`12.25` armazenados).
- **Itens com divergência de marca entre a proposta importada (`mslookup.db`) e a planilha final (`Nova Ponte - Registros Lançados.xlsx`) — isolar na comparação metodológica da Fase 3:**
  - **Item `5`:** banco `NATHY` vs planilha `ERIMAX` (`80698130001`)
  - **Item `93`:** banco `MEDIX` vs planilha `SR` (`80026180009`)
  - **Item `467`:** banco `PREMIUM` vs planilha `MYKATOS` (`80218930005`)
  - **Item `799`:** banco `DESCARPACK` vs planilha `MEDIX` (`80495510020`)
