"""Paridade entre a compilação em disco e a API em memória (revisão de 2026-12-09).

A referência é sempre `SynesisCompiler.compile()`. Quem compila em memória a partir de um
projeto em disco (synesis-coder, agentes) usa `read_project(p).load()`: o que o disco recusa,
a memória também recusa, e nenhum arquivo incluído se perde.
"""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

import synesis
from synesis import SynesisCompiler, read_project
from synesis.cli import main

TEMPLATE = (
    "SOURCE FIELDS\n    OPTIONAL description\nEND SOURCE FIELDS\n"
    "FIELD description TYPE TEXT\n    SCOPE SOURCE\nEND FIELD\n"
    "ITEM FIELDS\n    REQUIRED code\nEND ITEM FIELDS\n"
    "FIELD code TYPE CODE\n    SCOPE ITEM\nEND FIELD\n"
    "ONTOLOGY FIELDS\n    REQUIRED definition\nEND ONTOLOGY FIELDS\n"
    "FIELD definition TYPE TEXT\n    SCOPE ONTOLOGY\nEND FIELD\n"
)
GOOD = "SOURCE @a1\nEND SOURCE\n\nITEM @a1\n    code: water\nEND ITEM\n"


def _project(d: Path, synp_body: str, template: str = TEMPLATE, annotations: str = GOOD) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / "t.synt").write_text(template, encoding="utf-8")
    (d / "r.bib").write_text("@misc{a1,\n  title = {T}\n}\n", encoding="utf-8")
    (d / "a.syn").write_text(annotations, encoding="utf-8")
    (d / "o.syno").write_text("ONTOLOGY water\n    definition: Access to water.\nEND ONTOLOGY\n", encoding="utf-8")
    synp = d / "p.synp"
    synp.write_text(synp_body, encoding="utf-8")
    return synp


BASE = ('PROJECT p\nTEMPLATE "t.synt"\nINCLUDE BIBLIOGRAPHY "r.bib"\n'
        'INCLUDE ANNOTATIONS "a.syn"\nINCLUDE ONTOLOGY "o.syno"\nEND PROJECT\n')


def _codes(result) -> set:
    return {type(e).__name__ for e in result.validation_result.errors}


def test_valid_project_has_the_same_outcome_on_disk_and_in_memory(tmp_path):
    synp = _project(tmp_path, BASE)
    disk = SynesisCompiler(synp).compile()
    mem = read_project(synp).load()
    assert disk.success and mem.success
    assert (mem.stats.item_count, mem.stats.ontology_count) == (disk.stats.item_count, disk.stats.ontology_count)


# --- achado 1: validação do template também em memória ---------------------------------------


def test_template_errors_are_reported_in_memory_like_on_disk(tmp_path):
    bad = TEMPLATE + "FIELD code TYPE CODE\n    SCOPE ITEM\nEND FIELD\n"   # campo duplicado (E069)
    synp = _project(tmp_path, BASE, template=bad)
    disk = SynesisCompiler(synp).compile()
    assert not disk.success and "DuplicateFieldName" in _codes(disk)
    mem = synesis.load(project_content=synp.read_text(encoding="utf-8"), template_content=bad,
                       annotation_contents={"a.syn": GOOD})
    assert not mem.success and "DuplicateFieldName" in _codes(mem)
    assert not read_project(synp).load().success


# --- achado 4: exportação só de compilação sem erros ------------------------------------------


def test_exports_are_empty_when_the_compilation_has_errors():
    bad = TEMPLATE + "FIELD code TYPE CODE\n    SCOPE ITEM\nEND FIELD\n"
    mem = synesis.load(project_content=BASE, template_content=bad, annotation_contents={"a.syn": GOOD})
    assert not mem.success
    assert mem.linked_project is not None            # mantido para ferramentas de edição (LSP)
    assert mem.to_json_dict() == {} and mem.to_csv_tables() == {} and mem.to_alpaca_pairs() == []
    assert mem.to_okf_files() == {}
    with pytest.raises(ValueError, match="nothing is exported"):
        mem.to_dataframe("items")


# --- achado 2: ontologias compartilhadas homônimas ---------------------------------------------


