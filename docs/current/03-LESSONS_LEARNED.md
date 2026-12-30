# 03 — Lições Aprendidas (MSLookup)

Registro factual dos problemas encontrados em operação real, diagnóstico e experimentação, com causa conhecida, solução adotada ou proposta e medida preventiva. Causas ainda não investigadas são explicitadas como tal.

---

## LL-01 — Perda de zeros à esquerda e formatação implícita no Excel

- **Problema:** números de regularização sanitária iniciados por zero perderam o prefixo zero ao serem abertos/editados em planilhas externas, ou eram exportados como strings dentro de células com formato `General`.
- **Causa conhecida:** planilhas externas gravavam identificadores como células numéricas no Excel, e a primeira exportação do sistema atribuía valor string sem configurar `number_format = "@"` nas células e colunas.
- **Solução adotada:** na exportação (`src/services/excel_proposal_service.py`), colunas identificadoras (`Item` e `Número de Regularização`) recebem `data_type = "s"`, `number_format = "@"` em células preenchidas, vazias (`""`) e dimensões de coluna, além de proteção contra formula injection. Na importação externa (`parse_external_results_excel`), células `stored_as_numeric` são sinalizadas (`numeric_warning`) sem jamais inventar zeros ausentes.
- **Medida preventiva:** testes automatizados de round-trip com identificadores iniciados por zero e armazenamento estrito de CNPJs como texto de `14` caracteres.

## LL-02 — Confusão entre número original do item e posição na fila

- **Problema:** operadores confundiam o índice posicional na lista filtrada (`row_order`) com o número licitatório original (`item_number`), especialmente quando apenas itens cotados eram exibidos ou a numeração possuía saltos.
- **Causa conhecida:** interface inicial priorizava posição sequencial e filtros simples sem destaque primário do `item_number`, além de busca parcial em listas numéricas.
- **Solução adotada:** exibição destacada de `Item [item_number]` com posição secundária, recurso `Ir ao item` por `item_number` exato, busca na lista priorizando correspondência exata e pareamento externo exclusivo por `item_number`.
- **Medida preventiva:** invariante `DR-ITEM-01` e cobertura E2E com numeração descontínua (`mslookup.spec.ts`).

## LL-03 — Navegação alterando indevidamente o estado de revisão

- **Problema:** usar `Item anterior` / `Próximo item` durante a conferência marcava itens silenciosamente para revisão (`MARK_PENDING_REVISION`) ou interferia no status pendente.
- **Causa conhecida:** acoplamento inicial entre ação de avanço/retorno no fluxo e chamada de atualização de revisão.
- **Solução adotada:** navegação (`Item anterior`, `Próximo item`, salto exato e lista de itens) desacoplada de qualquer mutação no banco; mudança de status exige clique explícito em salvar decisão, limpar ou marcar revisão.
- **Medida preventiva:** regra `DR-NAV-01` e asserção dedicada em teste E2E de navegação sem alterar estado.

## LL-04 — Seleção de candidatos pouco intuitiva

- **Problema:** selecionar um candidato exigia expandir o card ou acionava ações que pareciam misturar inspeção e conclusão do item.
- **Causa conhecida:** ausência de controle direto no card recolhido e acoplamento visual entre escolher registro e avançar na fila.
- **Solução adotada:** seleção direta pelo indicador circular ou card recolhido salvando imediatamente via API no item atual, mantendo expansão, cópia do número e abertura do portal ANVISA como ações independentes.
- **Medida preventiva:** regra `DR-SEL-01` e testes unitários/E2E confirmando que expandir ou copiar não seleciona candidato.

## LL-05 — Importação externa com divergências comerciais (descrição e marca)

- **Problema:** na recuperação de Nova Ponte, planilhas externas apresentaram diferenças de descrição e marcas divergentes frente à proposta importada (itens `5`, `93`, `467` e `799`).
- **Causa conhecida:** negociação/ajuste comercial ocorrido fora do MSLookup antes da preparação da planilha final, sem canal estruturado para registrar a mudança de marca nem distinguir candidatos antigos.
- **Solução adotada:** prévia e resolução explícita em `ExternalImportService` e `ConferenceService.resolve_item_brand_divergence` (`skip`, `update_brand_and_apply`, `apply_keep_brand`), preservando `original_offered_brand`, gravando `brand_divergence_status` e sinalizando `candidates_brand_warning` para candidatos da marca anterior.
- **Medida preventiva:** bloqueio de reaproveitamento automático futuro quando `brand_divergence_status == "UNRESOLVED"`.

