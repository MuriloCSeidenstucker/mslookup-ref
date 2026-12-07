# 04 — Estado Atual do Projeto (MSLookup)

Documento de entrada rápida para continuidade entre sessões. Reflete o estado observado em `2026-12-07` após consolidação publicada da Fase 6A (`6f8922f`) e implementação isolada da Fase 6B.

---

## 1. Git, Branch e Checkpoints

- **Branch de desenvolvimento:** `feat/medical-devices-conference` (proibido `merge` na `main` sem autorização).
- **Checkpoints publicados em `origin/feat/medical-devices-conference`:** `6f8922f` (Fase 6A consolidada), `2a0b30d` (Fase 5 consolidada e operacional), `582e8e8` (Fase 5A), `5f0783a` (Fase 4C), `46b3d0f` (Fase 4B), `00a552a`, `84720a6`, `149d359`, `4870e2f`.
- **Escopo da Fase 6B implementado localmente (não commitado e não aplicado a `mslookup.db`, mantendo `/drugs/`, `medical_devices_search_v2`, memória operacional e frontend inalterados):**
  - Entidades isoladas `drug_presentations` e `drug_presentation_ingestion_runs` (`src/infra/db/entities/drug_presentation_entity.py`), repositório (`src/repositories/drug_presentations_repository.py`) e serviço de ingestão transacional/idempotente (`src/services/drug_presentation_ingestion_service.py`) preservando identificadores de 9 e 13 dígitos, `CÓDIGO GGREM`, `EAN 1/2/3`, origem (`CMED_ANVISA_CSV` vs `LEGACY_PDF_CACHE`) e perfis serializados.
  - Motor especializado independente `PharmaceuticalSearchService` (`src/services/pharmaceutical_search_service.py`) com cache indexado por engine e invalidação explícita (`invalidate_drug_search_index`), combinação controlada de substância, nome comercial, conhecimento comercial via `CommercialIdentityResolverService` (sem expandir `LEGACY_UNTYPED` ou vínculos societários) e comparação individual por apresentação.
  - Avaliador experimental A/B/C/D (`src/tasks/evaluate_pharmaceutical_search.py`) e suíte de integração obrigatória (`tests/integration/services/pharmaceutical_search_service_test.py`).
- **Escopo da Fase 6A consolidado e publicado em `6f8922f`:**
  - Modelos estruturados (`src/core/models/pharmaceutical.py`), vocabulário oficial (`src/services/pharmaceutical_vocabulary_service.py`, `drugs_vocab_v1`, `4.190` entradas e `17.400` nomes comerciais com índice O(1) por token), conversor dimensional (`src/services/pharmaceutical_conversion_service.py`), interpretador consolidado (`src/services/pharmaceutical_interpreter_service.py` com `XPE`, `CM`, `GRAN`, `MCG/JATO`, `+ SERINGA`, deduplicação de repetições dimensionalmente equivalentes e separação completude vs ambiguidade), comparador (`src/services/pharmaceutical_comparator_service.py`), avaliador (`src/tasks/evaluate_pharmaceutical_interpreter.py`) e testes (`tests/unit/services/pharmaceutical_foundation_test.py`).
