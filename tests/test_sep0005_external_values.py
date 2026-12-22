"""SEP-0005: ON BIBLIOGRAPHY / ON DATASET fields come only from outside.

A value written in a SOURCE block for an external field is E300 (at the line of the field),
whether it equals, differs from or is absent from the external value, and even when empty.
The written value never satisfies E079 / E085, and no consumer reads it.
"""

from pathlib import Path

from synesis import SynesisCompiler, read_project
from synesis.ast.nodes import SourceNode
from synesis.exporters._helpers import _get_source_field_value

GUIDE = "    DESCRIPTION d\n    GUIDELINES\n        g\n    END GUIDELINES\n"

BIB_TEMPLATE = (
    "SOURCE FIELDS\n    REQUIRED year ON BIBLIOGRAPHY\n    OPTIONAL publisher ON BIBLIOGRAPHY\n"
    "    OPTIONAL summary\nEND SOURCE FIELDS\n\n"
    "ITEM FIELDS\n    REQUIRED trecho\nEND ITEM FIELDS\n\n"
    "FIELD year TYPE TEXT\n    SCOPE SOURCE\n" + GUIDE + "END FIELD\n\n"
    "FIELD publisher TYPE TEXT\n    SCOPE SOURCE\n" + GUIDE + "END FIELD\n\n"
    "FIELD summary TYPE TEXT\n    SCOPE SOURCE\n" + GUIDE + "END FIELD\n\n"
    "FIELD trecho TYPE QUOTATION\n    SCOPE ITEM\n" + GUIDE + "END FIELD\n"
)

DS_TEMPLATE = (
    'SOURCE FIELDS\n    REQUIRED interview ON DATASET "interview.id"\n'
    '    REQUIRED region ON DATASET "interview.region"\nEND SOURCE FIELDS\n\n'
    "ITEM FIELDS\n    REQUIRED trecho\nEND ITEM FIELDS\n\n"
    "FIELD interview TYPE TEXT\n    SCOPE SOURCE\n    IDENTIFIES interview\n" + GUIDE + "END FIELD\n\n"
    "FIELD region TYPE TEXT\n    SCOPE SOURCE\n" + GUIDE + "END FIELD\n\n"
    "FIELD trecho TYPE QUOTATION\n    SCOPE ITEM\n" + GUIDE + "END FIELD\n"
)


def _bib_project(d: Path, source_lines: str, bib_year: str = "1952") -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / "anot").mkdir(exist_ok=True)
    (d / "t.synt").write_text(BIB_TEMPLATE, encoding="utf-8")
    year = f"  year = {{{bib_year}}},\n" if bib_year else ""
    (d / "r.bib").write_text("@book{s1,\n  title = {T},\n" + year + "  publisher = {P}\n}\n", encoding="utf-8")
    (d / "anot" / "s1.syn").write_text(
        "SOURCE @s1\n" + source_lines + "END SOURCE\n\nITEM @s1\n    trecho: ok\nEND ITEM\n", encoding="utf-8")
    synp = d / "p.synp"
    synp.write_text('PROJECT p\nTEMPLATE "t.synt"\nINCLUDE BIBLIOGRAPHY "r.bib"\n'
                    'INCLUDE ANNOTATIONS "anot"\nEND PROJECT\n', encoding="utf-8")
    return synp


def _ds_project(d: Path, source_lines: str, region: str = "Northeast") -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / "anot").mkdir(exist_ok=True)
    (d / "rec").mkdir(exist_ok=True)
    (d / "t.synt").write_text(DS_TEMPLATE, encoding="utf-8")
    reg = f'region = "{region}"\n' if region else ""
    (d / "rec" / "s1.toml").write_text('[interview]\nid = "s1"\n' + reg, encoding="utf-8")
    (d / "anot" / "s1.syn").write_text(
        "SOURCE @s1\n" + source_lines + "END SOURCE\n\nITEM @s1\n    trecho: ok\nEND ITEM\n", encoding="utf-8")
    synp = d / "p.synp"
    synp.write_text('PROJECT p\nTEMPLATE "t.synt"\nINCLUDE ANNOTATIONS "anot"\n'
                    'INCLUDE DATASET "rec/*.toml"\nEND PROJECT\n', encoding="utf-8")
    return synp