def test_shared_ontologies_with_the_same_name_are_both_kept(tmp_path):
    for sub, concept in (("one", "water"), ("two", "energy")):
        (tmp_path / sub).mkdir()
        (tmp_path / sub / "vocab.syno").write_text(
            f"ONTOLOGY {concept}\n    definition: {concept}.\nEND ONTOLOGY\n", encoding="utf-8")
    body = ('PROJECT p\nTEMPLATE "t.synt"\nINCLUDE BIBLIOGRAPHY "r.bib"\nINCLUDE ANNOTATIONS "a.syn"\n'
            'INCLUDE SHARED ONTOLOGY "../one/vocab.syno"\nINCLUDE SHARED ONTOLOGY "../two/vocab.syno"\nEND PROJECT\n')
    synp = _project(tmp_path / "proj", body)
    (synp.parent / "o.syno").unlink()                       # só as compartilhadas
    files = read_project(synp)
    assert len(files.ontology_contents) == 2                         # chaves únicas
    disk = SynesisCompiler(synp).compile()
    mem = files.load()
    assert disk.success and mem.success
    assert disk.stats.ontology_count == mem.stats.ontology_count == 2


# --- achado 3: INCLUDE obrigatório ausente ----------------------------------------------------


def test_missing_include_is_an_error_in_memory_too(tmp_path):
    body = BASE.replace('INCLUDE ANNOTATIONS "a.syn"', 'INCLUDE ANNOTATIONS "missing.syn"')
    synp = _project(tmp_path, body)
    disk = SynesisCompiler(synp).compile()
    assert not disk.success and "MissingAnnotationsFile" in _codes(disk)
    files = read_project(synp)
    assert files.has_errors() and "MissingAnnotationsFile" in _codes(files)
    assert not files.load().success


# --- achado 5: TEMPLATE comentado não conta ---------------------------------------------------


def test_commented_template_line_is_ignored(tmp_path):
    synp = _project(tmp_path, '# TEMPLATE "wrong.synt"\n' + BASE)
    assert SynesisCompiler(synp).compile().success
    files = read_project(synp)
    assert files.template_path is not None and files.template_path.name == "t.synt"
    assert files.load().success


# --- achado 6: diagnóstico de arquivo compartilhado aponta o arquivo certo ------------------------


def test_diagnostics_json_keeps_the_path_of_a_shared_file(tmp_path):
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "o.syno").write_text("ONTOLOGY water\nEND ONTOLOGY\n", encoding="utf-8")  # sem definition
    body = BASE.replace('INCLUDE ONTOLOGY "o.syno"', 'INCLUDE SHARED ONTOLOGY "../shared/o.syno"')
    synp = _project(tmp_path / "proj", body)                         # existe também proj/o.syno, homônimo
    out = tmp_path / "report.json"
    CliRunner().invoke(main, ["compile", str(synp), "--diagnostics-json", str(out)])
    report = json.loads(out.read_text(encoding="utf-8"))
    files = {d.get("file") for d in report["diagnostics"] if d.get("file")}
    assert "../shared/o.syno" in files and "o.syno" not in files


# --- 2ª revisão: bibliografia ilegível/vazia e INCLUDE DATASET ------------------------------


def test_unreadable_bibliography_is_an_error_in_memory_like_on_disk(tmp_path):
    synp = _project(tmp_path, BASE)
    (tmp_path / "r.bib").write_bytes(b"@misc{a1,\n  title = {\xff\xfe}\n}\n")   # UTF-8 inválido
    disk = SynesisCompiler(synp).compile()
    assert not disk.success and "UnreadableIncludedFile" in _codes(disk)
    files = read_project(synp)
    assert files.has_errors() and "UnreadableIncludedFile" in _codes(files)
    mem = files.load()
    assert not mem.success and "UnreadableIncludedFile" in _codes(mem)


def test_declared_empty_bibliography_still_checks_bibrefs(tmp_path):
    synp = _project(tmp_path, BASE)
    (tmp_path / "r.bib").write_text("", encoding="utf-8")
    disk = SynesisCompiler(synp).compile()
    mem = read_project(synp).load()
    assert disk.success == mem.success
    assert _codes(disk) == _codes(mem)
    # API: dict vazio = declarada (valida), None = sem bibliografia (não valida)
    declared = synesis.load(project_content=BASE, template_content=TEMPLATE,
                            annotation_contents={"a.syn": GOOD}, bibliography_contents={})
    undeclared = synesis.load(project_content=BASE, template_content=TEMPLATE,
                              annotation_contents={"a.syn": GOOD})
    assert not declared.success and undeclared.success


DS_TEMPLATE = (
    "SOURCE FIELDS\n    REQUIRED researcher_id ON DATASET \"meta.id\"\nEND SOURCE FIELDS\n"
    "FIELD researcher_id TYPE TEXT\n    SCOPE SOURCE\n    IDENTIFIES researcher\nEND FIELD\n"
    "ITEM FIELDS\n    REQUIRED code\nEND ITEM FIELDS\n"
    "FIELD code TYPE CODE\n    SCOPE ITEM\nEND FIELD\n"
    "ONTOLOGY FIELDS\n    REQUIRED definition\nEND ONTOLOGY FIELDS\n"
    "FIELD definition TYPE TEXT\n    SCOPE ONTOLOGY\nEND FIELD\n"
)
DS_GOOD = "SOURCE @rec-1\nEND SOURCE\n\nITEM @rec-1\n    code: water\nEND ITEM\n"


