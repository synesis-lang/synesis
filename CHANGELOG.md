# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).


## [Unreleased]

### Added
- **`ITEM @ref AS label`** (SEP-0004): an optional ITEM label that identifies the ITEM within its source. The item
  id in the JSON (`corpus[].id`, `indices.triples[].source_item`) and in the OKF (anchors, links and the `item` of
  each relation) is the position of the ITEM (`smith2024_item0002`), so inserting an ITEM renumbers the ones after
  it. With an ITEM label the id is `smith2024.q7k2` and does not depend on the position. An ITEM label takes ASCII
  letters, digits, `-` and `_`, and starts with a letter or digit; case is ignored, as in the bibref. The same ITEM
  label on two ITEMs of one source is an error (E180), also across files. An ITEM without `AS` keeps the id it has
  today. AST: `ItemNode.label`. Diagnostic codes 180-184 are reserved for SEP-0004.

## [0.19.0] - 2026-12-21

Values of `ON BIBLIOGRAPHY` and `ON DATASET` fields now come only from outside (SEP-0005). Anyone whose project
writes such a value in a SOURCE block should read **Changed** first: that project stops compiling (E300).

### Changed (SEP-0005, accepted 2026-12-21) — a project that compiles today may stop compiling
- A field declared `ON BIBLIOGRAPHY` or `ON DATASET` takes its value **only** from the `.bib` entry or the
  TOML record. A value written for it in a SOURCE block is now **E300** (`ExternalFieldWritten`), at the line
  of the field, even when it equals the external value. Before, it was accepted silently, and most consumers
  preferred it to the external value (JSON `bibliography` and `dataset`, CSV, XLS, OKF), while the link
  step between projects preferred the external one.
- E079 and E085 are no longer satisfied by a value written in the SOURCE block.
- All consumers read external fields only from outside. In the JSON, a dataset field no longer appears in
  `bibliography`. A project that writes no external value gives the same diagnostics and outputs.
- Fix: delete the line; if the written value was the right one, put it in the `.bib` entry or the record.
- Diagnostic codes 300–304 are reserved for SEP-0005.

### Changed
- Two concepts with the same `description` containing `->` now get the W071 warning, as any other repeated
  description does. `compile --strict` fails on warnings, so a project in this situation stops passing.

### Fixed
- `->` in a text field still came out wrong in places that the 0.18.0 correction did not reach, with no error or
  warning. The exports got the internal form of the parser (`ChainNode(nodes=['Menu A', 'B'], ...`), in the JSON
  sometimes an object with `nodes` and `relations`, and in the CSV and XLSX of the ONTOLOGY sometimes a text
  with other spacing or without its line breaks. It affected ITEM fields named `quote`, `quotation`, `note(s)` or
  `memo(s)`; ONTOLOGY fields of type MEMO, QUOTATION or DATE; the ONTOLOGY `description` of any text type;
  `parent` and `is_a` of any type except CHAIN and CODE; and any text field in the OKF export and in
  `EXPORT ALPACA` with `MAP`. The text now comes out as
  written. The hierarchy that `parent` and `is_a` give by name does not change.
- A template with a syntax error was reported as **"Template not found"** (E064), although the file
  exists. It is now **E076** (file found but not readable), at the line and column of the error in
  the template. A missing template is still E064.
- `read_project(path).load()` raised `SynesisSyntaxError` when an included file (template or
  annotations) had a syntax error. It now returns the same diagnostic as `synesis compile` (E076, at
  the error's position), as `read_project` documents. `synesis.load()` on strings still raises.

## [0.18.0] - 2026-12-15

Annotation in phases (SEP-0003) and the correction of the values the compiler altered. Anyone who compiles
a project with a text field that starts with a digit should read **Changed** first.

### Added
- **`synesis compile --until-phase <name>`** (SEP-0003, accepted 2026-12-15): validates a project between annotation
  phases. A required field of a phase declared *after* `<name>` is not an error (E020 once per block)
  but one informational notice per phase and field (I168, with the block count). A value that is
  present is still validated, and every other rule is unchanged. Without the option nothing changes.
  The same parameter exists in `synesis.load(until_phase=...)` and `SynesisCompiler(until_phase=...)`.
  An unknown phase is E169. The result is marked as partial: the CLI prints a banner and the JSON gets
  `export_metadata.until_phase`; only the JSON is written under the option (any other export is E170,
  and the in-memory exports other than JSON raise `ValueError`). Diagnostic codes 168-179 are reserved
  for SEP-0003.
- AST: `ChainNode.written` / `ChainNode.as_text()` and `FieldEntry.written` keep the text of a value read
  as a chain or a code list when it was not written in the canonical form (`A->B`, `a,b ,c`), so a field
  that is not CHAIN/CODE gets its text back. Nothing is stored for the canonical form.

### Fixed
- **A value that starts with a digit was altered in the compiled output, without any warning.**
  `2.000 entrevistados` came out as `2.0entrevistados`, `0800-025-9666` as `800-025-9666`,
  `01/02/2026` as `1/02/2026`, and `2.50` / `007` as the numbers `2.5` / `7`. It affected
  every text field (QUOTATION, TEXT, MEMO...) in SOURCE and ITEM, so the evidence recorded by the
  researcher could differ from the compiled JSON, CSV, XLSX and Alpaca. The value now reaches the
  output exactly as written; a number is read as a number only where the declared type asks for
  one (SCALE, ORDERED). In 16 of the 58 reference projects the compiled output differs for this reason
  and only for this reason (a space restored after the number, or a number now exported as text).
- `->` in a field that is not CHAIN (`trecho: Menu A -> B.`) was read as a chain and rejected
  (E028). The field keeps the text as written; a CHAIN field is unchanged.
- A value that starts with `:` (`trecho: : starts like this`) or a number followed by `:`
  (`12:30 horas`) made the whole file unreadable. Both are now plain values, in a one-line value
  and in a continuation line. The grammar gains the `COLON_TEXT` terminal; `TEXT_LINE` is unchanged and
  the standalone parser was regenerated.
- A field named `code`/`codes` or `chain`/`chains` whose declared type is not CODE/CHAIN was
  split into a list or read as a chain by its NAME. The declared type now decides; the text is
  kept as written (including spacing, e.g. `a,b ,c`) and does not enter the code index.
- E033 (invalid character in an identifier) now explains that `#` starts a comment only on a line
  of its own, when the invalid character comes from a trailing `# comment` in a CODE field.

### Changed
- **Output change to expect (decided: the compiled value follows the declared type of the field).** A
  TEXT-like field (QUOTATION, TEXT, MEMO, DATE, TOPIC) written only with digits (`score: 2`, `period: 1954`,
  `ind: 001`) was exported as a JSON number, and `001` lost its zeros; it is now exported as text (`"2"`,
  `"1954"`, `"001"`), as its declared type says. CODE gives a list of texts, ENUMERATED gives text, and SCALE
  and ORDERED are still exported as numbers. Consumers that compare these values as numbers must read them
  as text. The same change reaches CSV and XLSX. The Alpaca export is unaffected on the reference projects.
  This is a defect correction, not a language change, and needs no SEP.
- Fields named `note`/`notes`/`memo`/`memos` keep their legacy list form in the JSON (text intact);
  only the value-shape errors above were corrected.
- Performance, measured on the largest annotation set of the reference projects with an editable build
  (3.8 MB of annotations, two alternating runs): compile time 5.7 s to 5.9 s (within the noise between runs),
  peak memory 433 MB to 457 MB (about +5.5%). The origin of the increase was not investigated.

## [0.17.1] - 2026-12-11

### Changed
- README, package description, keywords and `CITATION.cff` present Synesis as an open declarative
  language for knowledge produced by people or by AI (synesis-lang.org positioning). The README no
  longer lists REFI-QDA and DOCX, which the compiler does not export, nor the nonexistent
  `compile --output` option.

### Fixed
- Alpaca export with `MAP` of several fields (`synesis export`): text, memo, quotation and chain
  fields were written as `name:` followed by a line break, so the label stuck to the content
  wherever lines are joined (`chain:isca → ...`). Every field is now `name: content` on the same
  line; content of several lines continues on the next lines.

## [0.17.0] - 2026-12-09

### Added
- `synesis.read_project(path)` → `ProjectFiles`: reads a project from disk with the
  compiler's own rules (INCLUDE resolution, commented lines ignored, files with the
  same name in different folders kept apart, missing or unreadable INCLUDE reported as
  error). `ProjectFiles.load()` calls `synesis.load()` and merges the reading errors.
  It also loads `INCLUDE DATASET` (`ProjectFiles.dataset_index`, same errors as on disk)
  and reports an unreadable `.bib` as `UnreadableIncludedFile` (E076).
  Lets in-memory consumers (synesis-coder) load a project exactly as `synesis compile`.

### Changed
- `synesis.load()` now runs `validate_template`, as the disk compiler already did:
  template errors (e.g. E069) make `success=False` in memory too.
- In-memory exports (`to_json_dict`, `to_csv_tables`, `to_dataframe(s)`,
  `to_alpaca_pairs`, `to_okf_files`) require a compilation without errors: they return
  an empty result (and `to_dataframe` raises `ValueError`) when `success=False`.
  `linked_project` is still kept for the LSP.
- `load(bibliography_contents={})`: an empty dict now means "bibliography declared, no
  entries" and bibrefs are still checked (E001), as on disk; `None` still disables the check.
- `--diagnostics-json` keeps the path of files outside the project folder relative
  (`../shared/o.syno`) instead of reducing it to the file name.

### Fixed
- Test fixtures that compiled only because `load()` skipped template validation.
- `rdflib` added to the `dev` extra, so the SKOS tests no longer skip silently.

## [0.16.0] - 2026-11-23

### Added — EXPORT ALPACA com composição declarada (`MAP <campos> TO INSTRUCTION/INPUT/OUTPUT`)

- Um bloco `EXPORT ALPACA` pode declarar quais campos formam cada chave:

  ```
  EXPORT ALPACA mecanismo
      OUTPUT "saida/mecanismo.jsonl"
      INSTRUCTION Identifique a relação causal no trecho e como o texto a apresenta.
      MAP trecho TO INPUT
      MAP chain, estatuto, justificativa TO OUTPUT
  END EXPORT
  ```

  - O formato Alpaca não muda: as três chaves são strings.
  - **Unidade:** um BUNDLE no mapa define as linhas, uma por ocorrência. Os campos fora
    dele são contexto, repetido inteiro em cada linha, e nunca multiplicam linhas. Sem
    bundle, a unidade é uma linha por ITEM.
  - **Texto:** com um campo na chave, sai só o valor. Com vários, um bloco por campo,
    rotulado pelo nome, na ordem do `MAP`. A CHAIN entra com todas as triplas
    (`A → REL → B`).
  - **OUTPUT vazio** é avaliado sobre os valores, sem tamanho mínimo. Só a duplicata exata
    do trio é removida, e a remoção é contada.
- **Cartão do dataset** `<saída>.card.json`, sem data, gravado ao lado do JSONL. Registra:
  - composição, hashes do `.synp` e do template;
  - contagens (unidades, linhas, vazias, bundle ausente, duplicatas);
  - contagem por valor dos ENUMERATED/ORDERED do OUTPUT;
  - campos excluídos.
- **Diagnósticos do bloco (impedem só o artefato):**
  - `SYNESIS_E158`: OUTPUT ausente;
  - `SYNESIS_E159`: nenhuma ou duas origens de instrução;
  - `SYNESIS_E160`: campo inexistente, com sugestão;
  - `SYNESIS_E161`: campo repetido no mesmo alvo;
  - `SYNESIS_E162`: campo do OUTPUT também em INPUT ou INSTRUCTION (vazamento);
  - `SYNESIS_E163`: campos de dois bundles;
  - `SYNESIS_E164`: campo de ONTOLOGY, ou SOURCE com ON BIBLIOGRAPHY/ON DATASET, ainda não
    suportado;
  - `SYNESIS_E165`: alvo inválido, ou `FROM`.
- **Informativos (nunca impedem o artefato), nova base `ExportBlockNotice`:**
  - `SYNESIS_I166`: parceiro qualificador do bundle fora do mapa;
  - `SYNESIS_I167`: os pares embutidos descartam o qualificador de um bundle com CHAIN.
    É o caso do estatuto no UFG Phishing: 399 das 2.186 cadeias são exportadas como
    afirmação.
- `CompilationResult.to_alpaca(path, export=None)` aceita o bloco.
- **Sem `MAP` nem `INSTRUCTION`,** a saída é idêntica à anterior: o bloco sem mapa e
  `synesis compile --alpaca` mantêm os pares embutidos e o defeito acima, agora avisado.
  O `synesis-coder finetune --project` também continua com os pares embutidos.

### Changed — caminhos relativos à pasta do projeto em todas as saídas (C-3)

- JSON, CSV e XLS gravavam caminhos absolutos da máquina de quem compilou
  (`traceability.file`, localizações de template, campos, ontologia e, conforme a
  invocação, do projeto e dos includes). Agora todo caminho é relativo à pasta do
  `.synp`, com barras normais; arquivo fora dela (`INCLUDE SHARED`) sai com `../`.
  O JSON declara `export_metadata.paths_relative_to = "project_folder"`.
- **Mudança de contrato:** consumidores resolvem o caminho juntando a pasta do
  projeto (não a do JSON) com o valor. Duas cópias do mesmo projeto passam a gerar
  o mesmo JSON.

### Fixed — identificador SPDX da licença (L-1)

- `license` passa de `AGPL-3.0-only AND LicenseRef-Synesis-data-output-exception` para
  `LicenseRef-Synesis-AGPL-3.0-with-Data-Output-Exception`. Em SPDX, `AND` significa duas
  licenças cumulativas, não uma permissão adicional sobre a AGPL; uma exceção não
  cadastrada se representa por um único `LicenseRef` com o conjunto dos termos
  (`LICENSE` + `LICENSE.exception`). A licença em si não mudou. O `CITATION.cff` segue
  `AGPL-3.0-only` (o CFF só aceita a lista SPDX).


### Fixed — linhas de continuação descartadas em silêncio (C-1)

- `campo: valor` seguido de uma linha mais recuada compilava **sem** a
  continuação, sem erro nem aviso (0.13.4 a 0.15.0). O `SynesisTransformer` não
  tinha regra para o nó `continuation_block`, que chegava a `field_entry` como
  `Tree` e era ignorado. Agora texto, lista de códigos e cadeia continuados
  compilam inteiros, e a forma continuada equivale à forma em bloco
  (`campo:` sozinho, valor nas linhas abaixo).
- **Mudança de comportamento:** projetos com valores continuados passam a ter o
  texto completo no JSON, CSV, XLS e OKF. Em `case-studies`, só o `Basic` (o
  modelo do `synesis init`, 6 linhas) tinha valores assim; a documentação em
  português também os ensina.

### Fixed — `.syn`/`.syno` vazio ou só com comentários (C-2)

- Um arquivo de anotações ou de organizador vazio, ou só com comentários `#`,
  levantava `Unexpected token <EOF>`. Agora não declara nenhum bloco e não é
  erro: um projeto novo pode incluir um `.syno` vazio, e o `synesis-coder
  ontology` consegue criar a primeira ontologia. Template e projeto vazios
  continuam sendo erro.
- O tratamento fica só no caminho de erro (`compile_string`, leitura de
  anotações e de organizador no compilador, LSP); arquivos que compilavam seguem
  o mesmo caminho de antes. Nova função `lexer.is_blank_source`.

### Added — `synesis compile --diagnostics-json PATH` (C-4)

- Grava todos os diagnósticos em JSON (`format: synesis-diagnostics`, versão 1):
  severidade, código, arquivo, linha, coluna e mensagem, com contagens e o
  código de saída. É gravado **em toda saída**: projeto com erros, `--strict`
  bloqueando a exportação, template ausente, erro de sintaxe no `.synp` e falha
  inesperada. Caminhos relativos à pasta do projeto. Uma falha ao gravar o
  relatório não altera o código de saída.
- No passo de ligação (vários projetos) ainda não é suportado: avisa em vez de
  ignorar, como `--alpaca` e `--okf`.


## [0.15.0] - 2026-11-17

### Fixed — `GENERATED_AT` com `Z` no Python 3.10

- `datetime.fromisoformat` só aceita o sufixo `Z` a partir do 3.11: no 3.10,
  `GENERATED_AT 2026-11-16T00:00:00Z` virava erro de bloco EXPORT, e o OKF
  recusava o mesmo valor. O `Z` passa a valer como `+00:00` em toda versão.

### Fixed — JSON: campo ONTOLOGY vazio repetido em cada ITEM (teste real, 2026-11-17)

- O `data` de cada ITEM repete os campos SCOPE ONTOLOGY dos conceitos que o
  trecho menciona. Campo que nenhum desses conceitos preenche saía como `null`
  (ou lista de `null`) em todos os trechos — no Fraudes Digitais, quatro campos
  em 1.182 trechos. Agora só entra quando há algum valor; havendo, a lista fica
  inteira, alinhada aos códigos. Coerente com a seção `ontology`, que já omitia
  campo vazio. Quem lia com `.get()` não percebe a diferença.

### Fixed — publicação SKOS (revisão de 2026-11-17)

- `--publish` com `REGISTRY` ilegível (pasta, falha de leitura) é erro
  `SYNESIS_E152`: nada é gravado. No export local continua aviso.
- `OUTPUT` e `REGISTRY` no mesmo arquivo (inclusive por grafia equivalente ou
  link) são recusados antes de qualquer leitura ou escrita, com e sem
  `--publish`: erro `SYNESIS_E157`; o arquivo existente fica intacto.
- Mudar o `NAMESPACE` **não bloqueia** (decisão do usuário: o namespace é do
  pesquisador). IRIs do registro fora do namespace atual saem como aviso
  `SYNESIS_E156`, com quantos e exemplos, porque ficam fora da conferência.
- Verificador do SKOS sem fechamento transitivo: ciclos por busca em
  profundidade iterativa e S27 sob demanda, só para os pares `related`. Cadeia
  de 2.000 conceitos: 1,9 s e 129 MiB → 0,15 s e 1,9 MiB.
- Ciclo hierárquico passa a ser apresentado como **regra do Synesis**, não
  condição do SKOS (que admite ciclos, §8.6.8): `Integrity: OK (SKOS S9, S13,
  S14, S27, S37; Synesis rule: acyclic broader)`. A proibição continua.

### Changed — relatório do `synesis export` e perfil sem "ontology"

- Cada bloco EXPORT vira uma seção: `Exporting SKOS: <nome> (<arquivo>:<linha>)`,
  `✔ Wrote <arquivo> (<n> triples)`, métricas do modelo, **tabela de
  mapeamento** (`SOURCE TARGET PAIRS SUPPORTED ACCEPTED DROPPED`, com motivos
  curtos: `below MIN_SOURCES`, `same hierarchy`…), validação e perfil.
- Avisos do bloco agrupados por tipo, sem repetir caminho e linha
  (`ExportBlockError.cli_group()`); avisos idênticos aos de um bloco anterior
  viram uma linha de referência ("same 4 as in `corroborado`"). Avisos do
  projeto continuam com arquivo:linha.
- Cores por papel, a mesma paleta da ajuda (`_PALETTE` no `cli.py`), no `export`
  e no resumo/perfil do `compile`: títulos de seção em amarelo negrito, nome do
  bloco e OK em verde, totais em negrito, perfis e identificadores em ciano,
  descartes e avisos em amarelo, violações em vermelho, caminhos e notas em
  cinza. Sem terminal (redirecionado, CI), o texto sai puro.
- Perfil conceitual: `Lightweight ontology` passa a **`Multi-relation
  taxonomy`** (mais de uma espécie de hierarquia), no `compile` e no `export`.
  SKOS é um sistema de organização do conhecimento, não uma ontologia OWL; o
  termo fica reservado para uma exportação OWL. Os demais rótulos não mudam.

### Added — verificação do SKOS antes de gravar (validação VocBench de 2026-11-17)

- `synesis export` confere o grafo SKOS gerado antes de gravar
  (`synesis/exporters/skos_check.py`, sem dependência nova). **Integridade**
  (S9, S13, S14, S27, S37 e ciclo de `broader`): violação é erro `SYNESIS_E154`
  e o arquivo não é gravado. **Qualidade editorial** (recurso sem `prefLabel`,
  rótulo sem idioma, conceito sem esquema, conceito sem posição nem topo,
  esquema sem topo — os grupos do ICV do VocBench): aviso agregado
  `SYNESIS_E155`, arquivo gravado. O relatório do terminal mostra as duas linhas.
