# 04 — Estado Atual do Projeto (MSLookup)

Documento de entrada rápida para continuidade entre sessões. Reflete o estado observado em `2026-12-07`.

---

## 1. Git, Branch e Checkpoints

- **Branch de desenvolvimento:** `feat/medical-devices-conference` (proibido `merge` na `main` sem autorização).
- **Último checkpoint publicado em `origin/feat/medical-devices-conference`:** `5f0783a` (`feat(commercial): implement and deploy phase 4c curation UI and API`), precedido por `46b3d0f`, `00a552a`, `84720a6`, `149d359` e `4870e2f`.
- **Escopo da Fase 5A implementado localmente (não commitado e não aplicado ao `mslookup.db` operacional; validado em banco isolado):**
  - Fundação persistente da memória operacional e catálogo de produtos (`src/core/models/operational_memory.py`, `src/infra/db/entities/operational_memory_entity.py`, `src/repositories/operational_memory_repository.py`) com quatro tabelas independentes (`operational_products`, `operational_product_observations`, `operational_sanitary_associations`, `operational_memory_events`).
  - Identificação determinística com preservação de diferenças técnicas relevantes (`src/utils/operational_product_identifier.py`: material, concentração, dosagem, volume, dimensão/tamanho, esterilidade, látex e pó).
  - Serviço independente dos motores de pesquisa (`src/services/operational_memory_service.py`) e serviço/CLI de prévia e experimento de recuperação histórica (`src/services/operational_memory_recovery_service.py`, `src/tasks/preview_operational_memory_recovery.py`).
- **Escopo da Fase 4C implementado, homologado e aplicado ao `mslookup.db` operacional:**
  - Schema/entidades com desativação lógica (`is_active`, `deactivated_at`, `deactivation_reason`), modelo independente de relacionamentos (`RelationshipType` societário/comercial, `ValidityStatus`, `EvidenceScope`, `is_event`/`event_date`, `ended_at`/`end_reason`) e trilha append-only (`commercial_curation_events` em `src/infra/db/entities/commercial_knowledge_entity.py`).
  - `CommercialKnowledgeRepository` estendido com busca paginada, proteção para siglas curtas (`<= 3` chars), ordenação em 5 tiers de relevância, filtros objetivos de revisão/pendências, indicadores diferenciados, detecção de compartilhamento/ambiguidade e exclusão de registros desativados no resolvedor e na ponte.
  - `CommercialCurationService`, `CommercialCurationTransferService` (`src/tasks/commercial_curation_transfer.py` para exportação e reaplicação seletiva via CNPJ), schemas e rotas `/commercial-knowledge/*` (`src/services/commercial_curation_service.py`, `src/api/commercial_knowledge_routes.py`, `src/api/commercial_knowledge_schemas.py`), incluindo revisão recíproca (`apply_to_reciprocal_id`), encerramento histórico (`/end`), cadastro contextual (`POST /commercial-knowledge/contextual`) e HTTP `503 CommercialKnowledgeUnavailable` quando tabelas comerciais estão ausentes.
  - Frontend: página `Conhecimento comercial` (`/commercial-knowledge`, `frontend/src/pages/CommercialKnowledgePage.tsx`) com aba `Vínculos a revisar`, painel lateral `CompanyDetailDrawer.tsx`, formulário estruturado `RelationshipReviewForm.tsx` e modal contextual não intrusivo durante conferência (`frontend/src/components/ContextualCommercialModal.tsx`).

---

## 2. Estado das Funcionalidades (Implementado vs Homologado)

- **Homologadas / consolidadas (Fases 1 a 3):**
  - Consulta de medicamentos (`GET /drugs/`), dispositivos médicos (`/medical-devices`) e conferência sanitária completa (`/conferences`, frontend React em 5 rotas).
  - Pesquisa em lote assíncrona com retomada incremental, histórico persistente append-only de buscas e decisões, importação externa de resultados `.xlsx` com resolução explícita de divergências de marca/descrição, exportação `.xlsx` com preservação textual (`number_format="@"`) de zeros à esquerda e proteção anti-fórmula, além de endurecimento do cache `BrandVocabIndex`.
  - O motor `medical_devices_search_v2` recebeu avaliação favorável em Nova Ponte e segue como motor padrão de busca em lote (`AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"`), ainda tratado como versão sujeita a validação externa adicional além de Nova Ponte.
