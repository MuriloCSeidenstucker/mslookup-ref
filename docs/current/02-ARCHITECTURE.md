# 02 — Arquitetura do Sistema (MSLookup)

Este documento descreve a arquitetura efetivamente implementada do MSLookup, seus limites entre módulos, responsabilidades, fluxos de dados e fronteiras entre o que está em produção e o que é evolução futura.

---

## 1. Visão Geral e Stack Tecnológica

O MSLookup é uma aplicação local-first cliente-servidor para consulta sanitária de bases abertas da ANVISA e conferência operacional de propostas licitatórias:

- **Backend:** Python `3.12` (`.python-version`), FastAPI `1.1.0` (`src/main.py`, `run.py`), SQLAlchemy `2.x` com SQLite em disco (`mslookup.db`), `openpyxl` para leitura/escrita `.xlsx`, `requests` + `certifi` para ingestão ANVISA, `uvicorn`. Gerenciado com Poetry (`pyproject.toml` / `poetry.lock`).
- **Frontend:** React `19.1`, TypeScript `5.8`, Vite `6`, Tailwind CSS `v4`, `react-router-dom` `7.6`, fontes locais `@fontsource/inter` e `@fontsource/jetbrains-mono` (sem CDN em produção).
- **Testes e Qualidade:** `pytest`, `pytest-cov`, `black`, `isort`, `pylint`, `pre-commit` no backend; `Vitest` + Testing Library e `Playwright` (Chromium E2E em banco isolado) no frontend.

---

## 2. Organização em Camadas e Limites entre Módulos

```
src/
  core/          -> Enums, dataclasses de domínio e exceções (sem dependência de DB/HTTP)
  infra/db/      -> Conexão SQLAlchemy, Base, entidades ORM, FTS5 e triggers SQLite
  repositories/  -> Consultas SQL/ORM/FTS5, normalização de critérios, ranqueamento e caches
  services/      -> Orquestração de casos de uso, regras transacionais, import/export Excel
  tasks/         -> CLIs de ingestão ANVISA e importação legada
  api/           -> Rotas FastAPI, schemas Pydantic e tratamento unificado de erros
  utils/         -> Normalização textual, tokenização/traços técnicos v2 e logging
frontend/src/
  api/           -> Cliente HTTP fetch e tipos TypeScript
  components/    -> UI modular (CandidateCard, ComplementarySearchBox, modais)
  pages/         -> Telas de fluxo único (Home, NewConference, Workspace, ReviewExport, Lookup)
  utils/         -> Regras auxiliares de apresentação/validação sanitária
```

### Fronteira Estrita entre Motores e Conhecimento Comercial

- **Motor de Medicamentos** (`DrugsRepository`, `DrugFinderService`, `drug_routes.py`) e **Motor de Dispositivos Médicos** (`MedicalDevicesRepository`, `MedicalDeviceSearchService`, `BrandVocabIndex`, `device_search_tokens.py`, `medical_device_routes.py`) operam com tabelas, tokenizadores e heurísticas especializadas **completamente separadas**.
- **Base de Conhecimento Comercial (Fases 4A e 4C) e Ponte Experimental (Fase 4B):** (`commercial_knowledge_entity.py`, `CommercialKnowledgeRepository`, `LegacyKnowledgeImportService`, `CommercialIdentityResolverService`, `CommercialOfficialSyncService`, `CommercialCurationService`, `commercial_knowledge_routes.py`, `CommercialSearchBridgeService`) mantêm-se isoladas e com a integração no ranqueamento **desativada por padrão** via feature flag `MSLOOKUP_COMMERCIAL_INTEGRATION`, sem alterar resultados de `v2` quando desligadas nem modificar o motor de medicamentos. A interface de gerenciamento/curadoria (`/commercial-knowledge`) opera independentemente dessa feature flag e degrada explicitamente quando as tabelas comerciais não estiverem aplicadas no banco conectado.

---

## 3. Persistência e Schema SQLite