- **Escopo da Fase 5 consolidado e aplicado ao `mslookup.db` operacional:**
  - **Fundação (Fase 5A):** tabelas independentes `operational_products`, `operational_product_observations`, `operational_sanitary_associations`, `operational_memory_events` (`src/infra/db/entities/operational_memory_entity.py`), criação automática integrada a `create_tables()` (`src/infra/db/settings/create_tables.py`), identificação determinística preservando traços técnicos (`src/utils/operational_product_identifier.py`), repositório (`src/repositories/operational_memory_repository.py`) e serviços (`src/services/operational_memory_service.py`, `src/services/operational_memory_recovery_service.py`).
  - **Reutilização assistida, catálogo mínimo e consolidação (Fase 5B + encerramento):**
    - Exceção `OperationalMemoryUnavailableError` (HTTP `503 OperationalMemoryUnavailable`) e rotas `/operational-memory/*` independentes de `MSLOOKUP_COMMERCIAL_INTEGRATION` (`src/api/operational_memory_routes.py`, `src/api/operational_memory_schemas.py`).
    - Captura idempotente pós-commit em `ConferenceService._safe_capture_operational_memory` e após aplicação efetiva em `ExternalImportService._capture_applied_external_decisions` (nunca em prévia; preserva `EXTERNAL_SPREADSHEET` e `UNREVIEWED_REFERENCE`, respeita `UNRESOLVED`, omite `EXEMPT`), além de reconciliação idempotente pós-falha em `OperationalMemoryRecoveryService.reconcile_conference_decisions` (tratando inclusive correções `R1 -> R2` e cancelamentos para `PENDING`/`EXEMPT` sem reativar associações obsoletas).
    - Frontend: `OperationalMemoryReferencesCard.tsx` + fluxo canônico `ManualDecisionModal.tsx` (sem seleção automática), catálogo `/operational-memory` (`OperationalMemoryPage.tsx`) e painel `OperationalProductDetailDrawer.tsx` ajustado na homologação para exibir `Características técnicas identificadas` em português (Identificadas / Conflitantes / Desconhecidas), recolher `Detalhes técnicos` brutos por padrão e corrigir overflow horizontal.
  - **Fase 5C absorvida pela Fase 5B:** com o catálogo mínimo homologado em `/operational-memory` e a captura/reconciliação completas, a antiga Fase 5C deixou de constituir etapa separada obrigatória.
- **Escopo da Fase 4C operacional:** schema/entidades comerciais com desativação lógica, trilha `commercial_curation_events`, `CommercialKnowledgeRepository`, `CommercialCurationService`, rotas `/commercial-knowledge/*` e frontend `/commercial-knowledge`.

---

## 2. Estado das Funcionalidades (Implementado vs Homologado)

- **Homologadas / consolidadas (Fases 1 a 3):**
  - Consulta de medicamentos (`GET /drugs/`), dispositivos médicos (`/medical-devices`), conferência sanitária completa (`/conferences`), importação/exportação `.xlsx` com preservação textual (`number_format="@"`), proteção anti-fórmula e busca em lote `medical_devices_search_v2` (sujeita a validação externa adicional além de Nova Ponte).
- **Aplicado ao banco operacional (`mslookup.db`), com integração automática ao ranqueamento desativada por padrão:**
  - **Fase 4A/4C (comercial):** `14.443` identidades ativas (`5.044` detentoras, `9.512` fabricantes, `112` entradas legadas), `299` aliases, `14.993` relacionamentos e revisões curadas seletivamente reaplicadas (`53` revisões de vínculo e `1` confirmação de nome).
  - **Fase 4B (`CommercialSearchBridgeService` sob `MSLOOKUP_COMMERCIAL_INTEGRATION=0`):** mantida **desativada** por padrão, sem alterar o ranqueamento sanitário de buscas.
  - **Fase 5 (Memória Operacional e Catálogo de Produtos):** schema aplicado aditivamente a `mslookup.db` mediante backup consistente (`raw_data/backups/mslookup_pre_fase5_operacional_20261207.db`) e validação integral prévia em cópia isolada (`raw_data/fase5_validacao_migracao/mslookup_validacao_fase5.db`); recuperação controlada de Nova Ponte aplicada com preservação de `496` produtos, `559` observações, `559` associações `EXTERNAL_SPREADSHEET`/`UNREVIEWED_REFERENCE`, `526` pares produto+registro, `30` produtos conflitantes, `53` registros ausentes da base local e `1.614` eventos.