- **Aplicado ao banco operacional (`mslookup.db`), com integração automática ao ranqueamento desativada por padrão:**
  - Fase 4A/4C (schema e serviços comerciais): aplicadas de forma aditiva e idempotente ao `mslookup.db` operacional mediante backup consistente prévio (`raw_data/backups/mslookup_pre_fase4c_operacional_20261207.db`), com reconciliação oficial (`5.044` detentoras, `9.512` fabricantes, `14.913` relacionamentos), importação do dicionário legado (`112` entradas de `sources/laboratories.json`, `299` aliases, `80` relacionamentos) e reaplicação seletiva das revisões homologadas (`53` revisões de relacionamento e `1` confirmação de nome, sem transferir registros sintéticos), totalizando `14.443` identidades ativas.
  - Fase 4B (`CommercialSearchBridgeService` sob `MSLOOKUP_COMMERCIAL_INTEGRATION=False` por padrão): implementada e mantida **desativada** no ambiente operacional (`MSLOOKUP_COMMERCIAL_INTEGRATION=0`), sem alterar o ranqueamento sanitário de buscas.
- **Implementado localmente e validado apenas em banco isolado (Fase 5A — sem aplicação em `mslookup.db` e sem acoplamento ao ranqueamento):**
  - Fundação de memória operacional e catálogo de produtos validada com `16` testes sintéticos (`tests/integration/services/operational_memory_service_test.py`) e experimento isolado em `raw_data/fase5a_experimentos/mslookup_fase5a_experimento.db` sobre a conferência de Nova Ponte (`501` produtos exatos distintos, `559` observações e `559` associações `UNREVIEWED_REFERENCE`, com `45` itens `EXEMPT` não reutilizados automaticamente e `25` conflitos de registro no mesmo produto identificados).

---

## 3. Estado Operacional do Banco e Ambiente

- **Banco operacional (`mslookup.db`):** íntegro (`PRAGMA integrity_check = [('ok',)]`), com schema comercial da Fase 4A/4C aplicado (`identities_total = 14.443`, `aliases = 299`, `relationships = 14.993`, `brands_total = 0`) e revisão curada seletivamente reaplicada.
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
  - **Experimentação isolada Fase 4B (`raw_data/fase4b_experimentos/experiments_report.json`):**
    - Equivalência flag OFF (`A` vs `benchmark_v2_pos_consolidacao.json`): `0` divergências (`flag_off_equivalence_diffs_count = 0`), funcionando inclusive sem tabelas comerciais no banco.
    - Custos de índice/memória (`tracemalloc`): `BrandVocabIndex` `24.09s` (`439.15 MB` / pico `460.30 MB`); `_CommercialDeviceMap` `24.83 ms` (`0.28 MB` / pico `0.29 MB`); invalidação `0.008 ms`.
    - Experimentos `B` (oficial), `C` (oficial + `laboratories.json`, `8/559` itens resolvidos, `+1.88 ms/item`) e `D` (+ contexto `HOLDER_MANUFACTURER`): mantiveram exatamente as métricas de `A` (`in_med_495`: `Hit@1=40.20%`, `Hit@50=83.64%`, `MRR@50=0.5000`; `all_559`: `Hit@1=35.60%`, `Hit@50=74.06%`, `MRR@50=0.4427`; `0` ganhos e `0` regressões).
  - **Nota sobre `MSLOOKUP_COMMERCIAL_INTEGRATION`:** feature flag experimental mantida **desativada por padrão (`False`)**; ativação em dispositivos médicos não é recomendada até haver curadoria independente de `commercial_brands` para produtos para saúde.
