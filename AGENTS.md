# Governança para Agentes — MSLookup

Este arquivo define as diretrizes operacionais obrigatórias para qualquer sessão de análise, desenvolvimento ou documentação neste repositório. Evite duplicar detalhes já mantidos em [`docs/current/`](docs/current/04-ACTIVE_STATE.md).

---

## 1. Ordem de Leitura Obrigatória

No início de uma sessão ou antes de modificar o projeto, leia nesta ordem:

1. **`AGENTS.md`** (este documento)
2. [`docs/current/04-ACTIVE_STATE.md`](docs/current/04-ACTIVE_STATE.md) — estado atual, branch, bloqueios e próxima etapa
3. [`docs/current/01-DOMAIN_RULES.md`](docs/current/01-DOMAIN_RULES.md) — regras de domínio e invariantes (`DR-*`)
4. [`docs/current/02-ARCHITECTURE.md`](docs/current/02-ARCHITECTURE.md) — arquitetura implementada vs futura e fronteiras técnicas
5. [`docs/current/03-LESSONS_LEARNED.md`](docs/current/03-LESSONS_LEARNED.md) — problemas já diagnosticados e prevenções (`LL-*`)
6. **Sob demanda:** [`docs/CONTRATOS_API_FRONTEND.md`](docs/CONTRATOS_API_FRONTEND.md) (rotas/payloads HTTP) e [`docs/design/README.md`](docs/design/README.md) (regras visuais da UI).

**Uso seletivo do histórico:** não carregue [`docs/archive/`](docs/archive/README.md) integralmente por padrão; consulte-o apenas para auditoria de fases passadas ou métricas históricas específicas.

---

## 2. Hierarquia das Fontes Normativas e Conflitos

1. Instruções e aprovações explícitas do usuário na solicitação vigente.
2. `AGENTS.md` e [`docs/current/01-DOMAIN_RULES.md`](docs/current/01-DOMAIN_RULES.md) (regras marcadas `[APROVADA]`).
3. Contratos canônicos da API (`src/api/*_schemas.py`, OpenAPI em runtime e [`docs/CONTRATOS_API_FRONTEND.md`](docs/CONTRATOS_API_FRONTEND.md)).
4. [`docs/design/README.md`](docs/design/README.md) e estado principal de UI em `docs/design/conferencia-principal/screen.webp` (prevalecem sobre diretrizes antigas de `docs/design/DESIGN.md`).
5. [`docs/current/02-ARCHITECTURE.md`](docs/current/02-ARCHITECTURE.md), [`03-LESSONS_LEARNED.md`](docs/current/03-LESSONS_LEARNED.md) e [`04-ACTIVE_STATE.md`](docs/current/04-ACTIVE_STATE.md).
6. Código-fonte e testes vigentes (evidência do comportamento implementado).
7. [`docs/archive/`](docs/archive/README.md) e `README.md` (referência histórica/introducional; não sobrepõem `docs/current/`).

**Diante de conflitos:** nunca resolva conflitos de regra de negócio arbitrariamente nem invente regras para preencher lacunas. Registre a divergência explicitamente (documentando o trecho normativo vs comportamento do código/teste) e peça decisão ao usuário quando impactar comportamento funcional.

---

## 3. Limites de Domínio e Arquitetura

- Respeite integralmente as regras `DR-*` em [`docs/current/01-DOMAIN_RULES.md`](docs/current/01-DOMAIN_RULES.md).
- Mantenha separados os domínios e motores especializados de **medicamentos** e **dispositivos médicos**.
- Não acople o `mslookup` ao `sicphub` nem altere o ranqueamento de busca (`v2`) fora de experimento isolado explicitamente autorizado.
- Nunca altere o pacote externo somente-leitura `D:/projects/mslookup_legacy_knowledge` nem copie planilhas comerciais reais ou dicionários externos para o código versionado.
- Propostas marcadas como `[PROPOSTA NÃO APROVADA]` ou listadas como arquitetura futura em [`docs/current/02-ARCHITECTURE.md`](docs/current/02-ARCHITECTURE.md) não devem ser implementadas nem descritas como prontas sem autorização.

---

## 4. Dados Operacionais, Backups, Testes e Benchmarks

- **Banco operacional (`mslookup.db`):** confirme que a aplicação não está em uso ativo antes de qualquer manutenção; preserve todas as conferências operacionais, candidatos, importações externas e históricos. Não execute migrações, recargas ou scripts experimentais diretamente sobre `mslookup.db` sem autorização explícita.
- **Política de backups:** antes de qualquer operação de schema/manutenção autorizada no banco real, realize backup consistente via `sqlite3.Connection.backup()` em `raw_data/backups/` e valide `PRAGMA integrity_check` na origem e no backup.
- **Isolamento de testes:** execute testes automatizados exclusivamente em `sqlite:///:memory:` ou bancos temporários isolados (`tmp_path`, `frontend/e2e/.tmp/`).
- **Preservação de benchmarks:** benchmarks (`raw_data/fase1_diagnostico/benchmark_inicial_nova_ponte.json` e comparativos da Fase 3) devem rodar apenas em leitura sobre snapshots preservados; nunca sobrescreva o benchmark inicial.
- **Sigilo e versionamento (`.gitignore`):** nunca publique ou versione bancos `*.db` (`*-wal`/`*-shm`), backups, planilhas comerciais reais, bases brutas em `raw_data/`, resultados operacionais, arquivos `.env*` ou credenciais.

