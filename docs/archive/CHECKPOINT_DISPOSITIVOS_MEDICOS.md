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

---

## 11. Fase 3 — Evolução Estrutural do Mecanismo de Pesquisa (`v2`)

**Estado atual:** implementada na branch `feat/medical-devices-conference` sobre o checkpoint da Fase 2 (`f75b2df`), pendente de homologação manual pelo usuário antes de commit/push.

### 11.1. Metodologia Experimental e Prevenção de Sobreajuste

- Backup pré-Fase 3 preservado em `raw_data/backups/mslookup_pre_fase3_20261203.db` (`205,361,152` bytes, `PRAGMA integrity_check = ok`). A conferência operacional `70199983-e53d-4843-a486-c4671b256b58` e suas decisões externas (`45 EXEMPT`, `559 NUMBER_PROVIDED` via `EXTERNAL_SPREADSHEET`, `3 PENDING`) não foram alteradas.
- Separados conjuntos disjuntos `dev` e `eval` via componentes conexos (`Union-Find` sobre `expected_reg` e descrição-núcleo normalizada de 6 tokens, isolando prefixos `(Exclusivo ME)`) em `raw_data/fase3_experimentos/splits_nova_ponte.json` (`171` componentes, zero vazamento entre splits):
  - `dev`: `279` itens (`250` em `medical_devices`, `36` `Exclusivo ME`).
  - `eval`: `280` itens (`245` em `medical_devices`, `44` `Exclusivo ME`).
- Nova Ponte não é tratada como validação externa totalmente independente por já ter sido parcialmente examinada no diagnóstico da Fase 1/2.

### 11.2. Mudanças Implementadas (`medical_devices_search_v2`)

1. **Normalização de editais e traços técnicos (`src/utils/device_search_tokens.py`, `desc_norm_v2`):**
   - Remoção de cláusulas administrativas (`(Exclusivo ME)`, `COTA RESERVADA`, `DEVERA CONSTAR...`, `REGISTRO ANVISA`, `GMS`, `CATMAT`, `DESC:`), expansão de `DESC.` para `descartavel`, separação de unidades coladas (`13x45mm`, `20ml`) e restauração de substantivos clínicos essenciais (`agulha`, `fios`, `balao`).
   - Extração de `TechnicalTraits` (esterilidade, finalidade cirúrgica/não cirúrgica, látex/isento de látex, pó/powder-free, faixa adulto/pediátrico, reusabilidade e especificações numéricas) verificando negações antes dos positivos e mantendo atributos ausentes neutros na ordenação.
2. **Índice e normalização comercial de marcas (`src/repositories/device_brand_index.py`, `BrandVocabIndex`):**
   - Cache thread-safe em memória por instância de `Engine` e identidade de banco (`WeakKeyDictionary[Engine, _EngineCacheState]` + `build_lock`), chaveado por geração do dataset (`dataset_generations` via triggers, metadados de ingestão, `COUNT`/`MAX(id)`/`MIN(id)` e checksum de conteúdo no fallback), indexando `commercial_name`, `holder_name` e `manufacturer_name` normalizados (`101.471` registros distintos).
   - Resolução em três camadas: correspondência exata de tokens (com proteção de fronteira de palavra para marcas curtas `len <= 3` como `SR`, `BD`, `ABC`), correspondência compacta (`len >= 4`, ex.: `SOFTAID` ↔ `SOFT+AID`, `GTECH` ↔ `G-TECH`), e correspondência fonética/aproximada controlada (`len >= 5`, ex.: `DELAMED` ↔ `DELLAMED`, `MEDLEWENSON` ↔ `MEDLEVENSOHN`, `TERCHNOFIO` ↔ `TECHNOFIO`, `MYKATOS` ↔ `MIKATOS`).