## LL-06 — Expressões administrativas de edital contaminando pesquisas

- **Problema:** prefixos como `(Exclusivo ME) -` (`80` itens com `0/80` acertos no `v1`), abreviações como `DESC.`, cláusulas de edital (`COTA RESERVADA`, `CATMAT`, `GMS`) e medidas coladas (`13x45mm`, `20ml`) impediam match FTS com os nomes da ANVISA.
- **Causa conhecida:** tokenizador inicial não removia blocos administrativos nem normalizava unidades coladas e substituía/descartava substantivos clínicos importantes.
- **Solução adotada:** pipeline `desc_norm_v2` em `src/utils/device_search_tokens.py` e extração de `TechnicalTraits` (esterilidade, cirúrgico, látex, pó, reusabilidade, calibre/dimensões).
- **Medida preventiva:** suíte dedicada `tests/unit/utils/device_search_v2_test.py` validando normalização de editais reais.

## LL-07 — Truncamento de candidatos no SQL antes do ranqueamento

- **Problema:** consultas amplas com mais de `50` registros compatíveis descartavam o registro correto antes do ranqueamento por relevância.
- **Causa conhecida:** `MedicalDevicesRepository.search` aplicava `ORDER BY MIN(commercial_name_normalized), registration_number LIMIT page_size` na query SQL antes de executar `_rank_group` em Python, além de `_rank_group` ignorar `query_tokens_override`.
- **Solução adotada:** ranqueamento e ordenação sobre os candidatos compatíveis antes da paginação em `MedicalDevicesRepository.search` e pipeline dedicado `search_conference_auto`.
- **Medida preventiva:** regra de não fatiar resultados antes da ordenação final e testes integrados em `device_search_v2_test.py`.

## LL-08 — Abandono prematuro da marca e consultas genéricas amplas

- **Problema:** no algoritmo `v1`, `211/559` itens descartavam a marca ofertada caindo em fallback de `1` termo genérico (`kit`, `coletor`, `luvas`), gerando até `10.697` candidatos ou falhando em variações gráficas (`SOFTAID` ↔ `SOFT+AID`, `GTECH` ↔ `G-TECH`).
- **Causa conhecida:** ausência de índice normalizado de vocabulário comercial das bases locais e fallback imediato que removia a restrição de marca antes de tentar variantes gráficas.
- **Solução adotada:** `BrandVocabIndex` com match exato (proteção para siglas curtas `len <= 3`), match compacto (`len >= 4`) e match aproximado controlado (`len >= 5`), associado às estratégias `brand_*` em `search_conference_auto`.
- **Medida preventiva:** verificação em `brand_vocab_cache_test.py` e proibição de queda genérica prematura sem esgotar sinais de marca.

## LL-09 — Invalidação insuficiente de caches em memória (`BrandVocabIndex`)

- **Problema:** cache indexado apenas por `id(bind)` e `(COUNT, MAX(id), MIN(id))` podia servir dados obsoletos após GC/reuso de endereço, `UPDATE` in-place preservando contagem/IDs ou inicialização concorrente duplicada.
- **Causa conhecida:** Python reutiliza `id()` de objetos coletados, contadores agregados não detectam alteração de conteúdo com mesmo range de `rowid` e ausência de lock por estado de engine.
- **Solução adotada:** `WeakKeyDictionary[Engine, _EngineCacheState]` + identidade do arquivo (`PRAGMA database_list main`), contador transacional `dataset_generations` alimentado por triggers SQLite, fallback de checksum, invalidação explícita pós-carga e double-checked locking por `build_lock`.
- **Medida preventiva:** testes específicos de mutação in-place e múltiplos bancos em `brand_vocab_cache_test.py`.

## LL-10 — Aliases empresariais ambíguos e siglas curtas

- **Problema:** abreviações legadas como `ems`, `nikkho`, `brace`, `sem` correspondem a múltiplas empresas com CNPJs distintos; siglas curtas (`jp`, `j.p.`, `sr`, `bd`) geram falsos positivos se expandidas por substring ou compactação irrestrita.
- **Causa conhecida:** dicionários informais de cotação usam nomes comerciais curtos compartilhados por grupos societários ou filiais diferentes.
- **Solução adotada:** `business_aliases` sem unicidade global, retorno explícito de múltiplos candidatos com `is_ambiguous = True` em `CommercialIdentityResolverService` sem escolha arbitrária e bloqueio de fallback compacto/substring para tokens com `len(norm) <= 3` ou `len(comp) <= 3`.
- **Medida preventiva:** regra `DR-KB-04`/`DR-KB-05` e testes obrigatórios para `jp`, `ems` e `nikkho`.