---

## 5. Autorizações e Política de Git

- **Branch de desenvolvimento:** `feat/medical-devices-conference`.
- **Commits, pushes e merges:** não realize `git commit`, `git push` ou `merge` (especialmente na `main`) sem autorização explícita do usuário para a etapa correspondente. Revise sempre os arquivos em stage antes de qualquer commit autorizado.
- **Escopo estrito:** não inicie fases subsequentes, refatorações fora de escopo ou novas funcionalidades sem solicitação expressa.

---

## 6. Política de Manutenção Documental

1. Cada regra possui uma fonte normativa principal; use links e referências cruzadas em vez de duplicar textos.
2. Mudanças de regra de negócio atualizam [`docs/current/01-DOMAIN_RULES.md`](docs/current/01-DOMAIN_RULES.md).
3. Mudanças estruturais ou de fluxo atualizam [`docs/current/02-ARCHITECTURE.md`](docs/current/02-ARCHITECTURE.md) (e [`docs/CONTRATOS_API_FRONTEND.md`](docs/CONTRATOS_API_FRONTEND.md) quando afetarem rotas HTTP/frontend).
4. Incidentes, regressões relevantes e prevenções atualizam [`docs/current/03-LESSONS_LEARNED.md`](docs/current/03-LESSONS_LEARNED.md).
5. Checkpoints, validações e transições de fase atualizam [`docs/current/04-ACTIVE_STATE.md`](docs/current/04-ACTIVE_STATE.md).
6. Propostas futuras nunca devem ser redigidas como comportamento implementado.
7. Divergências entre documentação, testes e código devem ser reportadas objetivamente.

---

## 7. Governança de Qualidade e Hooks de Commit

- **Verificações bloqueantes (`pre-commit` em [`.pre-commit-config.yaml`](.pre-commit-config.yaml)):**
  - Consistência e exportação de dependências via `poetry-check`, `poetry-lock`, `poetry-install`, `poetry-export` e `add-requirements` quando [`pyproject.toml`](pyproject.toml) ou `poetry.lock` forem alterados;
  - Formatação e ordenação de imports (`task lint`: `black --check --diff` e `isort --check --diff`) sobre o código Python versionado;
  - Erros efetivos de código Python (`pylint -rn -sn --errors-only --rcfile=.pylintrc`);
  - Execução da suíte automatizada (`task test`: `pytest -s -x --cov=src -vv`).
  - É proibido contornar falhas de hook com `git commit --no-verify`.
- **Verificações consultivas:**
  - O diagnóstico completo do Pylint (`poetry run task lint_full`, executando `pylint -rn -sn --rcfile=.pylintrc --load-plugins=pylint.extensions.docparams src tests`) avalia complexidade ciclomática, tamanho de módulos/métodos e convenções de docstrings sem bloquear commits quando não há erros (`E*`/`F*`).
- **Escopo dos arquivos analisados:**
  - Hooks e tarefas de qualidade (`task lint`, `pylint`, `pytest`) cobrem apenas código versionado do projeto (`src/`, `tests/`, `frontend/e2e/e2e_backend.py` e `run.py`), excluindo `raw_data/`, `backups/`, `frontend/e2e/.tmp/`, `frontend/node_modules/`, ambientes virtuais (`.venv/`, `venv/`) e `htmlcov/` ([`pyproject.toml`](pyproject.toml)). Scripts experimentais em `raw_data/` não devem ser modificados pelos hooks.
- **Atualização controlada dos hooks:**
  - `pre-commit-update` utiliza `stages: [manual]` e não roda automaticamente no `git commit`. Quando autorizada, a atualização deve ser acionada explicitamente com `poetry run pre-commit run pre-commit-update --hook-stage manual`, seguida de revisão de `git diff .pre-commit-config.yaml`.
- **Tratamento de falsos positivos:**
  - Não realizar supressão global de regras em `.pylintrc`. Falsos positivos comprovados, como `E1102 (not-callable)` em chamadas dinâmicas `sqlalchemy.sql.func.count(...)` (`_FunctionGenerator`), devem receber supressão estrita e delimitada (`# pylint: disable=not-callable` / `# pylint: enable=not-callable`) apenas no bloco específico, preservando `E1102` ativo no restante do repositório.
- **Dívidas técnicas estruturais conhecidas:**
  - Avisos de complexidade, tamanho de módulos/funções e duplicidade (`C0302`, `R0904`, `R0911`, `R0912`, `R0914`, `R0915`, `R0917`, `C0415`, `R0801`) em serviços consolidados (`conference_service.py`, `excel_import_analyzer.py`, `operational_memory_service.py`, `pharmaceutical_search_service.py`, `pharmaceutical_interpreter_service.py`, `create_tables.py`, `e2e_backend.py` e suítes extensas) permanecem registrados como passivo consultivo em [`docs/current/04-ACTIVE_STATE.md`](docs/current/04-ACTIVE_STATE.md), para endereçamento apenas em refatoração explicitamente autorizada.
