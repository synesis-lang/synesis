"""test_arrow_in_text_fields.py - `->` no texto de um campo que nao e CHAIN

Sem o template, `Menu A -> B` e lido como cadeia. Num campo de texto, o valor tem
de voltar como foi escrito em toda saida. Antes, os campos que o AST guarda pelo
nome (`quote`, `note`, `memo`... e a `description` da ontologia) saiam com a
representacao interna do ChainNode, sem erro nem aviso; no ONTOLOGY, tambem qualquer
campo de tipo MEMO, QUOTATION ou DATE.
"""

from __future__ import annotations

import json

import openpyxl
import pytest
from click.testing import CliRunner

import synesis
from synesis.ast.results import DuplicateOntologyDescription
from synesis.cli import main

PROJECT = """\
PROJECT p
    TEMPLATE "t.synt"
    INCLUDE BIBLIOGRAPHY "r.bib"
    INCLUDE ANNOTATIONS "a.syn"
    INCLUDE ONTOLOGY "o.syno"
END PROJECT
"""

TEMPLATE = """\
TEMPLATE t

ITEM FIELDS
    REQUIRED FIELD_NAME
    OPTIONAL codes_used, links
END ITEM FIELDS

ONTOLOGY FIELDS
    REQUIRED description
END ONTOLOGY FIELDS

FIELD FIELD_NAME TYPE FIELD_TYPE
    SCOPE ITEM
END FIELD

FIELD codes_used TYPE CODE
    SCOPE ITEM
END FIELD

FIELD links TYPE CHAIN
    SCOPE ITEM
    ARITY >= 2
END FIELD

FIELD description TYPE TEXT
    SCOPE ONTOLOGY
END FIELD
"""

BIB = "@article{s1,\n  title={T},\n  year={2024}\n}\n"

ROUTED = ["quote", "quotation", "note", "notes", "memo", "memos"]

# escrito -> valor esperado
WRITTEN = {
    "Menu A -> B.": "Menu A -> B.",
    "Menu A->B ,  C": "Menu A->B ,  C",
    "Menu A -> B\n        and then C -> D": "Menu A -> B\nand then C -> D",
    "\n        Menu A -> B": "Menu A -> B",
}


def load(field: str, value: str, *, description: str = "A code.", extra: str = "", field_type: str = "MEMO"):
    template = TEMPLATE.replace("FIELD_NAME", field).replace("FIELD_TYPE", field_type)
    item = f"ITEM @s1\n    {field}: {value}\n    codes_used: x\n{extra}END ITEM\n"
    result = synesis.load(
        PROJECT, template, {"a.syn": "SOURCE @s1\nEND SOURCE\n\n" + item},
        ontology_contents={"o.syno": f"ONTOLOGY x\n    description: {description}\nEND ONTOLOGY\n"},
        bibliography_content=BIB,
    )
    assert result.success, result.get_diagnostics()
    return result


def every_output(result) -> str:
    """JSON, CSV e OKF num texto so."""
    return json.dumps(
        [result.to_json_dict(), result.to_csv_tables(), result.to_okf_files()],
        ensure_ascii=False, default=str,
    )


@pytest.mark.parametrize("written", WRITTEN, ids=["inline", "spacing", "continuation", "block"])
@pytest.mark.parametrize("field", [*ROUTED, "comment"])
def test_text_comes_back_as_written(field, written):
    result = load(field, written)
    # note/memo mantem a forma legada de lista no JSON; os demais, texto.
    expected = [WRITTEN[written]] if field in ROUTED[2:] else WRITTEN[written]
    assert result.to_json_dict()["corpus"][0]["data"][field] == expected
    _headers, rows = result.to_csv_tables()["items"]
    assert rows[0][field] == WRITTEN[written]
    assert "ChainNode" not in every_output(result)