- O esquema principal ganha `skos:prefLabel` no idioma do EXPORT (nome do
  `title` do METADATA quando existe; senão, o do PROJECT), além do
  `dcterms:title`.
- Os valores de campos ENUMERATED/ORDERED são topos do seu esquema
  (`topConceptOf`/`hasTopConcept`); a ordem do ORDERED fica em `skos:notation` e
  não vira `broader`. No `ufg-fraudes` (Phishing): +33 triplas, nenhuma perdida;
  os 16 conceitos sem posição, o esquema sem topo e o recurso sem rótulo que o
  VocBench apontou deixam de existir.

### Fixed — avaliação de 2026-11-17 (R5)

- `synesis export --publish`: um IRI do `REGISTRY` sem bloco nem `USE` que o
  substitua passa a ser **erro** (E153) — nem o artefato nem o registro são
  gravados; a publicação promete que um IRI publicado nunca some. O export
  local continua tolerante (E153 aviso, arquivo gravado).
- Mensagens curtas que tinham ficado em português (ciclo de hierarquia E118,
  duas espécies, formatos inválidos, colisão de fases, colapso por USE, abas
  do workbook unificado) passam a inglês.

### Changed — saída do compilador em inglês, com o vocabulário do modelo organizador

- `synesis compile`: etapas `Reading project and template`, `Loading
  organizing model`, `Parsing annotations`, `Validating`, `Linking`; tagline
  "Compile your knowledge."; ajuda: "Declarative compiler for knowledge
  models."
- `--stats`: `Compilation Summary` com `Model entries` (blocos ONTOLOGY,
  separados em conceitos e preteridos de USE) e `Active codes` (conceitos
  citados nas anotações, CODE e CHAIN, pela identidade resolvida). A linha
  `Codes` anterior repetia a contagem de blocos.
- `Structural Profile` em inglês, alinhado, com a nota ao fim; o relatório do
  `EXPORT SKOS` usa o mesmo vocabulário (`Terminological … | Conceptual …`).
- O perfil diz de quem é: `Organizing model:` descreve o `.syno`, e cada
  `EXPORT SKOS` ganha a sua linha com o perfil do artefato que gera (o `MAP
  RELATIONS` pode torná-lo taxonomia, ontologia leve ou tesauro enquanto o
  `.syno` é lista plana). Sem blocos ONTOLOGY: `Organizing model: none`;
  códigos citados sem conceito entram na contagem ("N codes without concept").
- Licença no banner corrigida: o pacote é AGPL-3.0-only WITH
  Synesis-data-output-exception (o texto ainda dizia MIT).
- Diagnósticos e mensagens de erro continuam em português.

### Added — `ROLE USE`: consolidação de conceitos (etapa U)

- Um campo `CODE` com `ROLE USE` (um por template, valor único) marca o bloco
  **preterido**; o valor é o conceito que vale (Spec_USE_Etapa_U.md).
- A forma escrita não muda (`.syn`, `corpus`, triplas com proveniência); a
  **projeção analítica** é resolvida: `code_usage`, `frequency`,
  `source_count`, `code_frequency` e `indices.subtree` contam o preterido no
  alvo (um ITEM que cita os dois conta uma vez). Hierarquia e fundamentação
  sobre identidades resolvidas. `LinkedProject.aliases`; no JSON,
  `indices.aliases` (só quando há `USE`).
- O bloco preterido dispensa os REQUIRED do ONTOLOGY e não entra no perfil
  estrutural nem em `UngroundedConcept`.
- SKOS: o preterido não é conceito; o nome vira rótulo do alvo
  (`ALIAS_LABEL HIDDEN|ALTERNATIVE`, padrão HIDDEN). **C7** (política de
  IRIs): o IRI vem do `NAMESPACE` do projeto; `REGISTRY "arquivo"` guarda os
  IRIs publicados, e `synesis export --publish` os acrescenta. Um preterido
  com IRI publicado sai como obsoleto (`owl:deprecated`,
  `dcterms:isReplacedBy`). Pares de `MAP RELATIONS` resolvidos; o que colapsa
  vai ao relatório ("colapsa após USE").
- OKF: o preterido não tem página; links e menções vão ao alvo, que lista o
  nome em `synesis.aliases`. ALPACA não gera registro para o preterido.
- Diagnósticos: `E145` UseSelf, `E146` UseChain, `E147` UseMultipleTargets,
  `E148` AliasWithContent, `E149` HierarchyCollapsedByUse; do EXPORT: `E150`
  UnknownAliasLabel, `E151` AliasLabelCollision, `E152` RegistryNotFound,
  `E153` PublishedIriWithoutBlock.
- Tipos: os erros de mypy introduzidos nas etapas 1–8 foram corrigidos (261
  contra 262 no `main`).

### Added — bloco `PHASE` no `.synp` (etapa B1)

- `PHASE ANNOTATIONS|ONTOLOGY <nome>` com `FIELDS`, `INPUT`, `RULES` e, só em
  ONTOLOGY, `OUTPUT "<arquivo.syno>"`: o plano de produção dos campos pelo
  synesis-coder. O compilador só valida o plano; nunca executa uma fase, e as
  fases não entram no JSON.
- Diagnósticos: `SYNESIS_E133` propriedade desconhecida (ou `OUTPUT` fora de
  ONTOLOGY), `E134` propriedade repetida, `E135` lista vazia ou fase sem
  `FIELDS`, `E136` campo fora do template, `E137` campo em duas fases, `E138`
  escopo do campo diferente do da fase, `E139` (aviso) `INPUT` produzido só por
  uma fase posterior (um campo que nenhuma fase produz vem dos dados
  existentes), `E140` BUNDLE dividido entre fases, `E141` (aviso) campo
  REQUIRED sem fase, só nos escopos que o plano cobre (sem `PHASE
  ANNOTATIONS`, SOURCE e ITEM ficam de fora; os `ON BIBLIOGRAPHY`/`ON
  DATASET` não contam), `E142`
  destino ambíguo sem `OUTPUT`, `E143` `OUTPUT` que não é `.syno` local citado
  como arquivo, `E144` nomes que viram a mesma variável de ambiente.
- `PhaseNode.env_key`: o nome da fase na variável `SYNESIS_CODER_PHASE_<NOME>_*`.

### Added — `EXPORT SKOS` e `MAP RELATIONS` (etapa A3)

- **`EXPORT SKOS`** gera o princípio organizador como SKOS (Turtle) pelos papéis
  do template: rótulos (`prefLabel`, `altLabel`, `hiddenLabel`; sem `LABEL
  PREFERRED`, o nome do bloco com `_` trocado por espaço), notas
  (`definition`, `scopeNote`, `example`, `syn:counterExample`), hierarquia
  (`broader`/`narrower` mais a especialização ISO 25964 de cada espécie),
  conceitos de topo, `TOPIC` como `skos:Collection` (nunca em `broader`) e
  `ENUMERATED`/`ORDERED` como esquemas próprios. Propriedades: `OUTPUT`,
  `NAMESPACE`, `LANGUAGE` (obrigatórias), `GENERATED_AT`, `MIN_SOURCES`.
- **`MAP RELATIONS <relações> [FROM <campo>] TO HIERARCHY KIND|PART|INSTANCE|RELATED`**
  lê relações da CHAIN como hierarquia ou associação SÓ neste arquivo (visão de
  artefato): JSON, LSP, painéis e grafo continuam lendo só o `.syno`. Entra o par
  afirmado por pelo menos `MIN_SOURCES` fontes distintas (recorrência, não
  validade). O `.syno` prevalece, também na espécie: cai, e vai para o
  relatório, o par mapeado sem bloco, reflexivo, já declarado, com outra espécie,
  invertido, que formaria ciclo ou, em `RELATED`, na mesma linha hierárquica.
- **Mesma entrada, mesmos bytes**: recursos ordenados por IRI, propriedades em
  ordem fixa, sem data sem `GENERATED_AT`. Escrita direta, sem dependência nova.
- Relatório no terminal: triplas, conceitos, topo, coleções, esquemas, relações
  por espécie (do `.syno` e mapeadas), cada `MAP RELATIONS` com pares
  encontrados, com suporte, aceitos e caídos por motivo, rótulos derivados,
  campos não exportados e o perfil do artefato.
- Diagnósticos novos: `SYNESIS_E122` relação desconhecida, `E123` relação em
  vários campos CHAIN sem `FROM`, `E124` alvo não aceito, `E125` relação mapeada
  duas vezes, `E126` `MIN_SOURCES`, `E127` `NAMESPACE`, `E128` `LANGUAGE`,
  `E129` rótulo derivado igual ao de outro conceito, `E130` rótulo derivado
  igual a um rótulo alternativo do mesmo conceito (SKOS S13), `E131` IRI
  repetido, `E132` (aviso) grafias de `TOPIC` unidas numa coleção. Com erro, o
  arquivo SKOS não é gravado.
- Verificação: releitura com rdflib e as condições SKOS S9, S13, S14, S27 e
  S37; no piloto do Phishing, `MIN_SOURCES 1` dá 55 pares hierárquicos (39
  `TIPO_DE`, 16 `PARTE_DE`) e `MIN_SOURCES 2` dá 7.

### Added — `ROLE`: função dos campos do ONTOLOGY (etapas A2a–A2c)

Verificação: retrato dos 61 `.synp` dos estudos de caso antes e depois
(diagnósticos completos e hash por seção do JSON): projetos sem `ROLE` saem
idênticos, salvo `version` do JSON (3.1).

- **`ROLE <FAMÍLIA> [<ESPÉCIE>]` no FIELD**, só em `SCOPE ONTOLOGY`. Catálogo:
  `LABEL PREFERRED|ALTERNATIVE|HIDDEN` (TEXT), `NOTE DEFINITION|USAGE|EXAMPLE|
  COUNTEREXAMPLE` (TEXT), `HIERARCHY KIND|PART|INSTANCE` (CODE). `USE` e
  `DIVISION` são reservados. O papel vai para `template.field_specs.<campo>.role`
  só quando declarado.
- **Valor do ONTOLOGY lido pelo tipo declarado, com ou sem `ROLE`.** Um TEXT com
  `->` é texto (antes, erro de compilação); um CODE é lista de conceitos
  declarados; um campo `LABEL` é lista de termos. A leitura é uma projeção das
  ocorrências, calculada antes da validação e usada pelos três caminhos que
  validam ONTOLOGY (compilação em disco, `synesis.load`, adaptador do LSP), sem
  alterar o nó parseado (resultado igual em compilações sucessivas).
- **`NOTE DEFINITION` é a definição** (`description` do conceito no JSON, CSV,
  XLS e OKF); a rota pelo nome `description` vale só em templates sem o papel.
- **Hierarquia adotada pelo projeto**: relações por espécie, índice inverso
  pai → filhos e fechamento sob demanda; as três espécies são hierarquia.
- **JSON 3.1**: `indices.relations` (`{"KIND": [[filho, pai]], ...}`) e
  `indices.subtree` (filhos, descendentes, ITEMs próprios e da subárvore por
  UNIÃO, fundamentação), só em templates com papel `HIERARCHY`.
- **Sugestão do E004 por rótulo**: um código igual a um termo `LABEL
  ALTERNATIVE`/`HIDDEN` recebe como sugestão o conceito dono do rótulo.
- **Perfil estrutural** na CLI, sempre que o template declara `ROLE` (e com
  `--stats` em qualquer projeto).
- **Identidade com NFC**: `normalize_code` aplica a normalização Unicode NFC e é
  o único normalizador (o exportador JSON passa a delegar a ele).
- Diagnósticos novos: `SYNESIS_E101` conceito sem bloco num CODE do ONTOLOGY,
  `E102` item vazio, `E103` colisão de identidade (NFC), `E104`–`E112` papéis no
  template (papel desconhecido, reservado, sem espécie, tipo incompatível, fora
  do ONTOLOGY, repetido, único em dois campos, HIERARCHY obrigatório, nome de
  campo reservado), `E113`–`E119` rótulos e hierarquia (dois rótulos
  preferidos, termo em duas espécies, rótulo em dois conceitos, rótulo igual a
  outro conceito, autorreferência, ciclo, par em duas espécies), `E120` (aviso)
  conceito sem menção nem descendente mencionado, `E121` (aviso) hierarquia pela
  rota de nome `parent`/`is_a`.

### Changed

- Um CODE do escopo ONTOLOGY passa de texto cru a lista validada em qualquer
  template. Nenhum dos 60 templates dos estudos de caso tem um.

Blocos `QUESTIONS` e `EXPORT` no `.synp` e o comando `synesis export`
(etapas Q e A1 do plano ROLE/EXPORT). Verificação: os 61 `.synp` dos estudos de
caso compilados com o `main` e com esta versão; diagnósticos e JSON (sem o
`timestamp`) idênticos em todos.

### Added

- **`QUESTIONS` … `END QUESTIONS`: questões de competência do projeto.** Uma por
  linha recuada, `Q1: texto`, no molde de `METADATA`. Vão para o JSON em
  `project.questions` (`[{"id", "text"}]`), só quando o bloco existe; um projeto
  sem o bloco gera o mesmo JSON. Comentário recuado (`# ...`) não é questão.
  - Novos erros: `SYNESIS_E091` (linha sem identificador), `SYNESIS_E092`
    (questão sem texto), `SYNESIS_E093` (identificador repetido, sem distinguir
    caixa).
- **`EXPORT <FORMATO> [nome]` … `END EXPORT`: artefatos declarados no projeto.**
  Formatos: `JSON`, `CSV`, `XLS`, `ALPACA` e `OKF`; propriedades `OUTPUT`
  (obrigatória) e `GENERATED_AT` (JSON e OKF). A linha `MAP … TO …` já é
  reconhecida, mas nenhum formato desta versão a aceita.
  - Erros locais ao bloco, que na compilação aparecem como avisos:
    `SYNESIS_E094` (formato desconhecido ou ainda não disponível, como SKOS),
    `SYNESIS_E095` (propriedade desconhecida), `SYNESIS_E096` (falta `OUTPUT`),
    `SYNESIS_E097` (propriedade repetida), `SYNESIS_E098` (blocos do mesmo
    formato sem nome, nome repetido ou igual a um formato), `SYNESIS_E099`
    (`MAP` não aceito), `SYNESIS_E100` (`GENERATED_AT` sem fuso).
- **`synesis export projeto.synp [formato|nome]`.** Compila uma vez e roda os
  blocos `EXPORT`, todos ou só os escolhidos. Um erro do projeto impede todos os
  blocos (salvo `--force`); um erro de um bloco impede só aquele. `OUTPUT`
  relativo parte da pasta do `.synp`. O conteúdo é o mesmo das flags de
  `synesis compile`.
- **JSON: `generated_at`.** `build_json_payload` e `export_json` aceitam
  `generated_at=`; com ele, `export_metadata.timestamp` é fixo e a mesma entrada
  gera o mesmo arquivo.

### Notes

- Como os demais itens do `PROJECT`, os blocos novos seguem a indentação dos
  vizinhos: o projeto todo na coluna 0 ou todo recuado. Misturar é erro de
  sintaxe, como já acontecia com `DESCRIPTION`.
- Um bloco `EXPORT` sintaticamente quebrado impede o parse do `.synp` inteiro;
  só erros de validação de um bloco já lido são locais.


## [0.14.0] - 2026-11-16

Valor de campo por ocorrência. Os nós guardavam os valores fundidos por nome,
e o linker os reinterpretava estendendo a lista do transformer. Por isso um
CODE de nome livre repetido no mesmo ITEM (o padrão BUNDLE) saía duplicado, e a
duplicação crescia a cada recompilação no mesmo processo.

Verificação: os 51 `.synp` dos estudos de caso, compilados antes e depois nos
dois modos de `check_codes`.
- Diagnósticos, estatísticas e bibliografia saíram idênticos nos 51.
- JSON, CSV, XLS e Alpaca saíram idênticos em 47.
- Mudam 4, e só pelas correções abaixo:
  - Erica, nos dois `.synp`, e Projeto_Davi: só a remoção das duplicatas;
  - `posts`: só a tabela `chains` do CSV/XLS.

### Added