## LL-11 — Relacionamentos empresariais legados sem contexto ou alvo resolvido

- **Problema:** o campo `linked` de `sources/laboratories.json` (`81` entradas brutas) mistura vínculos sem natureza definida (`LEGACY_UNTYPED`), contém `2` razões sociais ausentes do próprio JSON (`FRESENIUS MEDICAL CARE LTDA` e `ABBOTT PRODUTOS PARA SAÚDE LTDA.`) e `11` diferenças nominais frente à ANVISA vigente.
- **Causa conhecida:** mapeamento legado construído empiricamente sem separação entre grupo econômico, distribuidor, razão social anterior ou titularidade oficial.
- **Solução adotada:** gravação isolada como `LEGACY_UNTYPED` + `UNVERIFIED` (permitindo `target_identity_id = NULL` com `unresolved_target_name`), proibição de expansão automática como empresas equivalentes e separação de vínculos oficiais `HOLDER_MANUFACTURER` (`OFFICIAL_MATCH`).
- **Medida preventiva:** regra `DR-KB-06` e validação automática contra alvos não resolvidos na importação.

## LL-12 — Limitações dos algoritmos e dados do projeto legado

- **Problema:** a investigação em `D:/projects/mslookup_legacy_knowledge` mostrou que heurísticas legadas aplicavam distância de edição/fuzzy na identificação de empresas e misturavam dados de medicamentos, apresentações e abreviações sem status de verificação oficial.
- **Causa conhecida:** foco do protótipo legado em flexibilizar busca textual de medicamentos sem camada normativa de identidade CNPJ.
- **Solução adotada:** na Fase 4A, `CommercialIdentityResolverService` **proíbe fuzzy matching para confirmação de identidade empresarial**, separa origem oficial ANVISA de `LEGACY_DICTIONARY` (`UNVERIFIED`) e mantém `pdf_db.json` e o parser farmacêutico fora desta etapa até modelagem dedicada na Fase 4B+.
- **Medida preventiva:** conferência por SHA-256 nas fontes externas, proibição de modificar `D:/projects/mslookup_legacy_knowledge` e exigência de aprovação antes de aproveitar catálogos adicionais.

## LL-13 — Risco de sobreajuste e contaminação de benchmarks

- **Problema:** usar o mesmo conjunto de itens diagnosticados (`Nova Ponte`) para calibrar e validar um algoritmo de pesquisa mascara falta de generalização e pode otimizar acidentalmente itens com marca divergente (`4` casos) ou registros ausentes na base local (`64/559` fora de `medical_devices`).
- **Causa conhecida:** disponibilidade de apenas uma planilha operacional real completa durante a Fase 1–3, já analisada na formulação das hipóteses.
- **Solução adotada:** preservação integral de `benchmark_inicial_nova_ponte.json`, particionamento via Union-Find sem vazamento em conjuntos disjuntos `dev` (`279`) e `eval` (`280`) (`splits_nova_ponte.json`), isolamento explícito dos `4` itens de marca divergente e registro integral das `31` regressões vs `142` recuperados sem rodadas adicionais de ajuste sobre o mesmo dataset.
- **Medida preventiva:** executar novos experimentos em leitura isolada e buscar novas amostras operacionais independentes para validação externa antes de promover alterações futuras no ranking.

## LL-14 — Truncamento oficial e divergência nominal entre fontes da ANVISA e legado

