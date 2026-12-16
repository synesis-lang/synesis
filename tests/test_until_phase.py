"""SEP-0003, validação entre fases: `--until-phase` / `until_phase=`.

Um caso por linha da tabela do §5.1 da SEP, mais E169, E170 e a marca no JSON.
Projeto mínimo de duas fases: `extracao` (trecho) e `classificacao` (categoria),
os dois campos REQUIRED, e ITEMs que só têm o trecho.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

import synesis
from synesis.cli import main

PROJECT = """\
PROJECT p
    TEMPLATE "t.synt"
    INCLUDE BIBLIOGRAPHY "r.bib"
    INCLUDE ANNOTATIONS "a.syn"
    PHASE ANNOTATIONS extracao
        FIELDS trecho
    END PHASE
    PHASE ANNOTATIONS classificacao
        FIELDS categoria
        INPUT trecho
    END PHASE
END PROJECT
"""

TEMPLATE = """\
TEMPLATE t

ITEM FIELDS
    REQUIRED trecho, categoria
END ITEM FIELDS

FIELD trecho TYPE QUOTATION
    SCOPE ITEM
END FIELD

FIELD categoria TYPE ENUMERATED
    SCOPE ITEM
    VALUES
        A: primeira
        B: segunda
    END VALUES
END FIELD
"""

BIB = "@article{s1,\n  title={T},\n  year={2024}\n}\n"

ONLY_PHASE_1 = (
    "SOURCE @s1\nEND SOURCE\n\n"
    "ITEM @s1\n    trecho: primeira evidência\nEND ITEM\n\n"
    "ITEM @s1\n    trecho: segunda evidência\nEND ITEM\n"
)
BOTH_PHASES = ONLY_PHASE_1.replace("primeira evidência\n", "primeira evidência\n    categoria: A\n").replace(
    "segunda evidência\n", "segunda evidência\n    categoria: B\n"
)


def load(annotations: str, **kwargs):
    return synesis.load(PROJECT, TEMPLATE, {"a.syn": annotations}, bibliography_content=BIB, **kwargs)


def codes(result, level: str) -> list[str]:
    return [e.CODE for e in getattr(result.validation_result, level)]


# --- sem a opção: a compilação final --------------------------------------------

def test_final_compilation_fails_on_missing_required_of_a_later_phase():
    result = load(ONLY_PHASE_1)
    assert not result.success
    assert codes(result, "errors").count("SYNESIS_E020") == 2
    assert result.until_phase is None


def test_final_compilation_passes_with_both_phases():
    assert load(BOTH_PHASES).success


# --- com a opção ---------------------------------------------------------------------

def test_missing_required_of_a_later_phase_is_not_an_error():
    result = load(ONLY_PHASE_1, until_phase="extracao")
    assert result.success, result.get_diagnostics()
    assert codes(result, "errors") == []


def test_one_info_per_phase_and_field_with_the_block_count():
    result = load(ONLY_PHASE_1, until_phase="extracao")
    infos = [e for e in result.validation_result.info if e.CODE == "SYNESIS_I168"]
    assert len(infos) == 1
    info = infos[0]
    assert (info.phase, info.field_name, info.block_type, info.block_count) == (
        "classificacao", "categoria", "ITEM", 2,
    )
    assert "pending in 2 ITEM block(s)" in info.to_cli_line()


def test_only_the_blocks_that_lack_the_field_are_counted():
    half = ONLY_PHASE_1.replace("primeira evidência\n", "primeira evidência\n    categoria: A\n")
    info = [e for e in load(half, until_phase="extracao").validation_result.info if e.CODE == "SYNESIS_I168"]
    assert [e.block_count for e in info] == [1]


def test_a_present_but_invalid_value_of_a_later_phase_is_still_an_error():
    wrong = ONLY_PHASE_1.replace("primeira evidência\n", "primeira evidência\n    categoria: Z\n")
    result = load(wrong, until_phase="extracao")
    assert not result.success
    assert "SYNESIS_E020" not in codes(result, "errors")  # the other ITEM is still only pending
    assert codes(result, "errors")  # the invalid value is reported


def test_a_field_of_the_named_phase_is_still_required():
    no_trecho = "SOURCE @s1\nEND SOURCE\n\nITEM @s1\n    categoria: A\nEND ITEM\n"
    result = load(no_trecho, until_phase="extracao")
    assert "SYNESIS_E020" in codes(result, "errors")


def test_naming_the_last_phase_leaves_nothing_pending():
    result = load(ONLY_PHASE_1, until_phase="classificacao")
    assert codes(result, "errors").count("SYNESIS_E020") == 2
    assert not [e for e in result.validation_result.info if e.CODE == "SYNESIS_I168"]


def test_a_complete_project_passes_with_the_option_and_has_no_pending_notice():
    result = load(BOTH_PHASES, until_phase="extracao")
    assert result.success
    assert not [e for e in result.validation_result.info if e.CODE == "SYNESIS_I168"]


# --- E169 ----------------------------------------------------------------------------

def test_unknown_phase_is_an_error_that_lists_the_declared_names():
    result = load(ONLY_PHASE_1, until_phase="inexistente")
    assert "SYNESIS_E169" in codes(result, "errors")
    text = result.get_diagnostics()
    assert "inexistente" in text and "extracao" in text and "classificacao" in text


def test_unknown_phase_in_a_project_without_phases():
    project = PROJECT.split("    PHASE")[0] + "END PROJECT\n"
    result = synesis.load(project, TEMPLATE, {"a.syn": BOTH_PHASES}, bibliography_content=BIB, until_phase="x")
    assert "SYNESIS_E169" in codes(result, "errors")
    assert "declares no PHASE" in result.get_diagnostics()


# --- a marca de incompleto e E170 ------------------------------------------------

def test_json_carries_the_partial_mark_only_under_the_option():
    partial = load(ONLY_PHASE_1, until_phase="extracao").to_json_dict()
    assert partial["export_metadata"]["until_phase"] == "extracao"
    assert "until_phase" not in load(BOTH_PHASES).to_json_dict()["export_metadata"]


@pytest.mark.parametrize("method", ["to_csv_tables", "to_alpaca_pairs", "to_okf_files", "to_dataframes"])
def test_other_in_memory_exports_are_refused_under_the_option(method):
    result = load(ONLY_PHASE_1, until_phase="extracao")
    with pytest.raises(ValueError, match="--until-phase extracao"):
        getattr(result, method)()


def test_the_other_exports_still_work_in_a_final_compilation():
    assert load(BOTH_PHASES).to_csv_tables()


# --- CLI ----------------------------------------------------------------------------------

@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    (tmp_path / "t.synt").write_text(TEMPLATE, encoding="utf-8")
    (tmp_path / "r.bib").write_text(BIB, encoding="utf-8")
    (tmp_path / "a.syn").write_text(ONLY_PHASE_1, encoding="utf-8")
    (tmp_path / "p.synp").write_text(PROJECT, encoding="utf-8")
    return tmp_path


def run(project_dir: Path, *args: str):
    return CliRunner().invoke(main, ["compile", str(project_dir / "p.synp"), *args])


def test_cli_without_the_option_fails_between_phases(project_dir):
    result = run(project_dir)
    assert result.exit_code == 1


def test_cli_until_phase_passes_prints_the_banner_and_writes_a_marked_json(project_dir):
    out = project_dir / "out.json"
    result = run(project_dir, "--until-phase", "extracao", "--json", str(out))
    assert result.exit_code == 0, result.output
    assert "Partial validation: until phase extracao; 1 pending field(s)" in result.output
    assert "I168" in result.output or "pending in 2 ITEM" in result.output
    assert json.loads(out.read_text(encoding="utf-8"))["export_metadata"]["until_phase"] == "extracao"


def test_cli_final_json_has_no_partial_mark(project_dir):
    (project_dir / "a.syn").write_text(BOTH_PHASES, encoding="utf-8")
    out = project_dir / "out.json"
    assert run(project_dir, "--json", str(out)).exit_code == 0
    assert "until_phase" not in json.loads(out.read_text(encoding="utf-8"))["export_metadata"]


@pytest.mark.parametrize("flag", ["--csv", "--xls", "--alpaca", "--okf"])
def test_cli_refuses_other_exports_with_the_option(project_dir, flag):
    target = project_dir / "saida"
    result = run(project_dir, "--until-phase", "extracao", flag, str(target))
    assert result.exit_code == 1
    assert f"{flag} not allowed with --until-phase extracao" in result.output
    assert not target.exists()


def test_cli_unknown_phase_exits_with_an_error(project_dir):
    result = run(project_dir, "--until-phase", "nada")
    assert result.exit_code == 1
    assert "nada" in result.output and "no such phase" in result.output


def test_cli_until_phase_with_several_projects_is_a_usage_error(project_dir):
    result = CliRunner().invoke(
        main, ["compile", str(project_dir / "p.synp"), str(project_dir / "p.synp"), "--until-phase", "extracao"]
    )
    assert result.exit_code != 0 and "one project" in result.output


# --- os códigos reservados pela SEP-0003 (faixa 168–179) --------------------------------

def test_diagnostic_codes_of_the_sep():
    from synesis.ast.results import PartialExportNotSupported, PendingPhaseFields, UnknownUntilPhase

    assert PendingPhaseFields.CODE == "SYNESIS_I168"
    assert UnknownUntilPhase.CODE == "SYNESIS_E169"
    assert PartialExportNotSupported.CODE == "SYNESIS_E170"
    error = PartialExportNotSupported(
        location=synesis.SourceLocation(Path("p.synp"), 1, 1), formats=["--csv"], until_phase="extracao"
    )
    assert "only the JSON export can carry that mark" in error.to_diagnostic()