- **Exportação OKF v0.2 (experimental): `synesis compile projeto.synp --okf pasta/`.**
  Gera um bundle [OKF](https://github.com/GoogleCloudPlatform/open-knowledge-format):
  uma pasta de Markdown com frontmatter YAML, que um agente de IA lê
  navegando, sem servidor.
  - Conteúdo do bundle:
    - `index.md` na raiz;
    - `codebook.md` com o template;
    - `concepts/`, um por ONTOLOGY;
    - `codes/`, para códigos sem conceito, com `status: draft`;
    - `topics/<campo>/`, para valores TOPIC de qualquer escopo;
    - `sources/`, um por SOURCE, com cada ITEM numa seção com âncora.
  - **Tudo vem do template.** Os campos aparecem na ordem do `.synt` e são
    renderizados pelo tipo, em qualquer escopo. Os valores são lidos **por
    ocorrência**, e o k-ésimo par de um BUNDLE junta a k-ésima ocorrência de
    cada membro. Cada CHAIN segue o modo do próprio campo.
  - **Proveniência:** `sources[].id` = bibref, com um rodapé por evidência.
    `generated.by` = `synesis/<versão>`.
  - **Valores sempre como texto literal.** O escape vale só onde o CommonMark
    criaria estrutura: nenhum valor vira cabeçalho, lista, link, rodapé, HTML ou
    tabela, e a prosa continua legível no arquivo cru.
  - **Mesma entrada, mesmos bytes.** `generated.at` só entra com
    `--okf-generated-at ISO` (com fuso).
  - **Fica de fora de propósito:**
    - `verified`, porque o Synesis não registra quem revisou;
    - marcar uma relação como hierarquia, porque IS_A é uma decisão de
      linguagem em aberto.
  - A pasta de destino precisa estar vazia. A CLI segue a regra dos outros
    formatos: não exporta projeto com erro, salvo com `--force`. No passo de
    linkagem (vários projetos), `--okf` avisa e não gera nada.
  - Na API: `CompilationResult.to_okf(pasta, generated_at=None)`,
    `MemoryCompilationResult.to_okf_files(generated_at=None)` e
    `synesis.exporters.build_okf_bundle(...)`. Não há dependência de execução
    nova; os testes usam `pyyaml` e `markdown-it-py`, do extra `dev`.
- **`FieldEntry` e `entries`.** `SourceNode`, `ItemNode` e `OntologyNode` passam
  a ter `entries`: a lista ordenada das ocorrências escritas, cada uma com nome,
  valor, localização e linhas brutas. Os atributos de sempre (`fields`,
  `extra_fields`, `quote`, `notes`...) não mudam de forma.
- **`synesis.semantic.occurrences`.**
  - `field_occurrences(node, nome, template)` devolve um valor **por
    ocorrência**, pelo tipo. CODE vira a lista de códigos daquela ocorrência,
    em qualquer escopo; CHAIN vira `ChainNode`. É a leitura que preserva a
    fronteira das ocorrências e o pareamento de BUNDLE.
  - `item_field_value(item, nome)` e `ontology_field_value(ontologia, nome)`
    leem pelo nome declarado.
  - `item_chains(item, template, ...)` devolve as cadeias de todo campo CHAIN,
    cada uma com o modo do seu campo. O linker e o JSON usam essa mesma regra.

### Fixed

- **CODE de nome livre duplicado.** Com `rotulos` escrito duas vezes no ITEM,
  `X, Y` + `Z` saía como `['X, Y', 'Z', 'X', 'Y', 'Z']`. Agora sai
  `['X', 'Y', 'Z']`.
  - O `code_frequency` também inflava: no Erica, `dinamica` foi de 409 para 320
    (−89 em 38 ITEMs); no Projeto_Davi, `ordem_2a` foi de 59.548 para 30.161
    (−29.387 em 9.303 ITEMs).
  - Os campos da ontologia que o JSON anexa a cada código do ITEM tinham
    valores a mais pelo mesmo motivo.
- **A recompilação no mesmo processo mudava o resultado.** O `parse_cache`
  devolve os mesmos nós, e o linker os modificava no lugar. A cada compilação,
  até um CODE escrito uma só vez ganhava mais uma cópia. O LSP é exatamente o
  caso de recompilação no mesmo processo.
  - Antes: 6 dos 51 projetos davam um JSON diferente na segunda compilação.
    Agora: nenhum.
  - O linker agora reconstrói o valor das ocorrências, de forma idempotente, e o
    validador lê as ocorrências, e não o que o linker já reinterpretou.
- **`note` e `memo` no mesmo ITEM recebiam os valores um do outro.** Os dois iam
  para `item.notes`. O acessor agora lê o nome exato. O atributo fundido só
  responde por um nome que não foi escrito, como antes.
- **`quote` escrito duas vezes guardava só a última ocorrência.** O acessor
  agora devolve as duas, como já fazia com um campo de nome livre.
  `item.quote` mantém o comportamento antigo.
- **JSON: CHAIN lido pelo tipo e no modo do próprio campo.** `_build_item_data`,
  `_build_triples_index` e `_build_chain_usage` usavam um indicador de relação
  global e só `item.chains`, ou seja, os campos chamados `chain`/`chains`.
  - Num template com um CHAIN qualificado e outro simples, a cadeia simples
    `Gama -> Delta -> Eps` virava a tripla `{from: Gama, relation: Delta, to: Eps}`.
  - Cadeias de nome livre ficavam fora de `indices.triples`, `frequency`,
    `source_count` e `code_frequency`.
  - Agora o JSON usa a mesma regra do linker (`occurrences.item_chains`). Nos 51
    projetos dos estudos de caso, o JSON sai idêntico: nenhum combina esses
    casos.
  - A frequência de um conceito usado em CHAIN conta **uma vez por ocorrência
    na tripla**, não por ITEM. O nó do meio de `A -> B -> C` conta 2. É a regra
    de antes, agora fixada em teste.
- **CSV e XLS: CHAIN lido pelo tipo e no modo do próprio campo.** A tabela e a
  planilha `chains` nem consultavam o template. Decidiam se a cadeia era
  qualificada pela contagem de elementos (ímpar ≥ 3) e liam só `item.chains`.
  - Uma cadeia simples de 3 elementos (`A -> B -> C`) virava a tripla
    `{A, relação B, C}`.
  - Uma cadeia de 2 elementos sumia.
  - No `posts` (Quinto_Andar), a tabela tinha 1 linha errada e agora tem as 3
    triplas corretas, iguais às do linker.
  - Agora CSV e XLS usam `occurrences.item_chains`. Sem template, a heurística
    continua como padrão do modo legado.
- **CHAIN de ONTOLOGY chamada `is_a`/`parent` sumia das exportações tabulares.**
  - O transformer a desvia por nome para `parent_chains`, e o acessor dos
    exportadores (`_get_ontology_field_value`) devolvia vazio. O CSV, o XLS e o
    Alpaca recebiam a coluna em branco.
  - Agora o campo volta pelo nome declarado, como qualquer outro.
  - O acesso não atribui sentido: o `hierarchy` continua formado só pelos nomes
    `parent`/`parents`/`is_a`/`isa`. Qual campo significa IS_A é decisão de
    linguagem, ainda em aberto.


## [0.13.4] - 2026-10-14

Compilação de projetos grandes muito mais rápida, e códigos sem conceito na
ontologia passam a ser resumidos numa linha. No face85 (2.409 fontes, 13.924
ITEMs, 3.338 códigos in vivo sem ontologia), o `synesis compile` caiu de ~400 s
para **4,2 s**; com `--check-codes`, 18,8 s.

Verificação: os 50 projetos dos estudos de caso foram compilados nos dois modos
antes e depois das correções de desempenho (100 compilações). Diagnósticos
(35.700), estatísticas, bibliografia e os 94 JSON exportados saíram idênticos;
nos JSON, só o `timestamp` da exportação foi ignorado.

### Added

- **`--check-codes` e o resumo E090.** Antes de a ontologia existir, todo código
  in vivo dispara o E004 (66 mil avisos no face85, com uma sugestão calculada
  para cada um). Agora a checagem por ocorrência é opcional e vem desligada:
  - sem a opção, o projeto recebe um único aviso no `.synp`,
    `SYNESIS_E090 UndefinedCodesSummary`:
    `3338 codigo(s) sem conceito na ontologia (33044 ocorrencia(s)); use --check-codes para listar`;
  - `synesis compile --check-codes` lista cada ocorrência com a sugestão, como
    antes. **`--strict` liga `--check-codes`**: o portão não passa com códigos
    indefinidos escondidos;
  - na API: `SynesisCompiler(path, check_codes=...)`, `synesis.load(..., check_codes=...)`,
    `validate_single_file(..., check_codes=...)` e
    `SemanticValidator(..., check_codes=...)`. O padrão é `False`, exceto no
    `SemanticValidator`, que mantém `True`. Desligada, a validação de um arquivo
    só (LSP) não emite nada sobre códigos; o resumo vem da compilação do
    projeto.

### Fixed

- **Código sem conceito era contado duas vezes.** O código de CHAIN recebia um
  E004 em `validate_chain`, na linha da chain, e outro em
  `_validate_codes_defined`, na linha do ITEM. O código de campo CODE recebia
  um do validador e outro do linker. Agora há um aviso por ocorrência: o
  face85 tem 33.044 ocorrências, não 66.088.

### Performance

- **Sugestão de conceito (E004).** `get_close_matches` comparava cada uso com
  todos os conceitos: 364 s de validação no face85. Agora a sugestão é
  calculada uma vez por código e guardada entre compilações do mesmo processo
  enquanto a ontologia não muda; o LSP recompila sem pagar de novo. A busca
  para cedo quando nenhum candidato pode vencer (`_closest_match`), com o
  mesmo resultado do difflib, inclusive no desempate: conferido em 5.345
  palavras.
- **Caixa real do caminho.** `_real_case` listava a pasta inteira para cada
  arquivo incluído, um custo quadrático (40 s com 2.400 anotações numa pasta).
  No Windows o `resolve()` já devolve a caixa real e a listagem foi retirada; nos
  demais sistemas o nome exato é testado antes da busca sem caixa.
- **.bib processado uma vez.** O formato (E072) e a união (E089) faziam cada
  um o parse do mesmo .bib (5 s por passada no face85). `parse_bibtex`
  guarda o resultado por conteúdo e devolve cópias das entradas.
- **bibtexparser >= 2.1.** A 1.x lê o .bib com pyparsing, ~10 vezes mais
  devagar: os 4,4 MB do face85 levavam 4,3 s; com a 2.1, 0,5 s.
  `parse_bibtex` já entregava o mesmo resultado nas duas versões (2.409
  entradas idênticas no face85, inclusive a ordem dos campos e as entradas
  malformadas). O caminho 1.x continua no código e no CI para ambiente que fixe
  a versão antiga, mas a dependência passa a exigir a 2.1.
- **INCLUDE expandido uma vez por compilação.** A estrutura (E061/E062) e a
  leitura das anotações expandiam os mesmos INCLUDE, e cada arquivo custava
  cerca de 8 acessos ao disco (`resolve` repetido, contenção e caixa calculadas
  de novo). Agora a expansão é guardada por compilação, e cada match leva um
  `resolve` e um `is_file`. A contenção (E075) usa os caminhos já resolvidos,
  com a mesma regra. No face85, 2.221 anotações: de ~1,7 s por expansão (duas
  vezes) para uma só, mais barata.

## [0.13.3] - 2026-10-13

Linhas de GUIDELINES chegam ao modelo como foram escritas.

### Fixed

- **O texto das GUIDELINES era alterado na remontagem.** Cada linha era
  reconstruída dos tokens já transformados, com um espaço entre eles:
  - palavra iniciada por keyword era partida — `Formativo` virava `FORMAT ivo`;
  - lista numerada ganhava espaço — `1. Uso` virava `1 . Uso`;
  - keyword saía em maiúsculas — `Format:` virava `FORMAT:`, e o exemplo
    `code: X` chegava como `CODE: X`.

  A `guideline_line` agora é remontada dos tokens brutos (`_transform_tree`),
  com a grafia original e espaço só onde o arquivo tinha. A gramática não muda.
  Nos templates dos estudos de caso, 254 linhas em 27 arquivos mudam, e as
  12.404 linhas de GUIDELINES passam a conferir com o texto do arquivo. O aviso
  de linha alterada do synesis-coder (`template_lint.py`) deixa de disparar
  nesses casos.


## [0.13.2] - 2026-10-09

Campos CHAIN coletados pelo tipo, não pelo nome.

### Fixed

- **Um CHAIN com nome diferente de `chain`/`chains` ficava fora de
  `all_triples` e `relation_index`.** O parser só põe em `item.chains` os campos
  com esses nomes, e o linker só lia `item.chains`. Com isso, o synesis-lsp
  (relações, grafo, estatísticas) e a lista de conceitos do synesis-coder ficavam
  cegos para o campo. O linker agora percorre todos os campos CHAIN do template
  pelo tipo (`_collect_item_chains`, espelho de `_collect_item_codes`), sem
  repetir a mesma cadeia. Nenhum template dos estudos de caso é afetado (todos
  usam `chain`); a correção é de generalidade da linguagem.
- **`has_relations` era global.** Bastava um campo CHAIN declarar RELATIONS para
  todas as cadeias serem lidas como qualificadas. Agora cada cadeia usa o modo do
  seu campo, e o `relation_index` registra `qualified`/`simple` por cadeia.

O linker não valida conceitos de cadeia contra a ontologia; a coleta ampliada
acrescenta triplas, sem avisos novos.


## [0.13.1] - 2026-09-28

Suporte ao `bibtexparser` 2.x, com resultado idêntico ao da 1.x.

A 0.13.0 limitou a dependência a `bibtexparser < 2` porque a 2.0 trocou a API.
Esta versão aceita `>= 1.4, < 3`: `parser.bib_loader.parse_bibtex` isola a
diferença, e o resto do compilador — e o `synesis-coder` — recebe o mesmo
formato com qualquer das duas.

### Added

- **`parse_bibtex(content)`** devolve as entradas no formato da 1.x e os
  blocos não reconhecidos, com a versão do `bibtexparser` que estiver instalada.

### Fixed

- **A 2.x com a pilha padrão entregava valores diferentes da 1.x.** Medido em
  43 arquivos e 3.422 entradas dos estudos de caso: diferença em 9 arquivos
  (abstracts, títulos, autores, meses). O caminho 2.x agora faz o parse sem
  middlewares e resolve o valor bruto com as regras da 1.x:
  - remove a indentação das linhas de continuação e converte `\r\n`;
  - expande as macros de mês (`month = jan` → `January`), mas `{jan}` entre
    chaves continua literal;
  - resolve concatenação e `@string` encadeadas (`pub # " Ltda"`);
  - chave repetida no mesmo arquivo: a última vence, como na 1.x;
  - nome de campo em minúsculas e a mesma ordem de chaves (o JSON exportado
    percorre a entrada nessa ordem).

  Com as duas versões, os 3.422 registros saem idênticos, inclusive a ordem, e o
  JSON exportado do face85 (2,7 MB) é igual byte a byte, exceto o horário.
- **Tipos de entrada não padrão (`@online`, `@dataset`, `@software`) eram
  descartados em silêncio pela 1.x** ("not considered"), e o bibref virava
  `SYNESIS_E001`. Exportações do Zotero usam `@online` com frequência. Agora são
  aceitos com as duas versões.

### Changed

- O CI roda os testes de bibliografia também com `bibtexparser` 1.x, em todos
  os 9 ambientes. A suíte principal usa a versão mais nova que a restrição
  aceita.

## [0.13.0] - 2026-09-28

Vários arquivos, curingas e pastas em todos os `INCLUDE` do `.synp`.

Um corpus grande é organizado por lote: um `.bib` por docente, uma pasta de
anotações por rodada. Até aqui, só `INCLUDE ANNOTATIONS` aceitava isso. A
bibliografia lia **um** arquivo: uma segunda linha `INCLUDE BIBLIOGRAPHY` era
ignorada em silêncio, e curinga ou pasta davam E063. O sintoma aparecia longe
da causa, como `SYNESIS_E001` nas anotações.

### Added

- **Arquivo, curinga ou pasta em `INCLUDE BIBLIOGRAPHY`, `ANNOTATIONS`,
  `ONTOLOGY` e `DATASET`, e várias linhas do mesmo tipo se somam.** Uma pasta é
  percorrida **recursivamente** pela extensão do tipo (`.bib`, `.syn`, `.syno`,
  `.toml`); um curinga casa só o que descreve.

  ```synesis
  INCLUDE BIBLIOGRAPHY "Sources"                  # todos os .bib da pasta
  INCLUDE ANNOTATIONS  "annotations_*/*.syn"
  INCLUDE ONTOLOGY     "ontologia"                # todos os .syno da pasta
  INCLUDE DATASET      "curriculos/2025/*.toml"
  ```

  A ordem é determinística e **igual em todos os sistemas operacionais**: linhas
  na ordem do `.synp` e, dentro de curinga ou pasta, ordem de caminho sem
  diferenciar caixa. A restrição ao projeto (`SYNESIS_E075`) vale para curinga e
  pasta, inclusive para links simbólicos. `INCLUDE SHARED ONTOLOGY` continua
  podendo apontar para fora.

- **`SYNESIS_E089` — chave repetida entre arquivos da bibliografia ou do
  dataset.** A mensagem aponta os dois arquivos e a linha da primeira
  ocorrência, que é a que vale. Decidir qual registro é o certo cabe ao
  pesquisador.

- **`synesis.load(bibliography_contents={nome: conteúdo, ...})`** para vários
  `.bib` em memória. `bibliography_content` (um `.bib`) continua aceito; passar
  os dois é `ValueError`.

- **Origem de cada entrada BibTeX:** campos internos `_source_file` e
  `_source_line`. Servem às mensagens de erro e ao editor. Não vão para o JSON
  exportado.

- **`parser.paths.expand_include`**: ponto único de expansão, usado pelo
  compilador e pelo `lsp_adapter`.

### Changed

- ⚠ **Uma segunda linha `INCLUDE BIBLIOGRAPHY`, antes ignorada, passa a valer.**
- ⚠ **Dataset com a mesma chave em dois `.toml`:** o compilador ficava com o
  último arquivo, sem aviso. Agora é `SYNESIS_E089`, e vale o primeiro.
- `SYNESIS_E063` ganha texto próprio quando um curinga ou uma pasta de
  `INCLUDE BIBLIOGRAPHY` não encontra nenhum `.bib`.
- `SYNESIS_E072` e `SYNESIS_E076` da bibliografia passam a apontar o arquivo
  `.bib` em que ocorrem, não mais a linha `INCLUDE` do `.synp`.
- A ordem dos arquivos de um curinga de `ANNOTATIONS` passa a ignorar a caixa
  também no Linux e no macOS. No Windows, nada muda.
- `SYNESIS_E061`/`SYNESIS_E062` (arquivo na raiz não declarado) passam a
  reconhecer arquivos cobertos por pasta ou por curinga de `ONTOLOGY`.
- Um mesmo arquivo alcançado por dois `INCLUDE` (pasta e literal) é lido uma vez.
- O `lsp_adapter` lê todas as bibliografias e ontologias pela mesma regra do
  compilador. Antes, parava no primeiro `INCLUDE BIBLIOGRAPHY`.

### Removed

- `lsp_adapter._find_bibliography` e `json_export._get_bib_metadata`: código sem
  nenhum chamador.

### Fixed

- **Dependência `bibtexparser` limitada a `< 2`.** A 2.0 trocou a API: não tem
  mais `bibtexparser.loads` nem `BibDatabase`. Com a restrição antiga
  (`>= 1.4`, sem teto), uma instalação nova a partir de hoje trazia a 2.x, e
  **toda leitura de `.bib` falhava** com `AttributeError`. Isso vale também para
  a 0.12.0 já publicada: quem a instalar agora precisa fixar
  `bibtexparser < 2` à mão, ou atualizar para esta versão. A migração para a
  API 2.x fica para uma versão futura.

## [0.12.0] - 2026-08-20

Forma canônica de `ORDERED`: o dado gravado é o **índice**.

⚠ **Mudança incompatível com dados existentes.** Anotações que gravavam o
rótulo num campo `ORDERED` (`aspect: Econômico`) passam a ser rejeitadas com
`SYNESIS_E088` — o compilador agora exige o índice (`aspect: 11`). O rótulo
pertence à declaração do template e é reconstituído na apresentação (inlay hint
do LSP), de modo que o arquivo continua legível sem carregá-lo.

**Como migrar:** o erro nomeia o índice a escrever em cada ocorrência, e a
saída agrupa as repetições. Projetos gerados pelo `synesis-coder` basta
regerar com a versão 0.10.0 ou superior. Templates que declarem `ENUMERATED`
com prefixo `[N]` também passam a falhar (`SYNESIS_E087`): remova o prefixo,
ou troque o tipo para `ORDERED` se a ordem for intencional.

### Added — `SYNESIS_E088`: campo `ORDERED` escrito com o rótulo

- **Em `ORDERED`, o dado gravado é o ÍNDICE — escrever o rótulo passa a ser
  erro.** `[11] Econômico: …` declara o valor `Econômico` na **posição 11**: o
  índice é o dado (define a ordem e não admite variantes de grafia), enquanto o
  rótulo pertence à declaração e é reconstituído na apresentação. O pesquisador
  lê `11 ← Econômico` no editor e escreve `11`.

  Antes, ambas as formas eram aceitas e o valor chegava ao consumidor exatamente
  como estava no arquivo — o **mesmo campo do mesmo template** retornava tipos
  diferentes:

  ```
  'acumulação_flexível'                    -> aspect = 'Econômico'  (str)
  'agravamento_das_disparidades_regionais' -> aspect = 2            (int)
  ```

  Isso quebra `group_by(aspect)` e `aspect == "Econômico"` em silêncio (`11` e
  `'Econômico'` são o mesmo aspecto e não comparam iguais) e obriga cada
  consumidor a reimplementar a resolução índice↔rótulo.

  **Rejeitar, em vez de normalizar em silêncio**, é o que faz o arquivo
  convergir: normalização silenciosa manteria o disco divergente do que o
  compilador entrega e deixaria a grafia livre continuar se acumulando no corpus.
  A mensagem é acionável — nomeia o índice a escrever:

  ```
  face85.syno:1:1  [ERROR]  `aspect: Econômico` — em ORDERED grave o índice (11);
                            o rótulo é só exibição
  ```

  Rótulo **inexistente** continua sendo erro de valor (`InvalidOrderedValue`,
  E029); rótulo válido na posição errada é erro de **forma** (E088). Índice
  escrito como texto (`"11"`) já está na forma certa e é aceito, apenas tipado.

- **Novo `normalize_label()`** em `synesis/ast/normalize.py`: casefold + remoção
  de acento. Serve para **reconhecer** o rótulo e poder apontar o índice correto
  na mensagem — não para aceitar a grafia.

- **`Linker` tipa valores `ORDERED`** (`_normalize_ordered_values`): índice
  escrito como texto vira `int`, de modo que o consumidor receba sempre `int`.
  Cobre os três escopos, que guardam campos em atributos distintos
  (`SourceNode.fields`, `OntologyNode.fields`, `ItemNode.extra_fields`).

### Changed — diagnósticos repetidos são agrupados na CLI

- **Mensagens idênticas passam a ser colapsadas** em `_print_diagnostics`, com a
  contagem e uma amostra de locais. Um defeito sistemático — um `.syno` inteiro
  gravado na forma errada — produzia centenas de linhas iguais que rolavam o
  terminal e escondiam os demais diagnósticos. No corpus de referência, a saída
  passou de **184 linhas para 32**:

  ```
  45x                [ERROR]  `aspect: Econômico` — em ORDERED grave o índice (11); …
                             em face85.syno:1:1, face85.syno:13:1, face85.syno:19:1, ... e mais 42
  ```

  Mesmo princípio já adotado por `ValidationResult._to_diagnostics_compact`, que
  agrupa `UndefinedCode` por código — aqui generalizado para qualquer mensagem
  repetida, em erros, avisos e informações.

  O agrupamento só age a partir de 4 repetições: abaixo disso, listar cada
  ocorrência é mais útil que resumir, e as linhas continuam saindo uma a uma
  (como se vê acima, `Cinemático` e `Espacial`, com 2 ocorrências cada).

### Fixed — `<campo>_label` ausente em parte das entradas do export JSON

- **`_add_ordered_field_labels` selecionava pelas chaves da entrada.** A função
  agia `if isinstance(field_value, int)` e dependia de uma lista de exclusão por
  nome (`frequency`, `source_count`, `theoretical_significance`) para não tratar
  inteiros comuns como índices `ORDERED` — lista que precisaria crescer a cada
  novo campo numérico injetado pelo exporter.

  A seleção passou a percorrer os `FieldSpec` **`ORDERED` do template**. A
  exclusão tornou-se desnecessária: chaves injetadas pelo exporter não estão no
  template, e campos de outros tipos (`SCALE`, `ENUMERATED`) não são `ORDERED`.
  A proteção deixou de ser uma lista de nomes e passou a ser estrutural.

### Added — `SYNESIS_E087`: prefixo `[N]` em `VALUES` de campo `ENUMERATED`

- **Novo erro `IndexOnEnumeratedValue` (E087)**, simétrico ao erro que `ORDERED`
  já emite quando o índice está **ausente**. O prefixo estabelece **ordem**:
  é obrigatório em `ORDERED` (onde o índice é o dado gravado) e não faz sentido
  em `ENUMERATED`, que não tem ordem e cujo dado é o próprio rótulo.

  Fecha a assimetria em que `[1] Aim: …` era aceito num `ENUMERATED`, populado em
  `spec.values[].index` e **silenciosamente ignorado** — o pesquisador declarava
  uma ordem que o sistema não honrava em lugar nenhum. Mesmo padrão de
  `ValuesOnNonEnumerable` (E086): erro acumulável, não `TemplateLoadError` fatal.

  Nenhum template do ecossistema (72 varridos) usa a construção, então a regra
  não invalida material existente.

- **Snippets de `VALUES` passam a variar por tipo.** O corpo era único e trazia
  `[1]`/`[2]`, o que faria o editor sugerir — e a sondagem de `language_info`
  compilar — um `ENUMERATED` inválido sob a nova regra. `ORDERED` recebe a
  variante indexada; `ENUMERATED`, a forma sem prefixo.

### Fixed — CI

- **`test_shared_authorizes_network_and_drive_paths` falhava em Linux e macOS**
  (`tests/test_shared_ontology.py`) — o teste usava `Z:/estudo/onto.syno` para
  provar que a keyword `SHARED` autoriza um alvo fora do projeto. No Windows
  isso é um caminho absoluto em outro drive; no POSIX é apenas um **diretório
  chamado `Z:`**, que cai *dentro* do projeto. Lá o resultado correto passa a
  ser `ESCAPES_PROJECT`, não `NOT_FOUND`:

  ```
  FAILED tests/test_shared_ontology.py::test_shared_authorizes_network_and_drive_paths
  AssertionError: Z:/estudo/onto.syno
  assert 'NOT_FOUND' == 'ESCAPES_PROJECT'
  ```

  Escapar do projeto é propriedade do **sistema de arquivos**, não do texto — o
  literal do "outro drive" agora é escolhido por plataforma (`Z:/…` no Windows,
  `/mnt/…` no POSIX). O caminho de rede `\\servidor\…` continua único: normaliza
  para `/servidor/…`, absoluto nos dois sistemas.

  Este era o **único** teste com falha real: os runs vermelhos desde 2026-07-16
  mostravam 7 jobs de matriz caindo, todos por este mesmo caso — `1 failed, 487
  passed, 4 skipped`. Windows sempre passou, o que mascarou o defeito no
  desenvolvimento local.

- **O job `Security` nunca auditou nada** (`.github/workflows/ci.yml`) — o passo
  monta `runtime-requirements.txt` lendo o `pyproject.toml` com `tomllib`, que
  só entrou na stdlib no **Python 3.11**, mas o job fixava `python-version:
  '3.10'`. O script morria em `ModuleNotFoundError: No module named 'tomllib'`
  **antes** de chamar o `pip-audit`.

  O efeito era duplamente ruim: o job ficava vermelho sugerindo vulnerabilidade,
  e a auditoria de fato nunca rodou desde que foi escrita. Verificado: com o
  comando exato do CI sob 3.11, o resultado é `No known vulnerabilities found`.

  Corrigido subindo **apenas o runner** desse job para 3.11. `requires-python =
  ">=3.10"` continua valendo e a matriz de testes segue cobrindo 3.10, 3.11 e
  3.12. (Ironia registrada: o próprio pacote já declara
  `tomli >= 2.0 ; python_version < '3.11'` como dependência de runtime — o
  problema estava resolvido no código e não no workflow.)

  Mesmo defeito e mesma correção em `synesis-lsp`.

## [0.11.0] - 2026-08-04

### Added — Ligação entre projetos visível na saída do link step

- **Duas seções novas na saída de `synesis compile <p1> <p2> ...`**, exibidas
  por padrão (não atrás de `--stats`). Estudo: `synesis-planning/synesis/`
  `mockup_template_inspector/ESTUDO_LINK_STEP_GRAFO.md` e
  `PROPOSTA_SAIDA_TOPOLOGIA.md`.

  **Seção 1 — `Ligacao entre projetos:`** (estrutura): tabela de todos os pares
  `IDENTIFIES`/`REFERS TO` declarados nos templates dos membros.

  ```
                ──────IDENTIFIES──────  ──────────REFERS TO──────────
    ENTITY      PROJETO   CAMPO         PROJETO    CAMPO
    company     empresas  empresa_slug  linkedin   empresa_atual_slug
    profile     linkedin  slug          github     linkedin_slug
                linkedin  slug          posts      slug
    researcher  lattes    lattes_id     abstracts  lattes_id
                lattes    lattes_id     linkedin   lattes_id
  ```

  As keywords são **cabeçalho de grupo** sobre o par `(PROJETO, CAMPO)`, não
  nomes de coluna: `IDENTIFIES`/`REFERS TO` são propriedades de um `FIELD` e o
  que vem depois delas é o rótulo da entidade — nunca um projeto. Nomear uma
  coluna `IDENTIFIES` com um projeto embaixo inverteria a relação que o
  template expressa.

  Derivada dos **templates**, não do `LinkResult`: uma referência declarada
  aparece mesmo que o projeto de origem ainda não tenha dados. Entidade sem
  `IDENTIFIES` correspondente aparece com as colunas de origem em vermelho
  (`(nenhum)`), tornando visível a falha estrutural que hoje só emerge como
  warning solto.

  **Seção 2 — `Resolucao das ligacoes:`** (estado): quanto cada referência
  resolveu, decomposto por projeto e campo de origem.

  ```
    linkedin (empresa_atual_slug)  ->  company        0 resolvidas
    github (linkedin_slug)         ->  profile      aguardando coleta
    posts (slug)                   ->  profile      aguardando coleta
    abstracts (lattes_id)          ->  researcher     7 resolvidas
    linkedin (lattes_id)           ->  researcher    36 resolvidas    9 orfaos  (80%)

    Projetos sem SOURCEs: posts, github, empresas  (nenhuma aresta pode resolver)
  ```

  Distingue **`aguardando coleta`** (projeto de origem sem SOURCEs — nenhuma
  aresta *pode* resolver) de **`0 resolvidas`** (tem dados e nada casou): um
  zero cru trataria as duas como falha. O campo de origem entre parênteses não
  é decorativo — um mesmo projeto pode referenciar entidades distintas
  (`linkedin` aparece duas vezes acima) e sem ele as linhas seriam
  indistinguíveis.

  Separadas porque respondem perguntas diferentes e mudam por motivos
  diferentes: a estrutura muda quando alguém edita um `.synt`; a resolução
  muda a cada coleta.

- **Novo aviso no sumário do link step**: `⚠ N de M rotulos sem nenhuma
  aresta: ...`. Sem ele, o `✓ N projetos linkados` lia como sucesso pleno
  mesmo quando a maior parte da ligação projetada não existia — no corpus
  Quinto Andar, 2 de 3 rótulos (`profile`, `company`) não resolvem nenhuma
  aresta porque os projetos de origem ainda estão em coleta.

### Added — `synesis export-snippets`: snippets de editor derivados

- **Novo comando `synesis export-snippets`**, que gera snippets de bloco
  `FIELD` (um por tipo, formato VS Code) a partir das regras da linguagem.
  Escreve em stdout ou em arquivo com `-o`.

  ```
  $ synesis export-snippets -o snippets/synesis.code-snippets
  10 snippets escritos em snippets\synesis.code-snippets
  ```

- **O corpo é derivado; só a ergonomia é curada.** Quais propriedades entram em
  cada snippet vem de `get_field_type_info()` — portanto do validador. O que é
  escrito à mão são prefixo (`field-chain`), posição dos tab-stops e nomes de
  exemplo. É a mesma divisão adotada por rust-analyzer, TypeScript e Roslyn:
  texto curado, aplicabilidade derivada.

  Efeito prático já observado: o erro `E086` (acima) removeu `VALUES` do
  snippet de `CHAIN` **automaticamente**, sem edição manual.

- Arquivo gerado leva cabeçalho `GERADO — NAO EDITAR A MAO`, com a versão do
  compilador que o produziu.

- Verificado por teste permanente: **os 10 snippets, expandidos como o editor
  faria, compilam sem erro nem warning**; os tab-stops são sequenciais e não se
  repetem; nenhum snippet contém propriedade proibida para o seu tipo.

### Added — `SYNESIS_E086`: `VALUES` fora de ORDERED/ENUMERATED

- **Novo erro `ValuesOnNonEnumerable` (E086)**, simétrico a `FormatOnNonScale`
  (E054), `ArityOnNonChain` (E055) e `RelationsOnNonChain` (E056).

  Fecha uma lacuna real: um bloco `VALUES` era aceito em **qualquer** tipo de
  campo, populado em `spec.values` e depois **silenciosamente ignorado**. Um
  pesquisador podia escrever uma lista de opções em `TYPE CHAIN` ou `TYPE TEXT`
  achando que restringia o vocabulário — e ela não tinha efeito nenhum, sem
  erro nem warning.

  ```
  O campo 'nota' define um bloco `VALUES`, mas seu tipo e
    `TEXT`. Blocos `VALUES` enumeram as opcoes validas de um
    vocabulario fechado — eles so tem efeito em campos `ORDERED` (opcoes com
    ordem, ex.: Baixo, Medio, Alto) ou `ENUMERATED` (opcoes sem ordem).
    Em `TEXT` a lista seria ignorada na validacao.
    Remova o bloco `VALUES` ou altere o tipo para `ORDERED`/`ENUMERATED`.
  ```

- **Como a lacuna foi encontrada:** pela sondagem de `language_info` (ver
  abaixo). Ao derivar a matriz tipo×propriedade do próprio compilador, `VALUES`
  apareceu como permitido nos 10 tipos, enquanto os três irmãos tinham guarda —
  assimetria que nenhuma leitura de código havia revelado. A descrição
  executável da linguagem funciona também como **auditoria** dela.

- **Impacto medido antes de aplicar:** os 38 templates do corpus
  `case-studies/` foram verificados — 34 via compilador, 4 por inspeção textual
  (não parseiam por erros pré-existentes de indentação/sintaxe). **Zero casos**
  de `VALUES` fora de ORDERED/ENUMERATED. Os 51 usos legítimos se dividem em 41
  `ENUMERATED` e 10 `ORDERED`. Nenhum template real passa a falhar.

- `synesis help-field` reflete a regra nova **automaticamente**: `VALUES` migrou
  de "PROPRIEDADES OPCIONAIS" para "NÃO SE APLICAM A ESTE TIPO" nos oito tipos
  afetados, sem qualquer alteração no módulo — a matriz é derivada, não copiada.

### Added — `synesis help-field`: descrição executável da linguagem

- **Novo módulo `synesis/language_info.py`** e comando `synesis help-field
  <TIPO>`, que responde *"o que posso escrever num campo deste tipo?"*. Estudo:
  `synesis-planning/synesis/estudo_help_e_snippets.md`.

  Cobre uma lacuna estrutural: todo o tooling existente (autocomplete, hover,
  `validate-template`) opera sobre um template que **já existe**; nada ajudava
  quem está **escrevendo** um. Um pesquisador não tinha como descobrir que
  `CHAIN` exige `ARITY` e aceita `RELATIONS` senão lendo template alheio ou
  errando.

  ```
  📦 CAMPO TYPE CHAIN

    📌 PROPRIEDADES OBRIGATORIAS
      * ARITY   (erro E047 se ausente)

    ✨ PROPRIEDADES OPCIONAIS
      + RELATIONS
      + VALUES
      + DESCRIPTION
      + GUIDELINES
      + CONTEXT FROM DATASET

    🚫 NAO SE APLICAM A ESTE TIPO
      - FORMAT   (erro E054 se declarada)

    💡 POR QUE ARITY E NECESSARIA?
      O campo 'nome_do_campo' e do tipo CHAIN, mas nao declara `ARITY`.
      [...]

    🔗 LIGACAO ENTRE PROJETOS
      IDENTIFIES / REFERS TO: apenas em SCOPE SOURCE
  ```

  Sem argumento, lista os tipos disponíveis.

  Apresentação orientada ao **pesquisador qualitativo**, não ao programador: o
  código de erro sai contextualizado (`erro E047 se ausente`) em vez de solto
  numa coluna, e ícones marcam a hierarquia das seções — com degradação
  automática para terminal sem suporte a Unicode, via `_safe_glyph()`.

- **A matriz é derivada do compilador por sondagem, nunca escrita à mão.** Para
  cada par (tipo, propriedade), o módulo monta um template mínimo em memória,
  compila e lê o código de erro: erro na ausência ⇒ obrigatória; erro na
  presença ⇒ proibida; sem erro ⇒ permitida. A classificação é **consequência
  observada do validador** — se uma regra mudar em `template_loader.py`, a
  resposta muda junto, sem segunda verdade a manter sincronizada.

  Fronteira registrada no módulo: o *andaime* dos templates de sondagem é fixo
  (é o mínimo sintático que o compilador aceita); a lista de tipos (enum
  `FieldType`), a lista de escopos (enum `Scope`), a classificação e o texto
  didático são derivados. Um tipo novo no enum passa a ser descrito sem tocar
  no módulo.

- **O texto explicativo reaproveita `to_diagnostic()`** — a mesma prosa que o
  pesquisador vê ao errar. Ajuda e diagnóstico não podem divergir porque têm
  uma fonte só.

- Custo: ~36 ms para um tipo, ~57 ms para a matriz completa. Roda sob demanda,
  em memória — sem cache, sem arquivo gerado, sem I/O.

### Changed — Estatísticas do link step reestruturadas

- **`Estatisticas por membro:` virou tabela com colunas alinhadas e linha de
  TOTAL**, no lugar de `k=v` concatenado por linha. Números de projetos
  diferentes passam a ser comparáveis verticalmente:

  ```
    PROJETO    SOURCES  ITEMS  CHAINS
    posts            0      0       0
    linkedin        72    721       0
    lattes          46    403      35
    ─────────  ───────  ─────  ──────
    TOTAL          125  1.156      81
  ```

  Projeto ainda sem SOURCEs sai em cinza: os zeros são ausência de coleta, não
  resultado de compilação.

- **Ontologia saiu da tabela por membro e virou bloco próprio.** Com
  `INCLUDE SHARED ONTOLOGY` a contagem é idêntica em todos os membros, então
  repeti-la em cada linha imprimia o mesmo número N vezes sem informação nova
  (no corpus Quinto Andar: `Ontologies=144, Codes=144` seis vezes):

  ```
  Ontologia compartilhada:

    144 conceitos, identica nos 6 projetos  (INCLUDE SHARED ONTOLOGY)
  ```

  Rótulo cai para `Ontologia:` quando não há sobreposição entre membros; o
  bloco é omitido por completo quando não há conceito nenhum.

- **Coluna `Codes` removida** da saída. Ela repetia `Ontologies`: `code_count`
  conta as chaves de `ontology_index`, construído a partir da mesma lista de
  blocos ONTOLOGY. As duas só divergiriam se dois blocos colapsassem na mesma
  chave normalizada — o que é erro duro (E068, conceito duplicado, detectado
  inclusive entre arquivos) e aborta a compilação antes da exibição. O
  agregado mantém uma única linha `Shared ontology`/`Ontology`.
  `CompilationStats.code_count` permanece na API — só deixou de ser impresso.

### Notas

- Mudança estritamente de **apresentação**: nenhuma alteração em gramática,
  AST, linker ou semântica; sem efeito em exit code. Todos os dados exibidos
  já eram calculados — `LinkResult.entity_owners` e `ResolvedEdge.from_member`
  só eram consumidos no payload `--json`, nunca na saída de terminal.
- Régua do cabeçalho de grupo degrada para ASCII (`-`) em terminal que não
  aceite box-drawing, via novo helper `_safe_glyph()`.

### Fixed — CI verde com zero testes executados

- **O passo de testes tolerava exit code 5 do pytest** (`no tests collected`),
  tratando-o como sucesso:

  ```
  python -c "... sys.exit(0 if code == 5 else code)"   # antes
  pytest --cov=synesis --cov-report=xml --cov-report=term   # agora
  ```

  Não era hipotético: no `synesis-lsp` o mesmo padrão mascarou uma quebra real
  — com `jsonschema` desatualizado, `tests/test_contract.py` falhava no import,
  abortava a coleta inteira, e o CI reportava **verde com zero testes
  executados**. Corrigido também em `synesis-lsp`, `synesis-graph` e
  `synesis-coder`.

- **`ruff check synesis/` falhava** por imports fora de ordem em
  `semantic/validator.py` (`MissingBundleField` depois de
  `MissingDatasetValue`). Como o ruff é bloqueante, era causa direta de falha
  de CI. Pré-existente, não relacionado às features desta versão.

- **21 erros de lint em `tests/`** corrigidos (imports não usados e fora de
  ordem, incluindo `import pytest` sem nenhuma chamada em dois arquivos).

- **Baseline de mypy do workflow atualizado**: declarava 229 erros "as of
  2026-07-13", a contagem real era 257. Um baseline defasado deixa de servir
  como referência de dívida. Permanece não-bloqueante.

### Changed — Dependência de desenvolvimento

- `jsonschema` exige efetivamente `>=4.18` (já declarado). Ambientes com a
  série 3.x quebram a coleta de testes do `synesis-lsp`; a migração de
  `RefResolver` (deprecado em 4.18) para `referencing` foi feita lá.


## [0.10.0] - 2026-07-24

### Licença — MIT → AGPL-3.0-only + Synesis Data-Output Exception

- **Mudança de licença**, decidida e aplicada em 2026-08-02. Estudo completo:
  `synesis-planning/synesis/new_licence_policy.md`.
  - `LICENSE` substituído pelo texto integral da AGPL-3.0 (Free Software
    Foundation); novo `LICENSE.exception` v1.0 concede a **Synesis
    Data-Output Exception** — a saída gerada pelo compilador (JSON, CSV,
    Excel, REFI-QDA, DOCX, Alpaca JSONL, exports de grafo) **não** é obra
    derivada e não herda a AGPL, incl. o *Synesis Runtime Material* (JS/CSS
    embutido no HTML de grafo).
  - `pyproject.toml`: `license = "AGPL-3.0-only AND LicenseRef-Synesis-data-output-exception"`
    (identificador PEP 639 — a forma `WITH LicenseRef-` é inválida) +
    `license-files = ["LICENSE", "LICENSE.exception", "NOTICE"]`; piso de
    `setuptools` elevado para `>=77` (requisito da expressão SPDX).
  - Novo `NOTICE`: registra as 5 obras predecessoras do compilador (BDM,
    SocioAtlas, DSAP, SocioAtlas/Sheets, DGT.7) com DOIs e a faixa de
    copyright 2011–2026.
  - `CITATION.cff`: `license: AGPL-3.0-only` (o schema 1.2.0 rejeita
    `LicenseRef-`; a exceção é referenciada em prosa no `abstract`), versão
    e `date-released` sincronizadas.
  - `README.md` e `CONTRIBUTING.md` atualizados; badge de licença trocado.
  - Releases publicados antes desta mudança (≤ 0.9.0) permanecem sob MIT.
  - Escopo: `synesis-lsp`, `synesis-graph` e `synesis-coder` migram junto
    (linkagem Python no mesmo processo aciona o copyleft da AGPL);
    `synesis-vscode` permanece MIT (consome o ecossistema só via processo
    externo — LSP por JSON-RPC, coder por CLI).

### Added

- **`INCLUDE DATASET` / `ON DATASET` / `CONTEXT ... FROM DATASET`** — leitura de
  datasets TOML estruturados como origem-de-valor de campo, espelhando o
  mecanismo já existente de `INCLUDE BIBLIOGRAPHY` / `ON BIBLIOGRAPHY`.
  - `synesis/parser/dataset_loader.py` (novo): loader **agnóstico de domínio**
    (não presume schema de currículo Lattes nem qualquer outro) — `load_dataset`
    (glob → dict indexado por chave configurável), `resolve_path` (navegação
    JSON-Pointer-com-ponto + pré-filtro determinístico `[campo=valor]`),
    `find_record`, `suggest_record`, `detect_malformed`. Dependência nova:
    `tomli >= 2.0 ; python_version < '3.11'` (stdlib `tomllib` só a partir de
    3.11; o piso do pacote é 3.10).
  - Gramática (`synesis.lark`): `KW_DATASET`/`KW_CONTEXT`/`KW_FROM`;
    `include_type` aceita `DATASET`; `requirement_clause` ganha as formas
    `REQUIRED/OPTIONAL <campo> ON DATASET "<caminho>"`; `field_props` ganha
    `CONTEXT FROM DATASET "<seção>"[, ...]`. O caminho e o pré-filtro
    vivem dentro da STRING — sem colisão com `scale_format`/`index_prefix`.
    `synesis_standalone.py` regenerado (lark 1.3.1).
  - **Ancoragem das duas cláusulas (decidida durante a implementação):**
    `ON DATASET` é *origem-de-valor* → cláusula do bloco `SOURCE/ITEM FIELDS`,
    espelhando `ON BIBLIOGRAPHY`. `CONTEXT FROM DATASET` é *insumo de
    processamento* → **propriedade do bloco `FIELD`**, irmã de `GUIDELINES`
    (que é o texto que interpreta esse insumo), sem `field_key` redundante.
    A Fase 0 havia ratificado a cláusula de `CONTEXT` no bloco de FIELDS; o
    uso real no `lattes.synt` mostrou que a ancoragem estava errada (as
    GUIDELINES passaram a precisar de "ver SOURCE FIELDS acima" para
    compensar a distância) e a decisão foi revertida antes do commit — ver
    `Planning/dataset_phase0_spec.md` (D1 revisado). Posição no bloco é livre;
    o uso canônico é logo antes de `GUIDELINES`.
  - `FieldSpec` ganha `dataset_path` e `context_from_dataset`; `value_origin`
    aceita `"dataset"` (terceiro valor, ao lado de `"document"`/`"bibliography"`).
  - `synesis.load()` ganha o parâmetro `dataset_index` (registros pré-carregados,
    mantendo a função livre de I/O — espelha `bibliography_content`).
  - `json_export`: nova seção `dataset` no payload v3.0, **separada** de
    `bibliography` (evita ambiguidade semântica para consumidores de grafo) —
    `_build_bibliography_section` permanece intacta.
  - `_resolve_field_values` (link_step): terceiro ramo para `value_origin ==
    "dataset"`, habilitando `IDENTIFIES`/`REFERS TO` sobre campos de dataset em
    linkagem multiprojeto sem mudança adicional no linker.

### Fixed

- **`MissingRequiredField` (E020) espúrio para campo `ON DATASET`** — o
  validador não conhecia a origem `"dataset"` e cobrava o campo como se devesse
  vir do bloco SOURCE. Corrigido em paralelo ao tratamento já existente de
  `ON BIBLIOGRAPHY`.
- **`MissingDatasetValue`/`MissingBibliographyValue` (E085/E079) disparavam para
  campos OPTIONAL** — `validate_dataset_values` e `validate_bibliography_values`
  sinalizavam qualquer campo de origem externa ausente, mesmo quando o campo é
  `OPTIONAL` (um valor ausente é legítimo nesse caso). Bug latente existia
  também no caminho `ON BIBLIOGRAPHY`, não só no novo `ON DATASET`. Agora os
  dois só disparam para campos `REQUIRED`. Encontrado pela codificação real de
  piloto (não por teste automatizado) — o E085 espúrio empurrava o registro ao
  loop de correção do `synesis-coder`, que chegava a alucinar o campo removido.
- Novo erro `MissingDatasetValue` (`SYNESIS_E085`) em `ast/results.py`, no
  padrão de `MissingBibliographyValue` (E079).

### Changed

- **`CONTEXT FROM DATASET` movida do bloco `SOURCE/ITEM FIELDS` para o bloco
  `FIELD`** (correção pré-commit da própria 0.10.0, sem incremento de versão).
  Forma nova: `CONTEXT FROM DATASET "s1"[, "s2"...]` como `field_props`, sem
  nomear o campo (o alvo é o bloco). **Sem compatibilidade retroativa** — a
  forma antiga (`CONTEXT <campo> FROM DATASET` dentro do bloco de FIELDS) agora
  é erro de sintaxe. Único consumidor existente (`lattes.synt` do case-study
  Quinto Andar) migrado. Impacto a jusante nulo: todos os consumidores leem
  `spec.context_from_dataset` (atributo do `FieldSpec`), não a estrutura do
  bloco — `dataset_mode`, `json_export`, `link_step`, `validator` e
  `synesis-graph` seguem sem alteração.
  - `requirement_clause` volta de 6-tupla a 5-tupla (`context_sections` sai).
  - `template_loader` deixa de reconciliar `context_from_dataset` — o
    `field_def_block` já o preenche direto.

### Testing

- Codificação real de 3 currículos TOML do corpus Quinto Andar via
  `synesis-coder dataset` (backend Anthropic, claude-sonnet-5): 3/3 `.syn`
  gerados corretamente, sem campo `ON DATASET` materializado, sem erro de
  validação.
- Suíte: 452 testes (incl. `test_dataset_loader.py`, `test_dataset_syntax.py`,
  `test_dataset_resolution.py`). Dois testes novos travam a ancoragem:
  `CONTEXT` conviver com `GUIDELINES` no mesmo `FIELD`, e a forma antiga no
  bloco de FIELDS ser rejeitada.
- Contexto serializado do `lattes.synt` verificado byte-a-byte idêntico ao de
  antes da migração (105176 / 71343 / 175203 chars nos 3 currículos).

---

## [0.9.0] - 2026-07-18

### Fixed

- **`DedentError` do Lark vazava cru pela API publica** (`synesis/parser/lexer.py`)
  - `parse_string()` capturava `UnexpectedToken` e `UnexpectedCharacters`, mas
    nao `DedentError`. Indentacao inconsistente — fechar um bloco numa coluna
    que nao alinha com nenhum nivel aberto — e erro comum de usuario e escapava
    sem passar pelo `error_handler` pedagogico: a CLI mostrava traceback de
    biblioteca e nenhum consumidor do ecossistema tratava o tipo.
  - Agora vira `SynesisSyntaxError` com mensagem explicativa e localizacao. O
    `DedentError` nao carrega linha/coluna, entao a posicao e recuperada
    re-tokenizando com `lex_tokens()` (que trunca no ponto da falha).
  - Encontrado por fuzzing de mutacao, nao por revisao — ver
    `tests/test_fuzz_robustness.py`.

### Added

- `synesis.lex_tokens(source)` — tokenizacao posicional tolerante a erro, com
  `LexToken` (type, value, line, column, end_line, end_column). Expoe o fluxo de
  tokens da gramatica para consumidores que precisam saber ONDE cada construto
  aparece: colorizacao semantica (LSP), navegacao, ferramentas de analise.

  Diferencas em relacao a `parse_string()`:
  - Nunca levanta excecao; retorna tokens parciais ate o ponto de falha e
    registra o truncamento em nivel `debug`.
  - Nao normaliza TABs (normalizar deslocaria as colunas: o editor conta um
    TAB como 1 caractere).

  Motivacao: substituir listas de keywords em regex reimplementadas nos
  consumidores, que divergiam da gramatica a cada construto novo. Ver
  `Planning/syntax_semantic_highlight.md`.

- **Ampliacao do protocolo de testes** — tres tecnicas complementares as
  fixtures curadas, que testam o que ninguem pensou em testar:

  - `tests/test_fuzz_robustness.py` (11 testes) — fuzzing de mutacao sobre
    fixtures reais, com seeds fixas. Trava o contrato: para qualquer entrada,
    `compile_string()` compila ou levanta `SynesisSyntaxError`, nunca excecao de
    biblioteca. Achou o vazamento de `DedentError` acima.
  - `tests/test_grammar_differential.py` (78 testes) — differential testing
    entre `synesis.lark` (fonte) e `synesis_standalone.py` (gerado). Previne o
    modo de falha de editar a gramatica sem regenerar o standalone, em que a
    suite fica verde e a mudanca simplesmente nao tem efeito. Compara assinatura
    de terminais (nome **e** padrao), conjunto de regras e tokenizacao de todas
    as fixtures.
  - `tests/test_error_coverage.py` (7 testes) — inventario do catalogo de
    erros. Uma auditoria encontrou 22 dos 69 codigos sem nenhum teste; quatro
    foram cobertos e o restante ficou travado por um teste-catraca que falha se
    a divida crescer. Documenta tambem o compartilhamento de `SYNESIS_E064` por
    tres classes distintas (ambiguidade de diagnostico conhecida).

## [0.8.1] - 2026-07-15

### Fixed

- **`--stats`, `--xls` e `--alpaca` eram ignorados em silêncio no passo de linkagem** (`synesis/cli.py`)
  - Reportado pelo usuário: `synesis compile p1.synp p2.synp --xls output.xls` terminava com exit 0 e nenhum arquivo `.xlsx` gerado, sem qualquer aviso. `_link_projects` recebia os três parâmetros mas nunca os usava — só `--json` e `--csv` estavam de fato implementados no link step.
  - `--stats` agora funciona: imprime as estatísticas de cada membro (`Sources`, `Items`, `Ontologies`, `Codes`, `Chains`) e o agregado da linkagem. Reaproveita `CompilationStats`, já calculado por membro durante a compilação isolada.
  - **Deduplicação da ontologia compartilhada no agregado:** `Sources`/`Items`/`Chains` são próprios de cada membro e agregam por soma; mas a ontologia é compartilhada (`INCLUDE SHARED ONTOLOGY`), então somar os contadores daria valor duplicado (ex.: `74 + 74 = 148` para uma única ontologia de 74 conceitos). O agregado agora deduplica pela união dos conjuntos de conceitos e rotula as linhas como `Shared ontology`/`Shared codes` quando há sobreposição entre membros. Sem sobreposição, mantém os rótulos comuns `Ontologies`/`Codes`.
  - `--xls` e `--alpaca` continuam **sem exportador** no link step (§6 do design: `SOURCE FIELDS` diverge entre membros, não há tabela/dataset único coerente), mas agora emitem um aviso explícito em vez de falhar silenciosamente — a lacuna vira comportamento visível, não uma armadilha.

### Documentation

- **Help da CLI documenta a compilação multiprojeto** (`synesis/cli.py`)
  - `synesis compile --help` (`_EPILOG_COMPILE`) ganhou exemplos do passo de linkagem (`synesis compile lattes.synp abstracts.synp`, com e sem exportação do agregado v3.1/`links.csv`, e com `--stats`) e notas explicando que o caminho de linkagem só ativa com 2+ projetos, que a compilação isolada de um projeto com `REFERS TO` emite apenas um aviso informativo (nunca erro/warning), e que `--xls`/`--alpaca` ainda não têm exportador no link step. O help geral (`synesis --help`) também passou a citar "one project (or links several)" na linha do comando `compile`.

## [0.8.0] - 2026-07-15

### Added

- **Modificador de campo `IDENTIFIES <entidade>`** (Etapa 1 da ligação multiprojeto — `synesis/grammar/synesis.lark`, `synesis/parser/transformer.py`, `synesis/ast/nodes.py`)
  - Novo modificador em `FIELD` que declara o campo como **chave primária** de uma entidade nomeada (ex.: `IDENTIFIES researcher`). Análogo a *candidate key* relacional: cada valor deve identificar um único SOURCE. Propriedade local do corpus — zero acoplamento a outros projetos.
  - Token `KW_IDENTIFIES` com lookahead de fronteira (como `KW_TOPIC`) para não casar como prefixo de nome de campo maior; nova alternativa em `field_props` e regra `entity_label`. O parser standalone (`synesis/grammar/synesis_standalone.py`) foi regenerado a partir da gramática.
  - `FieldSpec` ganha o campo `identifies: Optional[str] = None`, serializado em `to_dict()`. Aditivo: um campo sem o modificador mantém `identifies=None` e compila idêntico ao comportamento anterior.
- **Validação de unicidade de identidade — erro `SYNESIS_E077` (`DuplicateIdentityValue`)** (`synesis/semantic/validator.py`, `synesis/ast/results.py`)
  - Dois SOURCEs do mesmo corpus com o mesmo valor num campo `IDENTIFIES` agora produzem erro na compilação do próprio membro, antes de qualquer linkagem — um defeito de dados antes silencioso vira erro explícito. Comparação por igualdade exata pós-`trim` (sem *case-folding*, sem normalização), coerente com a regra anti-fuzzy planejada para o link step. Mensagem dual (`to_diagnostic`/`to_cli_line`) apontando entidade, valor e os dois bibrefs.
  - Ligado nos dois orquestradores de validação (`synesis/compiler.py` e `synesis/api.py`) via `validate_identity_uniqueness(sources)`.
- **Modificador de campo `REFERS TO <entidade>` + origem de valor `ON BIBLIOGRAPHY`** (Etapa 2a — `synesis/grammar/synesis.lark`, `synesis/parser/transformer.py`, `synesis/parser/template_loader.py`, `synesis/ast/nodes.py`)
  - `REFERS TO` declara o campo como **chave estrangeira** para uma entidade (aponta, pode repetir, não cria nó). Tokens `KW_REFERS`/`KW_TO`/`KW_ON` com lookahead de fronteira (palavras curtas — evita casar `to_do`, `on_hold`); nova alternativa em `field_props`.
  - `REQUIRED <campo> ON BIBLIOGRAPHY` (no `SOURCE FIELDS`) marca a **origem do valor** como a entrada `.bib` do SOURCE, não o texto do documento. Restrito a **cláusula de campo único** — `REQUIRED a, b ON BIBLIOGRAPHY` (lista) é erro de sintaxe, evitando ambiguidade de a qual campo o sufixo se aplica. `FieldSpec` ganha `refers_to` e `value_origin` (`"document"`/`"bibliography"`, default `"document"`), serializados em `to_dict()`.
- **Validações de ligação — erros `SYNESIS_E078`, `SYNESIS_E079` e INFO `SYNESIS_I080`** (`synesis/semantic/validator.py`, `synesis/parser/template_loader.py`, `synesis/ast/results.py`)
  - `E078` (`LinkageModifierOutsideSource`): `IDENTIFIES`/`REFERS TO` em campo que não é `SCOPE SOURCE` — a ligação opera sobre SOURCEs.
  - `E079` (`MissingBibliographyValue`): campo `REQUIRED ... ON BIBLIOGRAPHY` cujo valor não está na entrada `.bib` do SOURCE. Resolvido via `find_bibref`; o campo `ON BIBLIOGRAPHY` é **excluído** da verificação de campo obrigatório do bloco SOURCE (`MissingRequiredField`/E020), que passaria a disparar falso-positivo já que o valor não vive no bloco.
  - `I080` (`ExternalReferenceDeclared`, severidade **INFO**): projeto declara `REFERS TO` para uma entidade externa não resolvida isoladamente — informativo, emitido uma vez por entidade, nunca *warning* recorrente. As ligações só se materializam num link step (etapa seguinte).
- **Passo de linkagem multiprojeto na CLI — `synesis compile p1.synp p2.synp …`** (Etapa 2b — `synesis/cli.py`, `synesis/semantic/link_step.py`)
  - O comando `compile` passa a aceitar **N projetos** (`nargs=-1`) e despacha internamente: **1 projeto** segue o caminho legado `_compile_single` (inalterado); **≥2 projetos** dispara `_link_projects`, que compila cada membro isolado e resolve as ligações `IDENTIFIES`/`REFERS TO` entre eles — modelo do *linker* C/C++, exclusivo da CLI (o LSP nunca carrega o agregado).
  - Resolução por **rótulo de entidade + igualdade exata de valor** (pós-`trim`, sem normalização): cada `REFERS TO` casado com o `IDENTIFIES` dono vira uma aresta (suporta n:1 e n:n — campo multi-valorado gera uma aresta por valor). Valor de campo `ON BIBLIOGRAPHY` é resolvido da entrada `.bib` do SOURCE. Bibrefs são **qualificados por alias de membro** (`abstracts:@artigo_a`) — dissolve a colisão de bibref entre corpora.
  - Diagnósticos do link step: `SYNESIS_E081` (`DuplicateEntityOwner`, dois membros declaram `IDENTIFIES` do mesmo rótulo), `SYNESIS_E082` (`TypeMismatchInLinkage`, `TYPE` divergente entre campos da mesma entidade — erro duro), `SYNESIS_W083` (`OrphanReference`, `REFERS TO` sem `IDENTIFIES` correspondente). O órfão que **casaria só sob normalização de caixa** vira *warning* enriquecido de **quase-casamento** — o link step detecta e sugere canonizar na origem, mas **nunca funde** (evita unir entidades que a fonte considera distintas).
  - **Pacote de saída §6:** `--json` gera o agregado **schema v3.1 aditivo** (`kind: "link"`, `entity_owners`, seção `links` com arestas resolvidas + órfãos, bibrefs qualificados); `--csv` gera `links.csv`. Consumidores v3.0 ignoram as chaves novas.
- **CLI exibe diagnósticos INFO** (`synesis/cli.py`)
  - `_compile_single` agora imprime a seção INFO da validação (antes computada mas nunca exibida) — em particular o `I080` de referência externa na compilação isolada, conforme §5 do design. Aditivo: apenas exibe dado já presente no resultado.
- **`INCLUDE SHARED ONTOLOGY` — ontologia externa autorizada por declaração** (Etapa 3 — `synesis/grammar/synesis.lark`, `synesis/parser/paths.py`, `synesis/parser/transformer.py`, `synesis/ast/nodes.py`, `synesis/compiler.py`, `synesis/lsp_adapter.py`)
  - Nova keyword `SHARED` em `INCLUDE`: `INCLUDE SHARED ONTOLOGY "../shared/vocabulario.syno"` autoriza um alvo **fora** da pasta do projeto, permitindo que vários projetos do mesmo estudo compartilhem um único vocabulário conceitual sem duplicá-lo. A autorização mora na **declaração** (keyword versionada e auditável no `.synp`), não na geometria do path — por isso aceita caminho de rede (`\\servidor\...`), outro drive (`Z:/...`) e `..`, casos que nenhuma âncora de pasta conseguiria autorizar.
  - `resolve_include` ganha o parâmetro *keyword-only* `shared: bool = False`; quando `True`, pula a checagem de contenção `is_within`. O **default preserva o comportamento atual** em todos os call sites — só os dois de ontologia (`compiler._collect_include_paths`, `lsp_adapter._load_context_from_project`) propagam a keyword. `INCLUDE ONTOLOGY` sem `SHARED` continua produzindo `ESCAPES_PROJECT` (E075) byte-idêntico, inclusive no LSP.
  - `IncludeNode` ganha `shared: bool = False`, serializado em `to_dict()`. `include_type` na gramática passa a aceitar `KW_SHARED?` antes de **qualquer** tipo; a restrição "só ONTOLOGY" (D13) é **semântica**, para dar mensagem pedagógica em vez de erro de sintaxe cru.
  - `SYNESIS_E084` (`SharedOnlyForOntology`): `INCLUDE SHARED` com tipo diferente de `ONTOLOGY` (`BIBLIOGRAPHY`/`ANNOTATIONS`) — o escape autorizado não vaza para tipos que a motivação (compartilhar vocabulário) não pediu.

### Documentation

- Plano de design da ligação multiprojeto revisado até a **Rev. 7** (`Planning/multiproject_key_ref.md`): reenquadramento `IDENTIFIES`/`REFERS TO` como PK/FK, remoção da âncora `.synstudy` em favor de `INCLUDE SHARED ONTOLOGY`, e correções de verificação contra o código (encaixe gramatical de `ON BIBLIOGRAPHY`, wiring de `resolve_include`, baseline de testes dinâmico).


## [0.7.0] - 2026-07-13

### Security

- **Path traversal via glob em `INCLUDE ANNOTATIONS`** (`synesis/compiler.py`, `synesis/parser/paths.py`)
  - O guard de contenção fechava caminhos literais (`"../x.syn"` → E075), mas o ramo de glob não passava por ele: `Path.glob` segue `..`, então `INCLUDE ANNOTATIONS "../../*.syn"` lia e parseava arquivos fora da pasta do projeto, cujo conteúdo entrava no projeto compilado e podia ser exfiltrado por qualquer exportador. Como arquivos `.synp` circulam entre pesquisadores e são gerados por LLM, é leitura arbitrária de arquivos a partir de dado não-confiável.
  - Correção: nova função `resolve_glob()` expande o padrão e filtra pelo mesmo invariante de contenção (`is_within`); matches que escapam viram E075 e não são lidos.
- **Leitura de arquivo sem limite de tamanho (DoS de memória)** (`synesis/parser/lexer.py` e demais loaders)
  - Os loaders liam o arquivo inteiro com `read_text()` sem checar tamanho. O LSP é processo de longa duração; um `.syn`/`.bib` de vários GB (por engano ou gerado por LLM) travava o editor. Correção: `read_source_file()` recusa arquivos acima de `MAX_SOURCE_BYTES` (32 MB) com `SourceFileTooLarge` (subclasse de `OSError`), reportado como `UnreadableIncludedFile` (E076). Ponto único de leitura para `.syn`/`.syno`/`.synp`/`.synt`/`.bib`.
- **CSV/formula injection nos exportadores** (`synesis/exporters/csv_export.py`)
  - Células cujo texto (não-confiável) começa com `= + - @ \t \r` eram executadas como fórmula/DDE ao abrir o CSV no Excel/LibreOffice. Correção: `_sanitize_cell()` prefixa essas células com aspa simples antes da escrita, sem alterar o valor exibido.
- **Higiene de supply chain** (`.github/`, `.pre-commit-config.yaml`)
  - GitHub Actions pinadas por SHA de commit (antes usavam tags móveis `@v4`/`@release/v1`, sujeitas a comprometimento upstream — o job `publish` tem `id-token: write`).
  - `dependabot.yml` (pip + github-actions) e `SECURITY.md` (política de reporte privado, modelo de ameaça de arquivos não-confiáveis) adicionados.
  - Novo job `security` no CI: `pip-audit` sobre as dependências de runtime declaradas (isolado dos extras `[dev]`, para ser determinístico) + Gitleaks (varredura de segredos no histórico). Gitleaks também adicionado ao `pre-commit`.

### Changed

- **CI honesto: removido o mascaramento do smoke test de compilação** (`.github/workflows/ci.yml`)
  - O passo de integração usava `synesis compile ... || true` sobre uma fixture (`tests/fixtures/valid_project`) que não existe, então nunca testava nada de fato. Agora compila a fixture real `tests/fixtures/Basic/project.synp`, sem `|| true`, e verifica que o JSON foi gerado — uma regressão na compilação de ponta a ponta passa a falhar o CI visivelmente.

### Added

- **Módulo `synesis/parser/paths.py`** — ponto único de resolução de caminhos declarados no `.synp`
  - `uri_to_path` / `path_to_uri`: conversão URI ↔ Path. Substitui três implementações divergentes que existiam em `lsp_adapter.py` (uma delas incorreta — ver Fixed).
  - `resolve_include(project_dir, raw)`: resolve o literal de `TEMPLATE`/`INCLUDE` contra o diretório do projeto e devolve `IncludeResolution` (caminho canônico + motivo da falha). Nunca levanta exceção.
  - `normalize_include_path`: canoniza `\` → `/` no literal do `.synp`, tornando portável um projeto escrito no Windows.
  - `canonical_path`: caminho na caixa real do disco. Necessário porque `Path.resolve()` não normaliza caixa — em FS case-insensitive `NOTES.SYN` e `notes.syn` são o mesmo arquivo mas comparam como paths distintos.
  - Novos erros pedagógicos em `synesis/ast/results.py`: `MissingAnnotationsFile` (E073), `MissingOntologyFile` (E074), `IncludePathEscapesProject` (E075), `UnreadableIncludedFile` (E076).
  - Suíte de regressão `tests/test_include_paths.py` (22 testes). Detecta o tipo de FS em runtime e afirma o comportamento correto tanto em case-sensitive quanto case-insensitive — os defeitos de caixa e de separador passariam despercebidos se testados apenas no Windows.

### Fixed

- **Arquivo declarado em `INCLUDE ANNOTATIONS`/`INCLUDE ONTOLOGY` mas inexistente derrubava a compilação** (`synesis/compiler.py`)
  - `_parse_nodes()` chamava `parse_file(path)` sem checar existência, e `_collect_include_paths()` devolvia o caminho mesmo quando o arquivo não estava no disco. O resultado era `FileNotFoundError` escapando de `SynesisCompiler.compile()`. `TEMPLATE` (`_safe_load_template`) e `INCLUDE BIBLIOGRAPHY` (`_check_bibliography_file`) já tinham a checagem defensiva; `ANNOTATIONS` e `ONTOLOGY` nunca a receberam.
  - Correção: `_collect_include_paths()` passa a resolver via `resolve_include()` e emite E073/E074 para os arquivos ausentes, devolvendo apenas os caminhos legíveis. Um `INCLUDE` quebrado não impede mais o parsing dos demais arquivos do projeto.
  - Efeito no LSP: o `FileNotFoundError` chegava à extensão como notificação genérica ("LSP Error", mensagem técnica sem localização). Agora chega como diagnóstico posicionado no `.synp`, sem alteração em `synesis-lsp` nem em `synesis-vscode` — o compilador voltou a ser a fonte de verdade.

- **Erro de sintaxe ou encoding inválido em arquivo incluído escapava como exceção** (`synesis/compiler.py`)
  - `SynesisSyntaxError` e `UnicodeDecodeError` levantados ao parsear um `.syn`/`.syno` incluído atravessavam `compile()` inteiro. O caso do erro de sintaxe é o mais frequente no uso real, e era o que menos informação dava ao usuário: nenhuma indicação de qual arquivo continha o problema.
  - Correção: `_parse_nodes()` e `_parse_single_annotation()` (worker de `ProcessPoolExecutor`) capturam ambos e emitem `UnreadableIncludedFile` (E076). O worker devolve a falha como string, pois exceções não são garantidamente picklable entre processos.

- **`INCLUDE` podia ler arquivos fora da pasta do projeto** (`synesis/compiler.py`, `synesis/parser/paths.py`)
  - Caminhos como `INCLUDE ANNOTATIONS "../../etc/passwd"` eram resolvidos sem validação de contenção — o compilador lia e parseava qualquer arquivo do sistema apontado pelo `.synp`. Relevante porque arquivos `.synp`/`.syn` circulam entre pesquisadores e são gerados automaticamente pelo `synesis-coder`.
  - Correção: `resolve_include()` recusa caminhos que escapem do diretório do projeto (E075). Subpastas (`entrevistas/e01.syn`) continuam válidas.

- **Conversão URI→Path quebrada no Windows** (`synesis/lsp_adapter.py`)
  - `_parse_with_error_handling()` usava `Path(file_uri.replace("file://", ""))`, que deixava a barra inicial antes da letra do drive (`/C:/x` → `\C:\x`, caminho inexistente) e não decodificava percent-encoding — um projeto em `Meus Documentos` ou com acentos no nome virava `meu%20projeto/anota%C3%A7%C3%B5es.syn`. O `file_path` resultante era passado ao `SynesisTransformer`, contaminando o `SourceLocation` de todos os nós daquele arquivo.
  - A conversão correta já existia duplicada em outros dois pontos do mesmo arquivo (`discover_context` e `find_workspace_root`), inline. Correção: as três cópias foram substituídas por `uri_to_path()`.

- **Divergência de caixa entre o `.synp` e o disco produzia erro falso-positivo** (`synesis/compiler.py`)
  - `validate_project_structure()` comparava `set()` de paths via `Path.resolve()`, que não normaliza caixa. Um `.synp` com `INCLUDE ANNOTATIONS "NOTES.SYN"` para o arquivo `notes.syn` no disco: em FS case-insensitive (Windows/macOS) o arquivo abria normalmente mas gerava `MissingAnnotationsInclude` (E061) espúrio — e, com dois `INCLUDE` de caixas diferentes para o mesmo arquivo, também `DuplicateSourceBibref` (E070) espúrio, pois o arquivo era parseado duas vezes. Em FS case-sensitive (Linux) o mesmo `.synp` simplesmente crashava. O mesmo projeto se comportava de três formas distintas nos três sistemas.
  - Correção: comparações passam a usar `canonical_path()` (caixa real do disco). `SourceLocation.file` também passa a carregar a caixa do disco em vez da escrita no `.synp` — sem isso o LSP publicava diagnósticos numa URI (`.../ANNOTATIONS.SYN`) que o editor não reconhece, e o usuário não via o squiggle.

- **Separador `\` em `INCLUDE` não resolvia fora do Windows** (`synesis/compiler.py`, `synesis/parser/paths.py`)
  - `INCLUDE ANNOTATIONS "entrevistas\e01.syn"` — natural para quem escreve o `.synp` no Windows — funcionava lá e falhava no Linux/macOS, onde `\` é caractere válido de nome de arquivo e o caminho era interpretado literalmente. Correção: `normalize_include_path()` canoniza o separador antes da resolução.

### Changed

- **Assinatura de `SynesisCompiler.parse_annotations()` e `parse_ontologies()`** (`synesis/compiler.py`, `synesis/cli.py`)
  - Passam a devolver um `ValidationResult` adicional com os erros de carregamento (E073–E076), agregado em `compile()` e na CLI: `parse_ontologies()` → `(ontologies, result)`; `parse_annotations()` → `(sources, items, result)`. `_collect_include_paths()` e `_parse_nodes()` seguem o mesmo padrão. Métodos internos ao compilador; a API pública (`synesis.load()`, `CompilationResult`) não muda.
- **`SynesisCompiler.load_bibliography()` e `load_template()`** resolvem o caminho via `resolve_include()`, ganhando normalização de separador e contenção. A distinção semântica de `load_bibliography()` (`None` = sem `INCLUDE BIBLIOGRAPHY`, `{}` = declarada mas ilegível) é preservada.

## [0.6.0] - 2026-06-22

### Added

- **`OPTIONAL BUNDLE` em templates** (`synesis/grammar/synesis.lark`, `synesis/parser/transformer.py`, `synesis/ast/nodes.py`, `synesis/parser/template_loader.py`, `synesis/semantic/validator.py`, `synesis/exporters/csv_export.py`, `synesis/exporters/xls_export.py`, `synesis/exporters/alpaca_export.py`)
  - Nova cláusula `OPTIONAL BUNDLE field1, field2` em blocos `SCOPE FIELDS`. Semântica: ausência total do bundle é válida; presença parcial gera `MissingBundleField` (E016); contagens divergentes geram `BundleCountMismatch` (E017). O `REQUIRED BUNDLE` existente não foi alterado.
  - `TemplateNode` ganha o campo `optional_bundles: Dict[Scope, List[Tuple[str, ...]]]` com `default_factory=dict`; `to_dict()` o serializa. Retrocompatível: templates sem `OPTIONAL BUNDLE` produzem dicionário vazio.
  - `validate_optional_bundle` é uma função separada de `validate_bundle` (classificada CRITICAL pelo GitNexus) — sem alteração na lógica de REQUIRED BUNDLE.
  - Exporters CSV, XLS e Alpaca incluem campos de `optional_bundles` nas funções de expansão de linhas e mapeamento de bundle (`_collect_item_bundle_fields`, `_build_bundle_map`).
  - `synesis_standalone.py` regenerado com `compress=True` a partir da gramática atualizada.
  - Fixture `tests/fixtures/T09-OptionalBundle/` com 4 cenários: ausência total (válido), presença parcial (E016), contagem divergente (E017), bundle completo (válido).

### Fixed

- **E001 (`UnregisteredSource`) espúrio em projetos sem `INCLUDE BIBLIOGRAPHY`** (`synesis/compiler.py`, `synesis/api.py`)
  - `compiler.load_bibliography()` retornava `{}` quando não havia declaração `INCLUDE BIBLIOGRAPHY`. O validador, com guarda `if self.bibliography is None`, interpretava `{}` como "bib declarada mas vazia" e validava todos os `@bibref` contra um dicionário vazio, gerando E001 em cascata.
  - Correção: `load_bibliography()` retorna `None` quando não há `INCLUDE BIBLIOGRAPHY`. A distinção semântica é preservada: `None` → sem declaração, validação desativada; `{}` → bib declarada mas vazia, validação ativa e reporta E001. A guarda `is None` no validador permanece intocada.
  - O check E070 (`DuplicateSourceBibref`) é ortogonal à bibliografia e sobrevive à correção: projetos sem bib com `@silva2026` + `@SILVA2026` produzem 0× E001 e 1× E070, conforme verificado empiricamente.

- **`_has_chain_relations` ignorava campos `TYPE CHAIN` com nome customizado** (`synesis/exporters/json_export.py`)
  - `_has_chain_relations()` buscava `template.field_specs.get("chain")` — nome literal. Campos `TYPE CHAIN` renomeados (ex.: `causal_chain`) eram invisíveis à função, fazendo com que os triples do JSON saíssem com `relation='IMPLICIT'` em vez das relações nomeadas declaradas.
  - Correção: a função agora itera `template.field_specs.values()` verificando `spec.type == FieldType.CHAIN and spec.relations`, espelhando o padrão já adotado em `semantic/linker.py`.

- **`ARITY = 2.0` desativava silenciosamente a validação de aridade** (`synesis/parser/template_loader.py`, `synesis/ast/results.py`)
  - `_validate_chain_arity` chamava `int("2.0")`, que lançava `ValueError` capturado com `return None`, desativando toda a validação de arity para aquele campo sem nenhum aviso ao usuário.
  - Correção: `_check_invalid_arity_operator` em `template_loader.py` detecta operador válido com valor não-inteiro e emite `NonIntegerArityValue` (novo erro E060) antes que a execução chegue ao `int()`. O erro é explícito e pedagógico.

- **Bibrefs puramente numéricos (`@2026`, `@001`) eram rejeitados pelo parser** (`synesis/grammar/synesis.lark`, `synesis/grammar/synesis_standalone.py`)
  - `BIBREF: "@" /[a-zA-Z][a-zA-Z0-9_-]*/` exigia letra como primeiro caractere, herança da convenção BibTeX. Com SOURCE como unidade de evidência genérica, identificadores numéricos são casos de uso legítimos (entrevistas numeradas, anos, IDs institucionais).
  - Correção: primeiro caractere relaxado para `[a-zA-Z0-9]`. O `@` inicial é desambiguador suficiente — sem colisão com `NUMBER` nem `TEXT_LINE`. Projetos com bib e chaves numéricas passam a funcionar de ponta a ponta.

- **Nomes de campo que começam com keyword de tipo causavam `UnexpectedToken`** (`synesis/grammar/synesis.lark`, `synesis/grammar/synesis_standalone.py`)
  - Tokens como `KW_CODE.5: /code/i` venciam `FIELD_NAME.1` no lexer contextual, casando apenas o prefixo (`code` em `code_quality`) e deixando `_quality: x` como `TEXT_LINE` órfão.
  - Correção: cada keyword-type ganhou lookahead negativo `(?![\p{L}\p{N}_-])` na própria declaração do terminal, bloqueando o match apenas quando a keyword forma o nome inteiro do campo. `code_quality`, `chain_length`, `date_created`, `topic_area` etc. passam a parsear corretamente; keywords exatas (`code`, `chain`) continuam roteadas pelas alternativas explícitas de `field_key`.

## [0.5.7] - 2026-06-15

### Changed

- **`ValidationResult.to_diagnostics(verbose=False)`** — novo modo compacto para exibição ao usuário pesquisador (`synesis/ast/results.py`)
  - `verbose=True` (padrão): comportamento inalterado — mensagens pedagógicas completas para o LSP e para o LLM de auto-correção.
  - `verbose=False`: usa `to_cli_line()` por erro; agrupa todos os avisos `UndefinedCode` em um bloco único com contagem de ocorrências por código, ordenados por frequência; acrescenta dica `synesis-coder ontology` quando há códigos sem definição. Reduz saída de centenas de linhas repetidas para ~10 linhas no caso típico.
- **`MemoryCompilationResult.get_diagnostics(verbose=True)`** e **`CompilationResult.get_diagnostics(verbose=True)`** — repassa o kwarg `verbose` para `to_diagnostics()`. Default retrocompatível; nenhum chamador existente quebra.

## [0.5.6] - 2026-06-12

### Added

- **Verbosity flags `-v`/`-q` on `synesis` CLI** (`synesis/cli.py`)
  - `-v` / `--verbose` (count): raises log level to DEBUG. Repeatable.
  - `-q` / `--quiet` (count): lowers to WARNING (`-q`) or ERROR (`-qq`). Repeatable.
  - Implemented via `_configure_logging(verbose, quiet)` helper using `logging.basicConfig`.
  - `Global Options:` section added to `_build_main_help()` output — consistent with synesis-coder style.
  - No impact on compilation output; only controls Python logging channel.

## [0.5.5] - 2026-06-11

### Added

- **Quality toolchain and CI** (`pyproject.toml`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`)
  - `ruff==0.15.17` and `mypy==1.15.0` added to `dev` extras (pinned, shared across ecosystem).
  - `[tool.ruff]`: `line-length=100`, `target-version="py310"`; lint rules `["E","F","I","UP","B","SIM","C4"]`.
  - `[tool.mypy]`: `ignore_missing_imports=true`, `disallow_untyped_defs=false` (lenient baseline).
  - `.pre-commit-config.yaml`: `ruff` (lint + `--fix`), `ruff-format`, `mypy`, `end-of-file-fixer`, `trailing-whitespace`, `check-yaml`, `check-toml`, `check-merge-conflict`.
  - CI workflow (3 OS × 3 Python versions): `test` (pytest + coverage), `lint` (ruff + mypy), `build` (wheel + twine check), `integration` (`synesis --help/--version`).