- **Implementado em módulos independentes (Fase 6A publicada em `6f8922f`; Fase 6B implementada localmente apenas em ambiente isolado):**
  - Fase 6A: vocabulário oficial (`4.190` entradas distintas em `drugs`), interpretador de editais e apresentações (`1.606/1.654` formas `97,10%` e `1.648/1.654` doses `99,64%` após consolidação), conversor dimensional, comparador explicável e relatórios preservados em `raw_data/fase6a_experimentos/`.
  - Fase 6B: ingestão isolada da CMED (`TA_PRECO_MEDICAMENTO.csv`, `26.635` apresentações, cobrindo `8.335/10.362` = `80,44%` dos registros `Ativo` de `drugs`, `0` divergências de CNPJ) e motor especializado `PharmaceuticalSearchService` validado em `raw_data/fase6b_experimentos/mslookup_fase6b_experimento.db`, sem integração ao `/drugs/` ou à UI.

---

## 3. Estado Operacional do Banco e Ambiente

- **Banco operacional (`mslookup.db`):** íntegro (`PRAGMA integrity_check = [('ok',)]`), com schema comercial da Fase 4A/4C (`identities_total = 14.443`, `aliases = 299`, `relationships = 14.993`, `brands_total = 0`) e memória operacional da Fase 5 (`products_total = 496`, `observations_total = 559`, `associations_total = 559`, `unreviewed_associations = 559`, `confirmed_associations = 0`, `pending_revaluation_associations = 0`, `absent_official_associations = 53`, `conflicting_products_count = 30`, `events_total = 1.614`).
- **Conferência operacional preservada:** Nova Ponte (`70199983-e53d-4843-a486-c4671b256b58`), `607` itens preservados em `conference_items` (`NUMBER_PROVIDED: 559`, `EXEMPT: 45`, `PENDING: 3`), `958` `decision_events`, `607` `search_events` e `2` `external_imports`, status `IN_REVIEW`.
- **Bases ANVISA preservadas no `mslookup.db`:** `drugs` (`208.473` linhas), `medical_devices` (`116.958` linhas; `ingestion_metadata.source_updated_at = "12/01/2026 19:00:00"`). Base opcional de modelos (`1,23 GB`) não ingerida por padrão.
- **Acesso e rede local:** padrão loopback `127.0.0.1:5000` (backend) e `127.0.0.1:5173` (frontend), com LAN opcional via `API_HOST`, `CORS_ALLOWED_ORIGINS` e `VITE_DEV_HOST`.
- **Aplicação:** servidores operacionais ativos em `127.0.0.1:5000` (backend com `MSLOOKUP_COMMERCIAL_INTEGRATION=0`) e `127.0.0.1:5173` (frontend), conectados a `D:\projects\mslookup-ref\mslookup.db`.

---

## 4. Versões dos Motores, Configurações e Métricas de Referência

- **Motores vigentes (sem feature flag de runtime entre versões):**
  - Busca automática em lote: `AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"` (`src/services/conference_search_service.py`).
  - Busca complementar / `/medical-devices/search`: `COMPLEMENTARY_SEARCH_ALGORITHM_VERSION = "medical_devices_criteria_v1"`.
  - Consulta de medicamentos: `DrugsRepository` + `DrugFinderService` (`only_valid=True`).
- **Métricas de referência preservadas (Nova Ponte — leitura isolada):**
  - **Baseline `v1` (`raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json`):** `all_559`: `Hit@1=37.39%`, `Hit@5=50.27%`, `Hit@10=53.31%`, `Hit@50=54.20%`, `MRR@50=0.4284`; `in_med_495`: `Hit@1=42.22%`, `Hit@5=56.77%`, `Hit@10=60.20%`, `Hit@50=61.21%`, `MRR@50=0.4838`.
  - **Experimentação isolada Fase 4B (`raw_data/fase4b_experimentos/experiments_report.json`):** `0` divergências com flag OFF; `v2` em `in_med_495`: `Hit@1=40.20%`, `Hit@50=83.64%`, `MRR@50=0.5000`; `all_559`: `Hit@1=35.60%`, `Hit@50=74.06%`, `MRR@50=0.4427`.
  - **Nota sobre `MSLOOKUP_COMMERCIAL_INTEGRATION`:** mantida **desativada por padrão (`False`)** até curadoria independente de `commercial_brands` para dispositivos médicos e evolução dedicada para medicamentos.