3. **Recuperação multi-estratégia, correção de truncamento e ranqueamento (`src/repositories/medical_devices_repository.py`, `src/services/conference_search_service.py`):**
   - `MedicalDevicesRepository.search` corrige o truncamento alfabético pré-ranqueamento, ranqueando candidatos compatíveis antes de aplicar paginação (`GET /medical-devices/search` preservado).
   - `MedicalDevicesRepository.search_conference_auto` combina estratégias com marca (`brand_and_4`, `brand_and_2`, `brand_head_or`, `brand_syn_or`, `brand_portfolio` controlado para marcas até `120` registros), fallback por produto (`prod_and_4`, `prod_and_2`, `prod_syn_or`) e fallback de modelo somente quando necessário, classificando `CANDIDATES_AVAILABLE`, `INSUFFICIENT_MATCH` ou `NOT_FOUND`.
   - Ordenação hierárquica: `b_tier` → presença de produto/sinônimo principal → cobertura ponderada no nome comercial e técnico → contradição de traços técnicos (nunca rebaixando um produto compatível abaixo de um produto não relacionado) → traços compatíveis → cobertura descritiva → especificidade do nome comercial → BM25 / nome / registro.
4. **Interface da conferência (`frontend/src/pages/ConferenceWorkspacePage.tsx`):**
   - Exibição inicial dos `5` primeiros candidatos ordenados por relevância, mantendo o botão `Carregar mais registros` para expandir gradualmente os demais candidatos armazenados.

### 11.3. Resultados Comparativos (`v1_baseline` vs `v2_production`)

Medições isoladas em leitura sobre `raw_data/backups/mslookup_pre_fase3_20261203.db` (`raw_data/fase3_experimentos/benchmark_v2_production.json`, índice construído em `9.13s` para `101.471` registros):

| Universo | `Hit@1` (v1 → v2) | `Hit@3` (v1 → v2) | `Hit@5` (v1 → v2) | `Hit@10` (v1 → v2) | `Hit@50` (v1 → v2) | `MRR@50` (v1 → v2) | `avg_ms` (v2) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `all_559` | `37.39%` → `35.60%` | `47.41%` → `48.12%` | `50.27%` → `54.74%` | `53.31%` → `61.00%` | `54.20%` → `74.06%` | `0.4284` → `0.4427` | `23.21 ms` |
| `in_med_495` | `42.22%` → `40.20%` | `53.54%` → `54.34%` | `56.77%` → `61.82%` | `60.20%` → `68.89%` | `61.21%` → `83.64%` | `0.4838` → `0.5000` | `21.61 ms` |
| `consistent_brand_all_555` | `37.48%` → `35.50%` | — → `47.93%` | `50.27%` → `54.59%` | — → `60.90%` | `54.23%` → `73.87%` | `0.4288` → `0.4413` | `23.21 ms` |
| `consistent_brand_med_491` | `42.36%` → `40.12%` | — → `54.18%` | `56.82%` → `61.71%` | — → `68.84%` | `61.30%` → `83.50%` | `0.4847` → `0.4988` | `21.60 ms` |
| `dev_med` (`250`) | `40.00%` → `35.60%` | `44.40%` → `50.00%` | `50.40%` → `54.00%` | `55.60%` → `62.80%` | `56.40%` → `90.00%` | `0.4374` → `0.4571` | `21.41 ms` |
| `eval_med` (`245`) | `44.49%` → `44.90%` | `62.86%` → `58.78%` | `63.27%` → `69.80%` | `64.90%` → `75.10%` | `66.12%` → `77.14%` | `0.5311` → `0.5437` | `21.81 ms` |

- **Recortes críticos (`in_med_495`):**
  - `Exclusivo ME` (`66`): `0.00%` → `Hit@1=50.00%`, `Hit@5=75.76%`, `Hit@50=86.36%`, `MRR@50=0.6052`.
  - `Luvas` (`16`): `Hit@1=6.25%` → `12.50%`, `Hit@5=12.50%` → `25.00%`, `Hit@50=43.75%` → `87.50%`, `MRR@50=0.1206` → `0.2105`.
  - `SOFT AID` (`6`): `Hit@5=0.00%` → `33.33%`, `Hit@50=16.67%` → `100.00%`, `MRR@50=0.0051` → `0.1863`.
  - `Termos genéricos / famílias` (`81`): `Hit@5=61.73%` → `80.25%`, `Hit@50=65.43%` → `91.36%`, `MRR@50=0.5815` → `0.6089`.