- **CLI snapshot tests** (`tests/test_cli.py`)
  - Subprocess-based tests asserting structural anchors in `--help` output (title, `Usage:`, `Commands:`, subcommand names) and `--version` correctness — serve as regression guard for CLI refactors.

### Changed

- **CLI rewritten with Unix-style output, colors, and English-only interface** (`synesis/cli.py`)
  - Replaced the ad-hoc `_print_help()` function with a `_SynesisGroup` / `_SynesisCommand` architecture identical to the synesis-coder CLI pattern.
  - `_build_main_help()`: fully custom help rendered via `sys.stdout.buffer` with explicit UTF-8 encoding, bypassing Click's codec path to prevent character corruption on Windows terminals.
  - Commands grouped into three semantic sections: "Project Management", "Compilation & Export", "Validation & Debugging".
  - ANSI colors applied consistently: section headers in yellow/bold, command names in green/bold, option flags in cyan — colors suppressed automatically when stdout is not a TTY.
  - Global column alignment computed once across all groups (`col = max(cmd_names_len) + 2`), ensuring all command names align at the same column regardless of group.
  - `_SynesisCommand` subclass overrides `format_epilog` to write epilog lines verbatim (no Click reflowing), enabling structured `Examples:` blocks per subcommand.
  - `_ex(*lines)` helper colorizes example blocks: `synesis` in green/bold, subcommand names in green, `--flags` in cyan, `# comments` in bright_black.
  - All four subcommands (`compile`, `check`, `validate-template`, `init`) now carry colored `Examples:` epilogs.
  - `--version` handled via `@click.version_option`; `--help` via `get_help()` override — both paths write UTF-8 directly.
  - All user-facing strings translated to English; internal variable names and comments unchanged.