- **Última bateria de verificação executada após implementação da Fase 6B (`2026-12-07`):**
  - Backend: `pytest -q` → `159 passed` (`10.14s`, incluindo `10` suítes da Fase 6A em `tests/unit/services/pharmaceutical_foundation_test.py` e `3` testes de integração isolada da Fase 6B em `tests/integration/services/pharmaceutical_search_service_test.py`), `black --check`, `isort --check` e `pylint --errors-only src` aprovados.
  - Consolidação Fase 6A (`raw_data/fase6a_experimentos/pharmaceutical_evaluation_report_consolidada.json`): `1.654` apresentações de `pdf_db.json` sem falsos `NON_MEDICATION`, `99,64%` cobertura de concentração/dose (`1.648`), `97,10%` cobertura de forma (`1.606`); após otimização do índice de vocabulário por token inicial, interpretação caiu de `1.507 ms` para `280,46 ms` (`1.654` apresentações).
  - Avaliação isolada Fase 6B (`raw_data/fase6b_experimentos/pharmaceutical_search_experiments_report.json`):
    - Ingestão `CMED_ANVISA_CSV` (`26.635` linhas): `11.644,70 ms` (`11,64 s`), `26.634` mapeadas (`100%` dos registros válidos de 13 dígitos), `1` ausente (`EVRYSDI` com `'-'`), segunda execução `100%` idempotente (`0` inserções/atualizações); carga histórica adicional `LEGACY_PDF_CACHE` (`1.654` lidas / `1.651` inseridas).
    - Índice em memória (`32.931` registros únicos de `drugs`): `index_build_ms = 5.893,28 ms`, `tracemalloc` atual `42,61 MB` / pico `190,02 MB`.
    - Experimentos A/B/C/D sobre `14` consultas com gabarito independente derivado do catálogo oficial (`dev=6`, `eval=8`; `6` consultas configuradas sem par correspondente na CMED — `DEV-02`, `DEV-03`, `DEV-06`, `DEV-08`, `EVAL-02`, `EVAL-06` — foram excluídas): `A` (substância/produto) `Hit@1=42.86%`, `Hit@5=78.57%`, `MRR@50=0.5633`; `B` (+ comercial) `Hit@1=64.29%`, `MRR@50=0.7216`; `C` (+ apresentações) `Hit@1=50.00%`, `Hit@5=100.00%`, `MRR@50=0.6774`; `D` (combinado) `Hit@1=71.43%`, `Hit@5=100.00%`, `Hit@10=100.00%`, `Hit@50=100.00%`, `MRR@50=0.8357` (`96,81 ms/consulta`, média de `278,93` candidatos avaliados).
    - **Advertência metodológica Fase 6B:** devido ao tamanho reduzido da amostra (`14` consultas derivadas do catálogo oficial e exclusão das `6` consultas sem par na CMED), `Hit@5 = 100%` neste ensaio **não** deve ser apresentado como precisão operacional comprovada em planilhas externas reais; SHA-256 de `TA_PRECO_MEDICAMENTO.csv`: `e843e1ba8cbe781692101282ac4e7dee10ae66ad262a620aa03abc781918c7cf`.
