# MSLookup — Contratos da API para Integração Frontend

**Fonte canônica:** OpenAPI 3.1 gerado por FastAPI (`GET /openapi.json` e Swagger em `GET /docs`, versão `1.1.0`).

**Base URL local padrão:** `http://127.0.0.1:5000` (ou `http://localhost:5000`).

**CORS:** origens explícitas via `CORS_ALLOWED_ORIGINS` (padrão: `http://localhost:5173`, `http://127.0.0.1:5173`), sem wildcard `*`, com `Access-Control-Expose-Headers: Content-Disposition`.

---

## 1. Tratamento de Erros Padrão

Todos os erros de domínio e exceções tratadas seguem o formato unificado de [`src/api/errors/error_handler.py`](../src/api/errors/error_handler.py):

- **HTTP 400 (`BadRequest`)**: filtro ausente/inválido (`InvalidFilterError`), planilha inválida, decisão sanitária inválida ou tentativa de finalizar/exportar conferência com itens cotados pendentes (`BadRequestDomainError`).
- **HTTP 404 (`NotFound`)**: medicamento, dispositivo médico, conferência, item ou candidato não encontrado (`DrugNotFoundError`, `NotFoundDomainError`).
- **HTTP 422**: erro de validação de schema Pydantic/FastAPI (payload padrão `{"detail": [...]}`).
- **HTTP 503 (`CommercialKnowledgeUnavailable`)**: tabelas comerciais da Fase 4A/4C ainda não aplicadas ao banco de dados conectado (`CommercialKnowledgeUnavailableError`).
- **HTTP 500 (`Internal Server Error`)**: falha inesperada sem vazar stacktrace.

```json
{
  "errors": [
    {
      "title": "BadRequest",
      "detail": "Informe o texto destinado ao relatório para outra condição regulatória."
    }
  ]
}
```

---

## 2. Estados e Enumerações Canônicas

Definidos em [`src/core/models/conferences.py`](../src/core/models/conferences.py):

| Enum | Valores | Descrição |
| --- | --- | --- |
| `ConferenceStatus` | `IMPORTED`, `SEARCHING`, `IN_REVIEW`, `COMPLETED` | Ciclo de vida da conferência |
| `ItemSearchStatus` | `AWAITING_SEARCH`, `SEARCHING`, `CANDIDATES_AVAILABLE`, `INSUFFICIENT_MATCH`, `NOT_FOUND`, `SEARCH_ERROR` | Estado da pesquisa automática do item |
| `ItemReviewStatus` | `AWAITING_REVIEW`, `DECISION_RECORDED`, `OFFICIAL_VERIFIED`, `PENDING_REVISION` | Estado de revisão humana do item |
| `SanitaryDecisionType` | `PENDING`, `REGISTERED`, `NOTIFIED`, `NUMBER_PROVIDED`, `EXEMPT`, `NOT_APPLICABLE`, `OTHER` | Enquadramento sanitário do item (`NUMBER_PROVIDED` = número informado sem inferir registro/notificação) |
| `DecisionSource` | `CANDIDATE_SELECTION`, `MANUAL_ENTRY`, `EXTERNAL_SPREADSHEET` | Origem da decisão de regularização |

---

## 3. Módulo de Medicamentos

### `GET /drugs/`
Consulta registros válidos de medicamentos na base ANVISA (`only_valid=True`).

- **Query params:**
  - `product_name` (obrigatório, `1..100` chars)
  - `active_ingredient` (opcional, `1..100` chars)
  - `registration_holder` (opcional, `1..100` chars)
  - `regulatory_category` (opcional, `1..100` chars)
- **Resposta `200 OK` (`DrugResponseSchema`):**
  - `active_ingredient` e `expiration_date` são `string | null` (`null` quando ausente na base oficial).

```json
{
  "count": 1,
  "data": [
    {
      "registration_number": "104070015",
      "product_name": "DIPIRONA SODICA",
      "active_ingredient": null,
      "registration_holder": "LABORATORIO EXEMPLO LTDA",
      "regulatory_category": "Genérico",
      "expiration_date": "2030-12-31"
    }
  ]
}
```

- **Erros:** `404` se nenhum registro válido corresponder; `422` se `product_name` ausente/inválido.

---

## 4. Módulo de Dispositivos Médicos (`/medical-devices`)

### `GET /medical-devices/metadata`
Retorna metadados da última ingestão das bases de dispositivos e modelos (`200 OK`).

```json
{
  "medical_devices": {
    "dataset_key": "medical_devices",
    "source_url": "https://dados.anvisa.gov.br/dados/TA_PRODUTO_SAUDE_SITE.csv",
    "source_updated_at": "11/30/2026 19:00:00",
    "row_count": 116958,
    "distinct_registrations": 101471,
    "last_ingested_at": "2026-12-01T19:53:15.560846"
  },
  "medical_device_models": null
}
```