- **Problema:** na reconciliação de empresas entre `laboratories.json`, `drugs` e `medical_devices`, `15` CNPJs apresentaram diferença textual no nome empresarial (`13` entre `drugs` e `medical_devices`, e `2` entre legado e `drugs`).
- **Causa conhecida:** o CSV oficial `drugs` da ANVISA trunca a razão social em `registration_holder` após cerca de `63` caracteres do nome (`13` casos como `"GE HEALTHCARE DO BRASIL COMÉRCIO E SERVIÇOS PARA EQUIPAMENTOS M"` vs nome completo em `medical_devices`), enquanto diferenças legado vs ANVISA (`MYLAN` vs `VIATRIS`, `BRASTERAPICA EIRELI` vs `PHARMACEUTICA`) provêm de fonte legada não verificada sem comprovação cronológica. Além disso, a entrada duplicada do CNPJ `46179008000168` gerou colisão no alias `"brasterapica"` (`300` → `299`) e no auto-vínculo `EIRELI ↔ LTDA` (`81` → `80`).
- **Solução adotada:** distinguir `LEGACY_INDETERMINATE` (origem não oficial) e `OFFICIAL_VARIANT` (fontes oficiais concomitantes ou truncadas, preservando o nome completo em `LEGAL_NAME`) de `PREVIOUS_NAME` (apenas alteração temporal comprovada na mesma fonte ou curadoria confirmada), além de acumular origens consolidadas em `BusinessAliasEntity.source_reference` e `BusinessRelationshipEntity.evidence`.
- **Medida preventiva:** não rotular divergência entre fontes distintas como alteração histórica de razão social e manter testes de regressão em `commercial_knowledge_test.py`.

## LL-15 — Baixa sobreposição de dicionário farmacêutico legado sobre marcas de dispositivos médicos (Fase 4B)

- **Problema:** na avaliação experimental A/B/C/D sobre `559` itens de Nova Ponte, a ativação comercial resolveu apenas `8/559` itens no Experimento C/D (`JP`, `ROCHE`, `PHARLAB`) e `0/559` apenas com nomes oficiais (Experimento B), produzindo variação de `0.00 pp` em `Hit@1`..`Hit@50` e `MRR@50` (inclusive nos `31` registros perdidos do `v1` para `v2`).
- **Causa conhecida:** (1) `laboratories.json` (`112` empresas) cataloga essencialmente laboratórios de medicamentos; (2) na base de dispositivos médicos, marcas já presentes em `commercial_name`/`holder_name`/`manufacturer_name` (`97.37%` em `in_med_495`) já são cobertas pelo `BrandVocabIndex` do `v2`; e (3) em `26/31` das regressões `v1→v2`, a marca ofertada (`DESCARBOX`, `NUTRIEX`, etc.) não consta nos dados da ANVISA nem em catálogo externo independente de `commercial_brands` (sem usar decisões da própria Nova Ponte).
- **Solução adotada:** manter a integração implementada atrás da feature flag `MSLOOKUP_COMMERCIAL_INTEGRATION` **desativada por padrão (`False`)**, sem adicionar heurísticas especulativas nem vazar o benchmark.
- **Medida preventiva:** só recomendar ativação operacional para dispositivos após curadoria independente de `commercial_brands`/`brand_business_associations`, ou reutilizá-la diretamente no futuro módulo especializado de medicamentos.

## LL-16 — Substring irrestrito em buscas comerciais curtas e confusão entre encerramento histórico e desativação (Fase 4C)

- **Problema:** na homologação manual da Fase 4C, a busca por `"EMS"` retornou `179` identidades incluindo palavras contendo `"ems"` como `"SYSTEMS"`; além disso, a ausência de estado de vigência (`ENDED`) e de tipificação societária levou o operador a usar desativação (`is_active = False`) para registrar separações societárias historicamente verdadeiras (Sandoz/Novartis, Novartis/Alcon, Amgen/Bérgamo) e manter `LEGACY_UNTYPED` em revisões societárias.
- **Causa conhecida:** (1) `search_identities` aplicava `LIKE '%ems%'` sem proteção para siglas curtas (`<= 3` chars) nem ordenação por relevância; (2) `RelationshipType` possuía apenas `COMMERCIAL_REPRESENTATION`, `HOLDER_MANUFACTURER` e `LEGACY_UNTYPED`, sem modelo independente de natureza, evento pontual, vigência e abrangência de evidência.
- **Solução adotada:** (1) proteção por fronteira de palavra completa para termos curtos (`len(q_norm) <= 3`) e ordenação em 5 tiers (`CNPJ exato` → `Nome/alias exato` → `Normalizado exato` → `Palavras completas` → `Parcial complementar`), reduzindo `"EMS"` de `179` para `3` identidades legítimas; (2) evolução proporcional de `BusinessRelationshipEntity` com `ValidityStatus` (`UNKNOWN`/`ACTIVE`/`ENDED`), `EvidenceScope`, `is_event`/`event_date`, naturezas societárias/comerciais, suporte a múltiplos eventos entre as mesmas empresas, revisão recíproca com confirmação explícita e separação entre `end_relationship` (encerramento histórico) e `deactivate_relationship` (desativação por incorreção).
- **Medida preventiva:** manter testes específicos para busca curta (`EMS` vs `SYSTEMS`), separação `ENDED` vs `is_active=False` e preservação/reaplicação seletiva em `commercial_knowledge_routes_test.py`.