- **Itens divergentes de marca (`5, 93, 467, 799`):** Item `5` (`1 → 1`), Item `93` (`2 → 19`), Item `467` (`None → 2`), Item `799` (`None → 1`).
- **Saldo líquido em `in_med_495`:** `142` itens recuperados de `None` para Top-50 vs `31` perdidos de Top-50 (saldo `+111` itens recuperados; falhas de recuperação reduzidas de `192` para `81`).

---

## 12. Consolidação das Fases 2 e 3

Backup de consolidação preservado em `raw_data/backups/mslookup_pre_consolidacao_20261203.db` (`205,361,152` bytes, `PRAGMA integrity_check = ok`). Conferência operacional de Nova Ponte (`70199983-e53d-4843-a486-c4671b256b58`) e resultados do benchmark preservados integralmente sem alterações automáticas.

### 12.1. Pendências Resolvidas da Fase 2

1. **Formatação textual explícita no Excel (`src/services/excel_proposal_service.py`):**
   - Colunas identificadoras (`Item` e `Número de Regularização`) gravam `data_type = "s"`, `number_format = "@"` em **todas** as células (preenchidas e vazias `""`) e no estilo da coluna (`ws.column_dimensions[...].number_format = "@"`), preservando zeros à esquerda sem conversão numérica silenciosa.
   - Na importação externa (`parse_external_results_excel`), células originalmente em texto (`stored_as_text = True`) são distinguidas de células numéricas no Excel (`stored_as_numeric = True`) que podem ter perdido zeros à esquerda anteriormente — sem jamais inventar zeros ausentes.
2. **Contexto completo nas divergências (`ExternalImportService.preview_external_import` e `ExternalImportModal.tsx`):**
   - Exibição simultânea de número original do item, descrição do produto (resumida quando extensa com expansão no modal), marca atual na conferência, marca na planilha externa, informação sanitária externa e `base_commercial_name` recuperado da base local (além de detentor quando disponível).
3. **Resolução explícita de divergências de marca (`ExternalImportService`, `ConferenceService.resolve_item_brand_divergence` e UI):**
   - Disponibilizadas ações explícitas por item e em lote:
     - **Ignorar resultado externo** (`skip`).
     - **Atualizar a marca e importar o resultado** (`update_brand_and_apply` / `resolve-brand action="update_brand"`).
     - **Manter a marca atual e importar conscientemente** (`apply_keep_brand` / `resolve-brand action="keep_brand"`).
   - A atualização de marca preserva `original_offered_brand` no item, registra o histórico completo no `conference_decision_events`, sinaliza `candidates_brand_warning` para os candidatos gerados com a marca anterior (sem apagá-los nem executar nova busca automática) e desbloqueia a idempotência especificamente quando o usuário solicita resolução explícita de divergência já importada (casos pendentes como os itens `5`, `93`, `467` e `799`, mantidos intocados na base operacional até ação explícita do usuário).
   - Campo `brand_divergence_status` (`UNRESOLVED`, `UPDATED_TO_SPREADSHEET`, `KEPT_ORIGINAL_CONSCIOUSLY`) impede que associações com divergência comercial não resolvida sejam reutilizadas automaticamente em futuros catálogos.

### 12.2. Auditoria Técnica do `BrandVocabIndex`