def _errors(synp: Path):
    return SynesisCompiler(synp).compile().validation_result.errors


def _codes(errors) -> list:
    return sorted(e.CODE for e in errors)


# --- ON BIBLIOGRAPHY ---------------------------------------------------------------------------


def test_bib_value_written_and_different_is_e300_at_the_field_line(tmp_path):
    errors = _errors(_bib_project(tmp_path, "    year: 1999\n"))
    assert _codes(errors) == ["SYNESIS_E300"]
    e300 = errors[0]
    assert e300.field_name == "year" and e300.origin == "bibliography"
    assert e300.location.line == 2                          # the line of `year:`, not the block
    assert "edit the `.bib` entry" in e300.to_diagnostic()


def test_bib_value_written_and_equal_is_still_e300(tmp_path):
    assert _codes(_errors(_bib_project(tmp_path, "    year: 1952\n"))) == ["SYNESIS_E300"]


def test_bib_value_written_empty_never_compiles(tmp_path):
    # Q2 of SEP-0005 ("an empty written value is also E300") cannot arise: the grammar
    # already rejects `year:` with no value, so the project does not compile (E076).
    codes = _codes(_errors(_bib_project(tmp_path, "    year:\n")))
    assert codes == ["SYNESIS_E076"]


def test_written_value_no_longer_satisfies_e079(tmp_path):
    errors = _errors(_bib_project(tmp_path, "    year: 1999\n", bib_year=""))
    assert _codes(errors) == ["SYNESIS_E079", "SYNESIS_E300"]


def test_one_e300_per_written_external_field(tmp_path):
    errors = _errors(_bib_project(tmp_path, "    year: 1999\n    publisher: X\n    summary: ok\n"))
    assert sorted(e.field_name for e in errors if e.CODE == "SYNESIS_E300") == ["publisher", "year"]


def test_document_field_is_not_affected(tmp_path):
    assert _errors(_bib_project(tmp_path, "    summary: a document field\n")) == []


def test_valid_bib_project_exports_the_bib_value(tmp_path):
    synp = _bib_project(tmp_path, "    summary: s\n")
    data = read_project(synp).load().to_json_dict()
    assert data["bibliography"]["s1"]["year"] == "1952"
    assert data["bibliography"]["s1"]["summary"] == "s"


# --- ON DATASET --------------------------------------------------------------------------------


def test_dataset_value_written_is_e300(tmp_path):
    errors = _errors(_ds_project(tmp_path, "    region: South\n"))
    assert _codes(errors) == ["SYNESIS_E300"]
    assert errors[0].origin == "dataset" and errors[0].dataset_path == "interview.region"
    assert "edit the record" in errors[0].to_diagnostic()


def test_written_value_no_longer_satisfies_e085(tmp_path):
    errors = _errors(_ds_project(tmp_path, "    region: South\n", region=""))
    assert _codes(errors) == ["SYNESIS_E085", "SYNESIS_E300"]


def test_valid_dataset_project_exports_the_record_value_only_in_dataset(tmp_path):
    synp = _ds_project(tmp_path, "")
    data = read_project(synp).load().to_json_dict()
    assert data["dataset"]["s1"]["region"] == "Northeast"
    assert "region" not in data["bibliography"].get("s1", {})   # it leaked here before SEP-0005


# --- consumers read only from outside ----------------------------------------------------------


def test_shared_exporter_helper_ignores_a_written_external_value(tmp_path):
    synp = _bib_project(tmp_path, "    summary: s\n")
    r = read_project(synp).load()
    node = SourceNode(bibref="@s1", fields={"year": "1999", "summary": "s"})
    assert _get_source_field_value(node, "year", r.template, r.bibliography) == "1952"
    assert _get_source_field_value(node, "summary", r.template, r.bibliography) == "s"