### `GET /medical-devices/search`
Pesquisa dispositivos médicos agrupados por `registration_number`.

- **Query params (ao menos 1 critério obrigatório; caso contrário `400 BadRequest`):**
  - `q`, `commercial_name`, `technical_name`, `holder`, `manufacturer`, `model` (`1..200` chars)
  - `registration_number`, `holder_cnpj` (`1..30` chars)
  - `brand` (`1..100` chars)
  - `page` (`int >= 1`, padrão `1`), `page_size` (`1..100`, padrão `20`)
- **Resposta `200 OK` (`MedicalDeviceSearchResponseSchema`):**

```json
{
  "total_registrations": 1,
  "total_rows": 1,
  "page": 1,
  "page_size": 20,
  "count": 1,
  "data": [
    {
      "registration_number": "10237610014",
      "process_number": "250000179809554",
      "commercial_name": "PINCA ANATOMICA KOLPLAST",
      "technical_name": "Pincas",
      "risk_class": "I",
      "holder_cnpj": "12345678000199",
      "holder_name": "KOLPLAST CI LTDA",
      "publication_date": null,
      "validity_raw": "VIGENTE",
      "validity_date": null,
      "is_indeterminate_validity": true,
      "source_updated_at": "11/30/2026 19:00:00",
      "manufacturers": [
        {
          "manufacturer_name": "KOLPLAST CI LTDA",
          "manufacturer_country": "BRASIL"
        }
      ],
      "models": [],
      "match_evidences": ["tokens_produto(pinca)", "marca_em:detentor+fabricante"],
      "official_portal_url": "https://consultas.anvisa.gov.br/#/saude/",
      "official_detail_url": "https://consultas.anvisa.gov.br/#/saude/250000179809554/",
      "official_url_verified": false
    }
  ]
}
```

### `GET /medical-devices/{registration_number}`
Retorna os detalhes de um registro específico (`MedicalDeviceGroupSchema`, `200 OK` ou `404 NotFound`).

---

## 5. Módulo de Conferências Sanitárias (`/conferences`)

### 5.1 Importação de Planilha Excel
#### `POST /conferences/import/preview` (`200 OK`)
- **Content-Type:** `multipart/form-data`
  - `file`: arquivo `.xlsx` (SICP, DigitaGRP ou genérico com ao menos uma coluna de descrição).
  - Campos `Form` opcionais: `conference_domain` (`"MEDICAL_DEVICES"` padrão, `"MEDICATIONS"`, `"MIXED"`), `sheet_name`, `header_row`, `column_mapping_json`, `search_selection_mode` (`"ALL_ITEMS" | "QUOTED_ONLY" | "MANUAL"`), `selected_rows_json`, `generate_missing_item_numbers`, `included_doubtful_rows_json`, `number_convention` (`"AUTO" | "BR" | "US"`).
- **Resposta (`ProposalImportPreviewResponseSchema`):** retorna `file_sha256`, `preview_token`, `source_system`, `can_confirm`, `requires_manual_intervention`, `effective_config`, `sheets`, `header_candidates`, `columns`, `summary`, `sample_items`, `items`, `ignored_rows`, `doubtful_rows`, `ambiguities` e `duplicate_item_numbers`, sem qualquer persistência no banco.

#### `POST /conferences/import` (`201 Created`)
- **Content-Type:** `multipart/form-data`
  - `file`: arquivo `.xlsx` (SICP, DigitaGRP ou genérico com colunas compatíveis; colunas opcionais de item, marca/laboratório, fabricante, unidade, quantidade, valor unitário, modelo e código comercial).
  - `name` (opcional, `string`): título da conferência (padrão: nome do arquivo sem extensão).
  - Campos `Form` opcionais da prévia: `conference_domain`, `sheet_name`, `header_row`, `column_mapping_json`, `search_selection_mode`, `selected_rows_json`, `generate_missing_item_numbers`, `included_doubtful_rows_json`, `number_convention`, `expected_file_sha256` e `preview_token` (quando informados, validam que arquivo e configuração correspondem exatamente à prévia gerada).
- **Resposta (`ConferenceSchema`):** inclui opcionalmente `source_sheet_name`, `header_row_number`, `import_warnings` e `summary.selected_for_search_count`; cada `ConferenceItemSchema` expõe ainda `source_sheet_name`, `source_row_number`, `item_number_generated` e `has_duplicate_item_number`.