Configurada em [`src/infra/db/settings/connection.py`](../../src/infra/db/settings/connection.py) e [`src/infra/db/settings/create_tables.py`](../../src/infra/db/settings/create_tables.py):
- `PRAGMA foreign_keys=ON` em todas as conexões; `PRAGMA journal_mode=WAL` em arquivo e `StaticPool` em `:memory:`.
- `create_tables.py` cria tabelas ORM via `Base.metadata.create_all`, índice FTS5 + triggers (`medical_devices_ai/ad/au`), tabela/triggers de geração (`dataset_generations` com `medical_devices_gen_ai/ad/au`) e evoluções aditivas compatíveis com bancos existentes (`ensure_conference_history_schema`).

### Conjuntos de Tabelas

1. **Bases Oficiais ANVISA (somente-leitura para a UI; substituídas na ingestão):**
   - `drugs` (`DrugEntity`)
   - `medical_devices` (`MedicalDeviceEntity`), `medical_device_models` (`MedicalDeviceModelEntity`), `ingestion_metadata` (`IngestionMetadataEntity`)
   - `medical_devices_fts` (tabela virtual FTS5 `unicode61 remove_diacritics 0`) e `dataset_generations` (contador transacional de mutações)
2. **Conferência Sanitária e Auditoria:**
   - `conferences` (`ConferenceEntity`), `conference_items` (`ConferenceItemEntity`), `conference_item_candidates` (`ConferenceItemCandidateEntity`)
   - `conference_search_events` (`ConferenceSearchEventEntity`), `conference_decision_events` (`ConferenceDecisionEventEntity`), `conference_external_imports` (`ConferenceExternalImportEntity`)
3. **Conhecimento Comercial (Fases 4A e 4C — schema, reconciliação oficial, legado e curadoria seletiva aplicados ao `mslookup.db` operacional; integração ao ranqueamento desativada por padrão):**
   - `business_identities`, `business_names`, `business_aliases`, `commercial_brands`, `brand_business_associations`, `business_relationships`, `knowledge_import_batches`, `commercial_curation_events` (histórico append-only de curadoria; registros operacionais usam desativação lógica via `is_active`, `deactivated_at` e `deactivation_reason`).
4. **Memória Operacional e Catálogo de Produtos (Fase 5 — implementada e aplicada ao `mslookup.db` operacional):**
   - `operational_products`, `operational_product_observations`, `operational_sanitary_associations`, `operational_memory_events` (`src/infra/db/entities/operational_memory_entity.py`, criadas automaticamente via `create_tables()` / `ensure_operational_memory_tables(engine)`).
5. **Apresentações Farmacêuticas Complementares (Fase 6B — implementada localmente apenas em ambiente isolado; não incluída em `create_tables()` e ausente de `mslookup.db`):**
   - `drug_presentations` e `drug_presentation_ingestion_runs` (`src/infra/db/entities/drug_presentation_entity.py`, criadas explicitamente via `ensure_drug_presentation_tables(engine)`).

---

## 4. Fluxos de Negócio, API e Frontend

Os contratos JSON completos e exemplos de requisição/resposta residem em [`docs/CONTRATOS_API_FRONTEND.md`](../CONTRATOS_API_FRONTEND.md) (fonte canônica OpenAPI em `GET /openapi.json`). Resumo arquitetural:

- **Erros unificados (`src/api/errors/error_handler.py`):** erros de domínio (`400 BadRequest`, `404 NotFound`) serializam `{"errors": [{"title", "detail"}]}`; erros Pydantic usam `422`.
- **Conferências, importação flexível `.xlsx`, consulta manual compartilhada e pesquisa assíncrona:**
  - `src/services/excel_import_analyzer.py` e `src/services/excel_proposal_service.py` executam análise estrutural determinística multi-aba, detecção de cabeçalho, reconhecimento normalizado anti-colisão, tratamento de linhas estruturais/duvidosas e valores numéricos ambíguos, oferecendo prévia não persistente (`POST /conferences/import/preview`) vinculada por SHA-256 + token de configuração antes de `POST /conferences/import`.
  - `SanitaryRegistrationLookupService` (`src/services/sanitary_registration_lookup_service.py`) centraliza a consulta exata por dígitos (com preservação de zeros à esquerda) em `MedicalDevicesRepository` e `DrugsRepository.list_by_registration_number` tanto para `ConferenceService` quanto para `ExternalImportService`, tratando correspondências ausentes ou ambíguas (`AMBIGUOUS`) explicitamente.
  - `POST /conferences/{id}/search` altera `search_running=True` e executa `ConferenceSearchService._execute_batch` em `threading.Thread` (ou síncrono com `run_async=false`), persistindo progresso consultado via `GET /conferences/{id}/progress`.