@pytest.mark.parametrize("field_type", ["QUOTATION", "TEXT", "MEMO"])
def test_every_text_type(field_type):
    result = load("quote", "A -> B", field_type=field_type)
    assert result.to_json_dict()["corpus"][0]["data"]["quote"] == "A -> B"


def test_repeated_memo_keeps_both_texts():
    result = load("memo", "A -> B", extra="    memo: plain\n")
    assert result.to_json_dict()["corpus"][0]["data"]["memo"] == ["A -> B", "plain"]


ONTOLOGY_TEMPLATE = """\
TEMPLATE t

ITEM FIELDS
    REQUIRED excerpt, used
END ITEM FIELDS

ONTOLOGY FIELDS
    OPTIONAL FIELD_NAME
END ONTOLOGY FIELDS

FIELD excerpt TYPE QUOTATION
    SCOPE ITEM
END FIELD

FIELD used TYPE CODE
    SCOPE ITEM
END FIELD

FIELD FIELD_NAME TYPE FIELD_TYPE
    SCOPE ONTOLOGY
END FIELD
"""


def load_ontology(field: str, field_type: str, ontology: str):
    return synesis.load(
        PROJECT, ONTOLOGY_TEMPLATE.replace("FIELD_NAME", field).replace("FIELD_TYPE", field_type),
        {"a.syn": "SOURCE @s1\nEND SOURCE\n\nITEM @s1\n    excerpt: e\n    used: x\nEND ITEM\n"},
        ontology_contents={"o.syno": ontology},
        bibliography_content=BIB,
    )


@pytest.mark.parametrize("written", WRITTEN, ids=["inline", "spacing", "continuation", "block"])
@pytest.mark.parametrize("field_type", ["TEXT", "MEMO", "QUOTATION", "DATE"])
@pytest.mark.parametrize("field", ["description", "gloss"])
def test_ontology_text_comes_back_as_written(field, field_type, written):
    result = load_ontology(field, field_type, f"ONTOLOGY x\n    {field}: {written}\nEND ONTOLOGY\n")
    assert result.success, result.get_diagnostics()
    data = result.to_json_dict()
    concept = data["ontology"]["x"]
    assert concept[field] == WRITTEN[written]
    # O JSON repete os campos do conceito em cada ITEM que o usa.
    assert data["corpus"][0]["data"][field] == WRITTEN[written]
    _headers, rows = result.to_csv_tables()["ontologies"]
    assert rows[0][field] == WRITTEN[written]
    assert "ChainNode" not in every_output(result)


def test_ontology_text_in_okf():
    result = load_ontology("gloss", "MEMO", "ONTOLOGY x\n    gloss: cost -> adoption\nEND ONTOLOGY\n")
    [concept] = [text for path, text in result.to_okf_files().items() if path == "concepts/x.md"]
    assert concept.replace("\\", "").count("cost -> adoption") >= 1
    assert '"from"' not in concept


@pytest.mark.parametrize("field", ["parent", "is_a"])
def test_parent_declared_as_text_is_text_in_the_item_and_still_gives_the_hierarchy(field):
    ontology = f"ONTOLOGY x\n    {field}: x -> y\nEND ONTOLOGY\n\nONTOLOGY y\n    {field}: y -> z\nEND ONTOLOGY\n"
    result = load_ontology(field, "TEXT", ontology.replace("ONTOLOGY y", "ONTOLOGY z\nEND ONTOLOGY\n\nONTOLOGY y"))
    assert result.success, result.get_diagnostics()
    data = result.to_json_dict()
    assert data["corpus"][0]["data"][field] == "x -> y"
    assert data["indices"]["hierarchy"]["x"] == "y"


def test_repeated_description_with_arrow_is_reported_like_any_other():
    """W071 comparava a representacao interna, que tem a linha: nunca eram iguais."""
    for text in ("Cost -> adoption", "Cost and adoption"):
        block = "ONTOLOGY {}\n    description: " + text + "\nEND ONTOLOGY\n\n"
        result = load_ontology("description", "TEXT", block.format("x") + block.format("y"))
        warnings = result.validation_result.warnings
        assert any(isinstance(w, DuplicateOntologyDescription) for w in warnings), text