```json
{
  "id": "b6d9f1a0-...",
  "name": "Pregão 12/2026",
  "source_filename": "Proposta_DigitaGRP.xlsx",
  "source_system": "digitagrp",
  "status": "IMPORTED",
  "total_items": 831,
  "quoted_items": 320,
  "incomplete_items": 4,
  "search_total": 0,
  "search_processed": 0,
  "search_running": false,
  "last_base_updated_at": "11/30/2026 19:00:00",
  "imported_at": "2026-12-01T20:00:00+00:00",
  "updated_at": "2026-12-01T20:00:00+00:00",
  "summary": {
    "total_items": 831,
    "quoted_items": 320,
    "quoted_decided": 0,
    "quoted_pending": 320,
    "official_verified": 0,
    "base_change_alerts": 0,
    "by_search_status": { "AWAITING_SEARCH": 831 },
    "by_review_status": { "AWAITING_REVIEW": 831 },
    "by_decision_type": { "PENDING": 831 }
  }
}
```

### 5.2 Listagem, Detalhe, Gestão e Progresso Assíncrono
- **`GET /conferences/`** -> `list[ConferenceSchema]` (inclui `summary` para sinalização de pendências de pesquisa e decisão, ordenado por data decrescente).
- **`GET /conferences/{conference_id}`** -> `ConferenceSchema` com `summary` completo (`unquoted_items` e `by_decision_type_quoted` inclusos).
- **`PATCH /conferences/{conference_id}`** -> `ConferenceSchema` (renomeia conferência via `{"name": "..."}`).
- **`DELETE /conferences/{conference_id}`** -> `{"deleted": true, "id": "..."}` (remove conferência e itens em cascata).
- **`GET /conferences/{conference_id}/progress`** -> `ConferenceProgressSchema` (para polling não bloqueante durante pesquisa em lote):

```json
{
  "conference_id": "b6d9f1a0-...",
  "status": "SEARCHING",
  "search_running": true,
  "search_total": 320,
  "search_processed": 145,
  "search_pending": 175,
  "summary": {
    "total_items": 831,
    "quoted_items": 320,
    "quoted_decided": 12,
    "quoted_pending": 308,
    "official_verified": 4,
    "base_change_alerts": 0,
    "by_search_status": { "CANDIDATES_AVAILABLE": 110, "NOT_FOUND": 35, "AWAITING_SEARCH": 686 },
    "by_review_status": { "DECISION_RECORDED": 12, "AWAITING_REVIEW": 819 },
    "by_decision_type": { "REGISTERED": 10, "EXEMPT": 2, "PENDING": 819 }
  }
}
```

### 5.3 Pesquisa em Lote e Seleção de Itens
- **`POST /conferences/{conference_id}/search`** (`200 OK`):
  - **Body (`StartSearchRequestSchema`, opcional):**
    ```json
    {
      "item_ids": null,
      "only_selected": true,
      "only_unsearched": false,
      "run_async": true
    }
    ```
  - **Resposta (`StartSearchResponseSchema`):**
    ```json
    {
      "conference_id": "b6d9f1a0-...",
      "search_total": 320,
      "search_running": true
    }
    ```
- **`PATCH /conferences/{conference_id}/items/selection`** (`200 OK`):
  - Permite incluir/remover itens da fila de pesquisa (ex.: propostas ainda sem preços).
  - **Body (`UpdateSearchSelectionRequestSchema`):** `{"item_ids": ["..."], "selected_for_search": true}`
  - **Resposta (`UpdateSearchSelectionResponseSchema`):** `{"updated": 1, "selected_for_search": true}`

### 5.4 Paginação, Filtros e Consulta de Itens
- **`GET /conferences/{conference_id}/items`** (`ConferenceItemListResponseSchema`):
  - **Query params:**
    - `search_status`: `AWAITING_SEARCH | SEARCHING | CANDIDATES_AVAILABLE | INSUFFICIENT_MATCH | NOT_FOUND | SEARCH_ERROR`
    - `review_status`: `AWAITING_REVIEW | DECISION_RECORDED | OFFICIAL_VERIFIED | PENDING_REVISION`
    - `decision_type`: `PENDING | REGISTERED | NOTIFIED | NUMBER_PROVIDED | EXEMPT | NOT_APPLICABLE | OTHER`
    - `only_quoted`, `only_selected_for_search`, `pending_only`, `selected_only`, `no_candidates_only`, `incomplete_only` (`bool`)
    - `item_number` (`string`): correspondência exata pelo número original do item
    - `q` (`string`): busca em descrição, marca ofertada, número do item (priorizando exato) ou registro selecionado
    - `page` (`>= 1`, padrão `1`), `page_size` (`1..200`, padrão `50`)
  - **Resposta:** `{"total": 320, "page": 1, "page_size": 50, "count": 50, "items": [ConferenceItemSchema, ...]}`
