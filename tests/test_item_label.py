"""test_item_label.py - Rotulo opcional do ITEM (`ITEM @ref AS rotulo`)

Sem rotulo, o id do ITEM nas exportacoes e a sua posicao na fonte, e inserir um
ITEM muda o id dos seguintes. Com rotulo, o id vem do rotulo e nao depende da
posicao. Cobre: o id, a estabilidade, o rotulo repetido (E180), o que a sintaxe
aceita, o rotulo junto com as regras da 0.19.0 (E300 e E076) e o que nao muda para
quem nao usa AS. SEP-0004.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

import synesis
from synesis import SynesisCompiler, lex_tokens, read_project
from synesis.cli import main
from synesis.lsp_adapter import ValidationContext, validate_single_file
from synesis.parser.lexer import SynesisSyntaxError

PROJECT = """\
PROJECT p
    TEMPLATE "t.synt"
    INCLUDE BIBLIOGRAPHY "r.bib"
    INCLUDE ANNOTATIONS "*.syn"
END PROJECT
"""

TEMPLATE = """\
TEMPLATE t

ITEM FIELDS
    REQUIRED quote
    OPTIONAL as, link
END ITEM FIELDS

FIELD quote TYPE TEXT
    SCOPE ITEM
END FIELD

FIELD as TYPE TEXT
    SCOPE ITEM
END FIELD

FIELD link TYPE CHAIN
    SCOPE ITEM
    ARITY >= 2
    RELATIONS
        CAUSES: cause
    END RELATIONS