Riscos identificados e corrigidos em [`src/repositories/device_brand_index.py`](../src/repositories/device_brand_index.py), [`src/infra/db/settings/create_tables.py`](../src/infra/db/settings/create_tables.py) e [`src/tasks/medical_devices_loader.py`](../src/tasks/medical_devices_loader.py):
- **Risco anterior:** cache indexado por `id(bind)` bruto (sujeito a reuso de endereço de memória após GC e sem distinguir arquivos distintos com mesmo endereço) e assinatura restrita a `(COUNT, MAX(id), MIN(id))` (cega a `UPDATE` in-place ou re-ingestão preservando contagem/range de `rowid`), além de lock externo à construção permitindo inicialização concorrente duplicada.
- **Correção aplicada (sem alterar pesos/ranking v2):**
  - Registro por instância via `WeakKeyDictionary[Engine, _EngineCacheState]` combinado com `(dialect, str(engine.url), PRAGMA database_list main)`.
  - Assinatura composta por `COUNT/MAX/MIN`, metadados de `ingestion_metadata`, contador transacional `dataset_generations` atualizado via triggers SQLite (`AFTER INSERT/UPDATE/DELETE` em `medical_devices`) e checksum de comprimento como fallback quando `dataset_generations` não existe ou `row_count <= 2000`.
  - Invalidação explícita `invalidate_brand_vocab_cache(bind)` após `load_medical_devices_csv`.
  - Double-checked locking por `state.build_lock` garantindo build único sob concorrência.

### 12.3. Limitações Metodológicas, Metas Não Alcançadas e Registro de Regressões

- **Hit@1 e metas:** `Hit@1` em `in_med_495` variou de `42.22%` (`v1`) para `40.20%` (`v2`, `-2.02 pp`), e em `all_559` de `37.39%` para `35.60%` (`-1.79 pp`), enquanto `Hit@5` subiu `+5.05 pp` (`56.77% → 61.82%`), `Hit@10` subiu `+8.69 pp` (`60.20% → 68.89%`), `Hit@50` subiu `+22.43 pp` (`61.21% → 83.64%`) e `MRR@50` subiu para `0.5000`. Parte da queda pontual de `Hit@1` decorre de empates em famílias numerosas (ex.: seringas/luvas/instrumentais sem subtipo explícito na descrição) que em `v1` venciam ou perdiam por ordenação alfabética acidental.
- **Limitação metodológica:** Nova Ponte foi analisada nas Fases 1 e 2; apesar da separação em `dev` e `eval` sem vazamento, não substitui uma amostra externa independente de novos pregões/órgãos.
- **Artefatos de evidência preservados localmente (sem nova rodada de ajuste):**
  - [`raw_data/fase3_experimentos/regressoes_v1_para_v2.json`](../raw_data/fase3_experimentos/regressoes_v1_para_v2.json): **`31` regressões** (Top-50 no `v1` → ausentes no Top-50 do `v2`). Em **`26/31`** (`83.9%`), o registro esperado na ANVISA não contém a marca informada na proposta (marcas comerciais/distribuidores ausentes no detentor/fabricante ou equívocos na planilha original, onde `v1` acertou apenas por fallback genérico sem marca ou ordenação ASCII como `'-> Bolsa Coletora'`); os **`5/31`** restantes decorrem de desencontro específico entre tokens do produto e família/subconjunto estrito sob a marca.
  - [`raw_data/fase3_experimentos/recuperados_v1_para_v2.json`](../raw_data/fase3_experimentos/recuperados_v1_para_v2.json): **`142` itens recuperados** pelo `v2` que não constavam no Top-50 do `v1` (saldo líquido `+111` itens).

---

## 13. Diretrizes Futuras para a Base de Conhecimento (Fase 4 — Planejamento)

Com base nos problemas observados em campo (`26/31` regressões por vínculo marca/distribuidor-detentor ausente na base oficial, famílias amplas como `ABC`/`CASEX`, variações ortográficas) e no pacote em preparação a partir do conhecimento legado (`112` laboratórios catalogados, `300` abreviações comerciais, `49` relacionamentos empresariais legados, cache de `203` apresentações farmacêuticas, `6` planilhas de teste e lições sobre extração de substâncias/concentração), a arquitetura da próxima fase deverá observar os seguintes princípios:

1. **Separação estrita entre dado oficial e conhecimento operacional:** tabelas oficiais da ANVISA (`medical_devices`, `drugs`, `medical_device_models`) permanecem somente-leitura pela ingestão oficial; dicionários, aliases de marcas/abreviaturas, relacionamentos empresariais e catálogos operacionais vivem em camada desacoplada com `origin`, `confidence`, `verified_by` e `valid_from`/`valid_to`.
2. **Vocabulários especializados derivados de fontes oficiais:** consolidação de sinônimos clínicos, formas farmacêuticas, unidades e abreviações técnicas a partir de `ANVISA` + curadoria controlada do legado (`300` abreviações e `112` laboratórios após recebimento do pacote de transferência).
3. **Resolução de identidade comercial por CNPJ, nomes e aliases:** normalização de razão social, radical de marca fantasia, CNPJ raiz/filial e mapeamento explícito marca-comercial ↔ detentor/fabricante, sempre mantendo rastreabilidade.
4. **Relacionamentos empresariais com natureza, origem e vigência:** registrar tipo do vínculo (`GRUPO_ECONOMICO`, `IMPORTADOR_DISTRIBUIDOR`, `SUBMARCA`, `OEM`), fonte (`LEGACY_TRANSFER`, `CNPJ_ROOT`, `OPERATOR_CURATION`), evidência e vigência (`active`, `valid_from`, `valid_until`).
5. **Interpretadores especializados por domínio regulatório:** pipelines distintos para **medicamentos** (princípio ativo, sal, concentração, forma farmacêutica, apresentação) e **dispositivos médicos** (família técnica, dimensões/calibre, esterilidade, uso único, composição, modelo).
6. **Histórico de conferências como evidência complementar segura:** associações passadas de conferências podem atuar exclusivamente como *sinal complementar auditável* após revisão humana, **nunca** reutilizando automaticamente itens com `brand_divergence_status == "UNRESOLVED"`, decisões `manual_unverified` não verificadas ou itens fora da base oficial.
7. **Princípio regulatório inegociável:** relacionamentos empresariais, aliases comerciais ou histórico prévio **nunca constituem confirmação automática de equivalência regulatória**, exigindo validação e seleção explícita do conferente sanitário.

---

## 14. Fase 4A — Fundação da Base de Conhecimento Comercial

**Estado atual:** implementada na branch `feat/medical-devices-conference` sobre o checkpoint publicado `4870e2f` (Fases 2 e 3), sem integração com o ranqueamento dos motores de busca e sem aplicação automática sobre o banco operacional `mslookup.db`.

### 14.1. Preservação Pré-Fase 4A e Equivalência Pós-Consolidação

- Backup operacional preservado em `raw_data/backups/mslookup_pre_fase4a_20261203.db` (`205.393.920` bytes, `PRAGMA integrity_check = ok`).
- Checkpoint consolidado das Fases 2 e 3 publicado em `origin/feat/medical-devices-conference` (`4870e2f`), preservando integralmente a conferência operacional de Nova Ponte (`70199983-e53d-4843-a486-c4671b256b58`), histórico de pesquisas/decisões e configurações opcionais de LAN.
- Reexecução isolada do benchmark `medical_devices_search_v2` após o endurecimento do cache [`src/repositories/device_brand_index.py`](../src/repositories/device_brand_index.py) registrada em [`raw_data/fase3_experimentos/benchmark_v2_pos_consolidacao.json`](../raw_data/fase3_experimentos/benchmark_v2_pos_consolidacao.json): `0` divergências de rank ou contagem frente a `benchmark_v2_production.json` (`in_med_495`: `Hit@1=40.20%`, `Hit@5=61.82%`, `Hit@10=68.89%`, `Hit@50=83.64%`, `MRR@50=0.5000`; `all_559`: `Hit@1=35.60%`, `Hit@5=54.74%`, `Hit@10=61.00%`, `Hit@50=74.06%`, `MRR@50=0.4427`).

### 14.2. Auditoria do Pacote Legado e Diagnóstico dos Dados Atuais