- **`GET /conferences/{conference_id}/items/{item_id}`** -> `ConferenceItemSchema` (inclui `export_preview_text` e `next_pending_item_id`).
  - Retorna `offered_brand`, `original_offered_brand`, `brand_divergence_status` (`UNRESOLVED | UPDATED_TO_SPREADSHEET | KEPT_ORIGINAL_CONSCIOUSLY`) e `candidates_brand_warning` (alerta quando a marca foi atualizada após a última pesquisa, preservando candidatos históricos).
  - **`GET /conferences/{conference_id}/items/{item_id}/history`** -> histórico de eventos de busca (`search_events`) e decisão (`decision_events`) do item.

### 5.5 Candidatos e Pesquisa Complementar do Item
- **`GET /conferences/{conference_id}/items/{item_id}/candidates`** (`CandidateListResponseSchema`):
  - **Query params:** `page` (`>= 1`, padrão `1`), `page_size` (`1..100`, padrão `20`).
  - **Resposta:** `{"item_id": "...", "total_found": 56, "evaluated_count": 1316, "retrieved_count": 250, "stored_candidates": 52, "page": 1, "page_size": 100, "count": 52, "candidates": [CandidateSchema, ...]}` (com `evaluated_count` e `retrieved_count` opcionais para transparência operacional de medicamentos, além de `official_portal_url`, `official_detail_url` e `official_url_verified: false`).
- **`POST /conferences/{conference_id}/items/{item_id}/research`** -> `ConferenceItemSchema`:
  - **Body (`ResearchItemRequestSchema`, opcional; se todos os campos forem omitidos/nulos, refaz a busca automática):**
    ```json
    {
      "q": "pinca anatomica",
      "commercial_name": null,
      "technical_name": null,
      "registration_number": null,
      "holder": null,
      "holder_cnpj": null,
      "manufacturer": null,
      "brand": "kolplast",
      "model": null
    }
    ```
  - Atualiza `candidates` do item sem sobrescrever decisões sanitárias manuais já registradas.

### 5.6 Decisões Sanitárias e Revisão Humana
- **`PUT /conferences/{conference_id}/items/{item_id}/decision`** -> `ConferenceItemSchema`:
  - **Body (`ItemDecisionRequestSchema`):**
    ```json
    {
      "decision_type": "REGISTERED",
      "candidate_id": "cand-uuid",
      "registration_number": null,
      "model": "MOD-14",
      "normative_act": null,
      "normative_article": null,
      "justification": null,
      "supporting_link": null,
      "notes": "Conferido no portal oficial.",
      "custom_export_text": null,
      "official_verified": true
    }
    ```
  - **Regras de validação (retornam `400 BadRequest` quando violadas):**
    - `REGISTERED` / `NOTIFIED` / `NUMBER_PROVIDED`: exigem `candidate_id` ou `registration_number` não vazio; se manual e ausente na base local, grava `manual_unverified: true`.
    - `EXEMPT` / `NOT_APPLICABLE`: gravação direta com referência normativa opcional.
    - `OTHER`: exige texto descritivo ou `custom_export_text`.
    - `PENDING`: retorna o item para `AWAITING_REVIEW`, limpa campos regulatórios e preserva `notes`.
  - Retorna `next_pending_item_id` para facilitar o avanço contínuo na UI.
- **`DELETE /conferences/{conference_id}/items/{item_id}/decision`** -> `ConferenceItemSchema`: limpa decisão e retorna o item para `PENDING` / `AWAITING_REVIEW`.
- **`POST /conferences/{conference_id}/items/{item_id}/mark-pending`** -> `ConferenceItemSchema`:
  - **Body opcional (`MarkPendingRevisionRequestSchema`):** `{"notes": "Verificar lote/modelo com fabricante"}`.
  - Marca `review_status = "PENDING_REVISION"` sem apagar eventual decisão anterior.
- **`POST /conferences/{conference_id}/items/{item_id}/resolve-brand`** -> `ConferenceItemSchema`:
  - **Body (`ResolveBrandDivergenceRequestSchema`):** `{"action": "update_brand" | "keep_brand", "target_brand": "ERIMAX"}`.
  - Atualiza `offered_brand` (preservando `original_offered_brand`) ou registra manutenção consciente da marca (`KEPT_ORIGINAL_CONSCIOUSLY`), grava evento em `conference_decision_events` e sinaliza `candidates_brand_warning` se havia candidatos prévios, sem executar pesquisa automática.

