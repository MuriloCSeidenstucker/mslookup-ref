# 01 — Regras de Domínio (MSLookup)

Este documento consolida as regras normativas aprovadas e os invariantes de domínio do MSLookup, diferenciando explicitamente:

- **`[APROVADA | IMPLEMENTADA]`**: regra aprovada e refletida no código vigente.
- **`[IMPLEMENTADA | DIVERGÊNCIA]`**: comportamento implementado com desvio pontual em relação à documentação ou entre fluxos (registrado para decisão humana).
- **`[PROPOSTA NÃO APROVADA]`**: evolução planejada ainda sem autorização de implementação em produção.

---

## 1. Propósito, Limites e Automação Sanitária

- **DR-SYS-01 `[APROVADA | IMPLEMENTADA]` — Apoio técnico, sem substituição oficial:** o MSLookup auxilia a consulta e conferência regulatória a partir de dados públicos abertos da ANVISA; não substitui a consulta direta ao portal oficial da ANVISA nem realiza validação jurídica ou regulatória.
- **DR-SYS-02 `[APROVADA | IMPLEMENTADA]` — Separação entre módulos e sistemas externos:** não existe integração direta de código ou banco de dados entre `mslookup` e `sicphub`; o intercâmbio operacional ocorre via planilhas `.xlsx`.
- **DR-LIM-01 `[APROVADA | IMPLEMENTADA]` — Nenhuma confirmação regulatória automática:** o sistema nunca confirma candidatos automaticamente (mesmo quando único), não interpreta relacionamentos comerciais ou aliases como equivalência regulatória e não gera scores percentuais nem afirmações de conformidade automática.
- **DR-LIM-02 `[PROPOSTA NÃO APROVADA]` — Uso da base comercial no ranqueamento (Fase 4B):** a integração de `CommercialIdentityResolverService` e associações marca ↔ detentor/fabricante ao ranqueamento dos motores de busca depende de experimento isolado e aprovação explícita antes de entrar em produção.

---

## 2. Terminologia e Entidades Principais

- **DR-TERM-01 `[APROVADA | IMPLEMENTADA]` — Domínios regulatórios:** **Medicamento** (`Drug`) e **Dispositivo Médico** (`MedicalDevice`) possuem bases oficiais, modelos de dados, normalização e motores de pesquisa independentes.
- **DR-TERM-02 `[APROVADA | IMPLEMENTADA]` — Domínio de Conferência:** uma **Conferência** (`Conference`) agrupa **Itens Licitatórios** (`ConferenceItem`), **Candidatos** (`ConferenceItemCandidate`), **Eventos de Pesquisa** (`ConferenceSearchEvent`), **Eventos de Decisão** (`ConferenceDecisionEvent`) e **Importações Externas** (`ConferenceExternalImport`).
- **DR-TERM-03 `[APROVADA | IMPLEMENTADA]` — Domínio Comercial Compartilhável:** composto por **Identidade Empresarial** (`BusinessIdentity`), **Nome Empresarial** (`BusinessName`), **Alias Comercial** (`BusinessAlias`), **Marca Comercial** (`CommercialBrand`), **Associação Marca-Empresa** (`BrandBusinessAssociation`), **Relacionamento Empresarial** (`BusinessRelationship`) e **Lote de Importação** (`KnowledgeImportBatch`).

---

## 3. Medicamentos e Dispositivos Médicos