- **Interface React (`frontend/src/App.tsx`):** sete rotas principais (`/`, `/conferences/new`, `/conferences/:conferenceId`, `/conferences/:conferenceId/review`, `/lookup`, `/commercial-knowledge`, `/operational-memory`), coluna única central (`max-w-[780px]`), seguindo [`docs/design/README.md`](../design/README.md) e [`docs/design/DESIGN.md`](../design/DESIGN.md), incluindo o painel lateral [`CompanyDetailDrawer.tsx`](../../frontend/src/components/CompanyDetailDrawer.tsx), revisão estruturada de vínculos [`RelationshipReviewForm.tsx`](../../frontend/src/components/RelationshipReviewForm.tsx), modal contextual [`ContextualCommercialModal.tsx`](../../frontend/src/components/ContextualCommercialModal.tsx), referências assistidas [`OperationalMemoryReferencesCard.tsx`](../../frontend/src/components/OperationalMemoryReferencesCard.tsx) na conferência e catálogo [`OperationalMemoryPage.tsx`](../../frontend/src/pages/OperationalMemoryPage.tsx) com [`OperationalProductDetailDrawer.tsx`](../../frontend/src/components/OperationalProductDetailDrawer.tsx).

---

## 5. Ingestão das Bases Oficiais e Normalização

- **Medicamentos (`src/tasks/anvisa_ingestion.py`, `validator.py`, `loader.py`):** download CSV ANVISA, validação estrutural, cálculo de `is_registration_valid`, normalização de strings vazias em `active_ingredient` para `None` e substituição da tabela `drugs`.
- **Dispositivos Médicos (`src/tasks/medical_devices_ingestion.py`, `medical_devices_validator.py`, `medical_devices_loader.py`):** validação de 12 colunas (`TA_PRODUTO_SAUDE_SITE.csv`), carga transacional de `medical_devices`, rebuild de `medical_devices_fts`, atualização de `ingestion_metadata`, chamada explícita a `invalidate_brand_vocab_cache(bind)` e reconciliação não destrutiva de `conference_items` afetados (`base_change_alert` / `PENDING_REVISION`). Base de modelos (`medical_device_models_loader.py`) é opcional e independente.
- **Normalização textual:**
  - Geral (`src/utils/normalizer.py`): minúsculas, remoção de diacríticos e colapso básico de caracteres.
  - Edital/produto v2 (`src/utils/device_search_tokens.py`, `DESC_NORM_VERSION`): limpeza de cláusulas administrativas (`(Exclusivo ME)`, `COTA RESERVADA`, `CATMAT`, `GMS`, `REGISTRO ANVISA`), expansão de `DESC.` → `descartavel`, separação de dimensões coladas (`13x45mm`, `20ml`), restauração de termos clínicos e extração de `TechnicalTraits` respeitando negações antes de positivos.
  - Conhecimento comercial (`src/repositories/commercial_knowledge_repository.py`): `normalize_commercial_text` (preserva separação entre tokens) e `compact_commercial_text` (remove pontuação/espaços preservando alfanuméricos).

---

## 6. Mecanismos de Pesquisa, Ranqueamento e Caches

