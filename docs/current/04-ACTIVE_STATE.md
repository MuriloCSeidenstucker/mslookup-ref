# 04 — Estado Atual do Projeto (MSLookup)

Documento de entrada rápida para continuidade entre sessões. Reflete o estado observado em `2026-12-03`.

---

## 1. Git, Branch e Checkpoints

- **Branch de desenvolvimento:** `feat/medical-devices-conference` (proibido `merge` na `main` sem autorização).
- **Último checkpoint publicado em `origin/feat/medical-devices-conference`:** `4870e2f` (`feat: phase 3 search v2 and phase 2/3 consolidation`).
- **Checkpoints anteriores relevantes:** `f75b2df` (Fase 2), `92655e7` (pré-Fase 1/histórico), `497fa7e` (contratos/design), `7d53249` (frontend).
- **Alterações locais não commitadas (pendentes de revisão/autorização):**
  - Fundação da **Fase 4A (Base de Conhecimento Comercial Compartilhável)**: camada `core`, entidades `commercial_knowledge_entity.py`, `create_tables.py`, `tests/conftest.py`, repositório, `LegacyKnowledgeImportService` + CLI `import_legacy_knowledge.py`, `CommercialIdentityResolverService`, `CommercialOfficialSyncService` e suíte sintética `tests/integration/services/commercial_knowledge_test.py`.
  - **Consolidação documental e governança:** `AGENTS.md`, `docs/current/*`, `docs/archive/*`, atualização de `docs/CONTRATOS_API_FRONTEND.md` e `README.md`.

---

## 2. Estado das Funcionalidades (Implementado vs Homologado)

- **Homologadas / consolidadas (Fases 1 a 3):**
  - Consulta de medicamentos (`GET /drugs/`), dispositivos médicos (`/medical-devices`) e conferência sanitária completa (`/conferences`, frontend React em 5 rotas).
  - Pesquisa em lote assíncrona com retomada incremental, histórico persistente append-only de buscas e decisões, importação externa de resultados `.xlsx` com resolução explícita de divergências de marca/descrição, exportação `.xlsx` com preservação textual (`number_format="@"`) de zeros à esquerda e proteção anti-fórmula, além de endurecimento do cache `BrandVocabIndex`.
  - O motor `medical_devices_search_v2` recebeu avaliação favorável em Nova Ponte e segue como motor padrão de busca em lote (`AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"`), ainda tratado como versão sujeita a validação externa adicional além de Nova Ponte.
- **Implementado localmente, não integrado à busca nem aplicado ao banco operacional (Fase 4A):**
  - Schema e serviços independentes de identidades empresariais, nomes históricos, aliases ambíguos, marcas associadas, relacionamentos rastreáveis, importador legado idempotente e reconciliação oficial incremental — validados apenas em bancos isolados (`:memory:` e `raw_data/fase4a_validacao/legacy_isolated.db`).

---

## 3. Estado Operacional do Banco e Ambiente

- **Banco operacional (`mslookup.db`):** íntegro (`PRAGMA integrity_check = [('ok',)]`, tamanho observado `205.373.440` bytes), **sem tabelas/dados legados da Fase 4A aplicados**.
- **Conferência operacional preservada:** Nova Ponte (`70199983-e53d-4843-a486-c4671b256b58`), `607` itens importados/preservados em `conference_items` com suas decisões externas e históricos.
- **Bases ANVISA no snapshot pré-Fase 4A (`raw_data/backups/mslookup_pre_fase4a_20261203.db`):** `drugs` (`208.473` linhas), `medical_devices` (`116.958` linhas / `101.471` registros distintos; `ingestion_metadata.source_updated_at = "12/01/2026 19:00:00"`). Base opcional de modelos (`1,23 GB`) não ingerida por padrão.
- **Acesso e rede local:** padrão loopback `127.0.0.1:5000` (backend) e `127.0.0.1:5173` (frontend), com LAN opcional via `API_HOST`, `CORS_ALLOWED_ORIGINS` e `VITE_DEV_HOST`.
- **Aplicação:** servidores encerrados após validação pré-Fase 4A (iniciar apenas sob demanda).

---

## 4. Versões dos Motores, Configurações e Métricas de Referência