- **DR-REG-01 `[APROVADA | IMPLEMENTADA]` — Assimetria na validade de medicamentos (`src/repositories/drugs_repository.py`, `src/services/drug_finder_service.py`):** status negativos (`INATIVO`, `CADUCO/CANCELADO`) tratam o registro como inválido (`is_registration_valid = False`); status positivos e datas futuras não garantem regularidade vigente no portal oficial; `GET /drugs/` retorna apenas registros filtrados com `only_valid=True`.
- **DR-REG-02 `[APROVADA | IMPLEMENTADA]` — Preservação de medicamentos reais da ANVISA:** `active_ingredient` vazio é normalizado para `null` sem inventar princípio ativo nem excluir registros; `DrugAttributesSchema` aceita princípios ativos multicomponentes até `500` caracteres e registros históricos de `1` a `20` caracteres na serialização.
- **DR-REG-03 `[APROVADA | IMPLEMENTADA]` — Dispositivos médicos (`MedicalDevice`):** cada linha oficial `(NUMERO_REGISTRO_CADASTRO, NOME_FABRICANTE, NOME_PAIS_FABRIC)` é preservada e agrupada por `registration_number` na consulta; `VALIDADE_REGISTRO_CADASTRO = "VIGENTE"` é gravado como `is_indeterminate_validity = True` e `validity_date = None`.
- **DR-REG-04 `[APROVADA | IMPLEMENTADA]` — Links oficiais da ANVISA:** links gerados (`official_portal_url`, `official_detail_url`) são exibidos para conferência manual pelo usuário em nova aba, sempre acompanhados de `official_url_verified = false` devido ao bloqueio anti-bot do portal oficial em automação.

---

## 4. Identidade Licitatória e Importação de Propostas

- **DR-ITEM-01 `[APROVADA | IMPLEMENTADA]` — Identidade primária do item:** o identificador licitatório soberano de um item é seu **`item_number`** original na planilha (string textual), **não** sua posição ordinal (`row_order`) na fila de conferência ou em propostas filtradas.
- **DR-IMP-01 `[APROVADA | IMPLEMENTADA]` — Formatos suportados (`src/services/excel_proposal_service.py`):** aceita `Proposta_SICP`, `Proposta_DigitaGRP` e planilhas compatíveis, além de colunas opcionais `Fabricante`, `Modelo` e `Código Comercial`.
- **DR-IMP-02 `[APROVADA | IMPLEMENTADA]` — Cotação, completude e fila de pesquisa:** diferencia `is_quoted` e `has_incomplete_data`; inicializa `selected_for_search = is_quoted`, permitindo ao operador incluir/remover itens manualmente via `PATCH /conferences/{id}/items/selection` antes mesmo do preenchimento de preços.

---

## 5. Estados de Conferência, Pesquisa e Decisão

- **DR-CONF-01 `[APROVADA | IMPLEMENTADA]` — Ciclo da conferência (`ConferenceStatus`):** `IMPORTED` → `SEARCHING` → `IN_REVIEW` → `COMPLETED`. Renomeação (`PATCH`) é permitida; exclusão (`DELETE`) é bloqueada enquanto `search_running = True`. Retornar item concluído para `PENDING` ou `PENDING_REVISION` em conferência `COMPLETED` reverte o status da conferência para `IN_REVIEW`.
- **DR-SRCH-01 `[APROVADA | IMPLEMENTADA]` — Estado da pesquisa (`ItemSearchStatus`):** `AWAITING_SEARCH`, `SEARCHING`, `CANDIDATES_AVAILABLE`, `INSUFFICIENT_MATCH`, `NOT_FOUND`, `SEARCH_ERROR`. A pesquisa em lote suporta retomada incremental (`only_unsearched=true`), nunca confirma candidato e nunca sobrescreve decisões humanas já registradas (inclusive na pesquisa complementar).
- **DR-DEC-01 `[APROVADA | IMPLEMENTADA]` — Independência de dimensões:** estado da pesquisa (`search_status`), lista de candidatos, decisão sanitária (`decision_type`, `review_status`, `decision_source`), verificação oficial (`official_verified`) e texto de exportação (`custom_export_text`) são independentes.
- **DR-DEC-02 `[APROVADA | IMPLEMENTADA]` — Enquadramentos sanitários (`SanitaryDecisionType`):** `PENDING`, `REGISTERED`, `NOTIFIED`, `NUMBER_PROVIDED`, `EXEMPT`, `NOT_APPLICABLE`, `OTHER`. Origens registradas em `DecisionSource`: `CANDIDATE_SELECTION`, `MANUAL_ENTRY`, `EXTERNAL_SPREADSHEET`.

---

## 6. Seleção de Candidatos, Navegação e Persistência