### 5.7 Importação Externa de Resultados (`EXTERNAL_SPREADSHEET`)
- **`POST /conferences/{conference_id}/external-import/preview`** (`multipart/form-data`, campo `file` `.xlsx`):
  - Associa itens exclusivamente por `item_number`, valida descrição/marca, remove apenas espaços/caracteres invisíveis sem completar zeros e retorna prévia com contagens, divergências de marca/descrição com contexto completo (`conference_description`, `spreadsheet_description`, `conference_brand`, `spreadsheet_brand`, `original_offered_brand`, `brand_divergence_status`, `base_commercial_name`, `base_holder_name`), conflitos, duplicados, ausentes, `stored_as_text`, `stored_as_numeric` e `numeric_warning`.
- **`POST /conferences/{conference_id}/external-import/apply`** (`multipart/form-data`, campos `file` e `resolutions_json` opcional):
  - Políticas de divergência de marca suportadas em `brand_divergence_policy` e `item_actions[item_number]`: `"skip"`, `"update_brand_and_apply"` (atualiza marca preservando histórico e sinalizando candidatos prévios), `"apply_keep_brand"` (mantém marca atual conscientemente; `"apply"` mantido por retrocompatibilidade).
  - Quando há resolução explícita de divergência de marca (`update_brand_and_apply` / `apply_keep_brand`), a importação aplica a resolução mesmo para itens cuja decisão sanitária já havia sido aplicada (`already_applied: true`), registrando `updated_brands_count` no retorno e eventos append-only em `conference_decision_events`.
- **`GET /conferences/{conference_id}/external-imports`**: lista os lotes de importação externa aplicados à conferência.

### 5.8 Finalização e Exportação Excel
- **`POST /conferences/{conference_id}/finalize`** (`200 OK` -> `ConferenceSchema`):
  - Bloqueia com `400 BadRequest` se houver qualquer item **cotado** (`is_quoted: true`) com `decision_type == "PENDING"`. Itens não cotados não bloqueiam.
  - Marca `status = "COMPLETED"`.
- **`GET /conferences/{conference_id}/export`** (`200 OK`, arquivo binário `.xlsx`):
  - **Células de identificadores sanitários (`Item` e `Número de Regularização`):** exportadas como string (`data_type = "s"`) com formato explícito Texto (`number_format = "@"`), inclusive em células vazias e dimensões de coluna, preservando zeros à esquerda.
  - **Query params:**
    - `only_quoted` (`bool`, padrão `false`): exporta somente itens cotados se `true`.
    - `require_complete` (`bool`, padrão `false`): **parâmetro obsoleto mantido apenas por compatibilidade de assinatura e sem efeito funcional** — exportações parciais são sempre permitidas, inclusive para conferências incompletas (itens pendentes recebem marcação na aba `Resumo_Conferencia`).
  - **Headers relevantes para o frontend:**
    - `Content-Type: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`
    - `Content-Disposition: attachment; filename="Conferencia_<nome>.xlsx"` (exposto via CORS em `Access-Control-Expose-Headers`).

---

## 6. Fase 4A — Contratos Internos da Base de Conhecimento Comercial (Sem Rotas HTTP)

A Fase 4A introduz camada de persistência e serviços internos reutilizáveis entre medicamentos e dispositivos médicos **sem alterar** endpoints HTTP, schemas de API ou interface frontend existentes nas Fases 2 e 3:

- **Serviço de resolução (`src/services/commercial_identity_resolver_service.py`):**
  - `CommercialIdentityResolverService.resolve(brand_or_lab=None, manufacturer=None, business_identifier=None, domain_context=None) -> CommercialResolutionResult`
  - Retorna `candidates: list[IdentityCandidate]`, `resolved: bool`, `is_ambiguous: bool` e `ambiguity_reason: Optional[str]`, garantindo ordem determinística, preservação de zero à esquerda em `cnpj` (texto de `14` dígitos ou `null` para fabricantes sem CNPJ), bloqueio de fallback compacto/substring para siglas curtas (`len <= 3`) e exposição explícita de colisões (`ems`, `nikkho`, etc.) sem escolha arbitrária.
- **Serviço e CLI de importação legada (`src/services/legacy_knowledge_import_service.py`, `src/tasks/import_legacy_knowledge.py`):**
  - `python -m src.tasks.import_legacy_knowledge --file <caminho_json> [--dry-run] [--database-url <url>]` retorna relatório JSON (`LegacyImportReport`).
- **Reconciliação incremental com bases oficiais (`src/services/commercial_official_sync_service.py`):**
  - `CommercialOfficialSyncService.sync_from_official_bases(include_drugs=True, include_medical_devices=True, dry_run=False) -> OfficialSyncReport`.

---

## 7. Fase 4C — Módulo de Conhecimento Comercial e Curadoria (`/commercial-knowledge`)