END FIELD
"""

BIB = "@article{s1,\n  title={T},\n  year={2024}\n}\n@article{s1_a,\n  title={U},\n  year={2024}\n}\n"


def item(quote: str, label: str = "", ref: str = "s1", extra: str = "") -> str:
    head = f"ITEM @{ref} {label}".rstrip()
    return f"{head}\n    quote: {quote}\n{extra}END ITEM\n\n"


def load(*files: str):
    annotations = {f"f{i}.syn": text for i, text in enumerate(files)}
    annotations["f0.syn"] = "SOURCE @s1\nEND SOURCE\n\n" + annotations["f0.syn"]
    return synesis.load(PROJECT, TEMPLATE, annotations, bibliography_content=BIB)


def ids(result) -> dict[str, str]:
    """quote -> id de cada ITEM do JSON exportado."""
    assert result.success, result.get_diagnostics()
    return {c["data"]["quote"]: c["id"] for c in result.to_json_dict()["corpus"]}


# --- o id ----------------------------------------------------------------------------

def test_label_becomes_the_item_id():
    assert ids(load(item("one", "AS q7k2"))) == {"one": "s1.q7k2"}


def test_without_label_the_id_is_still_the_position():
    assert ids(load(item("one") + item("two"))) == {"one": "s1_item0001", "two": "s1_item0002"}


def test_labelled_id_survives_an_item_inserted_before_it():
    before = ids(load(item("one", "AS a1") + item("two", "AS b2")))
    after = ids(load(item("new") + item("one", "AS a1") + item("two", "AS b2")))
    assert {q: after[q] for q in before} == before


def test_labelling_one_item_does_not_change_the_id_of_the_others():
    before = ids(load(item("one") + item("two") + item("three")))
    after = ids(load(item("one", "AS a1") + item("two") + item("three")))
    assert after == {**before, "one": "s1.a1"}


def test_label_that_looks_like_a_position_does_not_collide():
    result = ids(load(item("one") + item("two", "AS item0001")))
    assert result == {"one": "s1_item0001", "two": "s1.item0001"}


def test_source_and_label_do_not_run_together():
    both = "SOURCE @s1_a\nEND SOURCE\n\n" + item("one", "AS a_b") + item("two", "AS b", ref="s1_a")
    assert ids(load(both)) == {"one": "s1.a_b", "two": "s1_a.b"}


def test_triples_and_okf_point_to_the_same_id():
    chain = "    link: A -> CAUSES -> B\n"
    result = load(item("one", "AS q7k2", extra=chain))
    assert ids(result) == {"one": "s1.q7k2"}
    triples = result.to_json_dict()["indices"]["triples"]
    assert [t["source_item"] for t in triples] == ["s1.q7k2"]
    okf = "\n".join(result.to_okf_files().values())
    assert '<a id="s1.q7k2"></a>' in okf
    assert "[s1.q7k2](/sources/s1.md#s1.q7k2)" in okf  # o link da pagina do conceito


# --- E180: rotulo repetido -----------------------------------------------------------

def duplicates(result) -> list:
    return [e for e in result.validation_result.errors if e.CODE == "SYNESIS_E180"]


def test_repeated_label_in_the_same_source_is_an_error():
    result = load(item("one", "AS q7k2") + item("two", "AS q7k2"))
    assert not result.success
    [error] = duplicates(result)
    assert (error.location.line, error.first_location.line) == (8, 4)
    assert "The ITEM label `q7k2` is already used by another ITEM of `@s1`" in error.to_diagnostic()
    assert error.to_cli_line() == "ITEM label `q7k2` duplicated in `@s1` (first in f0.syn:4)"


def test_repeated_label_in_another_file_is_an_error():
    [error] = duplicates(load(item("one", "AS q7k2"), item("two", "AS q7k2")))
    assert (error.location.file.name, error.first_location.file.name) == ("f1.syn", "f0.syn")


def test_message_says_where_the_first_one_is():
    [same] = duplicates(load(item("one", "AS q") + item("two", "AS q")))
    assert "(line 4)" in same.to_diagnostic() and "(first in f0.syn:4)" in same.to_cli_line()
    [other] = duplicates(load(item("one", "AS q"), item("two", "AS q")))
    assert "(in `f0.syn`, line 4)" in other.to_diagnostic()


def test_editor_reports_the_repeated_label_of_the_open_file(tmp_path):
    text = "SOURCE @s1\nEND SOURCE\n\n" + item("one", "AS q") + item("two", "AS q")
    context = ValidationContext(template=load(item("one")).template, bibliography={})
    result = validate_single_file(text, (tmp_path / "a.syn").as_uri(), context)
    assert [e.location.line for e in result.errors if e.CODE == "SYNESIS_E180"] == [8]


def test_command_line_with_one_file_per_item(tmp_path):
    """Mais de tres arquivos: a CLI parseia em processos, e o rotulo atravessa o pickle."""
    (tmp_path / "p.synp").write_text(PROJECT, encoding="utf-8")
    (tmp_path / "t.synt").write_text(TEMPLATE, encoding="utf-8")
    (tmp_path / "r.bib").write_text(BIB, encoding="utf-8")
    for i in range(5):
        head = "SOURCE @s1\nEND SOURCE\n\n" if i == 0 else ""
        (tmp_path / f"a{i}.syn").write_text(head + item(f"text {i}", f"AS k{i}"), encoding="utf-8")
    args = ["compile", str(tmp_path / "p.synp"), "--json", str(tmp_path / "o.json")]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    corpus = json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))["corpus"]
    assert {c["id"] for c in corpus} == {f"s1.k{i}" for i in range(5)}

    (tmp_path / "a4.syn").write_text(item("again", "AS k0"), encoding="utf-8")
    result = CliRunner().invoke(main, args)
    assert result.exit_code != 0
    assert "ITEM label `k0` duplicated" in result.output


def test_label_ignores_case_like_the_bibref():
    assert ids(load(item("one", "AS Q7K2"))) == {"one": "s1.q7k2"}
    assert len(duplicates(load(item("one", "AS Q7K2") + item("two", "AS q7k2")))) == 1


def test_same_label_in_different_sources_is_accepted():
    both = "SOURCE @s1_a\nEND SOURCE\n\n" + item("one", "AS x") + item("two", "AS x", ref="s1_a")
    assert ids(load(both)) == {"one": "s1.x", "two": "s1_a.x"}


# --- a sintaxe -----------------------------------------------------------------------

@pytest.mark.parametrize("label", ["AS q", "as q", "AS  q", "AS q # comment"])
def test_accepted_forms(label):
    assert ids(load(item("one", label))) == {"one": "s1.q"}


@pytest.mark.parametrize("label", ["AS 1", "AS 7k2q", "AS a-b_c", "AS end", "AS as"])
def test_accepted_labels(label):
    assert ids(load(item("one", label))) == {"one": f"s1.{label[3:]}"}


@pytest.mark.parametrize("label", ["AS", "AS a b", "AS a.b", "AS é", 'AS "a"', "ASq", "q", "AS @a"])
def test_refused_forms(label):
    with pytest.raises(SynesisSyntaxError):
        synesis.compile_string(item("one", label), "f.syn")


def test_source_takes_no_label():
    with pytest.raises(SynesisSyntaxError):
        synesis.compile_string("SOURCE @s1 AS q\nEND SOURCE\n", "f.syn")


def test_missing_label_is_named_in_the_message():
    with pytest.raises(SynesisSyntaxError, match="Expected: ITEM label"):
        synesis.compile_string(item("one", "AS"), "f.syn")


# --- junto com as regras da 0.19.0 ----------------------------------------------------

def write_project(folder, year_line: str = "", second: str = "") -> Path:
    """Projeto em disco com um campo do SOURCE que vem do .bib (SEP-0005)."""
    year = "SOURCE FIELDS\n    REQUIRED year ON BIBLIOGRAPHY\nEND SOURCE FIELDS\n\n"
    template = TEMPLATE.replace("TEMPLATE t\n\n", "TEMPLATE t\n\n" + year)
    template += "\nFIELD year TYPE TEXT\n    SCOPE SOURCE\nEND FIELD\n"
    first = f"SOURCE @s1\n{year_line}END SOURCE\n\n" + item("A -> B", "AS q7k2")
    files = {"p.synp": PROJECT, "t.synt": template, "r.bib": BIB, "a.syn": first, "b.syn": second or item("two")}
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder / "p.synp"


def test_label_with_a_source_value_that_comes_from_the_bibliography(tmp_path):
    data = read_project(write_project(tmp_path)).load().to_json_dict()
    assert {c["data"]["quote"]: c["id"] for c in data["corpus"]} == {"A -> B": "s1.q7k2", "two": "s1_item0002"}
    assert data["bibliography"]["s1"]["year"] == "2024"


def test_repeated_label_and_written_external_value_are_both_reported(tmp_path):
    path = write_project(tmp_path, "    year: 1999\n", item("two", "AS q7k2"))
    for result in (SynesisCompiler(path).compile(), read_project(path).load()):
        found = {(e.CODE, e.location.file.name, e.location.line) for e in result.validation_result.errors}
        assert found == {("SYNESIS_E300", "a.syn", 2), ("SYNESIS_E180", "b.syn", 1)}


def test_wrong_label_in_an_included_file_is_e076_at_its_position(tmp_path):
    path = write_project(tmp_path, second=item("two", "AS"))
    for result in (SynesisCompiler(path).compile(), read_project(path).load()):
        [error] = [e for e in result.validation_result.errors if e.CODE == "SYNESIS_E076"]
        assert (error.filename, error.location.line, error.location.column) == ("b.syn", 1, 12)
        assert "Expected: ITEM label" in error.reason


# --- o que nao muda ------------------------------------------------------------------

def test_as_is_still_an_ordinary_word_and_field_name():
    text = "    as: As entrevistadas\n        As pessoas disseram\n        as: coisas\n"
    result = load(item("As casas", extra=text))
    [entry] = result.to_json_dict()["corpus"]
    assert entry["data"]["quote"] == "As casas"
    assert entry["data"]["as"].split("\n") == ["As entrevistadas", "As pessoas disseram", "as: coisas"]


def test_lex_tokens_does_not_read_as_in_text_as_a_keyword():
    text = item("one", extra="        As pessoas disseram\n")
    assert "KW_AS" not in [t.type for t in lex_tokens(text)]


def test_node_keeps_the_label_as_written():
    [with_label, without] = synesis.compile_string(item("one", "AS Q7K2") + item("two"), "f.syn")
    assert (with_label.label, with_label.to_dict()["label"]) == ("Q7K2", "Q7K2")
    assert without.label is None and "label" not in without.to_dict()