## LL-17 — Rollback acidental em `StaticPool` ao usar `inspect(session.get_bind())` em transação aberta (Fase 5A)

- **Problema:** nos testes iniciais em SQLite `:memory:` com `StaticPool`, mutações válidas seguidas de `session.flush()` eram revertidas antes do `commit()`, fazendo consultas subsequentes retornarem registros que acabavam de ser marcados com `is_active = False`.
- **Causa conhecida:** chamar `inspect(session.get_bind()).has_table(...)` dentro de uma transação aberta obtém uma conexão do `Engine`; quando o `StaticPool` compartilha uma única conexão SQLite em memória, o encerramento da conexão auxiliar pelo inspetor dispara `ROLLBACK` na conexão compartilhada da própria `Session`.
- **Solução adotada:** substituir verificações de schema em sessões ativas por `inspect(session.connection())`, reutilizando exatamente a conexão e transação correntes da `Session` sem abrir conexão secundária no pool.
- **Medida preventiva:** proibir `inspect(session.get_bind())` dentro de métodos transacionais que utilizam `Session` compartilhada e manter testes específicos de desativação lógica com `revaluate_against_official_bases` e `rollback` em `operational_memory_service_test.py`.

## LL-18 — Fidelidade de exportação (9 vs 13 dígitos), priorização comercial sem truncamento e linguagem operacional (Fase 6C)

- **Problema:** durante a homologação e verificação final da Fase 6C foram identificados quatro riscos operacionais: (1) `excel_proposal_service.py` exportava apenas `selected_registration_number` (9 dígitos) mesmo quando o operador escolhia explicitamente uma apresentação CMED de 13 dígitos (`selected_presentation_registration_number`); (2) consultas especializadas e conferências de medicamentos podiam ocultar laboratórios correspondentes atrás do fatiamento `limit`/`pageSize`; (3) evidências técnicas expunham enums internos (`UNVERIFIED`, `['...']`, `active_ingredient`, `via_administracao`), atributos não aplicáveis pareciam ausências do candidato e a ação `Consultar na Anvisa` ficava oculta antes da expansão; e (4) a derivação `REGISTRO[:9]` não possui norma oficial anexada no repositório.
- **Solução adotada:** (1) criação de `_resolve_exported_registration_identifier` exportando `selected_presentation_registration_number or selected_registration_number` como texto (`number_format="@"`); (2) priorização comercial (`select_candidates_with_commercial_priority` com pool `max(limit, 250)` quando há marca/laboratório e `pageSize = 50` em `MEDICATION`), preservando aliases legados/ambíguos em `POSSIBLE_COMMERCIAL_MATCH` sem atribuir certeza indevida; (3) adoção transversal de Revelação Progressiva com resumo compacto sem mesclar apresentações, `Consultar na Anvisa` sempre visível no cartão recolhido e linguagem natural em `pt-BR`; e (4) documentação explícita de `REGISTRO[:9]` como regra empírica validada sobre `26.634/26.635` linhas da CMED.
- **Medida preventiva:** manter asserção explícita em `pharmaceutical_phase6c_test.py` comparando o identificador exportado no `.xlsx` para apresentação escolhida vs registro base, e testes unitários/E2E cobrindo agrupamento comercial, humanização e acesso visível ao portal oficial.

## LL-19 — `KeyError: 'concentration_and_dose'` na busca farmacêutica e ambiguidade de contadores na homologação