## [0.5.4] - 2026-06-10

### Changed

- **Campos `TYPE CHAIN` e `TYPE CODE` aceitam qualquer nome de campo** (`synesis/parser/transformer.py`, `synesis/semantic/validator.py`, `synesis/semantic/linker.py`)
  - Até v0.5.3.3, o compilador exigia que campos `TYPE CHAIN` se chamassem literalmente `chain`/`chains` e campos `TYPE CODE` se chamassem `code`/`codes`. Qualquer outro nome produzia `InvalidFieldType: expected chain, actual str` em todos os ITEMs que usavam o campo.
  - **Causa raiz:** `transformer.py:field_entry` convertia o valor para `ChainNode` apenas se `_is_chain_field_name(name)` fosse verdadeiro — qualquer outro nome despejava o valor como `str` em `extra_fields`. O validador (passo 6) lia a string e emitia `InvalidFieldType`; o linker (passo 7), que já suportava campos CHAIN genéricos por `spec.type`, rodava tarde demais.
  - **`transformer.py`**: `field_entry` passa a converter para `ChainNode` por **estrutura** (presença de `->` no valor), não por nome. Nova helper `_lines_contain_chain()` detecta `->` em valores multi-linha. `item_block` roteia `ChainNode` com nome não-canônico para `extra_fields` preservando o tipo.
  - **`validator.py`**: `__post_init__` pré-indexa `_chain_field_specs` (todos os campos `TYPE CHAIN` do template, análogo ao `_code_field_names` existente). `_validate_codes_defined` e `_validate_chains` iteram sobre `_chain_field_specs` em vez de fixar o literal `field_specs.get("chain")` — validação de arity, relações e `UndefinedCode` funciona para qualquer nome de campo CHAIN.
  - **`linker.py`**: `_has_chain_relations` itera por tipo (`spec.type == FieldType.CHAIN`) em vez de buscar pelo literal `"chain"`.
  - **Compatibilidade retroativa total:** campos nomeados `chain`/`code` continuam com comportamento idêntico — as condições novas são superconjuntos das anteriores. Projetos existentes não precisam de nenhuma alteração.
  - **Validação verificada:** `InvalidChainRelation`, `ChainArityViolation`, `SimpleChainWithRelationsRequired`, `UndefinedCode` em contexto CHAIN — todos funcionam corretamente para campos com nome descritivo (ex: `FIELD causal_chain TYPE CHAIN ... RELATIONS`).