- Auditoria somente-leitura de `D:/projects/mslookup_legacy_knowledge` com integridade SHA-256 confirmada nos `4` arquivos de `sources/`:
  - `sources/laboratories.json` (`5fe5169d...`): `112` entradas, `111` CNPJs distintos, duplicidade em `46179008000168` (`BRASTERAPICA`), aliases colidentes entre empresas distintas (`ems`, `nikkho`, `brace`, `sem`), `81` entradas brutas em `linked` (`80` vínculos distintos após consolidação por CNPJ, com `2` alvos ausentes: `FRESENIUS MEDICAL CARE LTDA` e `ABBOTT PRODUTOS PARA SAÚDE LTDA.`) e `11` diferenças nominais/pontuação frente à base ANVISA vigente.
  - Itens fora do escopo da Fase 4A (`sources/pdf_db.json`, parsing farmacêutico, SICP Hub e `TA_PRODUTO_SAUDE_MODELO.csv`) não foram migrados nem acoplados.
- Diagnóstico das tabelas oficiais no SQLite:
  - `drugs` (`208.473` linhas): `registration_holder` traz CNPJ embutido (`"<14_digitos> - <RAZAO_SOCIAL>"`, `727` normalizados distintos), sem fabricante ou coluna de marca dedicada.
  - `medical_devices` (`116.958` linhas / `101.471` registros distintos): `4.317` `holder_cnpj` distintos e `12.472` `manufacturer_name_normalized` em `89` países (fabricantes estrangeiros sem CNPJ próprio).

### 14.3. Modelo de Domínio, Persistência e Regras de Identidade

Implementação em [`src/core/models/commercial_knowledge.py`](../src/core/models/commercial_knowledge.py), [`src/infra/db/entities/commercial_knowledge_entity.py`](../src/infra/db/entities/commercial_knowledge_entity.py) e [`src/repositories/commercial_knowledge_repository.py`](../src/repositories/commercial_knowledge_repository.py):

1. **`business_identities`**: identificador UUID, `cnpj` (`VARCHAR(14)` textual anulável com índice único para CNPJs não nulos, preservando zeros à esquerda), `external_id_type`/`external_id_value`, `reference_name`, `reference_name_normalized`, `country`, `source`, `status` (`ACTIVE`, `HISTORICAL`, `PROVISIONAL`, `UNVERIFIED`), `verification_status` (`UNVERIFIED`, `OFFICIAL_MATCH`, `MANUAL_VERIFIED`, `AMBIGUOUS`) e timestamps de auditoria (`first_seen_at`, `last_seen_at`, `last_official_sync_at`, `source_updated_at`).
2. **`business_names`**: razões sociais e nomes (`LEGAL_NAME`, `TRADE_NAME`, `PREVIOUS_NAME`, `OFFICIAL_VARIANT`, `LEGACY_INDETERMINATE`), forma normalizada e compacta, vigência e origem.
3. **`business_aliases`**: abreviações, grafias e variações de pontuação (`ABBREVIATION`, `SPELLING_VARIANT`, `PUNCTUATION_VARIANT`, `QUOTATION_NAME`, `LEGACY_ABBREVIATION`), **sem unicidade global**, preservando colisões explícitas entre empresas distintas.
4. **`commercial_brands` e `brand_business_associations`**: marcas normalizadas/compactas associadas a identidades empresariais com `evidence_type`, `evidence_detail`, `source`, `verification_status` e vigência opcional.
5. **`business_relationships`**: relacionamentos direcionais (`LEGACY_UNTYPED`, `HOLDER_MANUFACTURER`, `COMMERCIAL_REPRESENTATION`) com suporte a alvo ainda não resolvido (`target_identity_id = NULL` e `unresolved_target_name`).
6. **`knowledge_import_batches`**: trilha transacional de importações com `file_sha256`, `is_dry_run`, contagens e `summary_json`.

### 14.4. Importação Legada, Reconciliação Oficial e Resolvedor Desacoplado