- **Problema:** durante homologação da importação flexível sobre conferência real de medicamentos (`Teste`, `302` itens), `5` itens (`16`, `273`, `274`, `275`, `467`) falharam com `SEARCH_ERROR: 'concentration_and_dose'`, e o contador `1.316` avaliados gerou dúvida diante de `52` candidatos armazenados e `50` carregados na página inicial.
- **Causa conhecida:** (1) em `PharmaceuticalSearchService._score_candidate`, sempre que qualquer apresentação CMED de um candidato avaliado continha termo de acessório/dispositivo (ex.: `+ HASTE + AGULHA`, `+ AGULHA`), `PharmaceuticalComparatorService.compare` retornava precocemente apenas com `attributes["medication_nature"]` sem preencher `concentration_and_dose`, `pharmaceutical_form` etc., disparando `KeyError` antes mesmo da ordenação final; e (2) `total_found` armazenava `total_candidates_evaluated` (`1.316`), `stored_candidates` refletia o recorte pós-agrupamento comercial (`2` correspondentes + `50` outros = `52`), e a UI paginava `50` por padrão.
- **Solução adotada:** leitura defensiva de `cmp_res.attributes` em `_evaluate_single_presentation` preservando os pesos e critérios de ranqueamento, exposição opcional de `evaluated_count` e `retrieved_count` em `CandidateListResponseSchema`, carregamento inicial de `100` candidatos em `MEDICATION` e rotulagem explícita (`disponibilizados` · `avaliados na base local` · `recuperados no recorte inicial`).
- **Medida preventiva:** teste de regressão dedicado em `pharmaceutical_search_service_test.py` para apresentações CMED com `+ AGULHA`/acessórios e separação explícita dos contadores na UI.

## LL-20 — Lacunas de segurança na Memória Operacional, falso `NON_MEDICATION` em acessórios CMED e calibres Gauge

- **Problema:** diagnóstico isolado (`diagnosis_report.json`) revelou: (1) recomendação direta indevida para luvas cirúrgicas `8,5` vs `7,5` e para atributo crítico exigido no edital ausente em referência `OPERATIONAL_CONFIRMED`; (2) falsos conflitos entre `10,0 ml` vs `10 ml` e `70,0 mg` vs `70 mg`; (3) falha de recuperação em abreviações/aliases farmacêuticos (`AC.`, `COMP.`, `AAS`); (4) apresentações CMED com `+ HASTE + AGULHA` / `+ AGULHA` classificadas erroneamente como `NON_MEDICATION`; (5) risco de colisão dimensional entre calibre `20G`/`22G` e massa `20 g`; (6) necessidade de ler `canonical_name` (em vez de atributo inexistente) nas hipóteses ortográficas em `_extract_pharma_signals`; e (7) dois falsos conflitos de atadura em `diagnosis_report_post.json` (`ordem_palavras`: `1M. X CM 10 ESTICADO M 4,5` gerando `spec[m]:1!=1,4.5`, e `pontuacao_acento`: substituição de `,` por espaço em `4 5 m` gerando `spec[m]:1,5!=1,4.5`).
- **Solução adotada:** introdução do perfil de comparação versionado `op_mem_cmp_v2` (preservando `identity_key` e `technical_fingerprint` `op_mem_norm_v1`) com extração contextual de `nominal_sizes`, separação estrita de calibre `gauge` vs gramas (`_rewrite_gauge_before_lower`), canonicalização via `Decimal`, conversão dimensional restrita reutilizando `PharmaceuticalConversionService`, bloqueio explícito de `INSUFFICIENT_INFO`, presença não única (`NOT_CHECKED`/`PRESENT_AMBIGUOUS`/`ABSENT`) e `PHARMA_ORTHOGRAPHIC_HYPOTHESIS` sobre `can_direct_reuse`, ampliação de `_ACCESSORY_SPLIT_RE` para `haste`/`agulha(s)`/`sist aplic` e preservação da extração conservadora de `spec[cm]:`/`spec[m]:` nas ataduras para não mascarar dimensões reais (`15cm x 1,8m` vs `10cm x 1,8m`).
- **Medida preventiva:** manter suíte dedicada em `operational_memory_security_test.py` (cobrindo `Gauge`, `NOT_CHECKED`/`PRESENT_AMBIGUOUS`, `PHARMA_ORTHOGRAPHIC_HYPOTHESIS` e acessórios CMED), baseline preservado em `diagnosis_report.json` e documentação explícita da limitação sintática em separação decimal por espaço antes de qualquer alteração no parser dimensional.

## LL-21 — Falta de sincronização da lista lateral e exposição operacional de itens fora do escopo (`HO-01` / `HO-02`)