- **Busca automática em lote (`AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"`):** executada por `ConferenceSearchService` via `MedicalDevicesRepository.search_conference_auto`. Combina estratégias multi-consulta com marca (`brand_and_4`, `brand_and_2`, `brand_head_or`, `brand_syn_or`, `brand_portfolio` limitado até `120` registros), fallback por produto (`prod_and_4`, `prod_and_2`, `prod_syn_or`) e fallback na tabela de modelos quando necessário, ordenando hierarquicamente por compatibilidade de marca (`b_tier`), presença de produto/sinônimo principal, cobertura ponderada, contradições de `TechnicalTraits`, traços compatíveis, especificidade e BM25 antes de aplicar paginação/limite (`DEFAULT_STORED_CANDIDATES_LIMIT = 50`).
- **Busca complementar / endpoint `GET /medical-devices/search` (`COMPLEMENTARY_SEARCH_ALGORITHM_VERSION = "medical_devices_criteria_v1"`):** `MedicalDevicesRepository.search` ordena e ranqueia candidatos compatíveis em Python antes de fatiar `page`/`page_size`, eliminando truncamento alfabético prévio do SQL.
- **Índice e cache de marcas (`src/repositories/device_brand_index.py`, `BrandVocabIndex`):**
  - Escopado por instância de `Engine` via `WeakKeyDictionary[Engine, _EngineCacheState]`, identidade de arquivo (`dialect`, `url`, `PRAGMA database_list main`) e double-checked locking (`state.build_lock`).
  - Assinatura combina `COUNT`, `MAX(id)`, `MIN(id)`, `ingestion_metadata`, geração transacional de `dataset_generations` e fallback de checksum para tabelas sem triggers ou pequenas (`<= 2000` linhas).
  - Resolução de marca em 3 camadas: match exato com fronteira de palavra (obrigatório para tokens `<= 3` chars), match compacto (`len >= 4`, ex. `SOFTAID` ↔ `SOFT+AID`) e match fonético/aproximado controlado (`len >= 5`).

---

## 7. Base de Conhecimento Comercial e Resolvedor (Fase 4A)

- **`LegacyKnowledgeImportService` e CLI (`src/tasks/import_legacy_knowledge.py`):** importa dicionários JSON validando formato, CNPJs módulo-11 e colisões; acumula múltiplas origens em `BusinessAliasEntity.source_reference` e múltiplas declarações consolidadas em `BusinessRelationshipEntity.evidence`; `--dry-run` executa via savepoint `begin_nested()` seguido de rollback; erro durante persistência aciona rollback integral.
- **`CommercialOfficialSyncService`:** reconcilia `drugs` (regex `^(\d{14})\s*-\s*(.+)$`) e `medical_devices` (`holder_cnpj`, `holder_name`, `manufacturer_name`, `manufacturer_country`), distinguindo `LEGACY_INDETERMINATE`, `OFFICIAL_VARIANT` (ex.: truncamentos em `drugs`) e `PREVIOUS_NAME` (apenas mudança temporal comprovada), preservando aliases manuais e fabricantes sem CNPJ com `cnpj = None`, além de registrar contexto de registros sanitários em `HOLDER_MANUFACTURER` (`portfolio_equivalence=false`).
- **`CommercialIdentityResolverService`:** consulta direta indexada no banco de dados (sem cache acoplado nesta fase) respeitando hierarquia `CNPJ_EXACT` → `EXTERNAL_ID_EXACT` → `NAME_*` → `ALIAS_*` → `BRAND_*`, proteção para tokens curtos, exclusão de registros desativados (`is_active = False`) e sinalização explícita de ambiguidade (`is_ambiguous = True`).
- **`CommercialCurationService`, transferência seletiva e API `/commercial-knowledge` (Fase 4C):**
  - Gerencia consulta paginada com proteção para siglas curtas e ordenação em 5 tiers de relevância (`CNPJ exato` → `Nome/alias exato` → `Normalizado exato` → `Palavras completas` → `Parcial`), filtros objetivos de revisão/pendências, indicadores detalhados (`relationships_missing_target`, `relationships_unverified`, `relationships_unclassified`, `relationships_unknown_validity`, `relationships_ended_or_inactive`), detalhamento em painel lateral, cadastro e manutenção de identidades (com ou sem CNPJ), nomes alternativos, aliases, marcas e relacionamentos/eventos tipificados com vigência, abrangência e suporte explícito a vínculos recíprocos (`apply_to_reciprocal_id`), além de encerramento histórico (`ENDED` mantendo `is_active = True`) separado de desativação por incorreção (`is_active = False`).
  - `CommercialCurationTransferService` (`src/tasks/commercial_curation_transfer.py`) exporta e reaplica seletivamente revisões de curadoria entre bancos isolados utilizando identificadores estáveis (CNPJ ou nome+país não ambíguo, sem depender de UUIDs internos) e `--dry-run`.
  - Toda mutação executa em transação atômica com registro em `commercial_curation_events` e invalidação explícita de `_CommercialDeviceMap` (`invalidate_commercial_device_cache`).
  - Registros desativados (`is_active = False`) são filtrados por `CommercialKnowledgeRepository`, `CommercialIdentityResolverService` e `CommercialSearchBridgeService`.
  - Quando as tabelas comerciais estiverem ausentes no banco, `/commercial-knowledge/status` e `/commercial-knowledge/identities` retornam `tables_available = False` (`200 OK`) e operações de detalhamento/escrita retornam HTTP `503 CommercialKnowledgeUnavailable`.