def _ds_project(d: Path, dataset_line: str, annotations: str = DS_GOOD) -> Path:
    synp = _project(d, "", template=DS_TEMPLATE, annotations=annotations)
    (d / "r.bib").unlink()
    (d / "records").mkdir()
    (d / "records" / "r1.toml").write_text('[meta]\nid = "rec-1"\n', encoding="utf-8")
    synp.write_text('PROJECT p\nTEMPLATE "t.synt"\n' + dataset_line
                    + 'INCLUDE ANNOTATIONS "a.syn"\nINCLUDE ONTOLOGY "o.syno"\nEND PROJECT\n',
                    encoding="utf-8")
    return synp


def test_dataset_is_loaded_in_memory_like_on_disk(tmp_path):
    synp = _ds_project(tmp_path, 'INCLUDE DATASET "records/r1.toml"\n')
    disk = SynesisCompiler(synp).compile()
    assert disk.success, disk.validation_result.to_diagnostics()
    files = read_project(synp)
    assert files.dataset_index and "rec-1" in files.dataset_index
    assert any(i.include_type == "DATASET" for i in files.includes)
    mem = files.load()
    assert mem.success, mem.get_diagnostics()


def test_missing_dataset_file_is_an_error_in_memory_like_on_disk(tmp_path):
    synp = _ds_project(tmp_path, 'INCLUDE DATASET "records/absent.toml"\n', annotations="")
    disk = SynesisCompiler(synp).compile()
    assert not disk.success
    files = read_project(synp)
    assert files.has_errors()
    mem = files.load()
    assert not mem.success
    assert _codes(disk) <= _codes(mem) | {"NoAnnotations"}


def test_commented_dataset_include_is_ignored(tmp_path):
    synp = _ds_project(tmp_path, '# INCLUDE DATASET "records/absent.toml"\nINCLUDE DATASET "records"\n')
    disk = SynesisCompiler(synp).compile()
    mem = read_project(synp).load()
    assert disk.success and mem.success


# --- 2026-12-21: erro de sintaxe num arquivo incluído -----------------------------------------
# Um template com erro de sintaxe era relatado como "template não encontrado" (E064), e
# `read_project(p).load()` levantava SynesisSyntaxError em vez de devolver o diagnóstico.


def _template_with_end_line() -> str:
    # Uma linha de GUIDELINES iniciada por `End` é lida como fim de bloco: erro de sintaxe.
    return TEMPLATE.replace(
        "FIELD code TYPE CODE\n    SCOPE ITEM\nEND FIELD\n",
        "FIELD code TYPE CODE\n    SCOPE ITEM\n    GUIDELINES\n        End with the period.\n"
        "    END GUIDELINES\nEND FIELD\n")


def test_template_syntax_error_is_e076_not_template_not_found(tmp_path):
    synp = _project(tmp_path, BASE, template=_template_with_end_line())
    disk = SynesisCompiler(synp).compile()
    assert "UnreadableIncludedFile" in _codes(disk)
    assert "MissingTemplateFile" not in _codes(disk)
    err = next(e for e in disk.validation_result.errors if type(e).__name__ == "UnreadableIncludedFile")
    assert err.filename == "t.synt" and err.location.line > 1      # at the error, not at the .synp


def test_template_syntax_error_is_a_diagnostic_in_memory_like_on_disk(tmp_path):
    synp = _project(tmp_path, BASE, template=_template_with_end_line())
    mem = read_project(synp).load()                                 # no exception
    assert not mem.success
    errors = [e for e in mem.validation_result.errors if type(e).__name__ == "UnreadableIncludedFile"]
    assert [e.filename for e in errors] == ["t.synt"]               # reported once
    assert "MissingTemplateFile" not in _codes(mem)


def test_annotation_syntax_error_is_a_diagnostic_in_memory_like_on_disk(tmp_path):
    bad = "ITEM @a1\n    code: water\n  END ITEM\nEND foo\n"
    synp = _project(tmp_path, BASE, annotations=bad)
    disk = SynesisCompiler(synp).compile()
    mem = read_project(synp).load()                                 # no exception
    assert "UnreadableIncludedFile" in _codes(disk)
    assert "UnreadableIncludedFile" in _codes(mem) and not mem.success
    with pytest.raises(synesis.api.SynesisSyntaxError):             # the string API keeps raising
        synesis.load(project_content=BASE, template_content=TEMPLATE, annotation_contents={"a.syn": bad})