Operacional independentemente da feature flag `MSLOOKUP_COMMERCIAL_INTEGRATION` (`False` por padrão). Quando as tabelas comerciais não estiverem aplicadas no banco conectado, `GET /commercial-knowledge/status` e `GET /commercial-knowledge/identities` retornam `tables_available: false` (`200 OK`) e demais endpoints retornam `503 CommercialKnowledgeUnavailable`.

- **`GET /commercial-knowledge/status`** -> `tables_available`, `commercial_integration_enabled`, `message`, `summary` (`identities_total`, `unverified_identities`, `ambiguous_aliases`, `unresolved_relationships`, `relationships_missing_target`, `relationships_unverified`, `relationships_unclassified`, `relationships_unknown_validity`, `relationships_ended_or_inactive`, `brands_total`).
- **`GET /commercial-knowledge/identities`**: consulta paginada (`q`, `search_type` em `all|name|cnpj|alias|brand`, `source`, `verification_status`, `pending_filter` em `all|unverified|ambiguous|unresolved_relationships|legacy_indeterminate`, `include_inactive`, `page`, `page_size`). Para consultas `<= 3` caracteres aplica proteção de palavra completa; ordena resultados por relevância (`CNPJ exato` → `Nome/alias exato` → `Normalizado exato` → `Palavras completas` → `Parcial`).
- **`GET /commercial-knowledge/identities/{identity_id}`**: detalhamento completo (`identity`, `names`, `aliases` com `is_shared`/`shared_identities`, `brands`, `relationships_from`, `relationships_to`, `curation_events`), aceitando `include_inactive=true`.
- **`POST /commercial-knowledge/identities`** (`201`), **`PATCH /commercial-knowledge/identities/{identity_id}`**, **`POST /commercial-knowledge/identities/{identity_id}/deactivate`** (exige `reason`), **`POST /commercial-knowledge/identities/{identity_id}/reactivate`**: proteção contra sobrescrita/desativação de identidades oficiais (`ANVISA_*` / `OFFICIAL_MATCH`) e validação estrita de CNPJ textual de 14 dígitos (ou `null` sem duplicar nome+país).
- **`POST /commercial-knowledge/identities/{identity_id}/names`** (`201`), **`PATCH /commercial-knowledge/names/{name_id}`**, **`POST /commercial-knowledge/names/{name_id}/deactivate`**: `PREVIOUS_NAME` exige `is_historical_change_confirmed: true` e `evidence` não vazia.
- **`POST /commercial-knowledge/identities/{identity_id}/aliases`** (`201`), **`PATCH /commercial-knowledge/aliases/{alias_id}`**, **`POST /commercial-knowledge/aliases/{alias_id}/deactivate`**: permite múltiplos aliases compartilhados retornando `is_shared` e `shared_identities`; bloqueia duplicidade ativa na mesma empresa.
- **`POST /commercial-knowledge/brands/associations`** (`201`), **`PATCH /commercial-knowledge/brands/associations/{association_id}`**, **`POST /commercial-knowledge/brands/associations/{association_id}/deactivate`**: vincula marca comercial a empresa preservando `evidence_type` e `evidence_detail` e sinalizando marcas compartilhadas.
- **`GET /commercial-knowledge/pending-relationships`** (`review_filter` em `all_reviewable|missing_target|unverified|unclassified|unknown_validity|ended_or_inactive|all`, `q`, `page`, `page_size`), **`POST /commercial-knowledge/relationships`** (`201`), **`POST /commercial-knowledge/relationships/{relationship_id}/review`** (alias `/resolve`), **`POST /commercial-knowledge/relationships/{relationship_id}/end`** (`end_reason`, `valid_until`, `temporal_reference`, `apply_to_reciprocal_id`), **`PATCH /commercial-knowledge/relationships/{relationship_id}`**, **`POST /commercial-knowledge/relationships/{relationship_id}/deactivate`**: `LEGACY_UNTYPED` é bloqueado na criação manual; suporta todas as naturezas societárias/comerciais (`CORPORATE_CONTROL`, `ECONOMIC_GROUP`, `CORPORATE_ACQUISITION`, `CORPORATE_MERGER_SUCCESSION`, `CORPORATE_SPIN_OFF`, `PORTFOLIO_ASSET_TRANSFER`, `COMMERCIAL_PARTNERSHIP`, `COMMERCIAL_REPRESENTATION`, `HOLDER_MANUFACTURER` com contexto por registro/produto e `OTHER` com `relationship_type_detail`), `validity_status` (`UNKNOWN`/`ACTIVE`/`ENDED`), `evidence_scope`, `scope_detail`, `is_event`/`event_date`, múltiplos eventos entre as mesmas empresas e confirmação explícita em vínculo recíproco (`apply_to_reciprocal_id`).
- **`GET /commercial-knowledge/preview`**: prévia determinística de resolução e colisões para `term` ou `cnpj`.
- **`POST /commercial-knowledge/contextual`** (`201`): cadastro contextual (`ALIAS` ou `BRAND`) vinculado a `(conference_id, item_id)` exigindo `evidence`, bloqueando itens com `brand_divergence_status == "UNRESOLVED"` (`400 BadRequest`) e preservando integralmente a decisão sanitária, candidatos e estado da conferência.