## [0.5.3.3] - 2026-06-01

### Changed

- **Projeto basico e scaffold `synesis init` agora incluem `GUIDELINES`** (`synesis/cli.py`, `README.md`, `case-studies/Basic/template.synt`)
  - Os seis campos do template introdutorio (`description`, `citation`, `note`, `code`, `definition`, `group`) agora incorporam instrucoes curtas para anotadores humanos e agentes de IA.
  - As orientacoes cobrem resumo de fontes, extracao literal de excertos, elaboracao de memos analiticos, reutilizacao de codigos da ontologia, definicao de criterios de aplicacao e agrupamento tematico em categorias amplas.
  - O exemplo completo do `README.md`, o projeto `case-studies/Basic` e novos projetos criados por `synesis init` permanecem sincronizados.
  - Mudanca aditiva: a estrutura de dados do exemplo nao foi alterada; os blocos sao exportados como `field_specs.<campo>.guidelines` no JSON compilado.

## [0.5.3.2] - 2026-05-21

### Fixed

- **Deteccao de chaves BibTeX com `@` no inicio** (`synesis/parser/bib_loader.py`)
  - Entradas no formato `@book{@BibliaNVT,...}` — onde o `@` faz parte da chave — eram parseadas com sucesso pelo bibtexparser mas armazenadas com chave inválida (`@biblianvt`). Isso impedia a correspondência com o `@bibref` da anotação, gerando E001 (`UnregisteredSource`) com sugestão incorreta (`@@biblianvt`).
  - `detect_malformed_entries()` estendida com um segundo caso de detecção: inspeciona `bib_database.entries` em busca de entradas cujo `ID` começa com `@`. O `@` inicial é removido antes de reportar (`clean_key = entry_id.lstrip("@")`), evitando duplo `@` na mensagem E072 e garantindo que `malformed_bib_keys` suprima corretamente o E001 correspondente.