- **Última bateria de verificação executada após implementação da Fase 5A (`2026-12-07`):**
  - Backend: `pytest -q` → `142 passed` (`7.00s`, inclui `17` novos casos sintéticos da Fase 5A em `tests/integration/services/operational_memory_service_test.py` e toda a regressão anterior), `black --check`, `isort --check` e `pylint --errors-only` aprovados nos novos módulos da Fase 5A; lição `LL-17` registrada em `03-LESSONS_LEARNED.md`.
  - Experimento isolado Nova Ponte (`raw_data/fase5a_experimentos/mslookup_fase5a_experimento.db`): carga inicial preservada (`501` produtos exatos, `559` observações e `559` associações `UNREVIEWED_REFERENCE`, `45` `EXEMPT` não reutilizadas, `3` `PENDING`, `5` grupos de possível duplicidade por domínio sem fusão automática); prévia pós-endurecimento da identidade (`nova_ponte_preview_pos_identidade.json`, sem dependência de registro oficial na `identity_key`): `496` produtos exatos, `63` grupos repetidos, `526` pares produto+registro e `30` produtos com múltiplos registros conflitantes.
- **Verificações anteriores preservadas na Fase 4C (sem alteração de frontend ou ranqueamento na Fase 5A):**
  - Frontend: `npm.cmd test -- --run` → `18 passed` (`6` arquivos), `npm.cmd run build` OK, Playwright E2E → `8 passed` (`31.2s`).
  - Migração operacional da Fase 4C concluída em `mslookup.db` sob checkpoint `5f0783a`.
  - Migração experimental validada em cópia isolada de `mslookup.db` (`raw_data/fase4c_validacao_migracao/migration_validation_report.json`): schema aplicado idempotentemente, `5.044` detentores e `9.512` fabricantes reconciliados, `112` entradas legadas importadas, `53` revisões de vínculo e `1` revisão de nome da homologação reaplicadas com sucesso em `--dry-run` e aplicação idempotente, `PRAGMA integrity_check = [('ok',)]` e preservação integral de Nova Ponte (`nova_ponte_exact_match = true`).
- **Validação isolada da Fase 4A pós-A5 (`raw_data/fase4a_validacao/`):**
  - Importação isolada de `D:/projects/mslookup_legacy_knowledge/sources/laboratories.json` (`legacy_isolated.db`): `--dry-run` (`0` gravações), carga real (`112` entradas, `111` CNPJs, `112` nomes, `299` aliases com `1` duplicata consolidada preservando ambas as origens em `source_reference`, `80` relacionamentos com `1` self-vínculo consolidado preservando ambas as direções em `evidence` e `2` sem alvo), reimportação (`0` criações).
  - Prova isolada de reconciliação oficial pós-A5: `5.044` detentores reconciliados (`13` `OFFICIAL_VARIANT`, `3` `LEGACY_INDETERMINATE`, `0` `PREVIOUS_NAME` artificial), `9.512` fabricantes sem CNPJ (`cnpj = None`), `14.913` vínculos `HOLDER_MANUFACTURER` com evidência contextual por registro sanitário (`portfolio_equivalence=false`).

---

## 5. Limitações Conhecidas e Pendências Técnicas

1. **Divergências saneadas na Etapa A:**
   - Contratos de exportação (`require_complete` marcado obsoleto e nome `Conferencia_<nome>.xlsx`), exemplo de erro para `OTHER`, `DESIGN.md` alinhado ao fluxo atual, `SanitaryRegistrationLookupService` unificado entre entrada manual e importação externa (incluindo `drugs` e tratamento explícito `AMBIGUOUS`) e regras A5 da Fase 4A foram saneados.
2. **Limitações operacionais e regulatórias:**
   - Links diretos da ANVISA permanecem com `official_url_verified = false` devido a bloqueio anti-bot do portal oficial.
   - Sem autenticação ou controle de usuários; uso restrito a ambiente local/LAN confiável.
   - `Hit@1` em `v2` permaneceu próximo ao `v1` (`40.20%` vs `42.22%` em `in_med_495`), exigindo amostra externa independente além de Nova Ponte.
   - Entradas importadas de `sources/laboratories.json` permanecem `UNVERIFIED` e `commercial_brands` permanece vazio (`brands_total = 0`) até curadoria operacional ou fase futura.
   - Avisos de estilo do `pylint` (`R0914`, `R0915`, `R0801`) existentes em serviços/testes anteriores permanecem pendentes de eventual refatoração futura.