---

## 8. Fase 5 — Memória Operacional e Reutilização Assistida (`/operational-memory`)

Operacional em `mslookup.db` e independente de `MSLOOKUP_COMMERCIAL_INTEGRATION` (`False` por padrão). Quando as tabelas `operational_*` estiverem ausentes no banco, `/operational-memory/status`, `/operational-memory/products` e `/operational-memory/conferences/{conference_id}/items/{item_id}/references` retornam `tables_available: false` (`200 OK`) e operações de detalhe, mutação ou reavaliação retornam HTTP `503 OperationalMemoryUnavailable`.

- **`GET /operational-memory/status`**: disponibilidade (`tables_available`) e resumo (`products_total`, `observations_total`, `associations_total`, `unreviewed_associations`, `confirmed_associations`, `pending_revaluation_associations`, `absent_official_associations`, `conflicting_products_count`, `events_total`).
- **`GET /operational-memory/products`**: busca paginada por descrição, marca ou número de regularização (`q`, `filter_mode` em `all|conflicts|pending_revaluation|unreviewed|confirmed|absent_official`, `domain`, `include_inactive`, `page`, `page_size`).
- **`GET /operational-memory/products/{product_id}`**: detalhamento do produto (`technical_features`, `comparison_fingerprint`, `normalization_version`), observações históricas, associações (distinguindo `official_presence_status`/snapshot histórico de `current_official_presence`/`current_official_snapshot`) e eventos em `operational_memory_events`. No frontend (`OperationalProductDetailDrawer.tsx`), os atributos técnicos são apresentados de forma legível em `Características técnicas identificadas` (separando identificadas, conflitantes e desconhecidas, incluindo a limitação documentada para tamanhos decimais sem unidade como `8,5`), mantendo `Descrição normalizada`, `Fingerprint técnico`, `Versão de normalização` e `Identificador interno` recolhidos por padrão em `Detalhes técnicos`.
- **`GET /operational-memory/conflicts`**: grupos de potenciais duplicidades, variantes técnicas/marca, conflitos de registro e números compartilhados.
- **`GET /operational-memory/conferences/{conference_id}/items/{item_id}/references`**: recuperação assistida separando `recommended_references`, `unreviewed_references`, `conflicting_references`, `absent_from_official_references`, `pending_revaluation_references` e `insufficient_or_incompatible_references`; omite a própria decisão atual (`excluded_self_references_count`), sinaliza ocorrências da mesma conferência (`is_same_conference`), expõe explicitamente `comparison_profile_version` (`op_mem_cmp_v2`), `retrieval_strategy`, `retrieval_reason`, `technical_compatibility_status` (`COMPATIBLE|INCOMPATIBLE|INSUFFICIENT_INFO`), `eligibility_status` (`ELIGIBLE_RECOMMENDED|REQUIRES_HUMAN_REVIEW|BLOCKED`), `missing_critical_attributes` e `unrequested_historical_attributes`, restringindo `can_direct_reuse = true` a referências `OPERATIONAL_CONFIRMED` compatíveis e presentes na base local (bloqueando atributos críticos desconhecidos, `UNREVIEWED_REFERENCE`, `PENDING_REVALUATION`, `ABSENT`, conflitos e `UNRESOLVED`).
- **`POST /operational-memory/associations/{association_id}/confirm`**, **`/correct`**, **`/deactivate`** e **`POST /operational-memory/revaluate`**: confirmação explícita, correção não destrutiva (`supersedes_association_id`), desativação lógica e reavaliação contra as bases oficiais locais preservando o último snapshot histórico válido.
- **Captura automática pós-decisão e pós-importação externa (`PUT /conferences/{conference_id}/items/{item_id}/decision`, resolução de divergência de marca e `POST /conferences/{conference_id}/external-import`):** após commit da decisão sanitária válida ou da aplicação efetiva da importação externa (nunca durante prévia), `ConferenceService` e `ExternalImportService` executam captura idempotente sem bloquear ou descartar a decisão sanitária em caso de falha; na importação externa mantém-se `origin = EXTERNAL_SPREADSHEET`, estado inicial `UNREVIEWED_REFERENCE`, omissão de `EXEMPT`, bloqueio por `UNRESOLVED` e retorno opcional do resumo em `operational_memory_capture`; `ItemDecisionRequestSchema` aceita opcionalmente `confirm_in_operational_memory` (`false` por padrão) e `operational_memory_evidence`. Falhas na captura podem ser identificadas nos logs e reconciliadas idempotentemente por `OperationalMemoryRecoveryService.reconcile_conference_decisions`, sem reativar associações obsoletas corrigidas/desativadas.

