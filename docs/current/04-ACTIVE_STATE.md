# 04 — Estado Atual do Projeto (MSLookup)

Documento de entrada rápida para continuidade entre sessões. Reflete o estado observado em `2026-12-03`.

---

## 1. Git, Branch e Checkpoints

- **Branch de desenvolvimento:** `feat/medical-devices-conference` (proibido `merge` na `main` sem autorização).
- **Último checkpoint anterior publicado em `origin/feat/medical-devices-conference`:** `00a552a` (`docs: consolidate project governance, normative docs, and api/design contracts`), precedido por `84720a6` (saneamento A1–A3), `149d359` (Fase 4A + A5) e `4870e2f` (Fases 2 e 3).
- **Escopo da Fase 4B publicado neste checkpoint:** `src/services/commercial_search_bridge_service.py`, integração sob feature flag `MSLOOKUP_COMMERCIAL_INTEGRATION` (`False` por padrão) em `src/repositories/medical_devices_repository.py`, `src/services/conference_search_service.py` e `src/tasks/medical_devices_loader.py`, suíte `tests/integration/services/commercial_search_integration_test.py` e documentação atualizada em `docs/current/`.

---

## 2. Estado das Funcionalidades (Implementado vs Homologado)

- **Homologadas / consolidadas (Fases 1 a 3):**
  - Consulta de medicamentos (`GET /drugs/`), dispositivos médicos (`/medical-devices`) e conferência sanitária completa (`/conferences`, frontend React em 5 rotas).
  - Pesquisa em lote assíncrona com retomada incremental, histórico persistente append-only de buscas e decisões, importação externa de resultados `.xlsx` com resolução explícita de divergências de marca/descrição, exportação `.xlsx` com preservação textual (`number_format="@"`) de zeros à esquerda e proteção anti-fórmula, além de endurecimento do cache `BrandVocabIndex`.
  - O motor `medical_devices_search_v2` recebeu avaliação favorável em Nova Ponte e segue como motor padrão de busca em lote (`AUTO_SEARCH_ALGORITHM_VERSION = "medical_devices_search_v2"`), ainda tratado como versão sujeita a validação externa adicional além de Nova Ponte.
- **Implementado localmente, não integrado por padrão ao ranqueamento nem aplicado ao banco operacional (Fases 4A e 4B):**
  - Fase 4A (schema e serviços comerciais) validada isoladamente e publicada em `149d359`; não aplicada automaticamente sobre `mslookup.db`.
  - Fase 4B (`CommercialSearchBridgeService` sob `MSLOOKUP_COMMERCIAL_INTEGRATION=False` por padrão) implementada e avaliada em experimentos isolados A/B/C/D sem alterar resultados quando desativada.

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
  - **Experimentação isolada Fase 4B (`raw_data/fase4b_experimentos/experiments_report.json`):**
    - Equivalência flag OFF (`A` vs `benchmark_v2_pos_consolidacao.json`): `0` divergências (`flag_off_equivalence_diffs_count = 0`), funcionando inclusive sem tabelas comerciais no banco.
    - Custos de índice/memória (`tracemalloc`): `BrandVocabIndex` `24.09s` (`439.15 MB` / pico `460.30 MB`); `_CommercialDeviceMap` `24.83 ms` (`0.28 MB` / pico `0.29 MB`); invalidação `0.008 ms`.
    - Experimentos `B` (oficial), `C` (oficial + `laboratories.json`, `8/559` itens resolvidos, `+1.88 ms/item`) e `D` (+ contexto `HOLDER_MANUFACTURER`): mantiveram exatamente as métricas de `A` (`in_med_495`: `Hit@1=40.20%`, `Hit@50=83.64%`, `MRR@50=0.5000`; `all_559`: `Hit@1=35.60%`, `Hit@50=74.06%`, `MRR@50=0.4427`; `0` ganhos e `0` regressões).
  - **Nota sobre `MSLOOKUP_COMMERCIAL_INTEGRATION`:** feature flag experimental mantida **desativada por padrão (`False`)**; ativação em dispositivos médicos não é recomendada até haver curadoria independente de `commercial_brands` para produtos para saúde.
- **Última bateria de verificação executada sobre o código após Fase 4B (`2026-12-03`):**
  - Backend: `pytest -q` → `115 passed` (`4.15s`, inclui `11` testes da Fase 4A, `3` da Etapa A3 e `3` da Fase 4B), `black --check src tests` (`97` arquivos) OK, `isort --check src tests` OK, `pylint --errors-only src` OK.
  - Frontend: `npm.cmd test -- --run` → `14 passed` (`4` arquivos), `npm.cmd run build` OK, Playwright E2E → `6 passed` (`25.9s`).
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

- **Fase 4B (concluída e publicada):** integração comercial experimental implementada sob `MSLOOKUP_COMMERCIAL_INTEGRATION=False` (desativada por padrão), com equivalência integral do motor `v2` comprovada (`0` diferenças) e ausência de ganhos/regressões nos experimentos A, B, C e D (`0.00 pp`). Permanece recomendada a não ativação em produção até haver evidências de benefício operacional.
- **Próxima etapa planejada:** **Fase 4C — gerenciamento do conhecimento comercial**, ainda **não autorizada** para implementação.

---

## 7. Portabilidade e Artefatos Locais (Fora do Git)

Todos os artefatos abaixo permanecem excluídos do controle de versão (`.gitignore`) e devem ser copiados manualmente ou reconstruídos quando continuar o desenvolvimento em outra máquina:

- **Banco operacional:** `mslookup.db` (e eventuais arquivos `-wal`/`-shm` gerados em execução SQLite; na ausência dele, recriar schema com `create_tables` e ingerir ANVISA pelas tasks `anvisa_ingestion` e `medical_devices_ingestion`).
- **Backups operacionais:** `raw_data/backups/mslookup_pre_saneamento_20261203.db`, `mslookup_pre_fase4a_20261203.db`, `mslookup_pre_consolidacao_20261203.db`, `mslookup_pre_fase3_20261203.db`, `mslookup_pre_fase2_20261203.db`, `mslookup_pre_fase1_20261202.db` (e snapshots anteriores).
- **Benchmarks das fases anteriores:** `raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json`, `raw_data/fase3_experimentos/benchmark_v2_pos_consolidacao.json`, `splits_nova_ponte.json`, `regressoes_v1_para_v2.json`, `recuperados_v1_para_v2.json`.
- **Experimentos e validações das Fases 4A/4B:** `raw_data/fase4a_validacao/legacy_isolated.db`, `import_post_a5.json`, `resolver_examples.json`, `raw_data/fase4b_experimentos/run_fase4b_experiments.py`, `experiments_report.json`.
- **Pacote legado externo (somente leitura):** `D:/projects/mslookup_legacy_knowledge` (`sources/laboratories.json` etc., fora do repositório `mslookup-ref`).
- **Configurações locais relevantes:** `.env` na raiz do backend (ex.: `DATABASE_URL`, `API_HOST`, `API_PORT`, `CORS_ALLOWED_ORIGINS`, `MSLOOKUP_COMMERCIAL_INTEGRATION` opcional — ausente/desativada por padrão) e `frontend/.env.local` (ex.: `VITE_API_BASE_URL`, `VITE_DEV_HOST`).