- **Problema:** durante homologação real do `Pregão Presencial 076/2026` de Nova Ponte (`516` itens importados, `477` em escopo), (1) a lista lateral não acompanhava o item atual ao avançar sequencialmente ou reabrir o painel (`HO-01`), e (2) o item original `12` (`is_quoted=0`, `selected_for_search=0`, não cotado) apareceu no fluxo sequencial após o item `11`, recebeu uma pesquisa individual (`ITEM_AUTO_RESEARCH`, `50` candidatos, sem decisão sanitária gravada) e expunha risco de registro sanitário indevido (`HO-02`).
- **Causa conhecida:** (1) ausência de sincronização condicional (`getBoundingClientRect` + `scrollIntoView({ block: "nearest" })`) na lista lateral de `ConferenceWorkspacePage.tsx`; (2) `ConferenceWorkspacePage.tsx` (`activeNavFilter="all"`, `navItems`, `sidebarItems`, `loadConferenceInitial`, contadores de progresso), `ConferencesRepository.find_next_pending_item_id`, `ConferenceService._validate_completion` e `set_item_decision`, `ConferenceSearchService.research_item` (e `start_batch_search` quando `item_ids` explícitos eram passados com `only_selected=True`) e `ExternalImportService.apply_external_import` não utilizavam `selected_for_search` como fronteira obrigatória de elegibilidade operacional.
- **Solução adotada:** implementadas no worktree isolado `fix/ho01-ho02-nav-scope`: (1) rolagem condicional da lista lateral ao mudar `currentItem.id` ou reabrir `sidebarOpen` sem deslocar itens já visíveis nem alterar filtros ativos silenciosamente; (2) filtro padrão `Em escopo` com abas `Fora do escopo` e `Todos`, navegação sequencial e `find_next_pending_item_id` restritos a `selected_for_search`, bloqueio HTTP `400` para decisões (`set_item_decision`) e pesquisas (`research_item`) em itens fora do escopo, `skipped_out_of_scope` em `ExternalImportService`, inclusão/exclusão explícita auditada (`UPDATE_SEARCH_SELECTION`), métricas aditivas `in_scope_*` / `out_of_scope_*` em `get_summary_counts` e banner inequívoco com ação explícita `Incluir no escopo de análise`.
- **Medida preventiva:** invariante `DR-SCOPE-01`, `DR-NAV-01` atualizada e suítes `tests/integration/api/ho01_ho02_scope_test.py` + `ConferenceWorkspacePage.test.tsx`.

## LL-22 — Diagnóstico de equivalência matemática aparente vs forma farmacêutica no caso real Ambroxol (`HO-03`, Item 27)

- **Problema:** no item `27` de `PP 076/2026` (`AMBROXOL, CLORIDRATO 15 MG/5 ML (SOLUÇÃO ORAL - FRASCO COM 120 ML)`, marca `TEUTO`), o candidato `103700312` (`3 MG/ML XPE CT FR PET AMB X 120 ML + CP MED`) exibia alerta de incompatibilidade técnica crítica, levantando suspeita de falha na equivalência matemática `15 mg/5 mL = 3 mg/mL`.
- **Causa conhecida:** a investigação sobre os dados reais armazenados comprovou que `PharmaceuticalConversionService` e `PharmaceuticalComparatorService` **já reconheciam** `3 mg/ml` e `15 mg/5 ml` como matematicamente equivalentes (`COMPATIBLE`), bem como `cloridrato de ambroxol`, `FRASCO` e `120 ml`. A única incompatibilidade real era **`Forma farmacêutica`: `SOLUCAO_ORAL` vs `XAROPE`**. A confusão operacional ocorreu porque a interface não explicava a equivalência (`3 mg/ml — equivalente a 15 mg/5 ml`) e apresentava alerta genérico sem apontar a forma farmacêutica.
- **Solução adotada:** no comparador existente (sem criar segundo motor), explicação compacta quando concentrações são matematicamente equivalentes com representação distinta (sem conversões redundantes quando idênticas); no cartão/drawer, exibição clara de `3 mg/ml — equivalente a 15 mg/5 ml` e alerta específico `Forma farmacêutica divergente (Xarope vs Solucao oral). Concentração equivalente.`, preservando integralmente a incompatibilidade de forma.
- **Medida preventiva:** `tests/unit/services/pharmaceutical_equivalence_ho03_test.py` cobrindo casos positivos (`15/5=3`, `250/5=50`, `300/3=100`, `0,5g=500mg`), idênticos e negativos (divergência de concentração, volume, associações, `UI` vs `mg`, `%` sem base, sais, vias e liberação).