---

## 9. Fase 6C — Contratos de Conferência Farmacêutica / Mista e Consulta Especializada

- **`POST /conferences/import`:** aceita campo `Form` opcional `conference_domain` (`"MEDICAL_DEVICES"` padrão, `"MEDICATIONS"`, `"MIXED"`), retornado em `ConferenceSchema.conference_domain`. Cada `ConferenceItemSchema` passa a expor `item_domain` (`"MEDICAL_DEVICE" | "MEDICATION" | "INDETERMINATE" | null`), `suggested_domain`, `domain_manually_set`, `selected_presentation_registration_number`, `selected_presentation_id` e `selected_presentation_description`.
- **`PATCH /conferences/{conference_id}/items/{item_id}/domain`:** payload `{ "item_domain": "MEDICAL_DEVICE" | "MEDICATION" | "INDETERMINATE", "notes"?: string }` atualiza manualmente o domínio do item e grava evento `CHANGE_ITEM_DOMAIN` em `conference_decision_events`.
- **`POST /conferences/{conference_id}/items/{item_id}/research`:** aceita `search_domain` opcional para roteamento explícito da pesquisa complementar (`"MEDICATION"` ou `"MEDICAL_DEVICE"`). Itens `INDETERMINATE` retornam `INSUFFICIENT_MATCH` sem inventar candidatos até definição manual do domínio.
- **`CandidateSchema` farmacêutico:** candidatos com `candidate_domain == "MEDICATION"` retornam `extra_details` estruturado (`classification`, `classification_label`, `registration_statuses_all`, `has_status_divergence`, `data_divergences`, `commercial_match_status`, `commercial_match_label`, `commercial_group` em `MATCHED_LAB_OR_BRAND | POSSIBLE_COMMERCIAL_MATCH | OTHER_LABS | UNGROUPED`, `commercial_is_ambiguous`, `commercial_ambiguity_reason`, `concentration_summary`, `pharmaceutical_form_summary`, `summary_presentation_description`, `summary_presentation_registration_number`, `has_multiple_equally_relevant_presentations`, `equally_relevant_presentations_count`, `presentations_available`, `matched_presentation` com distinção entre `compatible_attributes`, `incompatible_attributes`, `requested_unverified_attributes`, `unrequested_candidate_attributes` e `not_applicable_attributes`, `presentations[]`, `query_extracted` com `unknown_attributes` humanizado e `raw_unknown_attributes`, `requires_human_review = true`, `is_regulatory_equivalence = false`, `auto_selected = false`), sem expor pontuação interna de ranking.
- **`PUT /conferences/{conference_id}/items/{item_id}/decision` e `GET /conferences/{conference_id}/export`:** `ItemDecisionRequestSchema` aceita opcionalmente `presentation_registration_number`, `presentation_id` e `presentation_description`, validando o pertencimento ao registro ANVISA base do candidato selecionado (rejeitando divergências com HTTP `400`), preservando o registro oficial ANVISA em `selected_registration_number` e a apresentação opcional em `selected_presentation_registration_number` (e em `related_presentation_registration` na memória operacional). Na exportação `.xlsx` (`build_anvisa_export_text` e coluna `Número de Regularização`), exporta-se como texto (`number_format = "@"`) o identificador explicitamente escolhido (`selected_presentation_registration_number or selected_registration_number`).
- **`GET /drugs/`, `GET /drugs/grouped` e `GET /drugs/specialized-search`:** `GET /drugs/` permanece inalterado; `GET /drugs/grouped` agrupa linhas idênticas ou divergentes por `registration_number` retornando `distinct_registrations_count`, `raw_rows_count`, `registration_status_label` (`Divergente na base (...)` quando aplicável), `occurrence_count` e `data_divergences`; `GET /drugs/specialized-search?description=...&brand=...&complementary_info=...&limit=20` aplica priorização comercial sobre pool mínimo de `250` candidatos quando `brand` é informada (preservando ocorrências dos grupos correspondentes antes do limite de outros laboratórios) e retorna `PharmaceuticalSpecializedResponseSchema` (distinguindo `total_candidates_evaluated` de `count`, além de `presentations_table_available` e `presentations_status` em `extra_details`) sem criar conferência ou registros na memória operacional.