- **Motores vigentes (sem feature flag de runtime entre versões):**
  - Busca automática em lote: `AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"` (`src/services/conference_search_service.py`).
  - Busca complementar / `/medical-devices/search`: `COMPLEMENTARY_SEARCH_ALGORITHM_VERSION = "medical_devices_criteria_v1"`.
  - Consulta de medicamentos: `DrugsRepository` + `DrugFinderService` (`only_valid=True`).
- **Métricas de referência preservadas (Nova Ponte — leitura isolada):**
  - **Baseline `v1` (`raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json`):** `all_559`: `Hit@1=37.39%`, `Hit@5=50.27%`, `Hit@10=53.31%`, `Hit@50=54.20%`, `MRR@50=0.4284`; `in_med_495`: `Hit@1=42.22%`, `Hit@5=56.77%`, `Hit@10=60.20%`, `Hit@50=61.21%`, `MRR@50=0.4838`.
  - **Pós-consolidação `v2` (`raw_data/fase3_experimentos/benchmark_v2_pos_consolidacao.json`, idêntico em ranks a `benchmark_v2_production.json`):** `all_559`: `Hit@1=35.60%`, `Hit@5=54.74%`, `Hit@10=61.00%`, `Hit@50=74.06%`, `MRR@50=0.4427`; `in_med_495`: `Hit@1=40.20%`, `Hit@5=61.82%`, `Hit@10=68.89%`, `Hit@50=83.64%`, `MRR@50=0.5000`; `dev_med`: `Hit@50=90.00%`; `eval_med`: `Hit@50=77.14%`.
- **Última bateria de verificação executada sobre o código após Etapa A (`2026-12-03`):**
  - Backend: `pytest -q` → `112 passed` (`3.86s`, inclui `11` testes da Fase 4A e `3` de regressão de `SanitaryRegistrationLookupService`/export/justificativa), `black --check src tests` OK, `isort --check src tests` OK, `pylint --errors-only src` OK.
  - Frontend: `npm.cmd test -- --run` → `14 passed` (`4` arquivos), `npm.cmd run build` OK, Playwright E2E → `6 passed` (`24.7s`).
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
   - Entradas importadas de `sources/laboratories.json` permanecem `UNVERIFIED` e ainda não há população automática de `commercial_brands` por conferências curadas.
   - Avisos de estilo do `pylint` (`R0914`, `R0915`, `R0801`) existentes em serviços/testes anteriores permanecem pendentes de eventual refatoração futura.

---

## 6. Roadmap Vigente e Próxima Etapa

- **Fase 4A (atual, local):** fundação persistente da base de conhecimento comercial — concluída em código e validada isoladamente; **próximo passo imediato aguardando autorização do usuário:** revisar alterações locais (Fase 4A + governança documental) e decidir sobre eventual aplicação controlada/commit na branch `feat/medical-devices-conference`.
- **Fase 4B (planejada, não iniciada):** integração desacoplada e experimental de `CommercialIdentityResolverService` e `brand_business_associations` curadas à busca comercial (medindo impacto em experimento isolado antes de alteração operacional).
- **Fases subsequentes (planejadas):** evolução dedicada para pesquisa de medicamentos e aproveitamento auditado de catálogos legados (`pdf_db.json`).

---

## 7. Referências de Artefatos Locais (`raw_data/` — fora do Git)

- Backups operacionais: `raw_data/backups/mslookup_pre_fase4a_20261203.db` (mais recentes), `mslookup_pre_consolidacao_20261203.db`, `mslookup_pre_fase3_20261203.db`, `mslookup_pre_fase2_20261203.db`, `mslookup_pre_fase1_20261202.db`.
- Diagnóstico e benchmarks: `raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json`, `raw_data/fase3_experimentos/benchmark_v2_pos_consolidacao.json`, `splits_nova_ponte.json`, `regressoes_v1_para_v2.json`, `recuperados_v1_para_v2.json`.
- Validação Fase 4A: `raw_data/fase4a_validacao/legacy_isolated.db`, `resolver_examples.json`, `official_sync_probe.json`.
- Pacote legado externo (somente leitura): `D:/projects/mslookup_legacy_knowledge`.