- **DR-SEL-01 `[APROVADA | IMPLEMENTADA]` — Seleção direta e explícita:** expandir detalhes de candidato ou copiar seu número jamais seleciona o candidato. A seleção direta salva imediatamente via `PUT /conferences/{id}/items/{item_id}/decision` permanecendo no item atual até o usuário optar por avançar.
- **DR-NAV-01 `[APROVADA | IMPLEMENTADA]` — Navegação não destrutiva:** navegar (`Item anterior`, `Próximo item`, salto exato por `item_number` em `Ir ao item`, filtro na lista de itens) não grava decisão nem gera `MARK_PENDING_REVISION`; apenas ação explícita (`Salvar decisão`, `Limpar decisão`, `Marcar para revisão`) altera estado.
- **DR-NAV-02 `[APROVADA | IMPLEMENTADA]` — Busca exata na lista de itens:** ao informar `item_number` ou `q` numérico na consulta de itens, a correspondência exata pelo `item_number` original tem precedência sobre correspondências parciais.

---

## 7. Enquadramentos, Entrada Manual e Verificação Oficial

- **DR-FRAM-01 `[APROVADA | IMPLEMENTADA]` — Enquadramentos com identificador (`REGISTERED`, `NOTIFIED`, `NUMBER_PROVIDED`):** exigem `candidate_id` ou `registration_number` não vazio. `NUMBER_PROVIDED` registra número sanitário válido sem inferir se pertence a registro ou notificação quando a origem não os distingue.
- **DR-FRAM-02 `[APROVADA | IMPLEMENTADA]` — Consulta exata unificada nas bases locais (`SanitaryRegistrationLookupService`):** tanto a entrada manual (`ConferenceService._apply_registered_or_notified`) quanto a importação externa (`ExternalImportService._lookup_base_metadata`) utilizam o serviço compartilhado `SanitaryRegistrationLookupService` para consultar exatamente por dígitos (preservando zeros à esquerda) **ambas** as bases (`medical_devices` e `drugs`), preservando `regulatory_category` e origem quando houver correspondência única (`manual_unverified = False` mantendo `official_verified` independente), permitindo números ausentes (`manual_unverified = True`, sem atribuir categoria arbitrária) e tratando correspondências ambíguas (`AMBIGUOUS`) de forma explícita sem escolher produto ou categoria arbitrariamente.
- **DR-FRAM-03 `[APROVADA | IMPLEMENTADA]` — Enquadramentos sem número (`EXEMPT`, `NOT_APPLICABLE`, `OTHER`):** `EXEMPT` e `NOT_APPLICABLE` aceitam gravação direta ou com referência normativa opcional; `OTHER` exige `custom_export_text` ou `justification`.
- **DR-FRAM-04 `[APROVADA | IMPLEMENTADA]` — Proibição de conversão silenciosa:** `NOT_FOUND` (ausência de candidatos na base local) nunca é convertido automaticamente para `EXEMPT`, `NOT_APPLICABLE` ou irregularidade sanitária.
- **DR-VER-01 `[APROVADA | IMPLEMENTADA]` — Verificação oficial:** `official_verified = True` só pode ser marcado por ação humana explícita após conferência no portal oficial da ANVISA, promovendo `review_status` para `OFFICIAL_VERIFIED`.

---

## 8. Importação Externa, Divergências e Exportação Excel