- **Sugestoes de bibref sem `@` duplicado e com ate 3 alternativas** (`synesis/semantic/validator.py`, `synesis/ast/results.py`)
  - `_validate_bibref()`: chaves passadas ao `suggest_bibref` agora passam por `lstrip("@")`, eliminando sugestoes com `@@` independente do conteúdo do dicionário `.bib`.
  - `UnregisteredSource.to_cli_line()` e `to_diagnostic()`: exibem todas as sugestoes retornadas (ate 3), separadas por vírgula, no lugar de apenas a primeira.

## [0.5.3.1] - 2026-05-21

### Fixed

- **Supressao de erros `SYNESIS_E001` em cascata quando o `.bib` e malformado** (`synesis/semantic/validator.py`, `synesis/compiler.py`, `synesis/cli.py`, `synesis/api.py`)
  - Quando uma entrada do `.bib` era malformada (E072), o compilador tambem emitia um `UnregisteredSource` (E001) para cada `@bibref` que apontava para essa entrada — com uma "sugestao de correcao" incorreta apontando para outra chave de referencia. O comportamento gerava erros em cascata que escondiam a causa raiz (E072) e induziam o usuario a renomear corretamente um `@bibref` para uma referencia errada.
  - Fix: `SemanticValidator` agora recebe o conjunto de chaves malformadas (`malformed_bib_keys`) detectadas na etapa de validacao de formato do `.bib`. Em `_validate_bibref()`, bibrefs que correspondem a uma entrada malformada sao silenciados — o diagnostico E072 ja aponta o problema correto no `.bib`. A mudanca e puramente defensiva e nao afeta a validacao de bibrefs para entradas `.bib` validas.
  - Impacto zero no `synesis-lsp`: o caminho de validacao de arquivo unico (`validate_document`) ja era marcado como fora de escopo para deteccao de formato de `.bib`. O caminho de workspace (`validateWorkspace` → `SynesisCompiler.compile()`) beneficia-se automaticamente.

## [0.5.3] - 2026-05-21

### Added

- **Deteccao de entradas BibTeX malformadas no arquivo `.bib`** (`synesis/parser/bib_loader.py`, `synesis/ast/results.py`, `synesis/compiler.py`, `synesis/api.py`)
  - Novo erro `MalformedBibliographyEntry` (`SYNESIS_E072`): quando uma entrada do `.bib` nao esta em formato BibTeX valido — sem tipo de entrada, chave fora de chaves, ou campos com `:` no lugar de `=` — o compilador emite um diagnostico educativo apontando o proprio `.bib` e a linha da entrada, com exemplo do formato correto.
  - Causa do problema corrigido: o `bibtexparser` v1.4.4 nao lanca excecao com entradas malformadas — trata o bloco invalido como "comentario implicito" (armazenado em `BibDatabase.comments`, nunca em `entries`). O resultado era `load_bibliography()` retornar vazio e cada `@bibref` falhar depois como "referencia nao encontrada", apontando o arquivo `.syn` errado e escondendo a causa raiz no `.bib`.
  - `detect_malformed_entries(content)` em `bib_loader.py`: inspeciona `BibDatabase.comments` em busca de blocos iniciados por `@` (entradas que o parser nao reconheceu), extrai a chave suspeita e localiza a linha no conteudo original. Nao altera as assinaturas de `load_bibliography` / `load_bibliography_from_string` — mudanca puramente aditiva.
  - `SynesisCompiler._check_bibliography_format()`: nova etapa do pipeline, espelhando `_check_bibliography_file()` (erro 63), executada antes do carregamento da bibliografia.
  - Integrado tambem na API in-memory (`synesis.load()`), que passa a reportar o erro em `validation_result`.
  - Cobertura no VSCode sem alterar o `synesis-lsp`: a validacao de workspace do LSP ja roteia cada erro para o URI do seu `location.file` via `group_diagnostics_by_file()` — o diagnostico aparece no painel Problems atribuido ao arquivo `.bib`.

## [0.5.2.1] - 2026-05-21

### Fixed

- **Identificadores Unicode aceitos em nomes de conceitos e códigos** (`synesis/semantic/validator.py`)
  - A regex de validação de identificadores (erro 33) usava `[^a-zA-Z0-9_\-]`, rejeitando qualquer caractere fora do ASCII — incluindo letras acentuadas como `ç`, `ã`, `é`, `ü`. Isso causava `InvalidIdentifierCharacter` em conceitos de ontologia com nomes em português, espanhol ou qualquer idioma com diacríticos (ex.: `Perseguições`, `Conflitos`).
  - Contraste com a gramática: os tokens `IDENTIFIER`, `CONCEPT_NAME`, `CODE_ELEMENT` e `CHAIN_ELEMENT` em `synesis.lark` já usam `\p{L}` com flag Unicode, aceitando qualquer letra Unicode desde o parser. O validador semântico era o único ponto que bloqueava esses caracteres.
  - Fix: regex substituída por `[^\w\-]` com `re.UNICODE`. `\w` em modo Unicode cobre `[a-zA-Z0-9_]` mais qualquer letra ou dígito Unicode, alinhando o validador ao que o parser já aceita. Nomes ASCII não são afetados.

## [0.5.2] - 2026-05-15

### Changed

- **Paralelização de `parse_annotations` migrada para multiprocessing** (`synesis/compiler.py`)
  - `ThreadPoolExecutor` substituído por `ProcessPoolExecutor` no caminho paralelo de `parse_annotations()`. O parser Lark (incluindo o standalone gerado e o `SynesisIndenter`) é puramente Python; com a GIL, 4 worker threads serializavam o trabalho CPU-bound e ainda adicionavam overhead de coordenação. A paralelização introduzida na v0.4.0 era, na prática, uma regressão para projetos grandes: medido contra `Nave_Topical_Concordance` (26 arquivos `.syn`, 82.826 items, 8.6 MB), `ThreadPoolExecutor(4)` levava 39.2s — pior que rodar sequencial (12.0s).
  - Com `ProcessPoolExecutor(4)`, cada worker tem sua própria GIL e o parsing escala de fato: o mesmo projeto cai para ~4.0s (≈10× mais rápido que a versão anterior, ≈3× mais rápido que sequencial). Tempo total de compilação no Nave: ~42s → ~7s.
  - Threshold ajustado de `len(paths) <= 2` para `len(paths) <= 3`: o custo de spawn de processos no Windows (~50-100 ms por worker) só é amortizado a partir de 4 arquivos `.syn`. Projetos pequenos seguem no caminho sequencial sem overhead.
  - Remoção do pre-warm `create_parser()` na main thread antes do spawn: era específico ao modelo thread-local; com processos, cada worker importa `synesis_standalone` no seu próprio startup.
  - `_parse_single_annotation` já era function module-level (introduzida em 0.4.0 justamente para ser picklable) — nenhuma adaptação adicional foi necessária. Os nós AST (`SourceNode`, `ItemNode`, `ChainNode`, `SourceLocation`, enums) são `@dataclass` com tipos primitivos, picklados automaticamente pelo IPC do `multiprocessing`.

## [0.5.1] - 2026-04-09

### Fixed

- **Filtro de sentinelas em ORDERED/ENUMERATED** (`synesis/exporters/alpaca_export.py`)
  - Valores com `index=0` ou label `Undefined/None/N/A` eram incluídos na lista de opções das instruções ORDERED/ENUMERATED, treinando o LLM a reconhecer "Undefined" como resposta válida. Esses são marcadores estruturais de dados faltantes no compilador, não alvos de classificação.
  - Fix: `_is_sentinel_value()` detecta sentinelas por `index == 0` ou label em `{"undefined", "none", "n/a", "not available"}` e os remove das opções e dos outputs gerados.

- **Instrução abreviada para ORDERED com muitos valores** (`synesis/exporters/alpaca_export.py`)
  - Campos ORDERED com > 6 valores (ex: escala Dooyeweerd com 15 aspectos) listavam todas as opções na instrução, tornando-a excessivamente densa e desperdiçando tokens no fine-tuning.
  - Fix: quando `len(meaningful_values) > 6`, a instrução usa forma abreviada com exemplos representativos: `"Classify the concept 'X' into the most appropriate level of '...' (e.g., Quantitative, Spatial, ..., Fiducial)."` — o modelo já possui conhecimento latente dessas categorias e só precisa do vínculo conceito→nível.
  - Fix colateral: corrigido bug de `{{concept}}` (double brace) na forma abreviada que gerava `'{Cost}'` em vez de `'Cost'` nas instruções.

- **Citação bibliográfica legível em pares SOURCE** (`synesis/exporters/alpaca_export.py`)
  - Instruções SOURCE usavam apenas a chave BibTeX (`"Describe the source 'jenal2021' regarding: ..."`) — chave opaca que força o LLM a memorizar IDs arbitrários sem generalização.
  - Fix: `_format_citation()` extrai `author`, `title` e `year` da `BibEntry` e formata como `"Regarding Jenal et al. (2021) – 'Technological Transformation Processes...'", describe: ..."` — grounding real na referência bibliográfica.
  - `_format_authors()` normaliza strings BibTeX: 1 autor → `"Smith"`, 2 → `"Smith and Doe"`, 3+ → `"Smith et al."`.
  - Fallback gracioso para bibrefs sem entrada na bibliografia (mantém a chave).

- **Divisão de TOPIC_INDEX com muitos conceitos** (`synesis/exporters/alpaca_export.py`)
  - Tópicos com muitos conceitos (ex: "Behavior" com 40+ itens) geravam um único par com output excessivamente longo, de difícil aprendizado.
  - Fix: tópicos com > 15 conceitos são divididos em partes de 15 com instrução numerada `"(part 1 of 2)"`, garantindo que todos os conceitos sejam cobertos sem sobrecarregar nenhum par.

## [0.5.0] - 2026-04-09

### Added

- **Exportador Alpaca JSONL** (`synesis/exporters/alpaca_export.py`)
  - Novo módulo `alpaca_export` gera pares `{"instruction", "input", "output"}` para fine-tuning de LLMs diretamente a partir de qualquer projeto Synesis compilado — sem dependência de IA (Camada 1 estática, determinística).
  - `build_alpaca_pairs(linked, template, bibliography)` — retorna lista de pares em memória.
  - `export_alpaca(linked, output_path, template, bibliography)` — serializa como JSONL em disco.
  - Geração template-driven por tipo de campo:
    - **QUOTATION + MEMO (bundle)**: pares de interpretação analítica com trecho como `input` e memo como `output`.
    - **CHAIN + MEMO (bundle)**: pares causais com tripla + memo concatenados no `output` (`"A -> REL -> B. {memo}"`).
    - **CHAIN (sem bundle)**: pares de triplas causais com a QUOTATION do item como `input`.
    - **MEMO autônomo**: pares de interpretação analítica usando a QUOTATION como `input`.
    - **CODE**: pares de codificação conceitual com todos os códigos do item no `output`.
    - **ONTOLOGY TEXT**: pares de definição conceitual por conceito (`input` vazio).
    - **ONTOLOGY TOPIC**: pares de categorização temática por conceito.
    - **ONTOLOGY ENUMERATED/ORDERED**: pares de classificação com opções no enunciado.
    - **ONTOLOGY SCALE**: pares de escala numérica com intervalo no enunciado.
    - **SOURCE TEXT/MEMO/QUOTATION**: pares de descrição de fontes bibliográficas.
    - **Pares agregados** de `all_triples`: conceitos com ≥ 2 triples distintas entrantes.
    - **Pares de topic_index**: tópicos com ≥ 2 conceitos listam todos os membros.
  - Deduplicação exata por `(instruction, output)` — sem colisões entre geradores.
  - Descarte automático de `output` com menos de 5 caracteres.
  - BUNDLE-aware: detecta `(CHAIN, MEMO)` e `(QUOTATION, MEMO)` via `template.bundled_fields` — MEMOs bundled com CHAIN não são processados como MEMO autônomos.
  - Integrado em `CompilationResult.to_alpaca(path)` (`compiler.py`), `MemoryCompilationResult.to_alpaca_pairs()` (`api.py`) e opção `--alpaca` na CLI.
  - Validado em `social_acceptance` (452 sources, 1.505 items, 2.211 chains): **13.699 pares** gerados.

- **Opção `--alpaca` na CLI** (`synesis/cli.py`)
  - `synesis compile projeto.synp --alpaca dataset.jsonl` exporta JSONL de fine-tuning junto com os demais artefatos.
  - Compatível com `--force` e com qualquer combinação de `--json`, `--csv`, `--xls`.

- **Módulo `_helpers.py`** (`synesis/exporters/_helpers.py`)
  - Funções compartilhadas entre `csv_export`, `xls_export` e `alpaca_export`:
    - `_get_field_names_for_scope(template, scope)` — lista de nomes de campo para um dado scope.
    - `_get_field_names_for_scope_and_types(template, scope, types)` — filtrado por tipo.
    - `_get_item_field_value(item, name)` — acesso unificado a campos de ItemNode (extra_fields + campos canônicos).
    - `_get_ontology_field_value(ontology, name)` — acesso unificado a campos de OntologyNode.

### Changed

- **JSON v3.0** (`synesis/exporters/json_export.py`)
  - Campos de ontologia agora são planos no objeto (`"topic": "Theme"` em vez de `"fields": {"topic": "Theme"}`).
  - Chains exportadas como lista de objetos `{"from", "relation", "to"}` em vez de lista de nodes.
  - Seção `bibliography` enriquecida com os campos SOURCE do template (ex: `epistemic_model`, `method`).
  - Corrigido **bug de `frequency`/`source_count` sempre zero** em projetos cujos conceitos aparecem exclusivamente em campos CHAIN: `_build_chain_usage()` itera todos os chains do corpus para mapear conceitos → items, complementando o `code_usage` do linker que só registra referências diretas via CODE/ITEM.
  - `synesis2neo4j` e `synesis2graph` atualizados para consumir o formato v3.0 flat.

### Fixed

- **`frequency` e `source_count` sempre 0 em projetos CHAIN-only** (`synesis/exporters/json_export.py`)
  - Projetos que atribuem conceitos exclusivamente via campos CHAIN (sem campos CODE) tinham `item.codes = []`, portanto `linked.code_usage = {}`. Todos os conceitos da ontologia apareciam com `frequency: 0` e `source_count: 0` no JSON exportado.
  - Fix: `_build_chain_usage()` extrai ocorrências de conceitos dos chains de todos os items, e `_build_ontology_schema()` combina `code_usage` (direto) + `chain_usage` (via chains) para calcular `frequency` e `source_count` corretos.

## [0.4.7] - 2026-03-19

### Fixed
- **Race condition no parser paralelo** (`synesis/parser/lexer.py`)
  - O `SynesisIndenter` era singleton via `@lru_cache`, compartilhado entre todas as threads do `ThreadPoolExecutor` usado em `parse_annotations`. O estado mutável do Indenter (`indent_level`, `paren_level`) era corrompido quando múltiplas threads chamavam `parser.parse()` simultaneamente, produzindo erros espúrios de indentação (`_INDENT` inesperado) em projetos com mais de 2 arquivos `.syn`.
  - Fix: `create_parser()` migrado de `@lru_cache` para `threading.local` — cada thread recebe sua própria instância do parser (incluindo `SynesisIndenter`), criada uma vez na primeira chamada por thread.
  - Custo: ~4ms na primeira chamada por thread; zero nas subsequentes. Compilação sequencial (≤2 arquivos) não é afetada.

- **TAB misturado com espaços causa falha de parse** (`synesis/parser/lexer.py`)
  - O parser standalone Lark trata TAB e espaços como tokens distintos no terminal `NEWLINE`. Arquivos `.syn` com TAB em uma linha e espaços nas demais (comportamento comum de editores com `insertSpaces=false`) causavam `UnexpectedToken(_INDENT)` mesmo que a indentação numérica fosse equivalente (1 TAB = 4 espaços).
  - Fix: normalização `\t → "    "` em `parse_string()` antes do parse, com guard `if "\t" in content` para custo zero em arquivos sem TAB.

## [0.4.6] - 2026-03-19

### Fixed
- **`DuplicateSourceBibref` (E070) não reportado pelo LSP** (`synesis/lsp_adapter.py`)
  - `validate_single_file` validava cada `SourceNode` isoladamente via `SemanticValidator` — nunca acumulava o conjunto completo para checar bibrefs duplicados entre blocos SOURCE.
  - O erro era detectado apenas pelo CLI (fase de linking no `Linker._check_duplicate_source_bibrefs`), invisível no VSCode.
  - Fix: adicionada checagem cross-node em `_validate_semantics` após coleta dos sources — replica exatamente a lógica do Linker usando `normalize_bibref` para consistência (case-insensitive).
  - Fix: `filename` na mensagem de diagnóstico decodificado via `urllib.parse.unquote` — evita exibição de `%3A` em vez de `:` em paths Windows.

## [0.4.5] - 2026-03-18

### Fixed
- **API pública do `lsp_adapter.py`** — 3 funções privadas promovidas a nomes públicos com aliases backward-compat:
  - `_find_workspace_root` → `find_workspace_root`
  - `_discover_context` → `discover_context`
  - `_invalidate_cache` → `invalidate_cache`
  - Aliases `_find_workspace_root = find_workspace_root` etc. garantem que imports existentes não quebram.
  - Chamadas internas (`validate_single_file`, `discover_context`) atualizadas para usar os nomes públicos.

### Removed
- **`synesis/parser/error_handler.py`** — arquivo de código morto deletado.
  - Continha `SynesisErrorHandler` como `@dataclass(frozen=True)` com API incompatível com o handler ativo (`synesis/error_handler.py`).
  - Zero imports em qualquer repositório do ecossistema. Nunca exportado por `synesis/parser/__init__.py`.

## [0.4.4] - 2026-03-17

