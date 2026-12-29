"""
transformer.py - Conversao de parse tree para AST Synesis

Proposito:
    Transformar a arvore concreta do Lark em nos tipados da AST Synesis.
    Normaliza keywords e valores, preservando localizacao de origem.

Componentes principais:
    - SynesisTransformer: Transformer principal do Lark
    - Helpers para normalizacao de valores e acumulacao de campos

Dependencias criticas:
    - lark: Transformer, Token e metadados de parsing
    - synesis.ast.nodes: definicoes dos nos da AST

Exemplo de uso:
    from synesis.parser.transformer import SynesisTransformer
    ast_nodes = SynesisTransformer("arquivo.syn").transform(tree)

Notas de implementacao:
    - Chains sao armazenadas com elementos planos em ChainNode.nodes.
    - Valores multilinha sao dedentados e preservam quebras.

Gerado conforme: Especificacao Synesis v1.1
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lark import Token, Transformer, v_args

from synesis.ast.nodes import (
    ChainNode,
    ExportNode,
    ExportProp,
    FieldEntry,
    FieldSpec,
    FieldType,
    IncludeNode,
    ItemNode,
    MapNode,
    OntologyNode,
    OrderedValue,
    PhaseNode,
    ProjectNode,
    QuestionNode,
    Scope,
    SourceLocation,
    SourceNode,
    value_as_text,
)
from synesis.parser.lexer import SynesisSyntaxError


def _source_location(file_path: Path, meta: Any) -> SourceLocation:
    return SourceLocation(file=file_path, line=meta.line, column=meta.column)


# Identificador de questao: a mesma forma de IDENTIFIER na gramatica (letra ou _,
# depois letras, digitos, _ e -).
_QUESTION_ID = re.compile(r"[^\W\d][\w-]*")


def _flatten(items: List[Any]) -> List[Any]:
    flat: List[Any] = []
    for item in items:
        if isinstance(item, list):
            flat.extend(_flatten(item))
        else:
            flat.append(item)
    return flat


def _strip_quotes(value: str) -> str:
    if value.startswith('"') and value.endswith('"') and len(value) >= 2:
        return value[1:-1]
    return value


def _dedent_text(text: str) -> str:
    return textwrap.dedent(text).rstrip()


def _ensure_non_empty(value: str, location: SourceLocation, field_name: str) -> str:
    if value.strip() == "":
        raise SynesisSyntaxError(
            message=f"Empty value for field '{field_name}'",
            location=location,
        )
    return value


def _add_field(fields: Dict[str, Any], name: str, value: Any) -> None:
    if isinstance(value, CodeListValue):
        value = value.values
    if isinstance(value, TextBlockValue):
        value = value.text
    if name in fields:
        existing = fields[name]
        if isinstance(existing, list):
            existing.append(value)
        else:
            fields[name] = [existing, value]
    else:
        fields[name] = value


def _field_entry(
    name: str, value: Any, location: SourceLocation, lines: Optional[List[Any]] = None
) -> FieldEntry:
    """Ocorrência escrita, com o valor na forma que `_add_field` guardaria.

    O valor em lista é copiado: `_add_field` acumula por `append` e não pode
    alterar o valor guardado na ocorrência. `lines` e as localizações dos
    códigos são as listas do próprio transformer, compartilhadas (ninguém as
    altera): copiá-las dobraria o custo de serializar os nós.
    """
    code_locations = None
    written = None
    if isinstance(value, TextBlockValue):
        if lines is None:
            lines = value.lines
        value = value.text
    elif isinstance(value, CodeListValue):
        code_locations = value.locations or None
        written = value.written
        value = list(value.values)
    elif isinstance(value, list):
        value = list(value)
    return FieldEntry(
        name=name,
        value=value,
        file=location.file,
        line=location.line,
        column=location.column,
        lines=lines,
        code_locations=code_locations,
        written=written,
    )


def _field_type_from_kw(value: str | FieldType) -> FieldType:
    if isinstance(value, FieldType):
        return value
    mapping = {
        "QUOTATION": FieldType.QUOTATION,
        "MEMO": FieldType.MEMO,
        "CODE": FieldType.CODE,
        "CHAIN": FieldType.CHAIN,
        "TEXT": FieldType.TEXT,
        "DATE": FieldType.DATE,
        "SCALE": FieldType.SCALE,
        "ENUMERATED": FieldType.ENUMERATED,
        "ORDERED": FieldType.ORDERED,
        "TOPIC": FieldType.TOPIC,
    }
    return mapping[value]


def _scope_from_kw(value: str) -> Scope:
    mapping = {
        "SOURCE": Scope.SOURCE,
        "ITEM": Scope.ITEM,
        "ONTOLOGY": Scope.ONTOLOGY,
    }
    return mapping[value]


def _normalize_field_name(name: str) -> str:
    if name.isupper() and len(name) > 1:
        return name.lower()
    return name


@dataclass
class CodeListValue:
    values: List[str]
    locations: List[SourceLocation]
    # Texto escrito, SO quando difere de `a, b` (ver FieldEntry.written).
    written: Optional[str] = None


@dataclass
class TextBlockValue:
    text: str
    lines: List[Any]


@dataclass
class ConvertedValue:
    """Valor que o transformer converteu pelo CONTEUDO (cadeia ou lista), com as
    linhas escritas. O bloco ONTOLOGY guarda as linhas na ocorrencia, para o
    valor ser relido pelo TIPO declarado (um TEXT com `->` e texto). Os demais
    blocos so desembrulham: guardar um token por cadeia em ITEM custaria caro em
    projetos com milhoes de ocorrencias, e esses escopos ainda nao sao relidos.
    """

    value: Any
    lines: List[Any]


def _unwrap(value: Any) -> Tuple[Any, Optional[List[Any]]]:
    if isinstance(value, ConvertedValue):
        return value.value, value.lines
    return value, None


def _token_location(file_path: Path, token: Token, offset: int = 0) -> SourceLocation:
    return SourceLocation(
        file=file_path,
        line=getattr(token, "line", 1),
        column=max(1, getattr(token, "column", 1) + offset),
    )


def _split_codes_from_line(file_path: Path, token: Token) -> CodeListValue:
    text = str(token)
    values: List[str] = []
    locations: List[SourceLocation] = []
    start = 0
    while start <= len(text):
        comma_idx = text.find(",", start)
        if comma_idx == -1:
            segment = text[start:]
        else:
            segment = text[start:comma_idx]
        trimmed = segment.strip()
        if trimmed:
            leading_ws = len(segment) - len(segment.lstrip())
            offset = start + leading_ws
            values.append(trimmed)
            locations.append(_token_location(file_path, token, offset))
        if comma_idx == -1:
            break
        start = comma_idx + 1
    return CodeListValue(values=values, locations=locations)


def _split_chain_from_line(file_path: Path, token: Token) -> Tuple[List[str], List[SourceLocation]]:
    text = str(token)
    nodes: List[str] = []
    locations: List[SourceLocation] = []
    start = 0
    while start <= len(text):
        arrow_idx = text.find("->", start)
        if arrow_idx == -1:
            segment = text[start:]
        else:
            segment = text[start:arrow_idx]
        trimmed = segment.strip()
        if trimmed:
            leading_ws = len(segment) - len(segment.lstrip())
            offset = start + leading_ws
            nodes.append(trimmed)
            locations.append(_token_location(file_path, token, offset))
        if arrow_idx == -1:
            break
        start = arrow_idx + 2
    return nodes, locations


def _line_texts(lines: List[Any]) -> List[str]:
    return [str(line) for line in lines]


def _parse_code_lines(file_path: Path, lines: List[Any]) -> CodeListValue:
    values: List[str] = []
    locations: List[SourceLocation] = []
    for line in lines:
        if isinstance(line, Token):
            parsed = _split_codes_from_line(file_path, line)
            values.extend(parsed.values)
            locations.extend(parsed.locations)
        else:
            for part in str(line).split(","):
                part = part.strip()
                if part:
                    values.append(part)
    return CodeListValue(values=values, locations=locations)


def _written_if_not_canonical(canonical: str, text: str) -> Optional[str]:
    """O texto escrito, so quando difere da forma canonica reconstruivel."""
    return None if canonical == text else text


def _parse_chain_lines(
    file_path: Path, lines: List[Any], location: SourceLocation
) -> ChainNode:
    nodes: List[str] = []
    locations: List[SourceLocation] = []
    for line in lines:
        if isinstance(line, Token):
            parsed_nodes, parsed_locations = _split_chain_from_line(file_path, line)
            nodes.extend(parsed_nodes)
            locations.extend(parsed_locations)
        else:
            for part in str(line).split("->"):
                part = part.strip()
                if part:
                    nodes.append(part)
    text = _dedent_text("\n".join(_line_texts(lines)))
    return ChainNode(
        nodes=nodes,
        relations=[],
        location=location,
        node_locations=locations if locations else None,
        written=_written_if_not_canonical(" -> ".join(nodes), text),
    )


def _is_code_field_name(name: str) -> bool:
    return name.lower() in {"code", "codes"}


def _is_chain_field_name(name: str) -> bool:
    return name.lower() in {"chain", "chains"}


def _lines_contain_chain(lines: list) -> bool:
    """Retorna True se alguma linha textual contém '->', indicando sintaxe de chain."""
    for line in lines:
        text = str(line) if not isinstance(line, str) else line
        if "->" in text:
            return True
    return False


class _WrittenInt(int):
    """Inteiro que guarda o token escrito (lexema e posicao)."""

    token: Token


class _WrittenFloat(float):
    """Decimal que guarda o token escrito (lexema e posicao)."""

    token: Token


def _literal_value_token(number: Any, rest: Token | None) -> Token:
    """Valor de texto que comeca com algarismo, como foi escrito.

    O lexer separa o numero do resto e descarta o espaco entre os dois; o espaco
    volta pelas posicoes dos tokens. O Token resultante toma a posicao do numero,
    como qualquer outro valor de texto.
    """
    written: Token = number.token
    text = written.value
    if rest is not None:
        gap = (rest.start_pos or 0) - (written.end_pos or 0)
        text = text + " " * max(gap, 0) + str(rest)
    return Token(
        "TEXT_LINE",
        text,
        start_pos=written.start_pos,
        line=written.line,
        column=written.column,
        end_line=rest.end_line if rest is not None else written.end_line,
        end_column=rest.end_column if rest is not None else written.end_column,
        end_pos=rest.end_pos if rest is not None else written.end_pos,
    )


class SynesisTransformer(Transformer):
    def __init__(self, filename: str | Path):
        super().__init__()
        self.file_path = Path(filename)

    def start(self, items: List[Any]) -> List[Any]:
        return [
            item
            for item in items
            if not (isinstance(item, Token) and item.type == "NEWLINE")
        ]

    def block(self, items: List[Any]) -> Any:
        return items[0]

    def IDENTIFIER(self, token: Token) -> str:  # noqa: N802
        return token.value

    def FIELD_NAME(self, token: Token) -> str:  # noqa: N802
        return token.value

    def STRING(self, token: Token) -> str:  # noqa: N802
        return token.value

    def NUMBER(self, token: Token) -> int | float:  # noqa: N802
        # O numero convertido carrega o lexema escrito e a posicao: ARITY e SCALE
        # usam o numero; um valor de texto que COMECA com algarismo ("2.000
        # entrevistados", "0800-025-9666") precisa do texto como foi escrito.
        value = token.value
        number: _WrittenInt | _WrittenFloat
        if value.isdigit():
            number = _WrittenInt(value)
        else:
            number = _WrittenFloat(value)
        number.token = token
        return number

    def TEXT_LINE(self, token: Token) -> str:  # noqa: N802
        return token

    def CONCEPT_NAME(self, token: Token) -> str:  # noqa: N802
        return token.value

    def BIBREF(self, token: Token) -> str:  # noqa: N802
        return token.value

    def CHAIN_ELEMENT(self, token: Token) -> str:  # noqa: N802
        return token

    def CODE_ELEMENT(self, token: Token) -> str:  # noqa: N802
        return token

    def KW_PROJECT(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_SOURCE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ITEM(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ONTOLOGY(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_TEMPLATE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_FIELD(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_END(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_INCLUDE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_SHARED(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_BIBLIOGRAPHY(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ANNOTATIONS(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_DATASET(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_CONTEXT(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_FROM(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ROLE(self, token: Token) -> str:  # noqa: N802
        return str(token.value).upper()

    def KW_FIELDS(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_REQUIRED(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_OPTIONAL(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_FORBIDDEN(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_BUNDLE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_TYPE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_SCOPE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_IDENTIFIES(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_REFERS(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_TO(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ON(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_FORMAT(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_DESCRIPTION(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ARITY(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_VALUES(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_RELATIONS(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_METADATA(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_QUOTATION(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_MEMO(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_CODE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_CHAIN(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_TEXT(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_DATE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_SCALE(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ENUMERATED(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_ORDERED(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_TOPIC(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def KW_GUIDELINES(self, token: Token) -> str:  # noqa: N802
        return token.value.upper()

    def COMPARATOR(self, token: Token) -> str:  # noqa: N802
        return token.value

    @v_args(tree=True)
    def project_block(self, tree: Any) -> ProjectNode:
        meta = tree.meta
        items = tree.children
        name = items[1]
        template_path: Optional[Path] = None
        include_nodes: List[IncludeNode] = []
        metadata: Dict[str, str] = {}
        description = None
        questions: List[QuestionNode] = []
        exports: List[ExportNode] = []
        phases: List[PhaseNode] = []

        flattened: List[Any] = []
        for item in items[2:]:
            if isinstance(item, list):
                flattened.extend(item)
                continue
            if isinstance(item, Token) and item.type in {"NEWLINE", "_INDENT", "_DEDENT"}:
                continue
            flattened.append(item)

        keywords = {"PROJECT", "END", "TEMPLATE", "INCLUDE", "METADATA", "DESCRIPTION"}
        for item in flattened:
            if isinstance(item, tuple) and item[0] == "TEMPLATE":
                template_path = Path(item[1])
            elif isinstance(item, tuple) and item[0] == "QUESTIONS":
                questions.extend(item[1])
            elif isinstance(item, ExportNode):
                exports.append(item)
            elif isinstance(item, PhaseNode):
                phases.append(item)
            elif isinstance(item, IncludeNode):
                include_nodes.append(item)
            elif isinstance(item, dict):
                metadata = item
            elif isinstance(item, str):
                if not item.strip():
                    continue
                if item.upper() in keywords:
                    continue
                description = item

        if template_path is None:
            template_path = Path("")

        return ProjectNode(
            name=name,
            template_path=template_path,
            includes=include_nodes,
            metadata=metadata,
            description=description,
            location=_source_location(self.file_path, meta),
            questions=questions,
            exports=exports,
            phases=phases,
        )

    def project_body(self, items: List[Any]) -> List[Any]:
        cleaned = [
            item
            for item in items
            if not (isinstance(item, Token) and item.type in {"_INDENT", "_DEDENT", "NEWLINE"})
        ]
        if len(cleaned) == 1 and isinstance(cleaned[0], list):
            return cleaned[0]
        return cleaned

    def project_items(self, items: List[Any]) -> List[Any]:
        return [
            item
            for item in items
            if not (isinstance(item, Token) and item.type == "NEWLINE")
        ]

    def includes(self, items: List[Any]) -> Tuple[Optional[Path], List[IncludeNode]]:
        """
        Grammar: includes: include_stmt+
        Processes include_stmt results and separates TEMPLATE from INCLUDE
        """
        template_path = None
        include_nodes: List[IncludeNode] = []

        for item in items:
            if isinstance(item, tuple) and item[0] == "TEMPLATE":
                template_path = Path(item[1])
            elif isinstance(item, IncludeNode):
                include_nodes.append(item)

        return (template_path, include_nodes)

    @v_args(tree=True)
    def include_stmt(self, tree: Any) -> Any:
        """
        Grammar: include_stmt: KW_TEMPLATE STRING NEWLINE | KW_INCLUDE include_type STRING NEWLINE
        For TEMPLATE: items = [KW_TEMPLATE, STRING, NEWLINE] = ["TEMPLATE", string, newline]
        For INCLUDE: items = [KW_INCLUDE, include_type, STRING, NEWLINE] = ["INCLUDE", type_str, string, newline]
        """
        meta = tree.meta
        items = tree.children
        if items[0] == "TEMPLATE":
            return ("TEMPLATE", _strip_quotes(items[1]), _source_location(self.file_path, meta))
        # items = ["INCLUDE", include_type_result, STRING]
        include_type, shared = items[1]  # Result from include_type rule
        path = _strip_quotes(items[2])  # STRING token
        return IncludeNode(
            include_type=include_type,
            path=path,
            location=_source_location(self.file_path, meta),
            shared=shared,
        )

    def include_type(self, items: List[Any]) -> Tuple[str, bool]:
        """Grammar: include_type: KW_SHARED? (KW_BIBLIOGRAPHY | KW_ANNOTATIONS | KW_ONTOLOGY)

        Retorna (tipo, shared). O SHARED e aceito antes de qualquer tipo na
        gramatica; a restricao "so ONTOLOGY" e semantica (SharedOnlyForOntology),
        para dar mensagem pedagogica em vez de erro de sintaxe cru.
        """
        if items[0] == "SHARED":
            return (items[1], True)
        return (items[0], False)

    def metadata(self, items: List[Any]) -> Dict[str, str]:
        metadata: Dict[str, str] = {}
        for entry in items:
            if not isinstance(entry, tuple):
                continue
            name, value = entry
            metadata[name] = str(value)
        return metadata

    def metadata_line(self, items: List[Any]) -> Optional[tuple[str, str]]:
        if not items:
            return None
        line = str(items[0])
        if ":" not in line:
            return None
        key, value = line.split(":", 1)
        return key.strip(), value.strip()

    def description(self, items: List[Any]) -> str:
        lines: List[str] = []
        pending_blank = False
        keywords = {"DESCRIPTION", "END"}
        flattened: List[Any] = []
        for item in items:
            if isinstance(item, list):
                flattened.extend(item)
            else:
                flattened.append(item)
        for item in flattened:
            if isinstance(item, Token) and item.type == "NEWLINE":
                if pending_blank:
                    lines.append("")
                    pending_blank = False
                else:
                    pending_blank = True
                continue
            if isinstance(item, str):
                if item.upper() in keywords:
                    continue
                lines.append(item)
                pending_blank = False
        return "\n".join(lines).strip()

    def description_lines(self, items: List[Any]) -> List[Any]:
        return items

    def questions(self, items: List[Any]) -> Tuple[str, List[QuestionNode]]:
        """Grammar: questions: KW_QUESTIONS NEWLINE _INDENT question_lines _DEDENT KW_END KW_QUESTIONS

        Cada TEXT_LINE vira uma QuestionNode. A forma `<id>: <texto>` e validada
        depois (S5): aqui a linha fora da forma guarda id/texto vazios e o texto cru.
        """
        nodes: List[QuestionNode] = []
        for item in _flatten(items):
            # TEXT_LINE tambem casa uma linha `# ...`: comentario recuado nao e questao.
            if isinstance(item, Token) and item.type == "TEXT_LINE" and not item.lstrip().startswith("#"):
                nodes.append(self._question_node(item))
        return ("QUESTIONS", nodes)

    def question_lines(self, items: List[Any]) -> List[Any]:
        return items

    def _question_node(self, token: Token) -> QuestionNode:
        raw = str(token).strip()
        location = SourceLocation(file=self.file_path, line=token.line, column=token.column)
        qid, sep, text = raw.partition(":")
        qid = qid.strip()
        if not sep or not _QUESTION_ID.fullmatch(qid):
            return QuestionNode(id="", text="", raw=raw, location=location)
        return QuestionNode(id=qid, text=text.strip(), raw=raw, location=location)

    @v_args(tree=True)
    def export_block(self, tree: Any) -> ExportNode:
        """Grammar: export_block: KW_EXPORT IDENTIFIER IDENTIFIER? NEWLINE _INDENT (map_stmt | export_prop | NEWLINE)+ _DEDENT KW_END KW_EXPORT

        children[0] e o KW_EXPORT; o formato e o nome opcional vem antes do
        primeiro NEWLINE (IDENTIFIER chega como str simples, NEWLINE como Token).
        """
        children = tree.children
        header: List[str] = []
        for child in children[1:]:
            if isinstance(child, Token):
                break
            if isinstance(child, str):
                header.append(child)
        props = [c for c in children if isinstance(c, ExportProp)]
        maps = [c for c in children if isinstance(c, MapNode)]
        return ExportNode(
            format=header[0].upper() if header else "",
            name=header[1] if len(header) > 1 else None,
            props=props,
            maps=maps,
            location=_source_location(self.file_path, tree.meta),
        )

    @v_args(tree=True)
    def phase_block(self, tree: Any) -> PhaseNode:
        """Grammar: phase_block: KW_PHASE phase_scope IDENTIFIER NEWLINE _INDENT (export_prop | NEWLINE)+ _DEDENT KW_END KW_PHASE"""
        children = tree.children
        scope = str(children[1]).upper()
        name = str(children[2])
        return PhaseNode(
            scope=scope,
            name=name,
            props=[c for c in children if isinstance(c, ExportProp)],
            location=_source_location(self.file_path, tree.meta),
        )

    def phase_scope(self, items: List[Any]) -> str:
        return str(items[0]).upper()

    def KW_PHASE(self, token: Token) -> str:  # noqa: N802
        return str(token.value).upper()

    @v_args(tree=True)
    def export_prop(self, tree: Any) -> ExportProp:
        """Grammar: export_prop: (IDENTIFIER | KW_DESCRIPTION) TEXT_LINE NEWLINE"""
        name, value = tree.children[0], tree.children[1]
        return ExportProp(
            name=str(name).upper(),
            value=_strip_quotes(str(value).strip()),
            location=_source_location(self.file_path, tree.meta),
        )

    @v_args(tree=True)
    def map_stmt(self, tree: Any) -> MapNode:
        """Grammar: map_stmt: KW_MAP KW_RELATIONS? field_names (KW_FROM IDENTIFIER)? KW_TO map_target NEWLINE"""
        children = [c for c in tree.children if not (isinstance(c, Token) and c.type == "NEWLINE")]
        kind = "relations" if "RELATIONS" in children[:2] else "fields"
        names: List[str] = next(c for c in children if isinstance(c, list) and c[:1] == ["__NAMES__"])[1:]
        if kind == "fields":
            # Nomes de campo seguem a mesma normalizacao do template; nomes de
            # relacao ficam como escritos (as RELATIONS distinguem caixa).
            names = [_normalize_field_name(n) for n in names]
        from_field: Optional[str] = None
        if "FROM" in children:
            from_field = str(children[children.index("FROM") + 1])
        target_words = next(c for c in children if isinstance(c, list) and c[:1] == ["__TARGET__"])[1:]
        return MapNode(
            kind=kind,
            names=list(names),
            from_field=from_field,
            target=" ".join(w.upper() for w in target_words),
            location=_source_location(self.file_path, tree.meta),
        )

    def map_names(self, items: List[Any]) -> List[str]:
        return ["__NAMES__", *[str(i) for i in items]]

    def map_target(self, items: List[Any]) -> List[str]:
        # Marcador para o map_stmt distinguir o alvo da lista de nomes (ambos listas).
        return ["__TARGET__", *[str(i) for i in items]]

    def guideline_token(self, items: List[Any]) -> str:
        """Retorna o valor textual de um token dentro de uma linha de guidelines."""
        if not items:
            return ""
        item = items[0]
        if isinstance(item, Token):
            return str(item)
        return str(item)

    def _transform_tree(self, tree: Any) -> Any:
        # guideline_line é remontada dos tokens BRUTOS: os callbacks de terminal
        # (KW_* em maiúsculas, NUMBER em int) alterariam o texto que vai ao LLM.
        if tree.data == "guideline_line":
            return self._raw_guideline_line(tree)
        return super()._transform_tree(tree)  # type: ignore[misc]

    @staticmethod
    def _raw_guideline_line(tree: Any) -> str:
        """Reconstrói a linha como escrita: grafia original e espaço só onde havia."""
        tokens = [
            tok
            for tok in tree.scan_values(lambda v: isinstance(v, Token))
            if tok.type != "NEWLINE"
        ]
        tokens.sort(key=lambda t: t.start_pos if t.start_pos is not None else 0)
        parts: List[str] = []
        prev_end: Optional[int] = None
        for tok in tokens:
            if parts and (prev_end is None or tok.start_pos is None or tok.start_pos > prev_end):
                parts.append(" ")
            parts.append(tok.value)
            prev_end = tok.end_pos
        return "".join(parts)

    def guidelines_lines(self, items: List[Any]) -> List[Any]:
        return items

    def guidelines_block(self, items: List[Any]) -> Tuple[str, Any]:
        lines: List[str] = []
        pending_blank = False

        flattened: List[Any] = []
        for item in items:
            if isinstance(item, list):
                flattened.extend(item)
            else:
                flattened.append(item)

        for item in flattened:
            if isinstance(item, Token):
                if item.type == "NEWLINE":
                    if pending_blank:
                        lines.append("")
                        pending_blank = False
                    else:
                        pending_blank = True
                # _INDENT/_DEDENT e keywords GUIDELINES/END já são ignorados aqui
                continue
            # guideline_line retorna str; TEXT_LINE direto também é str
            if isinstance(item, str):
                kw = item.upper()
                if kw in {"GUIDELINES", "END"}:
                    continue
                lines.append(item)
                pending_blank = False

        text = "\n".join(lines).strip()
        return ("guidelines", text if text else None)

    @v_args(tree=True)
    def source_block(self, tree: Any) -> SourceNode:
        meta = tree.meta
        items = tree.children
        bibref = items[1]
        field_entries = items[2:-2]
        fields: Dict[str, Any] = {}
        entries: List[FieldEntry] = []
        for entry in field_entries:
            if isinstance(entry, Token) and entry.type == "NEWLINE":
                continue
            if not isinstance(entry, tuple):
                continue
            name, value, location = entry
            value, raw_lines = _unwrap(value)
            entries.append(_field_entry(name, value, location))
            if isinstance(value, TextBlockValue):
                value = value.text
            _add_field(fields, name, value)
        return SourceNode(
            bibref=bibref,
            fields=fields,
            items=[],
            location=_source_location(self.file_path, meta),
            entries=entries,
        )

    @v_args(tree=True)
    def item_block(self, tree: Any) -> ItemNode:
        meta = tree.meta
        items = tree.children
        bibref = items[1]
        field_entries = items[2:-2]
        quote = ""
        codes: List[str] = []
        notes: List[str] = []
        chains: List[ChainNode] = []
        extra_fields: Dict[str, Any] = {}
        code_locations: Dict[str, List[SourceLocation]] = {}
        field_line_tokens: Dict[str, List[List[Any]]] = {}
        field_names: List[str] = []
        entries: List[FieldEntry] = []
        label = next(
            (str(c) for c in items if isinstance(c, Token) and c.type == "ITEM_LABEL"), None
        )
        for entry in field_entries:
            if isinstance(entry, Token) and entry.type == "NEWLINE":
                continue
            if not isinstance(entry, tuple):
                continue
            name, value, location = entry
            value, raw_lines = _unwrap(value)
            if isinstance(value, TextBlockValue):
                token_lines = list(value.lines)
                entries.append(_field_entry(name, value, location, token_lines))
                field_line_tokens.setdefault(name, []).append(token_lines)
                value = value.text
            else:
                entries.append(_field_entry(name, value, location))
            field_names.append(name)
            lname = name.lower()
            if lname in {"quote", "quotation"}:
                quote = value_as_text(value)
                continue
            if lname in {"code", "codes"}:
                if isinstance(value, CodeListValue):
                    codes.extend(value.values)
                    if value.locations:
                        code_locations.setdefault(name, []).extend(value.locations)
                elif isinstance(value, list):
                    codes.extend([str(v) for v in value])
                else:
                    codes.append(str(value))
                continue
            if lname in {"note", "notes", "memo", "memos"}:
                if isinstance(value, list):
                    notes.extend([value_as_text(v) for v in value])
                else:
                    notes.append(value_as_text(value))
                continue
            if lname in {"chain", "chains"}:
                if isinstance(value, list):
                    chains.extend([v for v in value if isinstance(v, ChainNode)])
                elif isinstance(value, ChainNode):
                    chains.append(value)
                continue
            if isinstance(value, ChainNode):
                _add_field(extra_fields, name, value)
                continue
            if isinstance(value, CodeListValue):
                _add_field(extra_fields, name, value.values)
                if value.locations:
                    code_locations.setdefault(name, []).extend(value.locations)
            else:
                _add_field(extra_fields, name, value)
        return ItemNode(
            bibref=bibref,
            quote=quote,
            codes=codes,
            notes=notes,
            chains=chains,
            extra_fields=extra_fields,
            code_locations=code_locations,
            field_line_tokens=field_line_tokens,
            field_names=field_names,
            location=_source_location(self.file_path, meta),
            entries=entries,
            label=label,
        )

    @v_args(tree=True)
    def ontology_block(self, tree: Any) -> OntologyNode:
        meta = tree.meta
        items = tree.children
        concept = items[1].strip()
        field_entries = items[2:-2]
        description = ""
        fields: Dict[str, Any] = {}
        parent_chains: List[ChainNode] = []
        field_names: List[str] = []
        entries: List[FieldEntry] = []
        for entry in field_entries:
            if isinstance(entry, Token) and entry.type == "NEWLINE":
                continue
            if not isinstance(entry, tuple):
                continue
            name, value, location = entry
            value, raw_lines = _unwrap(value)
            entries.append(_field_entry(name, value, location, raw_lines))
            if isinstance(value, TextBlockValue):
                value = value.text
            field_names.append(name)
            lname = name.lower()
            if lname == "description":
                description = value_as_text(value)
                continue
            if lname in {"parent", "parents", "is_a", "isa"}:
                if isinstance(value, list):
                    parent_chains.extend([v for v in value if isinstance(v, ChainNode)])
                elif isinstance(value, ChainNode):
                    parent_chains.append(value)
                continue
            _add_field(fields, name, value)
        return OntologyNode(
            concept=concept,
            description=description,
            fields=fields,
            parent_chains=parent_chains,
            field_names=field_names,
            location=_source_location(self.file_path, meta),
            entries=entries,
        )

    def concept_name(self, items: List[Any]) -> str:
        return str(items[0]).strip()

    @v_args(tree=True)
    def template_header(self, tree: Any) -> Dict[str, Any]:
        meta = tree.meta
        items = tree.children
        name = items[1]
        metadata: Dict[str, Any] = {}
        for item in items[2:]:
            if isinstance(item, tuple):
                key, value = item
                metadata[key] = value
        return {
            "name": name,
            "metadata": metadata,
            "location": _source_location(self.file_path, meta),
        }

    def template_meta(self, items: List[Any]) -> Tuple[str, Any]:
        return items[0], items[1]

    def field_spec_block(self, items: List[Any]) -> Dict[str, Any]:
        scope = _scope_from_kw(items[0])
        clauses = next((item for item in items if isinstance(item, list)), [])
        required: List[str] = []
        optional: List[str] = []
        forbidden: List[str] = []
        bundles: List[Tuple[str, ...]] = []
        optional_bundles: List[Tuple[str, ...]] = []
        bibliography: List[str] = []  # campos com ON BIBLIOGRAPHY (origem-de-valor)
        dataset_paths: Dict[str, str] = {}  # campo -> caminho ON DATASET
        for clause in clauses:
            # clause: (kind, bundle, names, origin, dataset_path)
            origin = clause[3] if len(clause) > 3 else ""
            ds_path = clause[4] if len(clause) > 4 else None
            if clause[0] == "required":
                if clause[1]:
                    bundles.append(tuple(clause[2]))
                else:
                    required.extend(clause[2])
                    if origin == "bibliography":
                        bibliography.extend(clause[2])
                    elif origin == "dataset":
                        dataset_paths[clause[2][0]] = ds_path
            elif clause[0] == "optional":
                if clause[1]:
                    optional_bundles.append(tuple(clause[2]))
                else:
                    optional.extend(clause[2])
                    if origin == "bibliography":
                        bibliography.extend(clause[2])
                    elif origin == "dataset":
                        dataset_paths[clause[2][0]] = ds_path
            elif clause[0] == "forbidden":
                forbidden.extend(clause[1])
        return {
            "scope": scope,
            "required": required,
            "optional": optional,
            "forbidden": forbidden,
            "bundles": bundles,
            "optional_bundles": optional_bundles,
            "bibliography": bibliography,
            "dataset_paths": dataset_paths,
        }

    def field_list(self, items: List[Any]) -> List[Any]:
        return [
            item
            for item in items
            if not (isinstance(item, Token) and item.type == "NEWLINE")
        ]

    def requirement_clause(
        self, items: List[Any]
    ) -> Tuple[str, Any, Any, str, Optional[str]]:
        # Tupla: (kind, bundle, names, origin, dataset_path).
        # `origin` in {"", "bibliography", "dataset"} — marca origem-de-valor
        # externa ao bloco (reconciliada em value_origin pelo template_loader).
        # dataset_path so preenchido na forma ON DATASET.
        #
        # Forma ON BIBLIOGRAPHY (campo unico): [_, field_key, "ON", "BIBLIOGRAPHY"]
        if "ON" in items and "BIBLIOGRAPHY" in items:
            kind = "required" if items[0] == "REQUIRED" else "optional"
            field = _normalize_field_name(items[1])
            return (kind, False, [field], "bibliography", None)
        # Forma ON DATASET "caminho": [_, field_key, "ON", "DATASET", STRING]
        if "ON" in items and "DATASET" in items:
            kind = "required" if items[0] == "REQUIRED" else "optional"
            field = _normalize_field_name(items[1])
            path = _strip_quotes(items[-1])
            return (kind, False, [field], "dataset", path)
        if items[0] == "REQUIRED":
            has_bundle = "BUNDLE" in items
            names = items[-1]
            return ("required", has_bundle, names, "", None)
        if items[0] == "OPTIONAL":
            has_bundle = "BUNDLE" in items
            names = items[-1]
            return ("optional", has_bundle, names, "", None)
        return ("forbidden", items[1], None, "", None)

    def dataset_paths(self, items: List[Any]) -> List[str]:
        """Grammar: dataset_paths: STRING ("," STRING)* — lista de secoes TOML."""
        return [_strip_quotes(tok) for tok in items]

    def bundle_modifier(self, items: List[Any]) -> str:
        return items[0]

    def field_names(self, items: List[Any]) -> List[str]:
        return [_normalize_field_name(item) for item in items]

    def field_key(self, items: List[Any]) -> str:
        return items[0]

    @v_args(tree=True)
    def field_def_block(self, tree: Any) -> FieldSpec:
        meta = tree.meta
        items = tree.children
        name = _normalize_field_name(items[1])
        type_spec = next(item for item in items if isinstance(item, FieldType))
        props = [item for item in items if isinstance(item, tuple)]
        scope = None
        fmt = None
        description = None
        values = None
        relations = None
        arity = None
        guidelines = None
        identifies = None
        refers_to = None
        context_from_dataset = None
        role = None
        role_repeats: List[str] = []
        for prop in props:
            key, value = prop
            if key == "role":
                if role is None:
                    role = value
                else:
                    role_repeats.append(value)
            elif key == "scope":
                scope = value
            elif key == "format":
                fmt = value
            elif key == "description":
                description = value
            elif key == "values":
                values = value
            elif key == "relations":
                relations = value
            elif key == "arity":
                arity = value
            elif key == "guidelines":
                guidelines = value
            elif key == "identifies":
                identifies = value
            elif key == "refers_to":
                refers_to = value
            elif key == "context_from_dataset":
                context_from_dataset = value
        if scope is None:
            scope = Scope.ITEM
        return FieldSpec(
            name=name,
            type=type_spec,
            scope=scope,
            format=fmt,
            description=description,
            values=values,
            relations=relations,
            arity=arity,
            guidelines=guidelines,
            identifies=identifies,
            refers_to=refers_to,
            context_from_dataset=context_from_dataset,
            location=_source_location(self.file_path, meta),
            role=role,
            role_repeats=role_repeats or None,
        )

    def type_spec(self, items: List[Any]) -> FieldType:
        return _field_type_from_kw(items[0])

    def simple_type(self, items: List[Any]) -> FieldType:
        return _field_type_from_kw(items[0])

    def field_props(self, items: List[Any]) -> Tuple[str, Any]:
        if items[0] == "SCOPE":
            return ("scope", _scope_from_kw(items[1]))
        if items[0] == "ROLE":
            # Forma canonica: palavras em maiusculas separadas por um espaco.
            return ("role", " ".join(str(w).upper() for w in items[1:]))
        if items[0] == "FORMAT":
            return ("format", items[1])
        if items[0] == "DESCRIPTION":
            return ("description", items[1])
        if items[0] == "ARITY":
            return ("arity", f"{items[1]} {items[2]}")
        if items[0] == "IDENTIFIES":
            return ("identifies", items[1])
        if items[0] == "REFERS":
            # items = ["REFERS", "TO", <entity_label>]
            return ("refers_to", items[2])
        if items[0] == "CONTEXT":
            # items = ["CONTEXT", "FROM", "DATASET", [secoes]] — o campo-alvo e
            # o proprio bloco FIELD, sem field_key redundante.
            sections = items[-1] if isinstance(items[-1], list) else [_strip_quotes(items[-1])]
            return ("context_from_dataset", sections)
        if items[0] == "VALUES":
            return ("values", items[1])
        if isinstance(items[0], tuple) and items[0][0] == "guidelines":
            return items[0]
        return ("relations", items[1])

    def scope_type(self, items: List[Any]) -> str:
        return items[0]

    def entity_label(self, items: List[Any]) -> str:
        return str(items[0]).strip()

    def format_spec(self, items: List[Any]) -> str:
        return items[0]

    def scale_format(self, items: List[Any]) -> str:
        return f"[{items[0]}..{items[1]}]"

    def value_list(self, items: List[Any]) -> List[OrderedValue]:
        return [
            item
            for item in items
            if not (isinstance(item, Token) and item.type in {"NEWLINE", "_INDENT", "_DEDENT"})
        ]

    @v_args(tree=True)
    def value_entry(self, tree: Any) -> OrderedValue:
        meta = tree.meta
        items = tree.children
        index = -1
        if len(items) == 3:
            index = int(items[0])
            label = items[1]
            description = items[2]
        else:
            label = items[0]
            description = items[1]
        return OrderedValue(
            index=index,
            label=label,
            description=description,
            location=_source_location(self.file_path, meta),
        )

    def index_prefix(self, items: List[Any]) -> str:
        return items[0]

    def relation_list(self, items: List[Any]) -> Dict[str, str]:
        relations: Dict[str, str] = {}
        for item in items:
            if isinstance(item, Token) and item.type in {"NEWLINE", "_INDENT", "_DEDENT"}:
                continue
            name, description = item
            relations[name] = description
        return relations

    def relation_entry(self, items: List[Any]) -> Tuple[str, str]:
        return items[0], items[1]

    @v_args(tree=True)
    def field_entry(self, tree: Any) -> Tuple[str, Any, SourceLocation]:
        meta = tree.meta
        items = tree.children
        name = _normalize_field_name(items[0])
        location = _source_location(self.file_path, meta)
        cleaned = [
            item
            for item in items[1:]
            if not (isinstance(item, Token) and item.type == "NEWLINE")
        ]
        if not cleaned:
            raise SynesisSyntaxError(
                message=f"Empty value for field '{name}'",
                location=location,
            )
        if len(cleaned) == 1 and isinstance(cleaned[0], list):
            lines = cleaned[0]
            if _is_code_field_name(name):
                value = _parse_code_lines(self.file_path, lines)
                return (name, ConvertedValue(value, lines), location)
            if _is_chain_field_name(name) or _lines_contain_chain(lines):
                value = _parse_chain_lines(self.file_path, lines, location)
                return (name, ConvertedValue(value, lines), location)
            text = "\n".join(_line_texts(lines))
            text = _ensure_non_empty(_dedent_text(text), location, name)
            return (name, TextBlockValue(text=text, lines=lines), location)
        value = cleaned[0]
        if len(cleaned) > 1 and isinstance(cleaned[1], list):
            if not isinstance(value, (str, Token)):
                raise SynesisSyntaxError(
                    message=f"Invalid multiline value for field '{name}'",
                    location=location,
                )
            lines = [value] + cleaned[1]
            if _is_code_field_name(name):
                value = _parse_code_lines(self.file_path, lines)
                return (name, ConvertedValue(value, lines), location)
            if _is_chain_field_name(name) or _lines_contain_chain(lines):
                value = _parse_chain_lines(self.file_path, lines, location)
                return (name, ConvertedValue(value, lines), location)
            merged = "\n".join(_line_texts(lines))
            merged = _ensure_non_empty(_dedent_text(merged), location, name)
            return (name, TextBlockValue(text=merged, lines=lines), location)
        if isinstance(value, CodeListValue):
            return (name, value, location)
        if isinstance(value, ChainNode):
            return (name, value, location)
        if isinstance(value, (str, Token)):
            token_value = value if isinstance(value, Token) else None
            value_str = _ensure_non_empty(str(value), location, name)
            converted: Any
            lname = name.lower()
            if lname in {"code", "codes"}:
                if isinstance(value, Token):
                    value = _split_codes_from_line(self.file_path, value)
                    value.written = _written_if_not_canonical(", ".join(value.values), value_str)
                elif "," in value_str:
                    parts = [part.strip() for part in value_str.split(",") if part.strip()]
                    value = CodeListValue(
                        values=parts, locations=[],
                        written=_written_if_not_canonical(", ".join(parts), value_str),
                    )
                else:
                    value = value_str
            elif "->" in value_str:
                if isinstance(value, Token):
                    nodes, locations = _split_chain_from_line(self.file_path, value)
                    converted = ConvertedValue(ChainNode(
                        nodes=nodes,
                        relations=[],
                        location=location,
                        node_locations=locations if locations else None,
                        written=_written_if_not_canonical(" -> ".join(nodes), value_str),
                    ), [value])
                    return (name, converted, location)
                else:
                    elements = [part.strip() for part in value_str.split("->") if part.strip()]
                    value = ChainNode(
                        nodes=elements, relations=[], location=location,
                        written=_written_if_not_canonical(" -> ".join(elements), value_str),
                    )
            else:
                if token_value is not None:
                    value = TextBlockValue(text=value_str, lines=[token_value])
                else:
                    value = value_str
        return (name, value, location)

    def value(self, items: List[Any]) -> Any:
        if isinstance(items[0], (_WrittenInt, _WrittenFloat)):
            # Valor que comeca com algarismo: o texto fica como foi escrito. O numero
            # so e lido como numero onde o TIPO do campo pede (SCALE; ORDERED), no
            # validador e no linker.
            rest = items[1] if len(items) == 2 and isinstance(items[1], Token) else None
            return _literal_value_token(items[0], rest)
        value = items[0]
        if isinstance(value, CodeListValue):
            return value
        # Token is a subclass of str, so check Token FIRST to preserve location metadata
        if isinstance(value, Token):
            return value
        if isinstance(value, str):
            value = _strip_quotes(value).strip()
            return value
        if isinstance(value, list):
            return [str(v).strip() for v in value]
        return value

    def code_list(self, items: List[Any]) -> CodeListValue:
        values: List[str] = []
        locations: List[SourceLocation] = []
        for item in items:
            if isinstance(item, Token):
                values.append(str(item).strip())
                locations.append(_token_location(self.file_path, item))
            else:
                text = str(item).strip()
                if text:
                    values.append(text)
        return CodeListValue(values=values, locations=locations)

    def text_block(self, items: List[Any]) -> List[Any]:
        return [
            item
            for item in items
            if not (isinstance(item, Token) and item.type == "NEWLINE")
        ]

    def continuation_block(self, items: List[Any]) -> List[Any]:
        """Linhas que continuam o valor de `campo: valor` (mais recuadas).

        Sem esta regra o no chegava a `field_entry` como Tree, e nao como a lista
        de `text_block`; o teste `isinstance(cleaned[1], list)` falhava e a
        continuacao era descartada em silencio (synesis 0.13.4 a 0.15.0).
        """
        if len(items) == 1 and isinstance(items[0], list):
            return items[0]
        return [
            item
            for item in items
            if not (isinstance(item, Token) and item.type == "NEWLINE")
        ]

    @v_args(tree=True)
    def chain_expr(self, tree: Any) -> ChainNode:
        """
        Parseia chain_expr da gramatica.

        Chain pode ser:
        - Simples: A -> B -> C (apenas codigos)
        - Qualificada: A -> REL -> B -> REL -> C (codigos e relacoes alternados)

        A separacao entre codigos e relacoes e feita durante validacao semantica,
        pois depende do template (se define RELATIONS ou nao).

        Por ora, armazenamos todos os elementos em nodes e deixamos relations vazio.
        O validator.validate_chain() faz a separacao correta.
        """
        meta = tree.meta
        items = tree.children
        elements: List[str] = []
        locations: List[SourceLocation] = []
        for item in items:
            if isinstance(item, Token):
                elements.append(str(item).strip())
                locations.append(_token_location(self.file_path, item))
            else:
                elements.append(str(item).strip())
        return ChainNode(
            nodes=elements,
            relations=[],
            location=_source_location(self.file_path, meta),
            node_locations=locations if locations else None,
        )