- **Integração Experimental sob Feature Flag (`src/services/commercial_search_bridge_service.py` — Fase 4B):**
  - Controlada por `MSLOOKUP_COMMERCIAL_INTEGRATION` (`False` quando ausente ou diferente de `1|true|yes|on`). Quando desativada, `search_conference_auto` executa exatamente `v2` sem tocar em tabelas comerciais (funciona inclusive em bancos sem schema comercial); se ativada em banco sem tabelas comerciais, degrada graciosamente com `tables_available=False`.
  - `_CommercialDeviceMap` (em `WeakKeyDictionary[Engine, ...]`, invalidado junto com `BrandVocabIndex` por `invalidate_commercial_device_cache` e `_compute_dataset_signature`) mapeia CNPJs de detentores e razões normalizadas em `medical_devices`.
  - **Política de confiança no ranqueamento:** quando `use_commercial_integration=True`, registros recuperados apenas por evidência comercial **nunca** superam matches textuais diretos (`b_tier` `0` exato / `1` compacto) e **só** recebem ajuste de `b_tier` (`1.5` para evidência oficial/curada; `2.3` para legada não verificada ou ambígua) se houver compatibilidade de produto (`any_prod_match == True`) e zero contradição técnica (`t_contra == 0`). Vínculos `LEGACY_UNTYPED` e expansões transitivas permanecem bloqueados; evidências e resolução comercial são gravadas em `match_evidences` e `original_criteria_json["commercial_resolution"]`.
  - A camada `CommercialSearchBridgeService` mantém resolução empresarial agnóstica para futura reutilização pelo motor de medicamentos.

### Procedimentos Operacionais de Schema, Sincronização, Ativação e Reversão
1. **Backup prévio obrigatório:** gerar backup via `sqlite3.Connection.backup()` em `raw_data/backups/` validando `PRAGMA integrity_check` antes de alterar o banco real.
2. **Aplicação do schema comercial:** executar `.venv\Scripts\python.exe -m src.infra.db.settings.create_tables` (aditivo, não destrutivo).
3. **Reconciliação com bases oficiais:** executar `CommercialOfficialSyncService(session).sync_from_official_bases()` sobre `drugs` e `medical_devices`.
4. **Importação de dicionário legado (opcional):** executar primeiro `--dry-run` via `python -m src.tasks.import_legacy_knowledge --file <caminho_json> --database-url <url> --dry-run`, e depois sem `--dry-run`.
5. **Ativação e desativação:** definir `MSLOOKUP_COMMERCIAL_INTEGRATION=1` (ou `true`) no ambiente do backend para ativar e reiniciar a API; remover ou definir como `0` para desativar imediatamente com retorno integral ao comportamento `v2`.
6. **Atualizações e caches:** `load_medical_devices_csv` invalida automaticamente `BrandVocabIndex` e `_CommercialDeviceMap` via `dataset_generations` e chamadas explícitas (`invalidate_brand_vocab_cache`, `invalidate_commercial_device_cache`).
7. **Reversão operacional:** desativar `MSLOOKUP_COMMERCIAL_INTEGRATION` restaura o comportamento `v2` sem exigir alteração de schema; para reverter dados/tabelas no SQLite, restaurar o backup consistente de `raw_data/backups/`.