- **Última bateria de verificação executada após consolidação e ajuste de homologação da Fase 5 (`2026-12-07`):**
  - Backend: `pytest -q` → `146 passed` (`14.71s`, incluindo `17` testes em `tests/integration/services/operational_memory_service_test.py` e `4` testes em `tests/integration/api/operational_memory_routes_test.py`, cobrindo captura de importação externa, reimportação, falha na captura e reconciliação pós-falha), `black --check`, `isort --check` e `pylint --errors-only src` aprovados.
  - Frontend: `npm.cmd test -- --run` → `22 passed` (`8` arquivos), `npm.cmd run build` OK (`tsc -b && vite build`), Playwright E2E (`npm.cmd run test:e2e`) → `10 passed` (`44.3s`, `desktop-1366x768` e `desktop-1920x1080`, verificando drawer sem overflow horizontal e `Detalhes técnicos` recolhido por padrão).
  - Validação em cópia isolada (`raw_data/fase5_validacao_migracao/mslookup_validacao_fase5.db`) e aplicação em `mslookup.db`: criação de `496` produtos, `559` observações e `559` associações (pulando `45` `EXEMPT` e `3` `PENDING`), segunda execução idempotente (`0` criações, `559` reutilizações), `526` pares produto+registro, `30` produtos conflitantes, `PRAGMA integrity_check = [('ok',)]` e preservação integral de Nova Ponte e bases oficiais.

---

## 5. Limitações Conhecidas e Pendências Técnicas

1. **Divergências saneadas anteriormente:** contratos de exportação, `DESIGN.md`, `SanitaryRegistrationLookupService` unificado e regras A5 da Fase 4A permanecem saneados.
2. **Limitações operacionais e regulatórias vigentes:**
   - Links diretos da ANVISA permanecem com `official_url_verified = false` devido a bloqueio anti-bot do portal oficial.
   - Sem autenticação ou controle de usuários; uso restrito a ambiente local/LAN confiável.
   - `Hit@1` em `v2` permaneceu próximo ao `v1` (`40.20%` vs `42.22%` em `in_med_495`), exigindo amostra externa independente além de Nova Ponte.
   - Entradas importadas de `sources/laboratories.json` permanecem `UNVERIFIED` e `commercial_brands` permanece vazio (`brands_total = 0`) até curadoria operacional ou fase futura.
   - Tamanhos decimais sem unidade explícita em descrições (por exemplo `8,5` em luvas cirúrgicas) permanecem diferenciados em `normalized_description`, mas não são extraídos para `technical_features.specs` (o parser estruturado exige sufixo de unidade como `ml`, `cm`, `mm`, `fr`, `gauge` ou dimensões `AxB`), fato comunicado explicitamente no painel de detalhes do produto.
   - Na avaliação experimental da Fase 6B (`14` consultas avaliáveis após exclusão de `6` consultas sem correspondência na CMED), `Hit@5 = 100%` reflete amostra sintética controlada sobre catálogo oficial, exigindo validação externa futura; além disso, `2.396` registros em `drugs` apresentam linhas simultâneas com `Ativo` e `Inativo`.
   - Avisos de estilo do `pylint` (`R0914`, `R0915`, `R0801`) existentes em serviços/testes anteriores permanecem pendentes de eventual refatoração futura.

---

## 6. Roadmap Vigente e Próxima Etapa

- **Fase 4C (concluída e operacional):** interface `Conhecimento comercial`, API `/commercial-knowledge/*`, cadastro contextual em conferência e curadoria seletivamente reaplicada ao `mslookup.db`, com `MSLOOKUP_COMMERCIAL_INTEGRATION=0`.
- **Fase 5 (Fases 5A + 5B consolidadas e operacionais em `mslookup.db`; Fase 5C absorvida):** catálogo operacional persistente, captura pós-decisão e pós-importação externa, reconciliação pós-falha, reutilização assistida em conferência e catálogo `/operational-memory` ativos em `127.0.0.1:5000` / `5173`.
- **Fase 6A (concluída, consolidada e publicada em `6f8922f`):** fundação independente do interpretador, conversor e comparador farmacêutico (`src/services/pharmaceutical_*.py`).
- **Fase 6B (implementada localmente na branch após `6f8922f`; não commitada):** persistência isolada `drug_presentations`, ingestão validada da CMED (`TA_PRECO_MEDICAMENTO.csv`) e motor `PharmaceuticalSearchService` validados em ambiente isolado sem alterar `mslookup.db`, Nova Ponte, `/drugs/` ou `medical_devices_search_v2`.
- **Próxima etapa planejada (não iniciada):** **Fase 6C — Integração controlada da pesquisa e conferência de medicamentos** (mediante aprovação explícita, definição de contratos HTTP/UI e eventual ingestão controlada de apresentações em `mslookup.db`).