- **DR-EXT-01 `[APROVADA | IMPLEMENTADA]` — Importação externa idempotente (`EXTERNAL_SPREADSHEET`):** associa linhas exclusivamente por `item_number`, higieniza apenas espaços e caracteres invisíveis sem completar zeros ausentes, informa `stored_as_text` vs `stored_as_numeric` com alerta quando armazenado como número no Excel e nunca cria eventos artificiais em `conference_search_events`.
- **DR-DIV-01 `[APROVADA | IMPLEMENTADA]` — Divergências de descrição e marca:** na prévia e resolução, exibe descrição/marca da conferência junto com descrição/marca externa, `original_offered_brand`, `brand_divergence_status` e dados da base local. Ações explícitas de marca suportam `skip`, `update_brand_and_apply` e `apply_keep_brand`.
- **DR-DIV-02 `[APROVADA | IMPLEMENTADA]` — Atualização consciente de marca sem perda de histórico:** atualizar marca preserva `original_offered_brand`, registra evento em `conference_decision_events`, emite `candidates_brand_warning` mantendo candidatos anteriores preservados até nova pesquisa e só permite reaproveitamento seguro em catálogos futuros quando `brand_divergence_status != "UNRESOLVED"`.
- **DR-EXP-01 `[APROVADA | IMPLEMENTADA]` — Finalização e exportação:** `POST /conferences/{id}/finalize` bloqueia com HTTP `400` se houver item **cotado** (`is_quoted=True`) em `PENDING` ou inconsistente (sem número quando exigido ou `OTHER` sem texto); itens não cotados não bloqueiam. Células de saída ficam protegidas contra formula injection (`=`, `+`, `-`, `@`).
- **DR-EXP-02 `[APROVADA | IMPLEMENTADA]` — Exportação livre, `require_complete` obsoleto e padrão de arquivo:** `GET /conferences/{id}/export` permite sempre exportação livre (inclusive parcial), mantendo `require_complete` apenas por compatibilidade sem efeito funcional e gerando o arquivo no padrão `Conferencia_<safe_base>.xlsx`.
- **DR-TEXT-01 `[APROVADA | IMPLEMENTADA]` — Preservação de identificadores e zeros à esquerda:** colunas `Item` e `Número de Regularização` no Excel exportado são gravadas estritamente com `data_type = "s"` e `number_format = "@"` (inclusive células vazias `""` e estilo de coluna), preservando zeros à esquerda. CNPJs são manipulados e persistidos estritamente como texto de `14` dígitos.

---

## 9. Histórico, Rastreabilidade e Atualização das Bases Oficiais

- **DR-HIST-01 `[APROVADA | IMPLEMENTADA]` — Histórico append-only:** `conference_search_events`, `conference_decision_events` e `conference_external_imports` registram sequencialmente toda busca, alteração ou correção (`supersedes_event_id`, `is_correction`, `search_origin`, `decision_origin`, `algorithm_version`, metadados da base), gerando `SNAPSHOT_EXISTING` retroativo na primeira alteração de itens prévios sem apagar estados passados.
- **DR-SYNC-01 `[APROVADA | IMPLEMENTADA]` — Reconciliação da conferência após carga oficial (`medical_devices_loader.py`):** recargas de `medical_devices` substituem apenas as tabelas oficiais em transação única e sinalizam itens impactados (`base_change_alert`, `review_status = PENDING_REVISION`) sem apagar seleções ou decisões humanas.

---

## 10. Base de Conhecimento Comercial Compartilhável (Fase 4A)