---

## 8. Infraestrutura Local, Segurança, Backups e Variáveis

- **Rede local e CORS (`run.py`, `src/main.py`, `frontend/vite.config.ts`):**
  - Backend padrão em `127.0.0.1:5000` (`API_HOST`, `API_PORT`); CORS parametrizado por `CORS_ALLOWED_ORIGINS` (padrão `localhost:5173`/`127.0.0.1:5173`), rejeitando wildcard `*` e expondo `Content-Disposition`.
  - Frontend parametrizável via `VITE_API_BASE_URL` e `VITE_DEV_HOST` (com proxy `/api` no dev server Vite).
- **Segurança e acesso:** aplicação desenhada para uso local/LAN controlada, **sem autenticação ou controle de perfis implementado**. Dados comerciais reais, `.db`, `.env` e `raw_data/` são excluídos do versionamento via `.gitignore`.
- **Backups e migrações:** não há Alembic; evolução de schema ocorre via `create_tables.py` (aditiva em colunas de conferência) e backups consistentes do SQLite são gerados manualmente antes de cada fase via `sqlite3.Connection.backup()` em `raw_data/backups/`.

---

## 9. Testes, Benchmarks e Variáveis / Parâmetros

- **Suítes automatizadas:**
  - Backend (`tests/unit/`, `tests/integration/`, executados sobre `sqlite:///:memory:` ou arquivos em `tmp_path` com `DATABASE_URL` isolada).
  - Frontend unitário (`Vitest` em `frontend/src/**/*.test.*`) e E2E (`Playwright` em `frontend/e2e/mslookup.spec.ts` com servidor dedicado `e2e_backend.py` e SQLite temporário em `frontend/e2e/.tmp/`).
- **Benchmarks isolados:** utilizam snapshot fixo e splits disjuntos sem vazamento (`dev` e `eval` em `raw_data/fase3_experimentos/splits_nova_ponte.json`), executados sempre em leitura isolada sobre cópias/backups.
- **Variáveis de ambiente e constantes verificadas no código:**
  - Backend: `DATABASE_URL` (padrão `sqlite:///mslookup.db`), `API_HOST` (`127.0.0.1`), `API_PORT` (`5000`), `CORS_ALLOWED_ORIGINS`, `LOG_LEVEL` (`INFO`), `MSLOOKUP_LEGACY_KNOWLEDGE_FILE`, `MSLOOKUP_COMMERCIAL_INTEGRATION` (`False` por padrão).
  - Frontend: `VITE_API_BASE_URL` (`http://127.0.0.1:5000`), `VITE_DEV_HOST` (`127.0.0.1`).
  - Versões fixas de algoritmo no código: `AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"` e `COMPLEMENTARY_SEARCH_ALGORITHM_VERSION = "medical_devices_criteria_v1"`.
  - Invalidação de índices farmacêuticos: `_DrugSearchIndexManager` recalcula índice automaticamente diante de mudança em `file_identity` ou assinatura da tabela `drugs` (`COUNT`, `MIN(id)`, `MAX(id)`, `MAX(updated_at)`, soma de tamanhos), e `DrugPresentationIngestionService.ingest_cmed_csv` chama explicitamente `invalidate_drug_search_index(engine)` (invalidando índice em memória e `PharmaceuticalVocabularyService`) após o commit de novas cargas CMED.

---

## 10. Arquitetura Implementada do MVP (Fase 6C Concluída) e Próxima Etapa