### Fixed
- **Ontologia não carregada no contexto LSP** (`synesis/lsp_adapter.py`)
  - `_load_context_from_project` carregava template e bibliografia mas retornava sempre `ontology_index={}` — o campo `INCLUDE ONTOLOGY` do `.synp` era ignorado. Resultado: `validate_single_file` via LSP reportava todos os códigos como "não definidos na ontologia", mesmo com a ontologia corretamente declarada.
  - Fix: adicionado bloco "3. CARREGAR ONTOLOGIAS" em `_load_context_from_project` — itera `project.includes`, filtra `include_type == "ONTOLOGY"`, parseia cada `.syno` via `parse_file` + `SynesisTransformer` e popula `ontology_index` com os `OntologyNode` encontrados. Mesmo padrão já usado pelo compilador (`compiler.py:parse_ontologies`).
  - Verificado: `validate_single_file` no projeto Basic agora encontra `['Social_Cohesion', 'Collective_Action']` na ontologia e retorna 0 erros.

## [0.4.3] - 2026-03-17

### Fixed
- **`_find_workspace_root` e `_discover_context` falham silenciosamente no Windows** (`synesis/lsp_adapter.py`)
  - `Path(file_uri.replace("file://", ""))` transformava `file:///C:/...` em `/C:/...` — caminho inválido no Windows — fazendo `_find_workspace_root` retornar `None`. `_discover_context` então retornava contexto vazio e `validate_single_file` validava arquivos sem template, gerando **zero diagnósticos** mesmo com erros reais presentes.
  - Fix: substituído por `urlparse` + `unquote` com normalização de drive Windows (`/C:/...` → `C:/...`) — mesmo padrão já usado em `server.py:_normalize_workspace_path`. Aplicado em dois locais: `_find_workspace_root` (linha 484) e `_discover_context` (linha 355).
  - Verificado: `validate_single_file` com URI `file:///` passou de 0 para 10 diagnósticos no case-study T01.

## [0.4.2] - 2026-03-15

### Fixed
- **Bloco `GUIDELINES` aceita qualquer conteúdo de texto** (`grammar/synesis.lark`, `parser/transformer.py`, `grammar/synesis_standalone.py`)
  - O lexer tokenizava keywords (`CODE`, `CHAIN`, `DESCRIPTION`, etc.) com prioridade `.5` antes do terminal `TEXT_LINE` (.3), causando falha de parse quando linhas do GUIDELINES continham nomes de campos ou commands (ex: `CODE: Use taxonomy codes`).
  - Solução: regra `guideline_line` + `guideline_token` que aceita explicitamente qualquer keyword, `IDENTIFIER`, `FIELD_NAME`, `NUMBER`, `BIBREF`, `COLON`, `","`, `"->"` como texto. O transformer `guideline_line` reconstrói a linha sem espaço desnecessário antes de `:`.
  - `synesis_standalone.py` regenerado com a nova gramática.

## [0.4.1] - 2026-03-15

### Added

- `ast/results.py`: 38 novas subclasses `ValidationError` cobrindo erros de template (Fase 1),
  anotações (Fase 2), entidades cruzadas (Fase 3) e estrutura de projeto (Fase 4) — elevando de
  19 para 57 subclasses tipadas no total:
  - **Fase 1 — Validação estrutural de template:** `DuplicateFieldName`, `UndefinedFieldInScopeFields`,
    `OrphanFieldDefinition`, `SingleFieldBundle`, `FieldScopeListMismatch`, `ChainWithoutArity`,
    `ArityRelationsMismatch`, `OrderedWithoutValues`, `EnumeratedWithoutValues`, `ScaleWithoutFormat`,
    `InvalidFormatSyntax`, `InvalidArityOperator`, `FormatOnNonScale`, `ArityOnNonChain`,
    `RelationsOnNonChain`, `DuplicateScopeBlock`, `ValueWithWhitespace`, `DuplicateValue`
    (erros 18, 39–59, 69 do inventory).
  - **Fase 2 — Validação semântica de anotações:** `OntologyWithoutTemplateFields`,
    `QualifiedChainWithoutRelations`, `SimpleChainWithRelationsRequired`, `EmptyItemBlock`,
    `DecimalInIntegerScale`, `DuplicateCodeInField`, `TopicWithSpaces`, `InvalidIdentifierCharacter`
    (erros 5, 8, 9, 23, 26, 31–33).
  - **Fase 3 — Validação cross-entity:** `ChainWithoutArrowOperator`, `ConceptNameMatchesRelation`,
    `ConceptWithSpaces`, `DuplicateOntologyConcept`, `DuplicateSourceBibref`,
    `DuplicateOntologyDescription` (erros 6, 13–15, 68, 70, 71).
  - **Fase 4 — Estrutura de projeto:** `MissingAnnotationsInclude`, `MissingOntologyInclude`,
    `MissingBibliographyFile`, `MissingTemplateDeclaration`, `DuplicateProjectBlock`,
    `ModifiedBeforeCreated` (erros 61–63, 65–67).
- `parser/template_loader.py`: função `validate_template()` com 16 funções auxiliares que realiza
  validação estrutural completa do `TemplateNode` após parsing — substituindo os `TemplateLoadError`
  pontuais por `ValidationResult` acumulável compatível com o pipeline LSP/diagnósticos.
- `semantic/validator.py`: validações para erros 5, 8, 9, 23, 26, 31 integradas ao
  `SemanticValidator`; novo método `_validate_code_fields_duplicates` e helper `_validate_identifier`.
- `semantic/linker.py`: detecção de `DuplicateOntologyConcept` (erro 68), `DuplicateSourceBibref`
  (erro 70) e `DuplicateOntologyDescription` (erro 71) integradas ao `Linker`.
- `compiler.py`: chamada a `validate_template()` inserida no pipeline entre `load_template()` e
  `validate_all()`; verificações de estrutura de projeto (erros 61–67) integradas a `compile()`.
- `ast/nodes.py`: campo `parse_errors` adicionado a `TemplateNode` para propagar erros de parsing
  de template pelo pipeline `ValidationResult`.

### Changed

- `cli.py`: saída do comando `compile` reformulada para eliminar "ansiedade de tela preta" em
  projetos grandes. O pipeline agora é executado etapa a etapa com feedback visual em tempo real:
  spinner animado por etapa (`⠋ Lendo anotacoes...`), substituído por linha de conclusão com
  checkmark verde, tempo decorrido e contagem relevante (`✔ Lendo anotacoes  484 sources, 1.614 items  (1.2s)`).
  Em terminais não-TTY (pipe, redirect, CI) o spinner é desativado e as etapas são impressas como
  linhas simples sem animação.
- `cli.py`: mensagens de erro e aviso migradas para formato compacto de uma linha via novo método
  `to_cli_line()` na hierarquia de `ValidationError`. A mensagem pedagógica completa permanece em
  `to_diagnostic()` para uso no LSP/hover do VSCode.
- `cli.py`: localização nos diagnósticos exibe caminho relativo ao diretório do projeto em vez do
  caminho absoluto. Colunas de localização e label `[ERROR]`/`[WARNING]` alinhadas tabulariamente.
- `cli.py`: estatísticas (`--stats`) removem `Triples` (métrica técnica interna sem significado
  direto para o usuário) e exibem separador de milhar com ponto (`1.614`), alinhamento à direita
  dos números e título `Estatisticas da Compilacao:` em negrito.
- `cli.py`: cabeçalho `SYNESIS v{VERSION}  Compile seu pensamento.` exibido no início de cada
  compilação.
- `ast/results.py`: `ValidationError` recebe método `to_cli_line()` com implementação padrão
  (extrai primeira linha de `to_diagnostic()`). Todas as 57 subclasses implementam a versão
  especializada com mensagem de uma linha contendo dado principal + sugestão de correção quando
  disponível. Sugestões usam padrão uniforme `"Sugestao de correcao -> \`valor\`"`.

## [0.4.0] - 2026-03-13

### Added
- `ast/normalize.py`: módulo centralizado com `normalize_code()` e `normalize_bibref()`,
  substituindo 9 cópias independentes de `_norm_code` dispersas entre `validator.py`,
  `linker.py` e os 7 módulos do `synesis-lsp`. Cache opcional por compilação via `dict`
  passado explicitamente (`norm_cache`).
- `parser/parse_cache.py`: cache por arquivo `(path, mtime) → list[nodes]` para compilação
  incremental. Evita re-parsing de arquivos não modificados entre compilações no mesmo
  processo. API: `get_cached_nodes`, `put_cached_nodes`, `invalidate_cache`.
- `grammar/synesis_standalone.py`: parser LALR precompilado gerado via
  `lark.tools.standalone`, eliminando custo de cold-start (~52ms → ~8ms, redução ~84%).
  Ativado automaticamente em `create_parser()`; fallback para compilação da gramática se
  ausente.

### Changed
- `compiler.py`: `compile()` cria `norm_cache: dict` compartilhado entre `validate_all()`
  e `link_all()`, eliminando normalizações redundantes entre as duas fases.
- `compiler.py`: `parse_annotations()` paraleliza o parsing de >2 arquivos `.syn` via
  `ThreadPoolExecutor(max_workers=min(4, N))`. Projetos com 1-2 arquivos usam path
  sequencial sem overhead. Extrai `_parse_single_annotation()` como função de módulo
  (thread-safe).
- `compiler.py`: `_parse_nodes()` consulta `parse_cache` antes de parsear; armazena
  resultado no cache após parse+transform.
- `semantic/validator.py`: `SemanticValidator.__post_init__` pré-indexa `_code_field_names`
  (fields `CODE` no scope `ITEM`) — elimina iteração O(total_specs × total_items) em
  `_collect_item_codes()`. Remove `_norm_code()`; usa `normalize_code()` centralizado.
- `semantic/linker.py`: `Linker.link()` computa `has_relations` uma única vez antes do
  loop de items (era recalculado por chain). Remove `_norm_code()` e `_norm_bibref()`;
  usa `normalize_code()` e `normalize_bibref()` centralizados.
- `parser/lexer.py`: `create_parser()` tenta importar o parser standalone primeiro,
  patcheando `Tree`, `Token`, `UnexpectedToken` e `UnexpectedCharacters` para as classes
  oficiais do Lark antes de instanciar `Lark_StandAlone`.

### Fixed
- `semantic/validator.py`, `semantic/linker.py`: fields do tipo `CODE` com múltiplos valores
  separados por vírgula (ex: `topic: CREATOR, EARTH, HEAVENS_THE_NATURAL`) eram tratados como
  um único código, gerando falsos warnings de "código não definido na ontologia". Causa raiz:
  o token `TEXT_LINE` (prioridade 3) prevalece sobre `CODE_ELEMENT` (prioridade 2) no lexer
  contextual do Lark, tornando a regra `code_list` da gramática inacessível nesse contexto.
  Fix: `_extract_code_values()` faz split por vírgula quando o valor é uma `str` com vírgulas.

### Performance (medido em projetos reais)
| Otimização | Ganho estimado |
|---|---|
| Normalização com cache compartilhado | ~96% menos chamadas `split+join+lower` |
| Pre-indexação de field specs | ~88% menos iterações em `_collect_item_codes` |
| Parser standalone (cold-start) | ~84% (52ms → 8ms) |
| Parsing paralelo (>2 arquivos .syn) | ~70% no tempo de parse (4 workers) |
| Cache por arquivo (recompilação) | ~95% (só re-parseia arquivos modificados) |

## [0.3.0] - 2026-03-06

### Added
- `grammar/synesis.lark`: keyword `KW_GUIDELINES` e regras `guidelines_block` / `guidelines_lines`
  para suporte ao bloco `GUIDELINES...END GUIDELINES` dentro de `FIELD...END FIELD`.
- `ast/nodes.py`: campo `guidelines: Optional[str] = None` em `FieldSpec`; serializado
  automaticamente via `to_dict()` como `"guidelines"` no JSON exportado.
- `parser/transformer.py`: handler `KW_GUIDELINES`, transformers `guidelines_lines` e
  `guidelines_block`, detecção em `field_props()`, extração em `field_def_block()`.

### Notes
- Adição aditiva: templates sem `GUIDELINES` continuam compilando sem alteração.
- Semântica pass-through: o compilador armazena e exporta o conteúdo sem interpretá-lo.
- Consumidores (MCP Server, agentes de IA) lêem `guidelines` via `synesis.load()` → JSON.

## [0.2.11] - 2026-03-06

### Fixed
- `transformer.py`: replaced `@v_args(meta=True)` with `@v_args(tree=True)` in all 10
  Transformer methods to fix cross-platform incompatibility. Different Lark builds (e.g.
  Homebrew on macOS vs pip on Windows) pass arguments to `_vargs_meta` in opposite orders
  (`f(children, meta)` vs `f(meta, children)`). `@v_args(tree=True)` passes a single
  `Tree` object whose `.meta` and `.children` attributes are always stable, eliminating the
  build-dependent argument-order ambiguity that caused `'Meta' object is not subscriptable`
  on macOS.

## [0.2.10] - 2026-02-24

### Fixed
- Grammar now accepts empty SOURCE, ITEM, and ONTOLOGY blocks (no fields required for parsing).
  Previously, blocks with no fields caused a syntax error because the `_INDENT`/`_DEDENT` tokens
  were not emitted by the indentation lexer, failing before semantic validation.
  Empty blocks are now valid syntax; required-field enforcement is delegated to the semantic validator.

### Changed
- `synesis init`: renamed generated field `code_description` to `definition` in template and ontology
  files to avoid collision with the `KW_CODE` keyword token in the Lark lexer.

## [0.2.9] - 2026-02-04 - Consolidates changes since version 0.2.2

### Fixed
- Deduplication of `code_locations` in the linker to prevent duplicate CODE/CHAIN locations (transformer + linker)
- VSCode Explorer tree views now show only 1 occurrence per CODE/CHAIN (no more ITEM + CODE duplicates)
- Definitive fix for the duplication bug in CODE/CHAIN fields in the Explorer

## [0.2.8] - 2026-02-04

### Changed
- Consolidation release for CODE/CHAIN location fixes

## [0.2.7] - 2026-02-04

### Fixed
- `code_locations` now accumulates locations from multiple CODE lines instead of overwriting
- `value()` function preserves Token (subclass of str) to keep location metadata (fixes navigation in Code Explorer)

## [0.2.6] - 2026-02-04

### Added
- Post-processing with template to generate exact locations in TYPE CODE/CHAIN fields with a custom name.

### Changed
- Preservation of line tokens for single-line fields, enabling exact column calculation after parsing.

## [0.2.5] - 2026-02-04

### Added
- Exact location for TYPE CODE/CHAIN fields with a custom name, using the template after parsing.

### Changed
- Items now carry multiline line tokens to allow position calculation for CODE/CHAIN defined in the template.

## [0.2.4] - 2026-02-04

### Added
- AST now stores `code_locations` (ItemNode) and `node_locations` (ChainNode) for exact CODE/CHAIN positions, including multiline values.

### Changed
- Transformer preserves `TEXT_LINE` tokens to calculate exact columns in multiline CODE/CHAIN fields.
- Package version centralized in `pyproject.toml` (fallback via metadata/pyproject).

## [0.2.3] - 2026-02-03

### Added
- LinkedProject now includes `relation_index` with chain location/type provenance to support LSP relation navigation.

## [0.2.2] - 2026-01-23

### Fixed
- Dependencies `click` and `openpyxl` moved to required (were optional extras causing installation failures with `pipx install synesis`)
- Removed `[cli]`, `[excel]`, `[full]` extras - all compiler features now available in base installation

## [0.2.1] - 2026-01-22

### Fixed
- CI: correct Codecov v4 inputs and add optional token support
- Add regex dependency required by Lark when regex=True

## [0.2.0] - 2026-01-21

### Added
- `synesis.load()` in-memory compilation API (no disk I/O)
- `synesis.compile_string()` for single file parsing
- `MemoryCompilationResult` with `to_json_dict()`, `to_csv_tables()`, `to_dataframe()` methods
- `load_template_from_string()` in template_loader.py
- `load_bibliography_from_string()` in bib_loader.py
- `build_json_payload()` in json_export.py for in-memory JSON construction
- `build_csv_tables()` in csv_export.py for in-memory table construction
- `build_xls_workbook()` in xls_export.py for in-memory Workbook construction
- Pandas integration via `to_dataframe()` and `to_dataframes()`
- Tests for new API in tests/test_api.py
- In-memory API documentation

### Changed
- Dependencies `click` and `openpyxl` are now optional
- Reorganized dependencies in pyproject.toml: `[cli]`, `[excel]`, `[full]`, `[dev]`
- Exporters refactored to separate data construction from disk writing

  

## [0.1.0] - 2026-01-19

### Added

#### Language Features
- LALR(1) grammar with case-insensitive keywords
- Template system with REQUIRED/OPTIONAL/FORBIDDEN field constraints
- BUNDLE modifier for co-occurring field groups
- CHAIN type with qualified relations (A -> RELATION -> B)
- TOPIC type for dynamic hierarchical categorization
- Support for concepts with spaces in CODE and CHAIN elements
- Comprehensive field types: QUOTATION, MEMO, CODE, CHAIN, TEXT, DATE, SCALE, ENUMERATED, ORDERED, TOPIC
- Scientific notation support in TEXT fields (n=2383, p<0.05, etc.)

#### Compiler Features
- Full parsing pipeline with Lark-based parser
- AST construction with complete type safety
- Semantic validation with pedagogical error messages
- BibTeX integration with fuzzy matching for suggestions
- Source location tracking for all AST nodes (file:line:column)
- Result-based error handling (Ok/Err pattern inspired by Elm/Rust)
- Template validation ensuring consistency across annotations
- Ontology validation and indexing
- ARITY validation for chain cardinality
- BUNDLE validation ensuring paired field occurrences

#### Export Formats
- JSON v2.0 export with hierarchical structure
- CSV export generating multiple relational tables:
  - sources.csv
  - items.csv
  - codes.csv
  - chains.csv (triples format)
  - ontologies.csv
  - topics.csv
- Excel export with multi-sheet workbook
- Full traceability in all exports (source_file, source_line, source_column)

#### CLI Commands
- `synesis compile` - Compile project with multiple export options
- `synesis check` - Validate single file syntax
- `synesis validate-template` - Validate template structure
- `synesis init` - Initialize new project with examples

#### Development
- Comprehensive test suite with 1,713 lines of tests
- pytest-based testing framework
- Test fixtures for valid and invalid cases
- Module docstrings following strict guidelines
- Type hints throughout entire codebase

### Technical Details

#### Architecture
- 6,434 lines of production Python code
- 6 subpackages: ast, parser, semantic, exporters, grammar, tests
- Procedural style where appropriate, OOP where beneficial
- No redundant abstractions or premature optimization
- Clean separation of concerns

#### Dependencies
- lark >= 1.1 (LALR parser)
- bibtexparser >= 1.4 (BibTeX parsing)
- click >= 8.0 (CLI framework)
- openpyxl >= 3.0 (Excel export)
- pytest >= 7.0 (testing, dev only)

#### Compatibility
- Python >= 3.10
- Cross-platform (Windows, macOS, Linux)
- UTF-8 encoding (no BOM)

### Documentation
- Full language specification (v1.1)
- Comprehensive README with Quick Start
- Implementation guides and coding patterns
- Error handling documentation
- LSP adapter documentation
---

[0.12.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.12.0
[0.11.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.11.0
[0.10.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.10.0
[0.9.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.9.0
[0.8.1]: https://github.com/synesis-lang/synesis/releases/tag/v0.8.1
[0.8.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.8.0
[0.7.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.7.0
[0.6.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.6.0
[0.4.6]: https://github.com/synesis-lang/synesis/releases/tag/v0.4.6
[0.4.5]: https://github.com/synesis-lang/synesis/releases/tag/v0.4.5
[0.4.4]: https://github.com/synesis-lang/synesis/releases/tag/v0.4.4
[0.4.3]: https://github.com/synesis-lang/synesis/releases/tag/v0.4.3
[0.4.2]: https://github.com/synesis-lang/synesis/releases/tag/v0.4.2
[0.4.1]: https://github.com/synesis-lang/synesis/releases/tag/v0.4.1
[0.19.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.19.0
[0.18.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.18.0
[0.17.1]: https://github.com/synesis-lang/synesis/releases/tag/v0.17.1
[0.17.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.17.0
[0.4.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.4.0
[0.3.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.3.0
[0.2.2]: https://github.com/synesis-lang/synesis/releases/tag/v0.2.2
[0.2.1]: https://github.com/synesis-lang/synesis/releases/tag/v0.2.1
[0.2.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.2.0
[0.1.0]: https://github.com/synesis-lang/synesis/releases/tag/v0.1.0