- **DR-KB-01 `[APROVADA | IMPLEMENTADA]` — Identidade empresarial e CNPJ textual (`business_identities`):** CNPJ válido (dígito verificador módulo-11) é armazenado como texto de `14` caracteres com unicidade parcial no SQLite; CNPJs duplicados em fontes legadas são consolidados em `1` `BusinessIdentity` preservando todas as razões sociais observadas.
- **DR-KB-02 `[APROVADA | IMPLEMENTADA]` — Empresas e fabricantes sem CNPJ:** empresas brasileiras sem CNPJ catalogado e fabricantes estrangeiros (`medical_devices.manufacturer_name` + `manufacturer_country`) são persistidos com `cnpj = NULL`; **é proibido atribuir o CNPJ do detentor ao fabricante ou inventar CNPJ**.
- **DR-KB-03 `[APROVADA | IMPLEMENTADA]` — Distinção entre `PREVIOUS_NAME`, `OFFICIAL_VARIANT` e `LEGACY_INDETERMINATE`:** divergência entre dicionário legado (`UNVERIFIED`) e base oficial preserva o nome legado como `LEGACY_INDETERMINATE`; divergência concomitante ou truncada entre fontes oficiais distintas (`ANVISA_DRUGS` vs `ANVISA_MEDICAL_DEVICES`) registra `OFFICIAL_VARIANT` preferindo a grafia oficial não truncada sem inferir alteração histórica; `PREVIOUS_NAME` só é registrado quando há evidência temporal na mesma fonte oficial (`source_updated_at` distinto) ou curadoria confirmada (`is_historical_change_confirmed`), preservando todos os aliases existentes.
- **DR-KB-04 `[APROVADA | IMPLEMENTADA]` — Aliases sem unicidade global e ambiguidade explícita (`business_aliases`):** aliases podem apontar para múltiplas empresas (`ems`, `nikkho`); aliases idênticos em entradas consolidadas de mesmo CNPJ preservam todas as origens em `source_reference`; o resolvedor retorna todos os candidatos ordenados com `is_ambiguous = True` e **nunca escolhe arbitrariamente um deles**.
- **DR-KB-05 `[APROVADA | IMPLEMENTADA]` — Proteção para siglas curtas e proibição de fuzzy para identidade:** siglas curtas (`len(norm) <= 3` ou `len(comp) <= 3`, como `jp`, `ems`, `j.p.`) exigem correspondência exata normalizada sem fallback compacto ou substring; `CommercialIdentityResolverService` não utiliza fuzzy matching nem distância de edição para confirmar identidades.
- **DR-KB-06 `[APROVADA | IMPLEMENTADA]` — Relacionamentos comerciais rastreáveis (`business_relationships`):** vínculos do dicionário legado são gravados como `LEGACY_UNTYPED` + `UNVERIFIED` acumulando múltiplas declarações consolidadas em `evidence` (inclusive com `target_identity_id = NULL` e `unresolved_target_name` quando o alvo não existe na origem) e **não são expandidos automaticamente** como empresas equivalentes; vínculos oficiais detentor ↔ fabricante de dispositivos médicos usam `HOLDER_MANUFACTURER` + `OFFICIAL_MATCH` com contexto explícito dos registros sanitários observados e indicação de que não implicam equivalência entre portfólios.
- **DR-KB-07 `[APROVADA | IMPLEMENTADA]` — Origem, confiabilidade e não-exclusão (`KnowledgeSource`, `VerificationStatus`):** todo registro carrega origem (`LEGACY_DICTIONARY`, `ANVISA_DRUGS`, `ANVISA_MEDICAL_DEVICES`, `OPERATOR_CURATION`, `CONFERENCE_HISTORY`) e status (`UNVERIFIED`, `OFFICIAL_MATCH`, `MANUAL_VERIFIED`, `AMBIGUOUS`); importações legadas nunca sobrescrevem identidades oficiais e atualizações oficiais incrementais (`CommercialOfficialSyncService`) nunca excluem identidades ausentes em extrações posteriores.

---

## 11. Gerenciamento e Curadoria do Conhecimento Comercial (Fase 4C)

