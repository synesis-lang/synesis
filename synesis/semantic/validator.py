"""
validator.py - Validacoes semanticas basicas do Synesis

Proposito:
    Validar blocos SOURCE, ITEM e ONTOLOGY contra o TemplateNode.
    Retorna ValidationResult com erros e avisos estruturados.

Componentes principais:
    - SemanticValidator: valida referencias, campos e tipos basicos
    - validate_ordered_value: valida valores ORDERED por indice ou label

Dependencias criticas:
    - synesis.ast.nodes: nos e enums da AST
    - synesis.ast.results: tipos de erro e ValidationResult
    - synesis.parser.bib_loader: fuzzy matching para bibrefs

Exemplo de uso:
    validator = SemanticValidator(template, bibliography, ontology_index)
    result = validator.validate_item(item)

Notas de implementacao:
    - CHAIN e BUNDLE serao validados nas proximas etapas.
    - Validacoes de tipo sao basicas e focam nos tipos nucleares.

Gerado conforme: Especificacao Synesis v1.1
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from synesis.ast.nodes import (
    ChainNode,
    FieldEntry,
    FieldSpec,
    FieldType,
    ItemNode,
    OntologyNode,
    ProjectNode,
    Scope,
    SourceLocation,
    SourceNode,
    TemplateNode,
)
from synesis.ast.normalize import normalize_code, normalize_label
from synesis.ast.results import (
    BundleCountMismatch,
    ChainArityViolation,
    ChainWithoutArrowOperator,
    ConceptNameMatchesRelation,
    ConceptWithSpaces,
    DecimalInIntegerScale,
    DuplicateCodeInField,
    DuplicateIdentityValue,
    EmptyItemBlock,
    ExternalFieldWritten,
    ExternalReferenceDeclared,
    ForbiddenFieldPresent,
    InvalidChainRelation,
    InvalidEnumeratedValue,
    InvalidFieldType,
    InvalidIdentifierCharacter,
    InvalidOrderedValue,
    InvalidValueForm,
    MalformedQualifiedChain,
    MissingBibliographyValue,
    MissingBundleField,
    MissingDatasetValue,
    MissingRequiredField,
    OntologyWithoutTemplateFields,
    OrderedValueAsLabel,
    PendingPhaseFields,
    QualifiedChainWithoutRelations,
    ScaleOutOfRange,
    SimpleChainWithRelationsRequired,
    TopicWithSpaces,
    UndeclaredConcept,
    UndefinedCode,
    UndefinedCodesSummary,
    UnknownFieldName,
    UnregisteredSource,
    ValidationError,
    ValidationResult,
)
from synesis.parser.bib_loader import find_bibref, suggest_bibref
from synesis.semantic.occurrences import raw_item_fields
from synesis.semantic.written_number import read_written_number

_SUGGESTION_CUTOFF = 0.6

# Sugestões da última ontologia vista, reaproveitadas entre compilações do mesmo
# processo (o LSP recompila o projeto inteiro): só códigos novos pagam a busca.
_last_suggestions: tuple[tuple[str, ...], dict[str, list[str]]] = ((), {})


def _suggestion_cache_for(concept_keys: List[str]) -> dict[str, list[str]]:
    global _last_suggestions
    keys = tuple(concept_keys)
    if _last_suggestions[0] != keys:
        _last_suggestions = (keys, {})
    return _last_suggestions[1]


def _closest_match(word: str, candidates: List[str]) -> Optional[str]:
    """Equivale a `get_close_matches(word, candidates, n=1, cutoff=0.6)[0]`.

    `quick_ratio` é limite superior de `ratio`: os candidatos são visitados do
    maior limite para o menor e a busca para quando o limite fica abaixo do
    melhor `ratio` já achado. Empate continua sendo decidido como no difflib
    (maior par `(ratio, candidato)`), por isso a parada é só com limite menor.
    """
    matcher = SequenceMatcher()
    matcher.set_seq2(word)
    bounded: list[tuple[float, str]] = []
    for candidate in candidates:
        matcher.set_seq1(candidate)
        if matcher.real_quick_ratio() >= _SUGGESTION_CUTOFF:
            bound = matcher.quick_ratio()
            if bound >= _SUGGESTION_CUTOFF:
                bounded.append((bound, candidate))
    bounded.sort(reverse=True)
    best: Optional[tuple[float, str]] = None
    for bound, candidate in bounded:
        if best is not None and bound < best[0]:
            break
        matcher.set_seq1(candidate)
        score = matcher.ratio()
        if score >= _SUGGESTION_CUTOFF and (best is None or (score, candidate) > best):
            best = (score, candidate)
    return best[1] if best is not None else None


@dataclass
class SemanticValidator:
    template: TemplateNode
    bibliography: Dict[str, Any]
    ontology_index: Dict[str, Any]
    norm_cache: dict | None = None
    malformed_bib_keys: set = field(default_factory=set)
    dataset: Dict[str, Any] = field(default_factory=dict)  # registros TOML (ON DATASET)
    # E004 por ocorrencia, com sugestao. Desligado, o codigo indefinido so e
    # contado em undefined_codes, e undefined_codes_summary() devolve o E090.
    check_codes: bool = True
    # `--until-phase` (SEP-0003): campo REQUIRED de fase posterior -> nome da fase. Ausente,
    # nao e erro: e contado e resumido em I168.
    pending_required: Dict[str, str] = field(default_factory=dict)
    until_phase: Optional[str] = None

    def __post_init__(self) -> None:
        # (ITEM, campos lidos das ocorrências) do último ITEM: validate_item
        # consulta os campos do mesmo nó em ~7 verificações seguidas.
        self._item_fields_memo: Tuple[Optional[ItemNode], Optional[Dict[str, Any]]] = (None, None)
        self.undefined_codes: Dict[str, int] = {}
        # (fase, campo, escopo) -> [blocos sem o campo, primeira localizacao]
        self._pending: Dict[Tuple[str, str, str], list] = {}
        self.ontology_index = {normalize_code(key, self.norm_cache): value for key, value in self.ontology_index.items()}
        self._concept_keys: list[str] = list(self.ontology_index.keys())
        self._suggestion_cache = _suggestion_cache_for(self._concept_keys)

        # Pre-indexar: nomes de fields CODE no scope ITEM, excluindo "code"/"codes"
        # Invariante por compilação — evita iterar template.field_specs por item
        self._code_field_names: list[str] = []
        if self.template:
            for name, spec in self.template.field_specs.items():
                if spec.scope == Scope.ITEM and spec.type == FieldType.CODE:
                    if name.lower() not in {"code", "codes"}:
                        self._code_field_names.append(name)

        # Pre-indexar: todos os fields CHAIN no scope ITEM (incluindo "chain"/"chains")
        self._chain_field_specs: list[tuple[str, Any]] = []
        if self.template:
            for name, spec in self.template.field_specs.items():
                if spec.scope == Scope.ITEM and spec.type == FieldType.CHAIN:
                    self._chain_field_specs.append((name, spec))

        # Regex para validar identificadores Synesis: letras Unicode, números, underscore e hífen.
        # \w com re.UNICODE cobre [a-zA-Z0-9_] + qualquer letra/dígito Unicode (ç, ã, é, etc.).
        self._identifier_invalid_re = re.compile(r"[^\w\-]", re.UNICODE)

    def _suggest_concept(self, code: str) -> list[str]:
        """Retorna até 1 conceito similar ao code (mesmo resultado de get_close_matches).

        Guardado por código normalizado: a busca compara com todos os conceitos
        e, num projeto ainda sem ontologia para os códigos in vivo, rodava uma
        vez por uso (66 mil usos no face85 = 6 minutos de validação).
        """
        normalized = normalize_code(code, self.norm_cache)
        cached = self._suggestion_cache.get(normalized)
        if cached is None:
            cached = []
            matched_key = _closest_match(normalized, self._concept_keys)
            # Desnormalizar: retornar a forma original do conceito, não a normalizada
            if matched_key is not None:
                entry = self.ontology_index.get(matched_key)
                cached = [getattr(entry, "concept", matched_key)]
            self._suggestion_cache[normalized] = cached
        return list(cached)

    def validate_project(self, node: ProjectNode) -> ValidationResult:
        result = ValidationResult()
        # Erro 5: ontologias presentes mas template sem ONTOLOGY FIELDS
        if self.ontology_index and self.template:
            has_ontology_fields = bool(
                self.template.required_fields.get(Scope.ONTOLOGY)
                or self.template.optional_fields.get(Scope.ONTOLOGY)
                or self.template.forbidden_fields.get(Scope.ONTOLOGY)
                or self.template.bundled_fields.get(Scope.ONTOLOGY)
            )
            if not has_ontology_fields:
                result.add(OntologyWithoutTemplateFields(
                    location=node.location or SourceLocation(file=Path("<unknown>"), line=1, column=1)
                ))
        # QUESTIONS (erros do nucleo) e EXPORT (avisos locais ao bloco). Aqui, e
        # nao na estrutura do projeto, para valer tambem em `synesis.load`.
        from synesis.semantic.project_blocks import validate_project_blocks

        # Papeis (ROLE) do template: catalogo, tipo, escopo, unicidade (A2c).
        if self.template is not None:
            from synesis.semantic.roles import validate_template_roles

            for error in validate_template_roles(self.template):
                result.add(error)

        blocks = validate_project_blocks(node, self.template)
        for diagnostic in blocks.errors + blocks.warnings + blocks.info:
            result.add(diagnostic)
        return result

    def validate_source(self, node: SourceNode) -> ValidationResult:
        result = ValidationResult()
        self._validate_bibref(node.bibref, node.location, result)
        self._validate_declared_fields(list(node.fields.keys()), Scope.SOURCE, node.location, result)
        self._validate_fields(node, Scope.SOURCE, result)
        self._validate_external_fields_not_written(node, result)
        bundle_result = self.validate_bundle(node, Scope.SOURCE)
        result.errors.extend(bundle_result.errors)
        result.warnings.extend(bundle_result.warnings)
        result.info.extend(bundle_result.info)
        opt_bundle_result = self.validate_optional_bundle(node, Scope.SOURCE)
        result.errors.extend(opt_bundle_result.errors)
        result.warnings.extend(opt_bundle_result.warnings)
        result.info.extend(opt_bundle_result.info)
        return result

    def _validate_external_fields_not_written(self, node: SourceNode, result: ValidationResult) -> None:
        """Erro 300 (SEP-0005): campo ON BIBLIOGRAPHY / ON DATASET escrito no bloco SOURCE.

        O valor de um campo externo vem so do .bib ou do registro TOML. Qualquer linha
        do campo no SOURCE e erro, mesmo vazia ou igual ao valor externo: uma por
        ocorrencia escrita, na linha do campo. Segue a origem declarada no template
        (tipo do valor), nunca o nome do campo.
        """
        if not self.template:
            return
        occurrences = node.entries or [
            # Nos sem `entries` (construidos a mao, sem o transformer): um por campo, no bloco.
            FieldEntry(name=name, value=value, file=node.location.file if node.location else Path("<unknown>"),
                       line=node.location.line if node.location else 1,
                       column=node.location.column if node.location else 1)
            for name, value in node.fields.items()
        ]
        for entry in occurrences:
            spec = self.template.field_specs.get(entry.name)
            origin = getattr(spec, "value_origin", "document") if spec is not None else "document"
            if origin not in ("bibliography", "dataset"):
                continue
            result.add(ExternalFieldWritten(
                location=entry.location,
                field_name=entry.name,
                bibref=node.bibref,
                origin=origin,
                dataset_path=getattr(spec, "dataset_path", None) or "",
            ))

    def validate_identity_uniqueness(self, sources: List[SourceNode]) -> ValidationResult:
        """Erro 77: unicidade dos campos IDENTIFIES (chave primaria de entidade).

        Cross-source: cada valor de um campo `IDENTIFIES` deve identificar um unico
        SOURCE. Roda uma vez sobre todos os SOURCEs do membro, antes de qualquer
        linkagem. Comparacao por igualdade exata pos-trim (sem case-folding, sem
        normalizacao) — coerente com a regra anti-fuzzy do link step.
        """
        result = ValidationResult()
        if not self.template:
            return result

        identity_fields = [
            (name, spec)
            for name, spec in self.template.field_specs.items()
            if spec.identifies and spec.scope == Scope.SOURCE
        ]
        if not identity_fields:
            return result

        for field_name, spec in identity_fields:
            seen: Dict[str, str] = {}  # valor -> bibref do primeiro SOURCE que o usou
            for source in sources:
                raw = source.fields.get(field_name)
                if not self._has_value(raw):
                    continue
                value = str(raw).strip()
                if value in seen:
                    result.add(DuplicateIdentityValue(
                        location=source.location or SourceLocation(
                            file=Path("<unknown>"), line=1, column=1
                        ),
                        field_name=field_name,
                        entity=spec.identifies,
                        value=value,
                        first_bibref=seen[value],
                        duplicate_bibref=source.bibref,
                    ))
                else:
                    seen[value] = source.bibref
        return result

    def validate_external_references(self) -> ValidationResult:
        """INFO 80: projeto declara REFERS TO — referencia externa nao resolvida.

        Emitido uma vez por entidade distinta referenciada. Severidade INFO (nao
        warning): a referencia externa e esperada na compilacao isolada; so se
        resolve num link step. Nunca polui o painel com warning recorrente.
        """
        result = ValidationResult()
        if not self.template:
            return result
        seen_entities: set = set()
        for name, spec in self.template.field_specs.items():
            if spec.refers_to and spec.refers_to not in seen_entities:
                seen_entities.add(spec.refers_to)
                result.add(ExternalReferenceDeclared(
                    location=spec.location or SourceLocation(
                        file=Path("<template>"), line=1, column=1
                    ),
                    entity=spec.refers_to,
                    field_name=name,
                ))
        return result

    def validate_bibliography_values(self, sources: List[SourceNode]) -> ValidationResult:
        """Erro 79: campo REQUIRED ... ON BIBLIOGRAPHY sem valor no .bib do SOURCE.

        O valor de um campo `ON BIBLIOGRAPHY` vem da entrada `.bib` do proprio
        SOURCE (via bibref), nao do texto. Se a entrada nao tem o campo, o
        REQUIRED nao pode ser satisfeito.
        """
        result = ValidationResult()
        if not self.template:
            return result

        # Só campos REQUIRED disparam E079: um campo OPTIONAL ON BIBLIOGRAPHY
        # ausente do .bib é legítimo (nem toda entrada preenche todo campo).
        required_source = set(self.template.required_fields.get(Scope.SOURCE, []))
        bib_fields = [
            name
            for name, spec in self.template.field_specs.items()
            if spec.value_origin == "bibliography"
            and spec.scope == Scope.SOURCE
            and name in required_source
        ]
        if not bib_fields:
            return result

        for source in sources:
            key = source.bibref.lstrip("@")
            entry = find_bibref(self.bibliography, key) if self.bibliography else None
            for field_name in bib_fields:
                # O valor vem so do .bib (SEP-0005): um valor escrito no SOURCE e E300
                # e nao satisfaz este requisito.
                bib_val = entry.get(field_name) if entry else None
                if not self._has_value(bib_val):
                    result.add(MissingBibliographyValue(
                        location=source.location or SourceLocation(
                            file=Path("<unknown>"), line=1, column=1
                        ),
                        field_name=field_name,
                        bibref=source.bibref,
                    ))
        return result

    def validate_dataset_values(self, sources: List[SourceNode]) -> ValidationResult:
        """Erro 85: campo REQUIRED ... ON DATASET sem valor no registro TOML.

        Espelha validate_bibliography_values, mas a fonte e o dataset TOML: o
        valor vem de resolve_path(registro, spec.dataset_path), nunca do bloco
        SOURCE (SEP-0005; o valor escrito la e E300).
        """
        from synesis.parser.dataset_loader import find_record, resolve_path

        result = ValidationResult()
        if not self.template:
            return result

        # Só campos REQUIRED disparam E085: um campo OPTIONAL ON DATASET sem
        # valor no TOML é legítimo (nem todo registro preenche todo campo).
        required_source = set(self.template.required_fields.get(Scope.SOURCE, []))
        ds_fields = [
            (name, spec)
            for name, spec in self.template.field_specs.items()
            if spec.value_origin == "dataset"
            and spec.scope == Scope.SOURCE
            and name in required_source
        ]
        if not ds_fields:
            return result

        for source in sources:
            key = source.bibref.lstrip("@")
            record = find_record(self.dataset, key) if self.dataset else None
            for field_name, spec in ds_fields:
                # O valor vem so do registro (SEP-0005): um valor escrito no SOURCE e
                # E300 e nao satisfaz este requisito.
                ds_val = (
                    resolve_path(record, spec.dataset_path)
                    if record is not None and spec.dataset_path
                    else None
                )
                if not self._has_value(ds_val):
                    result.add(MissingDatasetValue(
                        location=source.location or SourceLocation(
                            file=Path("<unknown>"), line=1, column=1
                        ),
                        field_name=field_name,
                        bibref=source.bibref,
                        dataset_path=spec.dataset_path or "",
                    ))
        return result

    def validate_item(self, node: ItemNode) -> ValidationResult:
        result = ValidationResult()
        # Erro 23: ITEM vazio (sem campos)
        field_values = self._collect_fields(node)
        has_content = any(self._has_value(v) for v in field_values.values())
        if not has_content:
            result.add(EmptyItemBlock(
                location=node.location or SourceLocation(file=Path("<unknown>"), line=1, column=1)
            ))
            return result
        self._validate_declared_fields(node.field_names, Scope.ITEM, node.location, result)
        self._validate_fields(node, Scope.ITEM, result)
        self._validate_codes_defined(node, result)
        self._validate_chains(node, result)
        self._validate_code_fields_duplicates(node, result)
        bundle_result = self.validate_bundle(node, Scope.ITEM)
        result.errors.extend(bundle_result.errors)
        result.warnings.extend(bundle_result.warnings)
        result.info.extend(bundle_result.info)
        opt_bundle_result = self.validate_optional_bundle(node, Scope.ITEM)
        result.errors.extend(opt_bundle_result.errors)
        result.warnings.extend(opt_bundle_result.warnings)
        result.info.extend(opt_bundle_result.info)
        return result

    def validate_ontology(self, node: OntologyNode) -> ValidationResult:
        result = ValidationResult()
        self._validate_declared_fields(node.field_names, Scope.ONTOLOGY, node.location, result)
        self._validate_fields(node, Scope.ONTOLOGY, result)
        self._validate_ontology_code_lists(node, result)
        bundle_result = self.validate_bundle(node, Scope.ONTOLOGY)
        result.errors.extend(bundle_result.errors)
        result.warnings.extend(bundle_result.warnings)
        result.info.extend(bundle_result.info)
        opt_bundle_result = self.validate_optional_bundle(node, Scope.ONTOLOGY)
        result.errors.extend(opt_bundle_result.errors)
        result.warnings.extend(opt_bundle_result.warnings)
        result.info.extend(opt_bundle_result.info)
        return result

    def validate_ordered_value(
        self,
        field_spec: FieldSpec,
        value: Union[int, str],
        location: SourceLocation,
    ) -> Optional[ValidationError]:
        if not field_spec.values:
            return InvalidOrderedValue(
                location=location,
                field_name=field_spec.name,
                value=value,
                valid_options=[],
            )

        if isinstance(value, int):
            valid_indices = [v.index for v in field_spec.values]
            if value not in valid_indices:
                return InvalidOrderedValue(
                    location=location,
                    field_name=field_spec.name,
                    value=value,
                    valid_options=[v.label for v in field_spec.values],
                )
            return None

        if isinstance(value, str):
            stripped = value.strip()

            # Indice escrito como texto ("11"): forma correta, so nao tipada.
            if stripped.lstrip("-").isdigit():
                return self.validate_ordered_value(field_spec, int(stripped), location)

            # Rotulo que EXISTE no template: o valor foi entendido, mas a forma
            # esta errada — em ORDERED grava-se o indice (E088). Distinto de um
            # rotulo inexistente, que e erro de valor (InvalidOrderedValue).
            normalized = normalize_label(stripped)
            matching = [
                v for v in field_spec.values if normalize_label(v.label) == normalized
            ]
            if matching:
                return OrderedValueAsLabel(
                    location=location,
                    field_name=field_spec.name,
                    label=stripped,
                    index=matching[0].index,
                )

            return InvalidOrderedValue(
                location=location,
                field_name=field_spec.name,
                value=value,
                valid_options=[v.label for v in field_spec.values],
            )

        return InvalidOrderedValue(
            location=location,
            field_name=field_spec.name,
            value=value,
            valid_options=[v.label for v in field_spec.values],
        )

    def validate_chain(self, chain: ChainNode, field_spec: FieldSpec) -> ValidationResult:
        """
        Valida estrutura e semantica de cadeias causais.
        """
        result = ValidationResult()
        elements = [node.strip() for node in chain.nodes if node.strip()]
        if not elements:
            return result

        # Erro 13 (defensivo): chain com elemento unico sem seta — parser normalmente captura antes
        if len(elements) == 1:
            result.add(ChainWithoutArrowOperator(
                location=chain.location,
                raw_value=elements[0],
            ))
            return result

        # Erro 15: conceito com espacos em algum elemento
        for elem in elements:
            if " " in elem:
                result.add(ConceptWithSpaces(
                    location=chain.location,
                    concept=elem,
                ))

        has_relations = bool(field_spec.relations)
        codes: list[str] = []
        relations_found: list[str] = []

        if has_relations:
            # Extrai codigos (posicoes pares) e relacoes (posicoes impares)
            if len(elements) < 3 or len(elements) % 2 == 0:
                # Antes de declarar malformada: se tem 2 elementos e nenhum deles é
                # uma relação reconhecida → chain simples com RELATIONS exigido (erro 9)
                if len(elements) == 2:
                    second_is_relation = elements[1] in field_spec.relations
                    if not second_is_relation:
                        result.add(SimpleChainWithRelationsRequired(
                            location=chain.location,
                            field_name=field_spec.name,
                            valid_relations=list(field_spec.relations.keys()),
                        ))
                        return result
                result.add(
                    MalformedQualifiedChain(
                        location=chain.location,
                        elements=elements,
                    )
                )
                return result

            # Verifica se os elementos em posição ímpar parecem ser códigos em vez de relações.
            # Heurística: se nenhum elemento ímpar está nas RELATIONS definidas e nenhum é
            # totalmente maiúsculo, a chain foi escrita sem relações → erro 9.
            odd_elements = [elements[i] for i in range(1, len(elements), 2)]
            all_odd_are_codes = all(
                e not in (field_spec.relations or {}) and not e.isupper()
                for e in odd_elements
            )
            if all_odd_are_codes:
                result.add(SimpleChainWithRelationsRequired(
                    location=chain.location,
                    field_name=field_spec.name,
                    valid_relations=list(field_spec.relations.keys()),
                ))
                return result

            for idx, element in enumerate(elements):
                if idx % 2 == 0:
                    codes.append(element)
                else:
                    relations_found.append(element)
                    if element not in field_spec.relations:
                        result.add(
                            InvalidChainRelation(
                                location=chain.location,
                                relation=element,
                                valid_relations=list(field_spec.relations.keys()),
                                relation_descriptions=field_spec.relations,
                            )
                        )
        else:
            # Chain simples: todos os elementos sao codigos
            # Erro 8: se parece ter relações (número ímpar ≥ 3 com maiúsculas em posições ímpares)
            if len(elements) >= 3 and len(elements) % 2 == 1:
                odd_elements = [elements[i] for i in range(1, len(elements), 2)]
                if any(e.isupper() for e in odd_elements):
                    result.add(QualifiedChainWithoutRelations(
                        location=chain.location,
                        field_name=field_spec.name,
                    ))
                    return result
            codes = elements

        arity_error = self._validate_chain_arity(field_spec, len(codes), chain.location)
        if arity_error:
            result.add(arity_error)

        relation_names = set(field_spec.relations.keys()) if field_spec.relations else set()
        for code in codes:
            # Erro 33: caracteres inválidos no conceito de CHAIN
            self._validate_identifier(code, chain.location, result)
            # Erro 14: conceito com mesmo nome de uma relação
            if relation_names and code in relation_names:
                result.add(
                    ConceptNameMatchesRelation(
                        location=chain.location,
                        name=code,
                        field_name=field_spec.name,
                    )
                )
            self._check_code_defined(code, chain.location, "CHAIN", result)

        return result

    def _check_code_defined(
        self, code: str, location: SourceLocation, context: str, result: ValidationResult
    ) -> None:
        """E004 para codigo sem conceito; com check_codes desligado, so conta."""
        normalized = normalize_code(code, self.norm_cache)
        if normalized in self.ontology_index:
            return
        if not self.check_codes:
            self.undefined_codes[normalized] = self.undefined_codes.get(normalized, 0) + 1
            return
        # Codigo igual a um rotulo (LABEL ALTERNATIVE/HIDDEN) de um conceito: a
        # sugestao e esse conceito, antes da sugestao por semelhanca (Spec §5.3).
        # O compilador nunca substitui o codigo, e a severidade nao muda.
        by_label = self._label_owner().get(normalized)
        suggestions = [by_label] if by_label else self._suggest_concept(code)
        result.add(
            UndefinedCode(
                location=location,
                code=code,
                context=context,
                suggestions=suggestions,
            )
        )

    def _label_owner(self) -> Dict[str, str]:
        """{termo de LABEL ALTERNATIVE/HIDDEN normalizado: conceito}, calculado uma vez."""
        cached: Optional[Dict[str, str]] = getattr(self, "_label_owner_cache", None)
        if cached is not None:
            return cached
        owner: Dict[str, str] = {}
        if self.template is not None:
            from synesis.semantic.ontology_values import projected_fields

            names = [
                s.name for s in self.template.field_specs.values()
                if getattr(s, "role", None) in ("LABEL ALTERNATIVE", "LABEL HIDDEN")
            ]
            if names:
                for node in self.ontology_index.values():
                    fields = projected_fields(node, self.template) or {}
                    for name in names:
                        for term in fields.get(name) or []:
                            owner.setdefault(normalize_code(str(term), self.norm_cache), node.concept)
        self._label_owner_cache = owner
        return owner

    def _note_pending(self, field_name: str, scope: Scope, location: SourceLocation) -> None:
        key = (self.pending_required[field_name], field_name, scope.value)
        entry = self._pending.get(key)
        if entry is None:
            self._pending[key] = [1, location]
        else:
            entry[0] += 1

    def pending_phase_fields(self) -> List[PendingPhaseFields]:
        """I168: um por (fase, campo, escopo), na ordem de fase, campo e escopo."""
        if not self._pending:
            return []
        return [
            PendingPhaseFields(
                location=entry[1], phase=phase, field_name=field_name, block_type=scope,
                block_count=entry[0], until_phase=self.until_phase or "",
            )
            for (phase, field_name, scope), entry in sorted(self._pending.items())
        ]

    def undefined_codes_summary(self, location: SourceLocation) -> Optional[UndefinedCodesSummary]:
        """E090 com os codigos contados enquanto check_codes estava desligado."""
        if not self.undefined_codes:
            return None
        return UndefinedCodesSummary(
            location=location,
            code_count=len(self.undefined_codes),
            occurrence_count=sum(self.undefined_codes.values()),
        )

    def validate_bundle(
        self,
        node: SourceNode | ItemNode | OntologyNode,
        scope: Scope,
    ) -> ValidationResult:
        """
        Valida regras de BUNDLE:
        1. Campos do bundle nunca aparecem isolados
        2. Todos campos do bundle tem mesma quantidade
        3. Minimo 1 ocorrencia do bundle completo
        """
        result = ValidationResult()
        bundles = self.template.bundled_fields.get(scope, [])
        if not bundles:
            return result

        field_values = self._collect_fields(node)
        location = node.location or SourceLocation(file=Path("<unknown>"), line=1, column=1)

        for bundle in bundles:
            counts: Dict[str, int] = {}
            present_fields = set()
            # Valida tipos antes de contar para evitar falsos positivos
            if not self._bundle_types_valid(bundle, field_values):
                continue
            # Conta ocorrencias para cada campo do bundle
            for field_name in bundle:
                value = field_values.get(field_name)
                if value is None:
                    continue
                present_fields.add(field_name)
                counts[field_name] = self._count_value(value)

            # Validacao 2: ausencia completa do bundle
            if not present_fields:
                # Um BUNDLE pertence a uma fase: o de uma fase ainda nao executada esta
                # ausente por inteiro, e isso nao e erro sob `--until-phase`.
                if self.pending_required and all(f in self.pending_required for f in bundle):
                    for field_name in bundle:
                        self._note_pending(field_name, scope, location)
                    continue
                result.add(
                    MissingBundleField(
                        location=location,
                        bundle_fields=bundle,
                        present_fields=set(),
                    )
                )
                continue

            # Validacao 1: campo isolado
            if len(present_fields) != len(bundle):
                result.add(
                    MissingBundleField(
                        location=location,
                        bundle_fields=bundle,
                        present_fields=present_fields,
                    )
                )
                continue

            # Validacao 3: contagens diferentes
            if len(set(counts.values())) > 1:
                result.add(
                    BundleCountMismatch(
                        location=location,
                        bundle_fields=bundle,
                        counts=counts,
                    )
                )

        return result

    def validate_optional_bundle(
        self,
        node: SourceNode | ItemNode | OntologyNode,
        scope: Scope,
    ) -> ValidationResult:
        """
        Valida OPTIONAL BUNDLE: ausencia total e valida; presenca parcial ou
        contagens divergentes sao erro (mesma logica do validate_bundle, mas
        sem exigir presenca minima).
        """
        result = ValidationResult()
        bundles = self.template.optional_bundles.get(scope, [])
        if not bundles:
            return result

        field_values = self._collect_fields(node)
        location = node.location or SourceLocation(file=Path("<unknown>"), line=1, column=1)

        for bundle in bundles:
            counts: Dict[str, int] = {}
            present_fields = set()
            if not self._bundle_types_valid(bundle, field_values):
                continue
            for field_name in bundle:
                value = field_values.get(field_name)
                if value is None:
                    continue
                present_fields.add(field_name)
                counts[field_name] = self._count_value(value)

            # Ausencia total do bundle e valida (diferenca em relacao ao REQUIRED BUNDLE)
            if not present_fields:
                continue

            # Presenca parcial: erro
            if len(present_fields) != len(bundle):
                result.add(
                    MissingBundleField(
                        location=location,
                        bundle_fields=bundle,
                        present_fields=present_fields,
                    )
                )
                continue

            # Contagens divergentes: erro
            if len(set(counts.values())) > 1:
                result.add(
                    BundleCountMismatch(
                        location=location,
                        bundle_fields=bundle,
                        counts=counts,
                    )
                )

        return result

    def _validate_bibref(
        self,
        bibref: str,
        location: Optional[SourceLocation],
        result: ValidationResult,
    ) -> None:
        # Se bibliografia nao fornecida, nao valida bibrefs
        # (usado pelo LSP quando .bib nao disponivel)
        if self.bibliography is None:
            return

        normalized = bibref.lstrip("@").lower().strip()
        if normalized in self.malformed_bib_keys:
            return
        if normalized not in self.bibliography:
            clean_keys = [k.lstrip("@") for k in self.bibliography.keys()]
            suggestions = suggest_bibref(normalized, clean_keys)
            result.add(
                UnregisteredSource(
                    location=location or SourceLocation(file=Path("<unknown>"), line=1, column=1),
                    bibref=normalized,
                    suggestions=suggestions,
                )
            )

    def _validate_declared_fields(
        self,
        field_names: list[str],
        scope: Scope,
        location: Optional[SourceLocation],
        result: ValidationResult,
    ) -> None:
        if not field_names:
            return

        loc = location or SourceLocation(file=Path("<unknown>"), line=1, column=1)
        for name in sorted(set(field_names)):
            if name not in self.template.field_specs:
                result.add(
                    UnknownFieldName(
                        location=loc,
                        field_name=name,
                        block_type=scope.value,
                    )
                )

    def _validate_fields(
        self,
        node: SourceNode | ItemNode | OntologyNode,
        scope: Scope,
        result: ValidationResult,
    ) -> None:
        required = self.template.required_fields.get(scope, [])
        forbidden = self.template.forbidden_fields.get(scope, [])

        field_values = self._collect_fields(node)
        location = node.location or SourceLocation(file=Path("<unknown>"), line=1, column=1)

        if scope == Scope.ONTOLOGY:
            # Etapa U: o bloco preterido (campo USE) so aponta para o alvo; os
            # REQUIRED valem para o conceito que vale, nao para o preterido.
            from synesis.semantic.aliases import use_field

            alias_field = use_field(self.template)
            if alias_field and self._has_value(field_values.get(alias_field)):
                required = []

        for field_name in required:
            # Campos ON BIBLIOGRAPHY/ON DATASET tem valor na fonte externa (.bib
            # ou registro TOML), nao no bloco SOURCE — sua obrigatoriedade e
            # verificada por validate_bibliography_values (E079) e
            # validate_dataset_values (E085). Aqui os pulamos para nao emitir
            # E020 espurio.
            spec = self.template.field_specs.get(field_name)
            if spec is not None and spec.value_origin in ("bibliography", "dataset"):
                continue
            if not self._has_value(field_values.get(field_name)):
                if field_name in self.pending_required:
                    self._note_pending(field_name, scope, location)
                    continue
                result.add(
                    MissingRequiredField(
                        location=location,
                        field_name=field_name,
                        block_type=scope.value,
                    )
                )

        for field_name in forbidden:
            if self._has_value(field_values.get(field_name)):
                result.add(
                    ForbiddenFieldPresent(
                        location=location,
                        field_name=field_name,
                        block_type=scope.value,
                    )
                )

        for field_name, value in field_values.items():
            field_spec = self.template.field_specs.get(field_name)
            if not field_spec:
                continue
            self._validate_value(field_spec, value, location, result)

    def _collect_fields(self, node: SourceNode | ItemNode | OntologyNode) -> Dict[str, Any]:
        fields: Dict[str, Any] = {}
        if isinstance(node, SourceNode):
            fields.update(node.fields)
            return fields
        if isinstance(node, OntologyNode):
            # Valor pelo TIPO declarado (projecao compartilhada com o linker), lido
            # das ocorrencias e sem alterar o no: um TEXT com `->` e texto, um
            # CODE e lista. Vale para os tres caminhos que validam ONTOLOGY.
            from synesis.semantic.ontology_values import (
                projected_description,
                projected_fields,
            )

            projected = projected_fields(node, self.template)
            fields.update(node.fields if projected is None else projected)
            description = projected_description(node, self.template)
            if description:
                fields.setdefault("description", description)
            return fields
        if isinstance(node, ItemNode):
            # Estado do transformer, lido das ocorrências: o linker reinterpreta
            # CODE/CHAIN em `extra_fields`, e o parse_cache devolve o mesmo nó na
            # próxima compilação — validar `extra_fields` faria o resultado
            # depender de quantas vezes o projeto já foi compilado. Nomes
            # roteados (note, memo...) valem pelo nome exato; o atributo fundido
            # só responde, abaixo, pelo nome que não foi escrito.
            memo_node, raw = self._item_fields_memo
            if memo_node is not node:
                raw = raw_item_fields(node)
                self._item_fields_memo = (node, raw)
            fields.update(node.extra_fields if raw is None else raw)
            if node.quote:
                fields.setdefault("quote", node.quote)
                fields.setdefault("quotation", node.quote)
            if node.codes:
                fields.setdefault("code", node.codes)
                fields.setdefault("codes", node.codes)
            if node.notes:
                fields.setdefault("note", node.notes)
                fields.setdefault("notes", node.notes)
                fields.setdefault("memo", node.notes)
                fields.setdefault("memos", node.notes)
            if node.chains:
                fields.setdefault("chain", node.chains)
                fields.setdefault("chains", node.chains)
            return fields
        return fields

    def _validate_value(
        self,
        field_spec: FieldSpec,
        value: Any,
        location: SourceLocation,
        result: ValidationResult,
    ) -> None:
        if isinstance(value, list):
            for item in value:
                self._validate_value(field_spec, item, location, result)
            return

        expected = field_spec.type

        # O transformer le `->` pelo conteudo, sem conhecer o tipo: fora de um campo
        # CHAIN, a cadeia e o texto como foi escrito.
        if isinstance(value, ChainNode) and expected != FieldType.CHAIN:
            value = value.as_text()

        if expected == FieldType.TOPIC:
            # Coerção automática: números → string
            if isinstance(value, (int, float)):
                return  # Aceita números como string implicitamente
            if not isinstance(value, str):
                result.add(
                    InvalidFieldType(
                        location=location,
                        field_name=field_spec.name,
                        expected="string",
                        actual=type(value).__name__,
                    )
                )
                return
            # Erro 32: TOPIC com espaços
            if " " in value:
                result.add(TopicWithSpaces(
                    location=location,
                    field_name=field_spec.name,
                    value=value,
                ))
                return
            # Erro 33: caracteres inválidos em TOPIC
            self._validate_identifier(value, location, result)
            return

        if expected in {
            FieldType.QUOTATION,
            FieldType.MEMO,
            FieldType.TEXT,
            FieldType.DATE,
        }:
            # Coerção automática: números → string para campos de texto
            if isinstance(value, (int, float)):
                return  # Aceita números como string implicitamente
            if not isinstance(value, str):
                result.add(
                    InvalidFieldType(
                        location=location,
                        field_name=field_spec.name,
                        expected="string",
                        actual=type(value).__name__,
                    )
                )
            return

        if expected == FieldType.CODE:
            # Coerção automática: números → string
            if isinstance(value, (int, float)):
                return  # Aceita números como string implicitamente
            if not isinstance(value, str):
                result.add(
                    InvalidFieldType(
                        location=location,
                        field_name=field_spec.name,
                        expected="string",
                        actual=type(value).__name__,
                    )
                )
                return
            # Erro 33: caracteres inválidos nos identificadores CODE
            for code_part in self._extract_code_values(value):
                self._validate_identifier(code_part, location, result)
            return

        if expected == FieldType.CHAIN:
            if not isinstance(value, ChainNode):
                result.add(
                    InvalidFieldType(
                        location=location,
                        field_name=field_spec.name,
                        expected="chain",
                        actual=type(value).__name__,
                    )
                )
            return

        if expected == FieldType.ENUMERATED:
            # Coerção automática: números → string
            if isinstance(value, (int, float)):
                value = str(value)
            if not isinstance(value, str):
                result.add(
                    InvalidFieldType(
                        location=location,
                        field_name=field_spec.name,
                        expected="string",
                        actual=type(value).__name__,
                    )
                )
                return
            valid = [v.label for v in field_spec.values or []]
            if value not in valid:
                result.add(
                    InvalidEnumeratedValue(
                        location=location,
                        field_name=field_spec.name,
                        value=value,
                        valid_values=valid,
                    )
                )
            return

        if expected == FieldType.ORDERED:
            error = self.validate_ordered_value(field_spec, value, location)
            if error:
                result.add(error)
            return

        if expected == FieldType.SCALE:
            # O valor chega como foi escrito; SCALE le o numero pelo tipo.
            written = read_written_number(value)
            if written is not None:
                value = written
            if not isinstance(value, (int, float)):
                result.add(
                    InvalidFieldType(
                        location=location,
                        field_name=field_spec.name,
                        expected="number",
                        actual=type(value).__name__,
                    )
                )
                return
            scale_range = self._parse_scale_format(field_spec.format)
            if scale_range:
                min_value, max_value = scale_range
                # Erro 26: decimal em intervalo inteiro
                if min_value == int(min_value) and max_value == int(max_value):
                    if isinstance(value, float) and value != int(value):
                        result.add(
                            DecimalInIntegerScale(
                                location=location,
                                field_name=field_spec.name,
                                value=str(value),
                                min_val=min_value,
                                max_val=max_value,
                            )
                        )
                        return
                if value < min_value or value > max_value:
                    result.add(
                        ScaleOutOfRange(
                            location=location,
                            field_name=field_spec.name,
                            value=float(value),
                            min_value=min_value,
                            max_value=max_value,
                        )
                    )
            return

    def _parse_scale_format(self, fmt: Optional[str]) -> Optional[tuple[float, float]]:
        if not fmt:
            return None
        if not fmt.startswith("[") or ".." not in fmt or not fmt.endswith("]"):
            return None
        try:
            inner = fmt[1:-1]
            left, right = inner.split("..", 1)
            return float(left), float(right)
        except ValueError:
            return None

    def _has_value(self, value: Any) -> bool:
        if value is None:
            return False
        if isinstance(value, str):
            return value.strip() != ""
        if isinstance(value, list):
            return len(value) > 0
        return True

    def _extract_code_values(self, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, list):
            codes: list[str] = []
            for entry in value:
                codes.extend(self._extract_code_values(entry))
            return codes
        if isinstance(value, (int, float)):
            return [str(value)]
        if isinstance(value, str):
            # TEXT_LINE tem prioridade sobre CODE_ELEMENT no lexer contextual, então
            # "CREATOR, EARTH, HEAVENS" chega como string única. Fazemos o split aqui.
            if "," in value:
                return [part.strip() for part in value.split(",") if part.strip()]
            return [value]
        return []

    def _collect_item_codes(self, node: ItemNode) -> list[str]:
        codes = list(node.codes)
        if not self._code_field_names:
            return codes
        field_values = self._collect_fields(node)
        for name in self._code_field_names:
            codes.extend(self._extract_code_values(field_values.get(name)))
        return codes

    def _validate_codes_defined(self, node: ItemNode, result: ValidationResult) -> None:
        location = node.location or SourceLocation(file=Path("<unknown>"), line=1, column=1)
        for code in self._collect_item_codes(node):
            self._check_code_defined(code, location, "ITEM", result)
        # Códigos de CHAIN são checados em validate_chain, com a linha da chain.
        # Repeti-los aqui contava cada código de chain duas vezes.

    def _validate_chain_arity(
        self,
        field_spec: FieldSpec,
        count: int,
        location: SourceLocation,
    ) -> Optional[ValidationError]:
        if not field_spec.arity:
            return None
        try:
            op, raw_value = field_spec.arity.split()
            target = int(raw_value)
        except ValueError:
            return None
        ok = False
        if op == "=":
            ok = count == target
        elif op == ">=":
            ok = count >= target
        elif op == "<=":
            ok = count <= target
        elif op == ">":
            ok = count > target
        elif op == "<":
            ok = count < target
        if not ok:
            return ChainArityViolation(
                location=location,
                expected=field_spec.arity,
                found=count,
            )
        return None

    def _validate_chains(self, node: ItemNode, result: ValidationResult) -> None:
        field_values = self._collect_fields(node)
        for field_name, field_spec in self._chain_field_specs:
            raw = field_values.get(field_name)
            chain_nodes: list[ChainNode] = []
            if isinstance(raw, ChainNode):
                chain_nodes = [raw]
            elif isinstance(raw, list):
                chain_nodes = [v for v in raw if isinstance(v, ChainNode)]

            for chain in chain_nodes:
                chain_result = self.validate_chain(chain, field_spec)
                result.errors.extend(chain_result.errors)
                result.warnings.extend(chain_result.warnings)
                result.info.extend(chain_result.info)

    def _validate_identifier(
        self,
        name: str,
        location: SourceLocation,
        result: ValidationResult,
    ) -> None:
        """Erro 33: valida que o identificador contem apenas letras, numeros, underscore e hifen."""
        if not name:
            return
        match = self._identifier_invalid_re.search(name)
        if match:
            result.add(InvalidIdentifierCharacter(
                location=location,
                name=name,
                invalid_char=match.group(0),
            ))

    def _validate_code_fields_duplicates(
        self,
        node: ItemNode,
        result: ValidationResult,
    ) -> None:
        """Erro 31: mesmo codigo repetido na mesma ocorrencia de campo CODE."""
        location = node.location or SourceLocation(file=Path("<unknown>"), line=1, column=1)
        field_values = self._collect_fields(node)

        # Checar campo "code" padrao (node.codes)
        self._check_duplicate_codes_in_list("code", node.codes, location, result)

        # Checar campos CODE extras definidos no template
        for field_name in self._code_field_names:
            raw = field_values.get(field_name)
            if raw is not None:
                codes = self._extract_code_values(raw)
                self._check_duplicate_codes_in_list(field_name, codes, location, result)

    def _validate_ontology_code_lists(self, node: OntologyNode, result: ValidationResult) -> None:
        """Campos CODE do ONTOLOGY: lista de conceitos declarados, com ou sem ROLE.

        Le cada ocorrencia pelo tipo (ontology_values), sem alterar o no:
        item vazio (E102), item repetido (W031) e conceito sem bloco (E101).
        """
        if not self.template:
            return
        from synesis.semantic.ontology_values import _raw_text, project_value

        for entry in getattr(node, "entries", None) or []:
            spec = self.template.field_specs.get(entry.name)
            if spec is None or spec.type != FieldType.CODE or spec.scope != Scope.ONTOLOGY:
                continue
            raw = _raw_text(entry)
            if raw is None and isinstance(entry.value, str):
                raw = entry.value
            if raw is not None and any(not part.strip() for part in raw.split(",")):
                result.add(InvalidValueForm(location=entry.location, field_name=entry.name))
            codes = [c for c in project_value(entry, FieldType.CODE) if str(c).strip()]
            self._check_duplicate_codes_in_list(entry.name, codes, entry.location, result)
            for code in codes:
                if normalize_code(code, self.norm_cache) not in self.ontology_index:
                    result.add(UndeclaredConcept(
                        location=entry.location,
                        field_name=entry.name,
                        concept=code,
                        suggestions=self._suggest_concept(code),
                    ))

    def _check_duplicate_codes_in_list(
        self,
        field_name: str,
        codes: List[str],
        location: SourceLocation,
        result: ValidationResult,
    ) -> None:
        """Detecta codigos duplicados em uma lista de codigos de um mesmo campo."""
        seen: set = set()
        for code in codes:
            normalized = normalize_code(code, self.norm_cache)
            if normalized in seen:
                result.add(DuplicateCodeInField(
                    location=location,
                    field_name=field_name,
                    code=code,
                ))
            seen.add(normalized)

    def _count_value(self, value: Any) -> int:
        if isinstance(value, list):
            return len(value)
        return 1

    def _bundle_types_valid(self, bundle: Tuple[str, ...], field_values: Dict[str, Any]) -> bool:
        for field_name in bundle:
            value = field_values.get(field_name)
            if value is None:
                continue
            field_spec = self.template.field_specs.get(field_name)
            if field_spec and not self._is_valid_value_type(field_spec, value):
                return False
        return True

    def _is_valid_value_type(self, field_spec: FieldSpec, value: Any) -> bool:
        if isinstance(value, list):
            return all(self._is_valid_value_type(field_spec, item) for item in value)
        expected = field_spec.type
        if isinstance(value, ChainNode) and expected != FieldType.CHAIN:
            value = value.as_text()
        if expected == FieldType.TOPIC:
            return isinstance(value, str)
        if expected in {
            FieldType.QUOTATION,
            FieldType.MEMO,
            FieldType.TEXT,
            FieldType.DATE,
            FieldType.CODE,
        }:
            return isinstance(value, str)
        if expected == FieldType.CHAIN:
            return isinstance(value, ChainNode)
        if expected == FieldType.ENUMERATED:
            return isinstance(value, str)
        if expected == FieldType.ORDERED:
            return isinstance(value, (int, str))
        if expected == FieldType.SCALE:
            return read_written_number(value) is not None
        return True