def test_ontology_chain_field_is_still_a_chain():
    template = ONTOLOGY_TEMPLATE.replace("FIELD_NAME", "path").replace(
        "TYPE FIELD_TYPE\n    SCOPE ONTOLOGY", "TYPE CHAIN\n    SCOPE ONTOLOGY\n    ARITY >= 2"
    )
    result = synesis.load(
        PROJECT, template,
        {"a.syn": "SOURCE @s1\nEND SOURCE\n\nITEM @s1\n    excerpt: e\n    used: x\nEND ITEM\n"},
        ontology_contents={"o.syno": "ONTOLOGY x\n    path: A -> x\nEND ONTOLOGY\n"},
        bibliography_content=BIB,
    )
    assert result.linked_project.ontology_index["x"].fields["path"].nodes == ["A", "x"]


def test_command_line_exports(tmp_path):
    """Planilha e `synesis export` (Alpaca com MAP), com o campo tambem no SOURCE."""
    export = (
        '    EXPORT ALPACA pairs\n        OUTPUT "pairs.jsonl"\n        INSTRUCTION Explain.\n'
        "        MAP quote TO INPUT\n        MAP context, comment TO OUTPUT\n    END EXPORT\nEND PROJECT\n"
    )
    template = (
        "TEMPLATE t\n\nSOURCE FIELDS\n    REQUIRED context\nEND SOURCE FIELDS\n\n"
        "ITEM FIELDS\n    REQUIRED quote, comment\nEND ITEM FIELDS\n\n"
        "FIELD context TYPE TEXT\n    SCOPE SOURCE\nEND FIELD\n\n"
        "FIELD quote TYPE QUOTATION\n    SCOPE ITEM\nEND FIELD\n\n"
        "FIELD comment TYPE TEXT\n    SCOPE ITEM\nEND FIELD\n"
    )
    project = PROJECT.replace('    INCLUDE ONTOLOGY "o.syno"\n', "").replace("END PROJECT\n", export)
    annotations = (
        "SOURCE @s1\n    context: S -> T\nEND SOURCE\n\n"
        "ITEM @s1\n    quote: A -> B\n    comment: C -> D\nEND ITEM\n"
    )
    for name, text in {"p.synp": project, "t.synt": template, "r.bib": BIB, "a.syn": annotations}.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    result = CliRunner().invoke(main, ["compile", str(tmp_path / "p.synp"), "--xls", str(tmp_path / "o.xlsx")])
    assert result.exit_code == 0, result.output
    book = openpyxl.load_workbook(tmp_path / "o.xlsx")
    cells = {c.value for sheet in book for row in sheet.iter_rows() for c in row}
    assert {"S -> T", "A -> B", "C -> D"} <= cells

    result = CliRunner().invoke(main, ["export", str(tmp_path / "p.synp")])
    assert result.exit_code == 0, result.output
    [pair] = [json.loads(line) for line in (tmp_path / "pairs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert pair["input"] == "A -> B"
    assert "S -> T" in pair["output"] and "C -> D" in pair["output"]


def test_item_node_keeps_the_text():
    [item] = synesis.compile_string("ITEM @s1\n    quote: A->B\n    memo: C -> D\nEND ITEM\n", "a.syn")
    assert (item.quote, item.notes) == ("A->B", ["C -> D"])
    [concept] = synesis.compile_string("ONTOLOGY x\n    description: A->B\nEND ONTOLOGY\n", "o.syno")
    assert concept.description == "A->B"


def test_chain_field_is_still_a_chain():
    result = load("quote", "A -> B", extra="    links: C -> D\n")
    triples = result.to_json_dict()["indices"]["triples"]
    assert [(t["from"], t["to"]) for t in triples] == [("C", "D")]