- **DR-CUR-01 `[APROVADA | IMPLEMENTADA]` — Validação em banco isolado antes da ativação operacional:** a Fase 4C foi implementada e homologada em banco isolado antes de sua aplicação ao `mslookup.db` operacional mediante backup consistente prévio (`raw_data/backups/mslookup_pre_fase4c_operacional_20261207.db`), mantendo `MSLOOKUP_COMMERCIAL_INTEGRATION=0` por padrão.
- **DR-CUR-02 `[APROVADA | IMPLEMENTADA]` — Proteção integral de dados oficiais na curadoria:** identidades, nomes (`LEGAL_NAME`, `OFFICIAL_VARIANT`) e relacionamentos com origem `ANVISA_DRUGS` / `ANVISA_MEDICAL_DEVICES` ou status `OFFICIAL_MATCH` são protegidos contra sobrescrita ou desativação manual; complementações usam registros independentes (`OPERATOR_CURATION`, com `MANUAL_VERIFIED`, `UNVERIFIED` ou `AMBIGUOUS`, nunca `OFFICIAL_MATCH`). Registrar `PREVIOUS_NAME` exige confirmação explícita da alteração histórica (`is_historical_change_confirmed = True`) e evidência documental.
- **DR-CUR-03 `[APROVADA | IMPLEMENTADA]` — Disciplina, classificação, vigência e abrangência de relacionamentos (`CUR-02..CUR-06`):** `LEGACY_UNTYPED` permanece restrito aos vínculos importados de dicionário legado (sem criação manual do zero e sem uso automático em expansão de pesquisas); relacionamentos manuais e revisões suportam naturezas societárias e comerciais independentes (`CORPORATE_CONTROL`, `ECONOMIC_GROUP`, `CORPORATE_ACQUISITION`, `CORPORATE_MERGER_SUCCESSION`, `CORPORATE_SPIN_OFF`, `PORTFOLIO_ASSET_TRANSFER`, `COMMERCIAL_PARTNERSHIP`, `COMMERCIAL_REPRESENTATION`, `HOLDER_MANUFACTURER` com evidência contextualizada por produto/registro e `portfolio_equivalence=false`, e `OTHER` com descrição obrigatória), distinguindo relação contínua vs evento pontual (`is_event`/`event_date`), vigência (`UNKNOWN`, `ACTIVE`, `ENDED` — separando encerramento histórico de desativação por incorreção `is_active = False`), abrangência da evidência (`GLOBAL_GROUP`, `NATIONAL_OPERATION`, `BRAZILIAN_LEGAL_ENTITIES`, `SPECIFIC_BRANDS`, `SPECIFIC_PRODUCTS`, `SANITARY_REGISTRATIONS`, `UNDETERMINED`) e múltiplos eventos/vínculos entre as mesmas empresas. Evidência `GLOBAL_GROUP` não confirma automaticamente vínculo entre CNPJs brasileiros, e revisão de vínculo recíproco (`CUR-04`) exige confirmação explícita preservando direção e histórico originais.
- **DR-CUR-04 `[APROVADA | IMPLEMENTADA]` — Bloqueio contextual por divergência de marca:** o cadastro contextual a partir de item de conferência (`POST /commercial-knowledge/contextual`) é bloqueado sempre que `brand_divergence_status == "UNRESOLVED"`, orientando a resolução prévia da divergência comercial sem bloquear a conferência ou a pesquisa sanitária.
- **DR-CUR-05 `[APROVADA | IMPLEMENTADA]` — Confirmação explícita, desativação não destrutiva e independência da conferência:** sugestões e pré-preenchimentos nunca são gravados automaticamente; mutações comerciais exigem confirmação explícita do operador, gravam histórico append-only em `commercial_curation_events` e utilizam desativação lógica (`is_active = False`, `deactivated_at`, `deactivation_reason`), excluindo registros desativados (inclusive de identidades desativadas) de resoluções futuras sem destruir rastreabilidade. O cadastro contextual na conferência não altera decisão sanitária, candidatos, estado da conferência, fila ou pesquisas automáticas.
- **DR-CUR-06 `[APROVADA | IMPLEMENTADA]` — Busca exploratória vs resolução determinística (`CUR-07`):** na busca exploratória de `/commercial-knowledge/identities`, siglas curtas (`len(q_norm) <= 3`, como `ems`, `jp`) utilizam correspondência por fronteira de palavra completa evitando falsos positivos em fragmentos internos (`systems`), e os resultados são ordenados por relevância (`CNPJ exato` → `Nome/alias exato` → `Normalizado exato` → `Palavras completas` → `Parcial complementar`), mantendo inalterada a resolução determinística de `CommercialIdentityResolverService` e os motores sanitários.

---

## 12. Memória Operacional e Catálogo de Produtos (Fase 5 — Implementada e Operacional)