- **Importação legada idempotente ([`src/services/legacy_knowledge_import_service.py`](../src/services/legacy_knowledge_import_service.py) e CLI [`src/tasks/import_legacy_knowledge.py`](../src/tasks/import_legacy_knowledge.py)):**
  - Comandos CLI (sem caminhos fixos em código):
    - Dry-run isolado: `.venv\Scripts\python.exe -m src.tasks.import_legacy_knowledge --file <caminho_json> --database-url sqlite:///<caminho_db> --dry-run`
    - Importação transacional: `.venv\Scripts\python.exe -m src.tasks.import_legacy_knowledge --file <caminho_json> --database-url sqlite:///<caminho_db>`
  - Consolida duplicidades de CNPJ sem apagar nomes originais, valida dígito verificador módulo-11 preservando zeros à esquerda, preserva identidades oficiais existentes, grava `LEGACY_UNTYPED`/`UNVERIFIED` mesmo sem alvo resolvido e garante rollback completo em falhas ou `--dry-run` via savepoint.
- **Reconciliação incremental com bases oficiais ([`src/services/commercial_official_sync_service.py`](../src/services/commercial_official_sync_service.py)):**
  - Atualiza razões sociais oficiais de `drugs` e `medical_devices` por CNPJ mantendo o nome antigo como `PREVIOUS_NAME`, preserva todos os aliases/marcas legados e manuais, cria fabricantes estrangeiros ou nacionais sem CNPJ próprio mantendo `cnpj = NULL` (jamais atribuindo CNPJ do detentor ao fabricante), registra `HOLDER_MANUFACTURER` (`OFFICIAL_MATCH`) e nunca exclui identidades ausentes de novas extrações.
- **Resolvedor independente ([`src/services/commercial_identity_resolver_service.py`](../src/services/commercial_identity_resolver_service.py)):**
  - Ordem determinística: identificador exato (`CNPJ_EXACT`, `EXTERNAL_ID_EXACT`) → razão/nome (`NAME_EXACT`, `NAME_NORMALIZED`) → aliases (`ALIAS_EXACT`, `ALIAS_NORMALIZED`, `ALIAS_COMPACT`) → marcas (`BRAND_EXACT`, `BRAND_NORMALIZED`, `BRAND_COMPACT`).
  - Sem fuzzy matching para confirmação de identidade; proteção estrita para tokens curtos (`len(norm) <= 3` ou `len(comp) <= 3`, como `jp`, `ems`, `j.p.`), exigindo match exato normalizado sem fallback compacto/substring; ambiguidades permanecem explícitas (`is_ambiguous = True` com lista de candidatos) e vínculos `LEGACY_UNTYPED` nunca são expandidos automaticamente.

### 14.5. Resultados da Validação Isolada e Próxima Etapa (Fase 4B)

- **Importação real em SQLite isolado (`raw_data/fase4a_validacao/legacy_isolated.db`):** `--dry-run` confirmou `0` registros gravados; importação completa registrou `entries_read=112`, `distinct_cnpjs=111`, `identities_created=111`, `names_created=112`, `aliases_created=299`, `relationships_created=80`, `relationships_unresolved_target=2`, `ambiguous_aliases=4` (`brace`, `ems`, `nikkho`, `sem`), `invalid_entries=0`; segunda execução produziu `identities_created=0`, `names_created=0`, `aliases_created=0`, `relationships_created=0`.
- **Reconciliação ANVISA + legado em cópia isolada descartada (`raw_data/fase4a_validacao/official_sync_probe.json`):** `5.044` detentores reconciliados (`4.820` criados, `224` atualizados), `15` mudanças históricas arquivadas como `PREVIOUS_NAME`, `9.512` fabricantes sem CNPJ reconciliados com `cnpj = NULL` e `14.913` relacionamentos `HOLDER_MANUFACTURER`, preservando `299` aliases legados e `80` relacionamentos `LEGACY_UNTYPED`.
- **Limitações atuais:** entradas legadas permanecem `UNVERIFIED` até confirmação oficial ou curadoria humana; vínculos marca ↔ detentor/fabricante originados de conferências concluídas e catálogos farmacêuticos ainda não foram populados.
- **Proposta objetiva para a Fase 4B:** integrar `CommercialIdentityResolverService` de forma opcional/desacoplada ao índice comercial (`BrandVocabIndex` e busca de medicamentos/dispositivos), popular associações `BrandBusinessAssociation` auditadas a partir da base oficial e curadoria segura, e mensurar ganho e regressões em benchmark isolado antes de qualquer promoção operacional.