---

## 7. Portabilidade e Artefatos Locais (Fora do Git)

Todos os artefatos abaixo permanecem excluídos do controle de versão (`.gitignore`) e devem ser copiados manualmente ou reconstruídos quando continuar o desenvolvimento em outra máquina:

- **Banco operacional:** `mslookup.db` (e eventuais arquivos `-wal`/`-shm` gerados em execução SQLite; na ausência dele, recriar schema com `create_tables` e ingerir ANVISA pelas tasks `anvisa_ingestion` e `medical_devices_ingestion`).
- **Backups operacionais:** `raw_data/backups/mslookup_pre_fase5_operacional_20261207.db`, `mslookup_pre_fase4c_operacional_20261207.db`, `mslookup_pre_saneamento_20261203.db`, `mslookup_pre_fase4a_20261203.db`, `mslookup_pre_consolidacao_20261203.db`, `mslookup_pre_fase3_20261203.db`, `mslookup_pre_fase2_20261203.db`, `mslookup_pre_fase1_20261202.db`.
- **Artefatos de homologação e validação isolada:** `raw_data/fase4c_homologacao/mslookup_fase4c_homologacao.db`, `raw_data/fase4c_homologacao/homologacao_reviews_export.json`, `raw_data/fase5a_experimentos/mslookup_fase5a_experimento.db`, `raw_data/fase5a_experimentos/nova_ponte_preview.json`, `raw_data/fase5a_experimentos/nova_ponte_preview_pos_identidade.json` e `raw_data/fase5_validacao_migracao/mslookup_validacao_fase5.db`.
- **Artefatos experimentais das Fases 6A e 6B:** `raw_data/fase6a_experimentos/pharmaceutical_evaluation_report.json`, `raw_data/fase6a_experimentos/pharmaceutical_evaluation_report_consolidada.json`, `raw_data/fase6b_fontes/TA_PRECO_MEDICAMENTO.csv`, `raw_data/fase6b_fontes/TA_PRECO_MEDICAMENTO_GOV.csv`, `raw_data/fase6b_experimentos/mslookup_fase6b_experimento.db` e `raw_data/fase6b_experimentos/pharmaceutical_search_experiments_report.json`.
- **Benchmarks das fases anteriores:** `raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json`, `raw_data/fase3_experimentos/benchmark_v2_pos_consolidacao.json`, `splits_nova_ponte.json`, `regressoes_v1_para_v2.json`, `recuperados_v1_para_v2.json`.
- **Experimentos e validações das Fases 4A/4B:** `raw_data/fase4a_validacao/legacy_isolated.db`, `import_post_a5.json`, `resolver_examples.json`, `raw_data/fase4b_experimentos/run_fase4b_experiments.py`, `experiments_report.json`.
- **Pacote legado externo (somente leitura):** `D:/projects/mslookup_legacy_knowledge` (`sources/laboratories.json` etc., fora do repositório `mslookup-ref`).
- **Configurações locais relevantes:** `.env` na raiz do backend (ex.: `DATABASE_URL`, `API_HOST`, `API_PORT`, `CORS_ALLOWED_ORIGINS`, `MSLOOKUP_COMMERCIAL_INTEGRATION` opcional — ausente/desativada por padrão) e `frontend/.env.local` (ex.: `VITE_API_BASE_URL`, `VITE_DEV_HOST`).