- **MEM-01 `[APROVADA | IMPLEMENTADA]` — Independência entre histórico de conferências e catálogo:** `operational_products`, `operational_product_observations`, `operational_sanitary_associations` e `operational_memory_events` constituem persistência independente das tabelas de conferência e dos motores sanitários; alterações ou exclusões de conferências não apagam o catálogo operacional.
- **MEM-02 `[APROVADA | IMPLEMENTADA]` — Decisão anterior não equivale a confirmação regulatória atual:** decisões históricas (especialmente de `EXTERNAL_SPREADSHEET` ou `EXEMPT`/`NOT_APPLICABLE`) são preservadas como referência não revisada (`UNREVIEWED_REFERENCE`) e decisões de isenção/dispensa/não aplicabilidade **nunca** são reutilizadas automaticamente como associação sanitária reutilizável.
- **MEM-03 `[APROVADA | IMPLEMENTADA]` — Multiplicidade e contradições:** um mesmo produto operacional pode acumular múltiplas associações sanitárias ativas, inclusive contraditórias ou históricas, sem descarte silencioso.
- **MEM-04 `[APROVADA | IMPLEMENTADA]` — Preservação de diferenças técnicas relevantes e estabilidade da identidade:** material, concentração, dosagem, volume, tamanho/dimensão, esterilidade, presença/ausência de látex e presença/ausência de pó não podem ser eliminados na normalização (ressalvando que tamanhos decimais sem unidade explícita, como `8,5` em luvas cirúrgicas, permanecem diferenciados na descrição normalizada sem extração em `specs` estruturados); `id` interno e `identity_key` versionada (`OPERATIONAL_NORMALIZATION_VERSION = "op_mem_norm_v1"`) separam-se de `comparison_fingerprint`, nunca utilizam exclusivamente a descrição normalizada nem dependem de `commercial_identity_id` ou presença de registro sanitário para provar domínio; semelhança textual ou `EXACT_FINGERPRINT` (`is_definitive_equivalence = False`) gera apenas hipótese de correspondência sem fusão automática.
- **MEM-05 `[APROVADA | IMPLEMENTADA]` — Bloqueio por divergência comercial não resolvida:** `brand_divergence_status == "UNRESOLVED"` impede consolidação e confirmação automática de associações no catálogo; resolução comercial via `CommercialIdentityResolverService` não funde marcas semelhantes nem produtos apenas por compartilharem detentor, fabricante ou grupo empresarial.
- **MEM-06 `[APROVADA | IMPLEMENTADA]` — Origem e rastreabilidade integral:** toda observação e associação registra origem (`EXTERNAL_SPREADSHEET`, `CONFERENCE_SELECTION`, `MANUAL_ENTRY`, `OPERATOR_REVIEW`, `CORRECTION`), conferência/item/evento de origem, evidência e preservação textual integral do número de regularização (incluindo zeros à esquerda). Importações externas capturam decisões válidas somente após commit efetivo em `ExternalImportService.apply_external_import` (nunca durante prévia), mantendo `EXTERNAL_SPREADSHEET` e `UNREVIEWED_REFERENCE`.
- **MEM-07 `[APROVADA | IMPLEMENTADA]` — Confirmação explícita para reutilização:** importações externas e pré-preenchimentos permanecem como `UNREVIEWED_REFERENCE`; a promoção para `OPERATIONAL_CONFIRMED` exige ação explícita do operador (`confirm_association`) com evidência e justificativa, sem confundir presença local (`PRESENT_SINGLE`, `PRESENT_AMBIGUOUS`, `ABSENT`) com confirmação operacional.
- **MEM-08 `[APROVADA | IMPLEMENTADA]` — Correções, falhas de captura e reconciliação não destrutivas:** correções criam nova associação com `supersedes_association_id`, desativam logicamente a anterior (`is_active = False`, `CORRECTED`/`DEACTIVATED`, `deactivated_at`, `deactivation_reason`) e gravam trilha append-only em `operational_memory_events`; falhas na captura pós-decisão ou pós-importação nunca descartam a decisão sanitária persistida e são reconciliáveis idempotentemente por `OperationalMemoryRecoveryService.reconcile_conference_decisions`.
- **MEM-09 `[APROVADA | IMPLEMENTADA]` — Não ocultamento de resultados oficiais:** a memória operacional não é acoplada ao ranqueamento dos motores de busca sanitária (`MSLOOKUP_COMMERCIAL_INTEGRATION=0`, `v2` inalterado) e não oculta resultados oficiais atuais.
- **MEM-10 `[APROVADA | IMPLEMENTADA]` — Reavaliação após atualizações oficiais:** `revaluate_against_official_bases` confronta associações ativas com `SanitaryRegistrationLookupService` sem apagar histórico, sinalizando `PENDING_REVALUATION` quando o registro passa a ausente, ambíguo ou sofre alteração relevante de metadados.
