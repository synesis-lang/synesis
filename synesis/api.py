"""
api.py - API publica para compilacao em memoria

Proposito:
    Expoe funcoes para compilar projetos Synesis a partir de strings,
    sem dependencia de I/O em disco. Ideal para Jupyter Notebooks,
    servidores LSP e integracao com APIs.

Componentes principais:
    - load(): Compila projeto completo a partir de strings
    - compile_string(): Parseia arquivo unico retornando nos AST
    - MemoryCompilationResult: Resultado com metodos de exportacao em memoria

Dependencias criticas:
    - synesis.parser: parse_string, load_*_from_string
    - synesis.semantic: SemanticValidator, Linker
    - synesis.exporters: build_*_payload

Exemplo de uso:
    import synesis
    result = synesis.load(
        project_content='PROJECT Demo TEMPLATE "t.synt" END PROJECT',
        template_content='TEMPLATE Demo ... END TEMPLATE',
    )
    if result.success:
        data = result.to_json_dict()

Gerado conforme: Especificacao Synesis v1.1
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from synesis.ast.nodes import (
    ItemNode,
    OntologyNode,
    ProjectNode,
    SourceLocation,
    SourceNode,
    TemplateNode,
)
from synesis.ast.results import (
    DuplicateKeyAcrossFiles,
    MalformedBibliographyEntry,
    UnreadableIncludedFile,
    ValidationResult,
)
from synesis.parser.bib_loader import (
    BibEntry,
    DuplicateBibKey,
    detect_malformed_entries,
    merge_bibliographies,
)
from synesis.parser.lexer import SynesisSyntaxError, is_blank_source, parse_string
from synesis.parser.template_loader import load_template_from_string, validate_template
from synesis.parser.transformer import SynesisTransformer
from synesis.semantic.linker import LinkedProject, Linker
from synesis.semantic.validator import SemanticValidator


@dataclass
class CompilationStats:
    """Estatisticas de compilacao."""

    source_count: int = 0
    item_count: int = 0
    ontology_count: int = 0
    code_count: int = 0
    chain_count: int = 0
    triple_count: int = 0


@dataclass
class MemoryCompilationResult:
    """
    Resultado da compilacao em memoria.

    Contem o projeto compilado, resultado de validacao e metodos
    para exportar dados sem escrever em disco.

    Attributes:
        success: True se compilacao sem erros
        linked_project: Projeto vinculado. Fica disponivel mesmo com erros, para
            ferramentas de edicao (LSP: navegacao, completamento); as exportacoes
            (`to_*`) so produzem dados quando `success` e verdadeiro, como a
            compilacao em disco.
        validation_result: Erros, warnings e info
        template: Template carregado
        bibliography: Bibliografia carregada
        dataset: Registros TOML (ON DATASET) usados na compilacao
        stats: Estatisticas de compilacao

    Example:
        >>> result = synesis.load(project_str, template_str)
        >>> if result.success:
        ...     df = result.to_dataframe("items")
        ...     data = result.to_json_dict()
    """

    success: bool
    linked_project: Optional[LinkedProject]
    validation_result: ValidationResult
    template: Optional[TemplateNode] = None
    bibliography: Optional[Dict[str, BibEntry]] = None
    dataset: Optional[Dict[str, Any]] = None
    stats: CompilationStats = field(default_factory=CompilationStats)
    # Validacao parcial (SEP-0003): nome da fase ate onde se validou; None = final.
    until_phase: Optional[str] = None

    def has_errors(self) -> bool:
        """Retorna True se houver erros de validacao."""
        return self.validation_result.has_errors()

    def _refuse_partial(self, export: str) -> None:
        """E170: so o JSON leva a marca de incompleto (`export_metadata.until_phase`)."""
        if self.until_phase is None:
            return
        from synesis.ast.results import PartialExportNotSupported

        raise ValueError(
            PartialExportNotSupported(
                location=SourceLocation(Path("<project>"), 1, 1),
                formats=[export], until_phase=self.until_phase,
            ).to_diagnostic()
        )

    def _exportable(self) -> bool:
        """Exporta so compilacao sem erros (igual a interface em disco: `to_json`, `to_csv`...)."""
        return self.linked_project is not None and not self.has_errors()

    def has_warnings(self) -> bool:
        """Retorna True se houver warnings de validacao."""
        return self.validation_result.has_warnings()

    def get_diagnostics(self, *, verbose: bool = True) -> str:
        """Retorna mensagens de erro/warning formatadas.

        Args:
            verbose: Se True (padrão), mensagens completas pedagógicas (para LLM/LSP).
                Se False, mensagens compactas agregadas (para exibição ao usuário).
        """
        return self.validation_result.to_diagnostics(verbose=verbose)

    def to_json_dict(self) -> Dict[str, Any]:
        """
        Retorna estrutura JSON v2.0 como dict Python.

        Util para serializacao, APIs ou manipulacao programatica.

        Returns:
            Dict com estrutura JSON completa ou {} se erros

        Example:
            >>> data = result.to_json_dict()
            >>> print(json.dumps(data, indent=2))
        """
        if self.linked_project is None or self.has_errors():  # so compilacao sem erros
            return {}
        from synesis.exporters.json_export import build_json_payload

        return build_json_payload(
            self.linked_project, self.template, self.bibliography, self.dataset,
            until_phase=self.until_phase,
        )

    def to_csv_tables(self) -> Dict[str, tuple]:
        """
        Retorna tabelas CSV como dicts.

        Cada tabela e (headers, rows) onde rows e lista de dicts.

        Returns:
            Dict mapeando nome -> (headers, rows)

        Example:
            >>> tables = result.to_csv_tables()
            >>> headers, rows = tables["items"]
            >>> for row in rows:
            ...     print(row["bibref"])
        """
        self._refuse_partial("csv")
        if self.linked_project is None or self.has_errors():  # so compilacao sem erros
            return {}
        from synesis.exporters.csv_export import build_csv_tables

        return build_csv_tables(
            self.linked_project, self.template, self.bibliography, self.dataset
        )

    def to_dataframe(self, table_name: str) -> Any:
        """
        Retorna tabela como pandas DataFrame.

        Requer pandas instalado.

        Args:
            table_name: Nome da tabela (sources, items, ontologies, chains, codes)

        Returns:
            pandas.DataFrame com dados da tabela

        Raises:
            ValueError: Se a compilacao tem erros (nada e exportado)
            ImportError: Se pandas nao estiver instalado
            KeyError: Se tabela nao existir

        Example:
            >>> df = result.to_dataframe("items")
            >>> df.head()
        """
        # Erro de compilacao primeiro: e o problema real, com ou sem pandas instalado.
        if not self._exportable():
            raise ValueError(
                "The compilation has errors (success=False): nothing is exported. "
                "See get_diagnostics()."
            )
        self._refuse_partial("csv")
        try:
            import pandas as pd
        except ImportError:
            raise ImportError("pandas not found. Install it with: pip install pandas")
        tables = self.to_csv_tables()
        if table_name not in tables:
            available = ", ".join(tables.keys())
            raise KeyError(f"Table '{table_name}' not found. Available: {available}")

        headers, rows = tables[table_name]
        return pd.DataFrame(rows, columns=headers)

    def to_alpaca_pairs(self) -> List[Dict[str, str]]:
        """
        Retorna pares Alpaca para fine-tuning de LLMs.

        Returns:
            Lista de dicts {"instruction": str, "input": str, "output": str}

        Example:
            >>> pairs = result.to_alpaca_pairs()
            >>> print(len(pairs))
        """
        self._refuse_partial("alpaca")
        if self.linked_project is None or self.has_errors():  # so compilacao sem erros
            return []
        from synesis.exporters.alpaca_export import build_alpaca_pairs

        return build_alpaca_pairs(self.linked_project, self.template, self.bibliography)

    def to_okf_files(self, generated_at: Optional[str] = None) -> Dict[str, str]:
        """
        Retorna o bundle OKF v0.2 (EXPERIMENTAL) em memoria: {caminho: texto}.

        Args:
            generated_at: data ISO 8601 com fuso para `generated.at`; omitida
                por padrao (a mesma entrada da sempre os mesmos bytes).

        Example:
            >>> files = result.to_okf_files()
            >>> print(files["index.md"])
        """
        self._refuse_partial("okf")
        if self.linked_project is None or self.has_errors() or not self.template:
            return {}
        from synesis.exporters.okf_export import build_okf_bundle

        return build_okf_bundle(
            self.linked_project,
            self.template,
            self.bibliography,
            getattr(self, "dataset", None),
            generated_at=generated_at,
        )

    def to_dataframes(self) -> Dict[str, Any]:
        """
        Retorna todas as tabelas como DataFrames.

        Requer pandas instalado.

        Returns:
            Dict mapeando nome da tabela -> DataFrame

        Example:
            >>> dfs = result.to_dataframes()
            >>> dfs["items"].head()
        """
        self._refuse_partial("csv")
        try:
            import pandas as pd
        except ImportError:
            raise ImportError("pandas not found. Install it with: pip install pandas")

        tables = self.to_csv_tables()
        return {
            name: pd.DataFrame(rows, columns=headers)
            for name, (headers, rows) in tables.items()
        }


def load(
    project_content: str,
    template_content: str,
    annotation_contents: Optional[Dict[str, str]] = None,
    ontology_contents: Optional[Dict[str, str]] = None,
    bibliography_content: Optional[str] = None,
    dataset_index: Optional[Dict[str, Any]] = None,
    project_filename: str = "<project>",
    template_filename: str = "<template>",
    bibliography_contents: Optional[Dict[str, str]] = None,
    check_codes: bool = False,
    until_phase: Optional[str] = None,
) -> MemoryCompilationResult:
    """
    Compila projeto Synesis a partir de strings em memoria.

    Esta funcao executa o pipeline completo de compilacao sem
    acessar o sistema de arquivos. Ideal para Jupyter Notebooks,
    servidores LSP e testes.

    Args:
        project_content: Conteudo do arquivo .synp
        template_content: Conteudo do arquivo .synt
        annotation_contents: Dict[filename, content] para arquivos .syn
        ontology_contents: Dict[filename, content] para arquivos .syno
        bibliography_content: Conteudo de um arquivo .bib (opcional). Forma
            antiga, mantida por compatibilidade; equivale a
            `bibliography_contents={"<bibliography>": conteudo}`.
        bibliography_contents: Dict[filename, content] para varios arquivos .bib,
            unidos na ordem do dict. Chave repetida entre arquivos e E089 (vale a
            primeira). Nao pode ser usado junto com `bibliography_content`.
            Um dict vazio significa "bibliografia declarada, sem entradas": os
            bibrefs continuam validados (E001), como no disco; None desliga.
        dataset_index: Registros TOML ja carregados/indexados por chave
            (ON DATASET). Pre-carregado pelo chamador (dataset_loader) para
            manter load() sem I/O de disco, espelhando bibliography_content.
        project_filename: Nome virtual para mensagens de erro
        template_filename: Nome virtual para mensagens de erro
        check_codes: True emite um E004 (com sugestao) por codigo usado sem
            conceito na ontologia. False (padrao) emite um unico resumo E090.
        until_phase: Nome de uma PHASE do projeto (SEP-0003). Campo REQUIRED de fase
            declarada DEPOIS dela deixa de ser erro e vira um I168 por (fase, campo);
            o resultado fica marcado como parcial (so o JSON e exportavel). None
            (padrao) e a compilacao final.

    Returns:
        MemoryCompilationResult com projeto compilado e metodos de exportacao

    Raises:
        SynesisSyntaxError: Se houver erro de sintaxe nos conteudos
        ValueError: Se `bibliography_content` e `bibliography_contents` forem
            passados juntos

    Example:
        >>> import synesis
        >>> result = synesis.load(
        ...     project_content='''
        ...         PROJECT Demo
        ...             TEMPLATE "template.synt"
        ...         END PROJECT
        ...     ''',
        ...     template_content='''
        ...         TEMPLATE Demo
        ...         SOURCE FIELDS
        ...             REQUIRED date
        ...         END SOURCE FIELDS
        ...         ITEM FIELDS
        ...             REQUIRED quote
        ...         END ITEM FIELDS
        ...         FIELD date TYPE DATE SCOPE SOURCE END FIELD
        ...         FIELD quote TYPE QUOTATION SCOPE ITEM END FIELD
        ...     ''',
        ...     annotation_contents={
        ...         "sample.syn": '''
        ...             SOURCE @ref2020
        ...                 date: 2020-01-15
        ...             END SOURCE
        ...             ITEM @ref2020
        ...                 quote: Texto de exemplo
        ...             END ITEM
        ...         '''
        ...     },
        ... )
        >>> if result.success:
        ...     print(f"Compilado: {result.stats.item_count} items")
    """
    # 1. Parse project
    project = _parse_project(project_content, project_filename)

    # 2. Load template
    template = load_template_from_string(template_content, template_filename)

    # 3. Load bibliography (se fornecido)
    # None quando nenhum conteudo .bib e passado: os identificadores de SOURCE sao
    # tratados como chaves internas e a validacao de bibref (E001) e desativada,
    # espelhando compiler.load_bibliography(). {} so ocorreria com .bib vazio explicito.
    if bibliography_content is not None and bibliography_contents is not None:
        raise ValueError(
            "Use bibliography_content (one .bib) OR bibliography_contents (several), not both."
        )
    bib_parts: Dict[str, str] = dict(bibliography_contents or {})
    if bibliography_content:
        bib_parts = {"<bibliography>": bibliography_content}
    bib_parts = {name: text for name, text in bib_parts.items() if text}

    # Tres estados, como no disco (load_bibliography): None = projeto sem bibliografia
    # (bibref nao e validado); {} = declarada mas vazia/ilegivel (bibref ainda e validado).
    # Um dict em `bibliography_contents`, mesmo vazio, conta como declarada.
    bibliography: Optional[Dict[str, BibEntry]] = {} if bibliography_contents is not None else None
    duplicates: List[DuplicateBibKey] = []
    if bib_parts:
        bibliography, duplicates = merge_bibliographies(bib_parts.items())

    # 4. Parse ontologies (se fornecido)
    ontologies: List[OntologyNode] = []
    if ontology_contents:
        for filename, content in ontology_contents.items():
            nodes = compile_string(content, filename)
            ontologies.extend([n for n in nodes if isinstance(n, OntologyNode)])

    # 5. Parse annotations (se fornecido)
    sources: List[SourceNode] = []
    items: List[ItemNode] = []
    if annotation_contents:
        for filename, content in annotation_contents.items():
            nodes = compile_string(content, filename)
            for node in nodes:
                if isinstance(node, SourceNode):
                    sources.append(node)
                elif isinstance(node, ItemNode):
                    items.append(node)

    # 6. Validacao semantica
    ontology_index = {o.concept: o for o in ontologies}
    validation_result = ValidationResult()

    # Validacao estrutural do template (erros 6, 18, 39-60, 69): a mesma da compilacao em
    # disco. Antes so o disco a fazia, e um template recusado la (ex.: campo duplicado, E069)
    # passava aqui: o coder validava contra um contrato mais frouxo que o do compilador.
    _merge_validation(validation_result, validate_template(template))

    # Erro 72: entradas BibTeX malformadas na bibliografia fornecida
    for bib_name, bib_text in bib_parts.items():
        for entry_key, line_number in detect_malformed_entries(bib_text):
            validation_result.add(MalformedBibliographyEntry(
                location=SourceLocation(Path(bib_name), line_number or 1, 1),
                filename=bib_name,
                entry_key=entry_key,
            ))
    # Erro 89: mesma chave em dois arquivos .bib
    for dup in duplicates:
        validation_result.add(DuplicateKeyAcrossFiles(
            location=SourceLocation(Path(dup.duplicate_file), dup.duplicate_line or 1, 1),
            kind="BIBLIOGRAPHY",
            key=dup.key,
            first_file=dup.first_file,
            first_line=dup.first_line,
            duplicate_file=dup.duplicate_file,
        ))

    malformed_keys = {
        e.entry_key.lower() for e in validation_result.errors
        if isinstance(e, MalformedBibliographyEntry)
    }
    pending_required: Dict[str, str] = {}
    if until_phase is not None:
        from synesis.ast.results import UnknownUntilPhase
        from synesis.semantic.project_blocks import until_phase_plan

        pending_required, unknown_phases = until_phase_plan(project, until_phase)
        if unknown_phases is not None:
            validation_result.add(UnknownUntilPhase(
                location=project.location or SourceLocation(Path(project_filename), 1, 1),
                name=until_phase, available=unknown_phases,
            ))
    validator = SemanticValidator(
        template, bibliography, ontology_index,
        malformed_bib_keys=malformed_keys,
        dataset=dataset_index or {},
        check_codes=check_codes,
        pending_required=pending_required,
        until_phase=until_phase,
    )

    _merge_validation(validation_result, validator.validate_project(project))
    _merge_validation(validation_result, validator.validate_identity_uniqueness(sources))
    _merge_validation(validation_result, validator.validate_bibliography_values(sources))
    _merge_validation(validation_result, validator.validate_dataset_values(sources))
    _merge_validation(validation_result, validator.validate_external_references())
    for source in sources:
        _merge_validation(validation_result, validator.validate_source(source))
    for item in items:
        _merge_validation(validation_result, validator.validate_item(item))
    for ontology in ontologies:
        _merge_validation(validation_result, validator.validate_ontology(ontology))
    summary = validator.undefined_codes_summary(
        project.location or SourceLocation(Path(project_filename), 1, 1)
    )
    if summary is not None:
        validation_result.add(summary)
    for pending in validator.pending_phase_fields():
        validation_result.add(pending)

    # 7. Vinculacao
    linker = Linker(sources, items, ontologies, project=project, template=template)
    linked_project = linker.link()
    _merge_validation(validation_result, linker.validation_result)

    # 8. Estatisticas
    stats = _compute_stats(linked_project, sources, items, ontologies)
    success = not validation_result.has_errors()

    return MemoryCompilationResult(
        success=success,
        # mantido com erros para ferramentas de edicao; as exportacoes exigem success
        linked_project=linked_project,
        validation_result=validation_result,
        template=template,
        bibliography=bibliography,
        dataset=dataset_index,
        stats=stats,
        until_phase=until_phase,
    )


def compile_string(content: str, filename: str = "<string>") -> List[Any]:
    """
    Parseia arquivo Synesis unico, retornando nos AST.

    Util para LSP, validacao incremental ou parsing de fragmentos.

    Args:
        content: Conteudo do arquivo .syn, .syno, etc.
        filename: Nome virtual para mensagens de erro

    Returns:
        Lista de nos AST (SourceNode, ItemNode, OntologyNode, etc.)

    Raises:
        SynesisSyntaxError: Se houver erro de sintaxe

    Example:
        >>> nodes = synesis.compile_string('''
        ...     SOURCE @ref2020
        ...         date: 2020-01-15
        ...     END SOURCE
        ... ''')
        >>> source = nodes[0]
        >>> print(source.bibref)
        ref2020
    """
    try:
        tree = parse_string(content, filename)
    except SynesisSyntaxError:
        if is_blank_source(content):
            # Vazio ou so comentarios: nenhum bloco (um .syno novo, por exemplo).
            return []
        raise
    transformer = SynesisTransformer(Path(filename))
    return transformer.transform(tree)


def _parse_project(content: str, filename: str) -> ProjectNode:
    """Parseia conteudo de projeto e extrai ProjectNode."""
    nodes = compile_string(content, filename)
    for node in nodes:
        if isinstance(node, ProjectNode):
            return node
    raise ValueError(f"No PROJECT block found in {filename}")


def _merge_validation(base: ValidationResult, other: ValidationResult) -> None:
    """Mescla resultados de validacao."""
    base.errors.extend(other.errors)
    base.warnings.extend(other.warnings)
    base.info.extend(other.info)


def _compute_stats(
    linked: Optional[LinkedProject],
    sources: List[SourceNode],
    items: List[ItemNode],
    ontologies: List[OntologyNode],
) -> CompilationStats:
    """Calcula estatisticas de compilacao."""
    stats = CompilationStats()
    stats.source_count = len(sources)
    stats.item_count = len(items)
    stats.ontology_count = len(ontologies)
    if linked:
        stats.code_count = len(linked.ontology_index)
        stats.chain_count = sum(len(item.chains) for item in items)
        stats.triple_count = len(linked.all_triples)
    return stats


# ---------------------------------------------------------------------------
# Leitura do projeto em disco pelas regras do compilador
# ---------------------------------------------------------------------------


@dataclass
class IncludedFile:
    """Um arquivo incluido pelo .synp, como o compilador o expande."""

    include_type: str          # ANNOTATIONS | ONTOLOGY | BIBLIOGRAPHY
    key: str                   # rotulo unico: relativo ao projeto com "/", absoluto se fora
    path: Path
    shared: bool = False       # INCLUDE SHARED ONTOLOGY
    single: bool = True        # o INCLUDE cita um arquivo (nao pasta nem curinga)


@dataclass
class ProjectFiles:
    """Conteudo de um projeto em disco, lido pelas regras do compilador, para `load()`.

    Quem compila em memoria a partir de um projeto em disco (synesis-coder, LSP,
    agentes) deve ler os arquivos por aqui, e nao por conta propria: o .synp e
    parseado pela gramatica (comentarios ignorados), os INCLUDE sao expandidos como
    no `synesis compile` e as falhas de inclusao viram os mesmos diagnosticos
    (E063, E064, E065, E073, E074, E075, E076). As chaves dos dicts sao as do
    compilador: unicas, mesmo com arquivos homonimos em pastas diferentes.
    """

    project_path: Path
    project_content: str
    template_path: Optional[Path]
    template_content: Optional[str]
    includes: List[IncludedFile]
    annotation_contents: Dict[str, str]
    ontology_contents: Dict[str, str]
    bibliography_contents: Optional[Dict[str, str]]  # None: o projeto nao declara .bib
    validation_result: ValidationResult
    # Registros de INCLUDE DATASET indexados pela chave do template, como no disco:
    # None = nao declarado (ou template sem campo ON DATASET); {} = declarado e falhou.
    dataset_index: Optional[Dict[str, Any]] = None

    def has_errors(self) -> bool:
        return self.validation_result.has_errors()

    def get_diagnostics(self, *, verbose: bool = True) -> str:
        return self.validation_result.to_diagnostics(verbose=verbose)

    @property
    def template_label(self) -> str:
        return self.template_path.name if self.template_path else "<template>"

    def load(self, *, annotations: bool = True, ontologies: bool = True, **kwargs: Any) -> MemoryCompilationResult:
        """`load()` sobre estes arquivos, com os erros da leitura somados aos da compilacao.

        `annotations`/`ontologies` = False deixam esses arquivos de fora (o chamador
        so precisa do template, por exemplo). Demais argumentos vao para `load()`.
        """
        if self.template_content is None:
            return MemoryCompilationResult(
                success=False, linked_project=None,
                validation_result=_copy_validation(self.validation_result),
            )
        try:
            result = load(
                project_content=self.project_content,
                template_content=self.template_content,
                annotation_contents=(self.annotation_contents or None) if annotations else None,
                ontology_contents=(self.ontology_contents or None) if ontologies else None,
                bibliography_contents=self.bibliography_contents,
                project_filename=self.project_path.name,
                template_filename=self.template_label,
                **{"dataset_index": self.dataset_index, **kwargs},
            )
        except SynesisSyntaxError as exc:
            # As in `synesis compile`: a syntax error in an included file is a diagnostic
            # (erro 76, at the error's position), not an exception. `load()` itself still raises.
            merged = _copy_validation(self.validation_result)
            location = exc.location or SourceLocation(self.project_path, 1, 1)
            filename = Path(str(location.file)).name
            # The read may have reported this file already (the template, via _safe_load_template).
            if not any(isinstance(e, UnreadableIncludedFile) and e.filename == filename
                       for e in merged.errors):
                merged.add(UnreadableIncludedFile(location=location, filename=filename,
                                                  reason=exc.message))
            return MemoryCompilationResult(success=False, linked_project=None, validation_result=merged)
        merged = _copy_validation(self.validation_result)
        _merge_validation(merged, result.validation_result)
        result.validation_result = merged
        result.success = not merged.has_errors()
        return result


def _copy_validation(base: ValidationResult) -> ValidationResult:
    out = ValidationResult()
    _merge_validation(out, base)
    return out


def read_project(project_path: Path | str) -> ProjectFiles:
    """Le um projeto em disco pelas regras do compilador (ver `ProjectFiles`).

    Nao compila: devolve os textos e os diagnosticos de leitura. Para compilar em
    memoria com exatamente esses arquivos, use `read_project(p).load()`.

    Raises:
        FileNotFoundError: o .synp nao existe.
        SynesisSyntaxError: erro de sintaxe no .synp (como no `synesis compile`).
        ValueError: o .synp nao tem bloco PROJECT.
    """
    from synesis.compiler import SynesisCompiler
    from synesis.parser.lexer import read_source_file
    from synesis.parser.paths import normalize_include_path, resolve_include

    path = Path(project_path)
    if not path.exists():
        raise FileNotFoundError(f"Project not found: {path}")
    compiler = SynesisCompiler(path)
    project_content = read_source_file(path)
    project, result = compiler.parse_project()
    _merge_validation(result, compiler.validate_project_structure(project))
    _merge_validation(result, compiler._check_bibliography_file(project))

    # Template: mesmos erros da compilacao (E064, E075); o texto vem do caminho resolvido.
    template_node, template_result = compiler._safe_load_template(project)
    _merge_validation(result, template_result)
    # INCLUDE DATASET: mesmo carregamento do disco (E075, E076, E089); so com template.
    dataset_index: Optional[Dict[str, Any]] = None
    if template_node is not None:
        dataset_index, dataset_result = compiler.load_dataset_index(project, template_node)
        _merge_validation(result, dataset_result)
    template_path: Optional[Path] = None
    template_content: Optional[str] = None
    raw_template = normalize_include_path(str(project.template_path)) if project.template_path else ""
    if raw_template:
        resolution = resolve_include(compiler.project_dir, raw_template)
        if resolution.ok:
            try:
                template_content = read_source_file(resolution.path)
                template_path = resolution.path
            except (OSError, UnicodeDecodeError):
                template_content = None

    includes: List[IncludedFile] = []
    contents: Dict[str, Dict[str, str]] = {"ANNOTATIONS": {}, "ONTOLOGY": {}, "BIBLIOGRAPHY": {}}
    for include_type in ("ANNOTATIONS", "ONTOLOGY"):
        _paths, include_result = compiler._collect_include_paths(project, include_type)
        _merge_validation(result, include_result)
    seen: set = set()
    for include_type in ("BIBLIOGRAPHY", "ANNOTATIONS", "ONTOLOGY"):
        for include, expansion in compiler._expand_includes(project, include_type):
            shared = bool(include.shared) and include_type == "ONTOLOGY"
            for file_path in expansion.files:
                if (include_type, file_path) in seen:
                    continue
                seen.add((include_type, file_path))
                key = compiler._file_label(file_path)
                includes.append(IncludedFile(include_type, key, file_path, shared,
                                             getattr(expansion, "kind", "file") == "file"))
                try:
                    contents[include_type][key] = read_source_file(file_path)
                except (OSError, UnicodeDecodeError) as exc:
                    # .bib ilegivel: E076 como no disco (_check_bibliography_format), que
                    # aponta o proprio arquivo; os demais apontam a linha do INCLUDE.
                    location = (SourceLocation(file_path, 1, 1) if include_type == "BIBLIOGRAPHY"
                                else include.location)
                    result.add(UnreadableIncludedFile(
                        location=location, filename=key, reason=str(exc),
                    ))
    # Os .toml de DATASET entram na lista de arquivos do projeto; o conteudo ja foi
    # carregado e validado acima, por load_dataset_index.
    for include, expansion in compiler._expand_includes(project, "DATASET"):
        for file_path in expansion.files:
            if ("DATASET", file_path) in seen:
                continue
            seen.add(("DATASET", file_path))
            includes.append(IncludedFile("DATASET", compiler._file_label(file_path), file_path,
                                         False, getattr(expansion, "kind", "file") == "file"))

    return ProjectFiles(
        project_path=path,
        project_content=project_content,
        template_path=template_path,
        template_content=template_content,
        includes=includes,
        annotation_contents=contents["ANNOTATIONS"],
        ontology_contents=contents["ONTOLOGY"],
        bibliography_contents=(contents["BIBLIOGRAPHY"]
                               if any(i.include_type.upper() == "BIBLIOGRAPHY" for i in project.includes)
                               else None),
        validation_result=result,
        dataset_index=dataset_index,
    )