1. **MVP funcional concluído (Fases 1 a 6C operacionais em `mslookup.db`):**
   - **Fase 5:** memória operacional (`src/services/operational_memory_service.py`, extrator `op_mem_norm_v1` + perfil derivado de comparação `op_mem_cmp_v2` com `nominal_sizes`, `Decimal`, conversão dimensional restrita e recuperação complementar controlada), rotas `/operational-memory/*`, captura pós-decisão e pós-importação externa e catálogo `/operational-memory`.
   - **Fase 6A (publicada em `6f8922f`):** modelo farmacêutico (`src/core/models/pharmaceutical.py`), vocabulário (`src/services/pharmaceutical_vocabulary_service.py`), conversor (`src/services/pharmaceutical_conversion_service.py`), interpretador (`src/services/pharmaceutical_interpreter_service.py`, separando acessórios pós-`+` incluindo `haste`/`agulha(s)`/`sist aplic` em `_ACCESSORY_SPLIT_RE`), comparador (`src/services/pharmaceutical_comparator_service.py`) e avaliador (`src/tasks/evaluate_pharmaceutical_interpreter.py`).
   - **Fase 6B (publicada em `f47387a`):** entidades e repositório de apresentações (`src/infra/db/entities/drug_presentation_entity.py`, `src/repositories/drug_presentations_repository.py`), ingestão idempotente validada de CMED (`src/services/drug_presentation_ingestion_service.py`), motor especializado de medicamentos (`src/services/pharmaceutical_search_service.py`) e avaliador (`src/tasks/evaluate_pharmaceutical_search.py`).
   - **Fase 6C (aplicada em `mslookup.db` e operacional):** roteamento e adaptação farmacêutica (`src/services/conference_domain_service.py`, `src/services/pharmaceutical_conference_adapter.py`), busca manual de 13 dígitos em `SanitaryRegistrationLookupService`, captura segura em `OperationalMemoryService`, tarefa operacional de ingestão CMED (`src/tasks/cmed_ingestion.py`), agrupamento comercial sem truncamento silencioso (`select_candidates_with_commercial_priority`), exportação do identificador explicitamente escolhido em `excel_proposal_service.py` e frontend com Revelação Progressiva ([`docs/design/README.md`](../design/README.md)) em `DrugCandidateCard.tsx`, `GroupedDrugCandidatesList.tsx`, `CandidateCard.tsx`, `ConferenceWorkspacePage.tsx`, `NewConferencePage.tsx` e `LookupPage.tsx`.
2. **Procedimento operacional de atualização da base CMED (`TA_PRECO_MEDICAMENTO.csv`):**
   - Confirmar ausência de uso ativo e encerrar o backend antes de alterar o banco.
   - Gerar backup consistente via `sqlite3.Connection.backup()` em `raw_data/backups/` com verificação `PRAGMA integrity_check` na origem e no backup.
   - Validar previamente em cópia isolada e, em seguida, executar `.venv\Scripts\python.exe -m src.infra.db.settings.create_tables` seguido de `.venv\Scripts\python.exe -m src.tasks.cmed_ingestion --database-url sqlite:///D:/projects/mslookup-ref/mslookup.db --csv-path <caminho_csv> --source-version <versao>`.
   - Conferir SHA-256 da fonte, contagens (`rows_inserted`, `rows_updated`, `rows_absent_from_source`, `holder_divergences`), idempotência e integridade antes de reiniciar `127.0.0.1:5000` e `127.0.0.1:5173` com `MSLOOKUP_COMMERCIAL_INTEGRATION=0`. A atualização preserva decisões e trilha histórica `absent_from_latest_source`/`drug_presentation_history_events` e invalida automaticamente os índices farmacêuticos em memória.
3. **Próxima etapa planejada — Fase 7 (Validação durante licitações reais):**
   - Utilização do MVP em fluxo real de licitações (dispositivos médicos, medicamentos e propostas mistas) para coleta de evidências externas independentes; benchmarks experimentais anteriores (`Nova Ponte` Fase 3/4B e ensaio `14` consultas Fase 6B) permanecem registros históricos e **não** devem ser apresentados como comprovação de precisão operacional.
   - Evoluções condicionadas à validação externa e autorização futura: curadoria de `commercial_brands`/`brand_business_associations` para dispositivos médicos e eventuais ajustes de ranqueamento com amostras independentes.
