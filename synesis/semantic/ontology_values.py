"""
ontology_values.py - Valor dos campos do ONTOLOGY interpretado pelo tipo

Propósito:
    Projeção única do valor de cada campo de um bloco ONTOLOGY pelo tipo
    declarado no template (Spec ROLE/EXPORT v7, §3). O transformer não conhece
    o template e decide a forma pelo conteúdo: um TEXT com `->` vira cadeia, e
    listas só são separadas em campos chamados `code`/`codes`. Aqui o tipo
    decide, com ou sem ROLE:
        TEXT  -> o texto como foi escrito (`->` é texto)
        CODE  -> lista de conceitos, uma por ocorrência acumulada
        CHAIN -> a cadeia
        demais tipos -> como o transformer produziu, com `->` de volta ao texto

Componentes principais:
    - projected_fields: campos do nó já interpretados (para o validador)
    - project_ontology: cópia do nó com os campos interpretados (para o linker)

Notas:
    A projeção é calculada ANTES da validação de forma e é lida pelos três
    caminhos que validam ONTOLOGY (compilação em disco, `synesis.load` e o
    adaptador do LSP). Nada aqui altera o nó: o parse_cache devolve o mesmo nó
    na compilação seguinte, e uma mutação faria o resultado depender de quantas
    vezes o projeto já foi compilado.
"""

from __future__ import annotations

import unicodedata
from dataclasses import replace
from typing import Any, Dict, Optional

from synesis.ast.nodes import (
    ChainNode,
    FieldEntry,
    FieldType,
    OntologyNode,
    TemplateNode,
    value_as_text,
)
from synesis.semantic.occurrences import resolve_occurrence
from synesis.semantic.written_number import read_written_number

# Nomes que o transformer desvia para atributos próprios do OntologyNode.
_ROUTED = {"description", "parent", "parents", "is_a", "isa"}


def _raw_text(entry: FieldEntry) -> Optional[str]:
    """Texto escrito de uma ocorrência que o transformer converteu."""
    if not entry.lines:
        return None
    from synesis.parser.transformer import _dedent_text, _line_texts

    text = _dedent_text("\n".join(_line_texts(entry.lines))).strip()
    return text or None


def _chain_text(entry: FieldEntry, field_type: Optional[FieldType]) -> Optional[str]:
    """Texto escrito de um `A -> B` num campo cujo tipo declarado não é CHAIN nem CODE."""
    if field_type in (None, FieldType.CHAIN, FieldType.CODE):
        return None
    if not isinstance(entry.value, ChainNode):
        return None
    raw = _raw_text(entry)
    return entry.value.as_text() if raw is None else raw


def project_value(
    entry: FieldEntry, field_type: Optional[FieldType], role: Optional[str] = None
) -> Any:
    """Valor de UMA ocorrência do ONTOLOGY pelo tipo (e pelo papel) do campo."""
    if field_type == FieldType.TEXT and role and role.startswith("LABEL"):
        # LABEL: lista de termos livres, separados por virgula, em NFC.
        text = project_value(entry, FieldType.TEXT)
        return [unicodedata.normalize("NFC", t.strip()) for t in str(text).split(",") if t.strip()]
    text = _chain_text(entry, field_type)
    if text is not None:
        return text
    if field_type == FieldType.TEXT:
        value = entry.value
        if isinstance(value, list):
            raw = _raw_text(entry)
            return raw if raw is not None else ", ".join(str(v) for v in value)
        return value
    if field_type == FieldType.CODE:
        return resolve_occurrence(entry, FieldType.CODE)
    if field_type == FieldType.ORDERED and isinstance(entry.value, str):
        # O indice chega escrito; em ORDERED o dado e o indice (int).
        text = entry.value.strip()
        return int(text) if text.lstrip("-").isdigit() else entry.value
    if field_type == FieldType.SCALE:
        number = read_written_number(entry.value)
        return entry.value if number is None else number
    return entry.value


def _types(template: Optional[TemplateNode]) -> Dict[str, FieldType]:
    if template is None:
        return {}
    return {name: spec.type for name, spec in template.field_specs.items()}


def _roles(template: Optional[TemplateNode]) -> Dict[str, Optional[str]]:
    if template is None:
        return {}
    return {name: getattr(spec, "role", None) for name, spec in template.field_specs.items()}


def _accumulate(fields: Dict[str, Any], name: str, value: Any, field_type: Optional[FieldType]) -> None:
    """Acumula como o transformer; CODE repetido junta as listas."""
    if name not in fields:
        fields[name] = list(value) if isinstance(value, list) else value
        return
    existing = fields[name]
    if field_type == FieldType.CODE and isinstance(existing, list):
        existing.extend(value if isinstance(value, list) else [value])
    elif isinstance(existing, list) and field_type != FieldType.CODE:
        existing.append(value)
    else:
        fields[name] = [existing, value]


def projected_fields(node: OntologyNode, template: Optional[TemplateNode]) -> Optional[Dict[str, Any]]:
    """Campos do bloco (sem os desviados por nome) interpretados pelo tipo.

    Devolve None quando o nó não tem `entries` (construído à mão): quem chama
    usa então `node.fields`, como antes.
    """
    entries = getattr(node, "entries", None)
    if not entries:
        return None
    types = _types(template)
    roles = _roles(template)
    fields: Dict[str, Any] = {}
    for entry in entries:
        if entry.name.lower() in _ROUTED:
            continue
        field_type = types.get(entry.name)
        role = roles.get(entry.name)
        value = project_value(entry, field_type, role)
        # LABEL acumula como lista (as ocorrencias juntam termos), como CODE.
        acc_type = FieldType.CODE if (role or "").startswith("LABEL") else field_type
        _accumulate(fields, entry.name, value, acc_type)
    return fields


def projected_description(node: OntologyNode, template: Optional[TemplateNode]) -> str:
    """O campo `description` (rota por nome) também lido pelo tipo."""
    types = _types(template)
    for entry in getattr(node, "entries", None) or []:
        if entry.name.lower() == "description":
            value = project_value(entry, types.get(entry.name, FieldType.TEXT))
            return value_as_text(value) if value is not None else ""
    return node.description


def project_ontology(node: OntologyNode, template: Optional[TemplateNode]) -> OntologyNode:
    """Cópia do nó com os campos interpretados; o próprio nó se nada muda."""
    fields = projected_fields(node, template)
    if fields is None:
        return node
    description = projected_description(node, template)
    # Com ROLE NOTE DEFINITION, a definicao e esse campo (Spec §5.2, item 7); a
    # rota pelo nome `description` so vale em templates sem o papel.
    from synesis.semantic.roles import definition_field

    definition = definition_field(template)
    if definition and definition in fields:
        value = fields[definition]
        description = "\n\n".join(map(str, value)) if isinstance(value, list) else str(value)
    # As ocorrencias tambem: exportadores leem `description` e os campos por elas.
    types = _types(template)
    texts = [_chain_text(entry, types.get(entry.name)) for entry in node.entries]
    if any(text is not None for text in texts):
        node = replace(node, entries=[
            entry if text is None else replace(entry, value=text)
            for entry, text in zip(node.entries, texts)
        ])
    if fields == node.fields and description == node.description:
        return node
    return replace(node, fields=fields, description=description)