---

## 6. Roadmap Vigente e Próxima Etapa

- **Fase 4C (concluída e aplicada ao ambiente operacional):** interface `Conhecimento comercial`, API `/commercial-knowledge/*`, cadastro contextual em conferência e curadoria seletivamente reaplicada ao `mslookup.db` operacional, com `MSLOOKUP_COMMERCIAL_INTEGRATION=0`.
- **Fase 5A (implementada localmente e validada isoladamente; não aplicada ao `mslookup.db`):** modelo persistente (`operational_*`), identificação determinística, serviços independentes de memória operacional e prévia experimental da recuperação de Nova Ponte.
- **Próxima etapa planejada (aguardando solicitação expressa):** **Fase 5B — Consulta assistida na conferência e interface de revisão de produtos e associações pendentes** (escopo não iniciado).
- **Limites mantidos:** Fase 5B, integração ao ranqueamento sanitário, parser farmacêutico completo e aplicação das tabelas da Fase 5A ao `mslookup.db` operacional permanecem fora de escopo / não autorizados nesta etapa.

---

## 7. Portabilidade e Artefatos Locais (Fora do Git)

Todos os artefatos abaixo permanecem excluídos do controle de versão (`.gitignore`) e devem ser copiados manualmente ou reconstruídos quando continuar o desenvolvimento em outra máquina:

- **Banco operacional:** `mslookup.db` (e eventuais arquivos `-wal`/`-shm` gerados em execução SQLite; na ausência dele, recriar schema com `create_tables` e ingerir ANVISA pelas tasks `anvisa_ingestion` e `medical_devices_ingestion`).
- **Backups operacionais:** `raw_data/backups/mslookup_pre_fase4c_operacional_20261207.db`, `mslookup_pre_saneamento_20261203.db`, `mslookup_pre_fase4a_20261203.db`, `mslookup_pre_consolidacao_20261203.db`, `mslookup_pre_fase3_20261203.db`, `mslookup_pre_fase2_20261203.db`, `mslookup_pre_fase1_20261202.db` (e snapshots anteriores).
- **Artefatos de homologação da Fase 4C preservados:** `raw_data/fase4c_homologacao/mslookup_fase4c_homologacao.db` e `raw_data/fase4c_homologacao/homologacao_reviews_export.json`.
- **Experimento isolado da Fase 5A:** `raw_data/fase5a_experimentos/mslookup_fase5a_experimento.db` e `raw_data/fase5a_experimentos/nova_ponte_preview.json`.
- **Benchmarks das fases anteriores:** `raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json`, `raw_data/fase3_experimentos/benchmark_v2_pos_consolidacao.json`, `splits_nova_ponte.json`, `regressoes_v1_para_v2.json`, `recuperados_v1_para_v2.json`.
- **Experimentos e validações das Fases 4A/4B:** `raw_data/fase4a_validacao/legacy_isolated.db`, `import_post_a5.json`, `resolver_examples.json`, `raw_data/fase4b_experimentos/run_fase4b_experiments.py`, `experiments_report.json`.
- **Pacote legado externo (somente leitura):** `D:/projects/mslookup_legacy_knowledge` (`sources/laboratories.json` etc., fora do repositório `mslookup-ref`).
- **Configurações locais relevantes:** `.env` na raiz do backend (ex.: `DATABASE_URL`, `API_HOST`, `API_PORT`, `CORS_ALLOWED_ORIGINS`, `MSLOOKUP_COMMERCIAL_INTEGRATION` opcional — ausente/desativada por padrão) e `frontend/.env.local` (ex.: `VITE_API_BASE_URL`, `VITE_DEV_HOST`).
