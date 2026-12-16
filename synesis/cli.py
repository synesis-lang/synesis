"""
cli.py - Interface de linha de comando do compilador Synesis

Proposito:
    Expor comandos de compilacao, validacao e inicializacao de projetos.
    Gerencia saida de diagnosticos e codigos de retorno.

Componentes principais:
    - main: grupo principal Click
    - compile/check/validate_template/init: comandos CLI

Dependencias criticas:
    - click: CLI
    - synesis.compiler: pipeline principal
    - synesis.parser/template_loader: validacao isolada

Exemplo de uso:
    synesis compile projeto.synp --json out.json --csv out_dir

Notas de implementacao:
    - Saidas usam formato arquivo:linha:coluna: [SEVERITY] mensagem.
    - --force permite exportacao mesmo com erros.

Gerado conforme: Especificacao Synesis v1.1
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterable

try:
    import click
except ImportError:
    raise ImportError(
        "click not found. The CLI requires: pip install synesis[cli]"
    )

from synesis import __version__ as VERSION
from synesis.compiler import CompilationStats, SynesisCompiler
from synesis.exporters.alpaca_export import export_alpaca
from synesis.exporters.csv_export import export_csv
from synesis.exporters.json_export import export_json
from synesis.exporters.okf_export import export_okf
from synesis.exporters.xls_export import export_xls
from synesis.parser.lexer import SynesisSyntaxError, parse_file
from synesis.parser.template_loader import TemplateLoadError, load_template

# ---------------------------------------------------------------------------
# Helpers de estilo
# ---------------------------------------------------------------------------

def _tty() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


def _c(text: str, **kwargs) -> str:
    return click.style(text, **kwargs) if _tty() else text


#: Paleta dos relatorios do CLI, por papel — a mesma da ajuda (`synesis --help`):
#: amarelo nos titulos de secao, verde no que deu certo e nos nomes, ciano em
#: identificadores e valores, cinza no secundario, vermelho no que falhou.
_PALETTE: dict[str, dict[str, Any]] = {
    "title": {"fg": "yellow", "bold": True},    # titulo de secao
    "header": {"bold": True},                    # cabecalho de tabela
    "name": {"fg": "green", "bold": True},       # nome de bloco/artefato
    "label": {},                                 # rotulo de linha
    "total": {"bold": True},                     # totalizacao
    "ok": {"fg": "green", "bold": True},         # OK, aceitos
    "bad": {"fg": "red", "bold": True},          # violacao, erro
    "warn": {"fg": "yellow"},                    # descartes, avisos
    "value": {"fg": "cyan"},                     # perfil, identificadores
    "dim": {"fg": "bright_black"},               # caminho, separador, nota
}


def _paint(text: str, role: str) -> str:
    """Aplica a paleta por papel; sem terminal, devolve o texto puro."""
    style = _PALETTE.get(role)
    return _c(text, **style) if style else text


def _configure_logging(verbose: int, quiet: int) -> None:
    """Set root log level: -q → WARNING/ERROR, default → INFO, -v → DEBUG."""
    if quiet >= 2:
        level = logging.ERROR
    elif quiet == 1:
        level = logging.WARNING
    elif verbose >= 1:
        level = logging.DEBUG
    else:
        level = logging.INFO
    logging.basicConfig(level=level, format="[%(levelname)s] %(message)s")


_COPYRIGHT = "Copyright (c) 2011-2026 Christian Maciel de Britto"
_LICENSE   = "AGPL-3.0-only WITH Synesis-data-output-exception"
_URL       = "https://github.com/synesis-lang/synesis"

_CREDITS_TEXT = f"""\
SYNESIS — Intellectual Genealogy
=================================
{_COPYRIGHT}
https://orcid.org/0000-0003-1431-3924

The Synesis compiler is the formal culmination of a research and
development trajectory spanning more than a decade. The following
prior works contributed to its architecture:

  BDM — Banco de Dados Multimodal (2011-2013)
  Master's dissertation, UFPR. DOI:10.13140/RG.2.2.10686.10563
  First definition of: sources, items, factors, relations,
  ontology, and knowledge graph as an integrated structure.

  SocioAtlas (2016-2018)
  Doctoral thesis, UFPR. DOI:10.13140/RG.2.2.26449.17760
  Integration of annotations, audit trails, Zotero,
  georeferenced data, and knowledge graphs.

  DSAP annotation pipeline (2019-2020)
  Professional consultancy, environmental sector.
  First professional validation of the audit trail:
  corpus → item → summary → theme → score.

  SocioAtlas para Google Sheets (2022)
  Independent development, Google Workspace Marketplace.
  Collaboration and portability; first attempt at systematic
  theological study within the same framework.

  DGT.7 pipeline (2024)
  Independent development.
  Text-file knowledge representation; exposed the need
  for formal, readable, validatable syntax.

Full history:
  https://synesis-lang.github.io/synesis-docs/pt/explanation/sobre.html
  https://synesis-lang.github.io/synesis-docs/en/explanation/about.html
"""


# Tagline das saidas de compile/export (saida do compilador em ingles).
_TAGLINE = "— Compile your knowledge."


def _build_main_help() -> str:
    title = _c("SYNESIS COMPILER", fg="green", bold=True) + f" (v{VERSION})"
    copyright_line = _c(_COPYRIGHT, fg="bright_black")
    url_line       = _c(_URL, fg="bright_black")
    desc = "Declarative compiler for knowledge models."
    license_line = _c(f"Licensed under {_LICENSE}.", fg="bright_black")
    usage = _c("Usage:", fg="yellow", bold=True) + " synesis [COMMAND] [OPTIONS]"

    groups = [
        ("Project Management", [
            ("init",              "Creates the minimal structure for a new project"),
        ]),
        ("Compilation & Export", [
            ("compile",           "Compiles one project (or links several) and generates artifacts (JSON, CSV, XLS, Alpaca)"),
            ("export",            "Runs the EXPORT blocks declared in a project (.synp)"),
        ]),
        ("Validation & Debugging", [
            ("check",             "Validates the syntax and integrity of a single file"),
            ("validate-template", "Verifies the structure and consistency of a template file"),
        ]),
        ("Language Reference", [
            ("help-field",        "Shows which properties a field type accepts, requires or forbids"),
            ("export-snippets",   "Generates editor snippets (VS Code) from the language rules"),
        ]),
    ]

    opt_rows = [
        ("-v, --verbose",  "Increase log verbosity (DEBUG). Repeatable."),
        ("-q, --quiet",    "Decrease log verbosity (-q WARNING, -qq ERROR). Repeatable."),
        ("--version",      "Show version and exit"),
        ("--credits",      "Show intellectual genealogy and prior works"),
        ("--help",         "Show this message and exit"),
    ]

    cmd_names_len = max(len(name) for _, rows in groups for name, _ in rows)
    opt_names_len = max(len(name) for name, _ in opt_rows)
    col = max(cmd_names_len, opt_names_len) + 2

    options = _c("Global Options:", fg="yellow", bold=True) + "\n" + "\n".join(
        f"  {_c(name.ljust(col), fg='cyan')}  {desc_}"
        for name, desc_ in opt_rows
    )

    def _render_group(label, rows):
        lines = [_c("  " + label, fg="yellow", bold=True)]
        for name, desc_ in rows:
            lines.append(f"    {_c(name.ljust(col), fg='green', bold=True)}  {desc_}")
        return "\n".join(lines)

    commands = _c("Commands:", fg="yellow", bold=True) + "\n\n" + "\n\n".join(
        _render_group(label, rows) for label, rows in groups
    )

    hint = _c(
        "Run 'synesis COMMAND --help' for specific parameters, output formats, and examples.",
        fg="bright_black",
    )

    return "\n\n".join([title, copyright_line, url_line, desc, license_line, usage, options, commands, hint]) + "\n"


class _SynesisCommand(click.Command):
    def format_epilog(self, ctx, formatter):
        if self.epilog:
            formatter.write("\n")
            for line in self.epilog.splitlines():
                formatter.write(line + "\n")


class _SynesisGroup(click.Group):
    command_class = _SynesisCommand

    def format_help(self, ctx, formatter):
        pass

    def get_help(self, ctx):
        out = _build_main_help()
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(out.encode("utf-8"))
            sys.stdout.buffer.flush()
            raise SystemExit(0)
        return out


def _ex(*lines: str) -> str:
    import re
    out = [_c("Examples:", fg="yellow", bold=True)]
    for line in lines:
        stripped = line.lstrip()
        indent = line[: len(line) - len(stripped)]
        if stripped.startswith("#"):
            out.append(indent + _c(stripped, fg="bright_black"))
        else:
            tokens = re.split(r"(\s+)", stripped)
            result = []
            for tok in tokens:
                if tok == "synesis":
                    result.append(_c(tok, fg="green", bold=True))
                elif re.match(r"^--[\w-]+=?", tok):
                    result.append(_c(tok, fg="cyan"))
                elif tok in ("compile", "export", "check", "validate-template", "init"):
                    result.append(_c(tok, fg="green"))
                else:
                    result.append(tok)
            out.append(indent + "".join(result))
    return "\n".join(out)


_EPILOG_COMPILE = _ex(
    "  # Compile and export to JSON",
    "  synesis compile project.synp --json output.json",
    "",
    "  # Compile and export to CSV directory",
    "  synesis compile project.synp --csv output_csv/",
    "",
    "  # Compile and export to Excel",
    "  synesis compile project.synp --xls output.xlsx",
    "",
    "  # Export Alpaca JSONL for LLM fine-tuning",
    "  synesis compile project.synp --alpaca dataset.jsonl",
    "",
    "  # Export an OKF knowledge bundle for AI agents (experimental, OKF v0.2)",
    "  synesis compile project.synp --okf bundle/",
    "",
    "  # Combine multiple export formats",
    "  synesis compile project.synp --json out.json --csv out_csv/ --alpaca dataset.jsonl",
    "",
    "  # Show compilation statistics",
    "  synesis compile project.synp --stats",
    "",
    "  # List each code missing from the ontology, with suggestions",
    "  # (default: one summary line; --strict also turns this on)",
    "  synesis compile project.synp --check-codes",
    "",
    "  # Link two or more projects: fields declared with IDENTIFIES/REFERS TO",
    "  # in the templates are resolved into edges across the aggregate.",
    "  synesis compile lattes.synp abstracts.synp",
    "",
    "  # Link N projects and export the aggregate (JSON v3.1 + links.csv)",
    "  synesis compile lattes.synp abstracts.synp --json export.json --csv out_csv/",
    "",
    "  # Show per-member and aggregate statistics (sources, items, edges, orphans)",
    "  synesis compile lattes.synp abstracts.synp --stats",
    "",
    "  # A single project always compiles isolated — the linking path only",
    "  # activates when 2+ .synp files are given. Isolated compilation of a",
    "  # project that declares REFERS TO emits an informational note (never a",
    "  # warning); compile it together with the project that owns IDENTIFIES",
    "  # for that entity to resolve the edges.",
    "",
    "  # Export the linked package as spreadsheets: --xls names a DIRECTORY here,",
    "  # with one .xlsx per member plus links.xlsx (resolved edges, with a readable",
    "  # label from each side). SOURCE FIELDS differ across members, so there is no",
    "  # single coherent table — the package is tabular per member.",
    "  synesis compile lattes.synp abstracts.synp --xls quinto_andar/",
    "",
    "  # --alpaca still has no per-member exporter in the linking path: the CLI",
    "  # warns instead of silently skipping it — run that export per project.",
)

_EPILOG_CHECK = _ex(
    "  # Validate a single annotations file",
    "  synesis check annotations.syn",
    "",
    "  # Validate a template file syntax",
    "  synesis check template.synt",
)

_EPILOG_VALIDATE_TEMPLATE = _ex(
    "  # Verify a template before running compile",
    "  synesis validate-template template.synt",
)

_EPILOG_INIT = _ex(
    "  # Initialize a new project in the current directory",
    "  synesis init",
)

_EPILOG_HELP_FIELD = _ex(
    "  # What can a CHAIN field declare?",
    "  synesis help-field CHAIN",
    "",
    "  # List the available field types",
    "  synesis help-field",
)

_EPILOG_EXPORT_SNIPPETS = _ex(
    "  # Print editor snippets to stdout",
    "  synesis export-snippets",
    "",
    "  # Regenerate the VS Code extension snippets file",
    "  synesis export-snippets -o snippets/synesis.code-snippets",
)


# ---------------------------------------------------------------------------
# Spinner
# ---------------------------------------------------------------------------

class _Spinner:
    """Spinner animado para etapas do pipeline. Desativa-se se stdout nao for TTY."""

    _FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

    def __init__(self) -> None:
        self._active = False
        self._thread: threading.Thread | None = None
        self._label = ""
        self._is_tty = sys.stderr.isatty()

    def start(self, label: str) -> None:
        self._label = label
        if not self._is_tty:
            sys.stderr.write(f"  {label}...\n")
            sys.stderr.flush()
            return
        self._active = True
        self._t0 = time.monotonic()
        self._thread = threading.Thread(target=self._spin, daemon=True)
        self._thread.start()

    def _spin(self) -> None:
        i = 0
        while self._active:
            frame = self._FRAMES[i % len(self._FRAMES)]
            sys.stderr.write(f"\r  {frame} {self._label}...")
            sys.stderr.flush()
            time.sleep(0.08)
            i += 1

    def done(self, suffix: str = "") -> None:
        if not self._is_tty:
            return
        self._active = False
        if self._thread:
            self._thread.join()
        elapsed = time.monotonic() - self._t0
        elapsed_str = click.style(f"({elapsed:.1f}s)", fg="bright_black")
        check = click.style("✔", fg="green", bold=True)
        suffix_str = f"  {suffix}" if suffix else ""
        sys.stderr.write(f"\r  {check} {self._label}{suffix_str}  {elapsed_str}\n")
        sys.stderr.flush()

    def fail(self) -> None:
        if not self._is_tty:
            return
        self._active = False
        if self._thread:
            self._thread.join()
        cross = click.style("✖", fg="red", bold=True)
        sys.stderr.write(f"\r  {cross} {self._label}\n")
        sys.stderr.flush()




def _version_callback(ctx: click.Context, _param: click.Parameter, value: bool) -> None:
    if not value or ctx.resilient_parsing:
        return
    lines = [
        f"synesis {VERSION}",
        _COPYRIGHT,
        f"License: {_LICENSE}",
        _URL,
    ]
    click.echo("\n".join(lines))
    ctx.exit()


def _credits_callback(ctx: click.Context, _param: click.Parameter, value: bool) -> None:
    if not value or ctx.resilient_parsing:
        return
    click.echo(_CREDITS_TEXT, nl=False)
    ctx.exit()


@click.group(cls=_SynesisGroup, invoke_without_command=True)
@click.option("--version", is_flag=True, is_eager=True, expose_value=False,
              callback=_version_callback, help="Show version and exit.")
@click.option("--credits", is_flag=True, is_eager=True, expose_value=False,
              callback=_credits_callback, help="Show intellectual genealogy and prior works.")
@click.option("-v", "--verbose", count=True, default=0,
              help="Increase log verbosity (-v for DEBUG). Repeatable.")
@click.option("-q", "--quiet", count=True, default=0,
              help="Decrease log verbosity (-q for WARNING, -qq for ERROR). Repeatable.")
@click.pass_context
def main(ctx: click.Context, verbose: int, quiet: int) -> None:
    """Compilador semântico para validação e consolidação de conhecimento."""
    _configure_logging(verbose, quiet)
    if ctx.invoked_subcommand is None:
        out = _build_main_help()
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(out.encode("utf-8"))
            sys.stdout.buffer.flush()
        else:
            click.echo(out)


@main.command(cls=_SynesisCommand, epilog=_EPILOG_COMPILE)
@click.argument("projects", type=click.Path(exists=True), nargs=-1, required=True)
@click.option("--json", "json_path", type=click.Path(), help="Export canonical JSON v3.0")
@click.option("--csv", "csv_dir", type=click.Path(), help="Export CSV tables to directory")
@click.option("--xls", "xls_path", type=click.Path(), help="Export Excel workbook (.xlsx)")
@click.option("--alpaca", "alpaca_path", type=click.Path(), help="Export Alpaca JSONL for LLM fine-tuning")
@click.option("--okf", "okf_dir", type=click.Path(),
              help="Export an OKF v0.2 knowledge bundle to a new or empty directory (experimental)")
@click.option("--okf-generated-at", "okf_generated_at", metavar="ISO",
              help="Date for OKF generated.at (ISO 8601 with time zone); omitted by default")
@click.option("--strict", is_flag=True, help="Treat warnings as errors (implies --check-codes)")
@click.option("--check-codes", is_flag=True,
              help="List every code missing from the ontology, with suggestions (default: one-line summary)")
@click.option("--stats", is_flag=True, help="Show compilation statistics")
@click.option("--force", is_flag=True, help="Generate artifacts even with errors")
@click.option("--diagnostics-json", "diagnostics_json", type=click.Path(), metavar="PATH",
              help="Also write every diagnostic as JSON (written even when the project has errors)")
@click.option("--until-phase", "until_phase", metavar="NAME",
              help="Validate only up to this PHASE: required fields of later phases are pending, not "
                   "errors (SEP-0003). Only --json is written, marked as partial")
def compile(projects: tuple[str, ...], json_path: str | None, csv_dir: str | None, xls_path: str | None, alpaca_path: str | None, okf_dir: str | None, okf_generated_at: str | None, strict: bool, check_codes: bool, stats: bool, force: bool, diagnostics_json: str | None = None, until_phase: str | None = None) -> None:
    """Compile one Synesis project, or link several (compile p1 p2 ...)."""
    # --strict e o portao: nao pode passar com codigos indefinidos escondidos.
    check_codes = check_codes or strict
    if until_phase is not None:
        if len(projects) != 1:
            raise click.UsageError("--until-phase works on one project; compile each project separately.")
        _refuse_partial_exports(projects[0], until_phase, csv_dir, xls_path, alpaca_path, okf_dir)
    if len(projects) == 1:
        _compile_single(projects[0], json_path, csv_dir, xls_path, alpaca_path, strict, stats, force, check_codes,
                        okf_dir=okf_dir, okf_generated_at=okf_generated_at,
                        diagnostics_json=diagnostics_json, until_phase=until_phase)
    else:
        if diagnostics_json:
            click.echo(click.style(
                "warning: --diagnostics-json is not yet supported in the linking step (multiple projects) "
                "- no report was written. Compile each project separately.",
                fg="yellow",
            ), err=True)
        _link_projects(projects, json_path, csv_dir, xls_path, alpaca_path, strict, stats, force, check_codes,
                       okf_dir=okf_dir)


def _refuse_partial_exports(
    project: str, until_phase: str, csv_dir: str | None, xls_path: str | None,
    alpaca_path: str | None, okf_dir: str | None,
) -> None:
    """E170: so o JSON leva a marca de incompleto; os demais formatos nao sao gravados."""
    from synesis.ast.nodes import SourceLocation
    from synesis.ast.results import PartialExportNotSupported

    requested = [name for name, value in (
        ("--csv", csv_dir), ("--xls", xls_path), ("--alpaca", alpaca_path), ("--okf", okf_dir),
    ) if value]
    if not requested:
        return
    error = PartialExportNotSupported(
        location=SourceLocation(Path(project), 1, 1), formats=requested, until_phase=until_phase,
    )
    click.echo(click.style(f"SYNESIS v{VERSION}", bold=True) + f" {_TAGLINE}")
    _print_diagnostics([error], "ERROR", Path(project).parent)
    raise SystemExit(1)


def _compile_single(project: str, json_path: str | None, csv_dir: str | None, xls_path: str | None, alpaca_path: str | None, strict: bool, stats: bool, force: bool, check_codes: bool = False, *, okf_dir: str | None = None, okf_generated_at: str | None = None, diagnostics_json: str | None = None,
                    until_phase: str | None = None) -> None:
    """Compile a single Synesis project (unchanged legacy path)."""
    click.echo(click.style(f"SYNESIS v{VERSION}", bold=True) + f" {_TAGLINE}")
    report = _DiagnosticsReport(diagnostics_json, Path(project))

    spinner = _Spinner()
    project_path = Path(project)
    project_dir = project_path.parent

    try:
        from synesis.ast.results import MalformedBibliographyEntry, ValidationResult
        from synesis.parser.template_loader import validate_template

        compiler = SynesisCompiler(project_path, check_codes=check_codes, until_phase=until_phase)

        # Etapa 1: projeto + template + bibliografia
        spinner.start("Reading project and template")
        project_node, project_validation = compiler.parse_project()
        project_validation_structure = compiler.validate_project_structure(project_node)
        bib_validation = compiler._check_bibliography_file(project_node)
        bib_format_validation = compiler._check_bibliography_format(project_node)
        template, template_load_result = compiler._safe_load_template(project_node)
        if template is None:
            spinner.fail()
            result_early = ValidationResult()
            compiler._merge(result_early, project_validation)
            compiler._merge(result_early, project_validation_structure)
            compiler._merge(result_early, template_load_result)
            compiler._merge(result_early, bib_validation)
            compiler._merge(result_early, bib_format_validation)
            _print_diagnostics(result_early.errors, "ERROR", project_dir)
            report.write(result_early, exit_code=1)
            raise SystemExit(1)
        template_validation = validate_template(template)
        bibliography = compiler.load_bibliography(project_node)
        dataset, dataset_load_result = compiler.load_dataset_index(project_node, template)
        spinner.done()

        # Etapa 2: ontologia
        spinner.start("Loading organizing model")
        ontologies, ontology_load_result = compiler.parse_ontologies(project_node)
        spinner.done(f"{len(ontologies):,} model entries")

        # Etapa 3: anotacoes (etapa mais lenta — paralela)
        spinner.start("Parsing annotations")
        sources, items, annotations_load_result = compiler.parse_annotations(project_node)
        spinner.done(f"{len(sources):,} sources, {len(items):,} items")

        # Etapa 4: validacao semantica
        spinner.start("Validating")
        norm_cache: dict = {}
        malformed_keys = {
            e.entry_key.lower() for e in bib_format_validation.errors
            if isinstance(e, MalformedBibliographyEntry)
        }
        validation_result = compiler.validate_all(
            project=project_node,
            template=template,
            bibliography=bibliography,
            sources=sources,
            items=items,
            ontologies=ontologies,
            norm_cache=norm_cache,
            malformed_bib_keys=malformed_keys,
            dataset=dataset,
        )
        compiler._merge(validation_result, project_validation)
        compiler._merge(validation_result, project_validation_structure)
        compiler._merge(validation_result, template_validation)
        compiler._merge(validation_result, bib_validation)
        compiler._merge(validation_result, bib_format_validation)
        compiler._merge(validation_result, dataset_load_result)
        compiler._merge(validation_result, ontology_load_result)
        compiler._merge(validation_result, annotations_load_result)
        n_errors = len(validation_result.errors)
        n_warnings = len(validation_result.warnings)
        if n_errors:
            spinner.done(click.style(f"{n_errors} error(s)", fg="red"))
        elif n_warnings:
            spinner.done(click.style(f"{n_warnings} warning(s)", fg="yellow"))
        else:
            spinner.done("no errors")

        # Etapa 5: vinculacao
        spinner.start("Linking")
        linked_project = compiler.link_all(
            project=project_node,
            template=template,
            sources=sources,
            items=items,
            ontologies=ontologies,
            validation_result=validation_result,
            norm_cache=norm_cache,
        )
        spinner.done()

        result_stats = compiler._compute_stats(linked_project, sources, items, ontologies)

        click.echo("")
        _print_diagnostics(validation_result.errors, "ERROR", project_dir)
        _print_diagnostics(validation_result.warnings, "WARNING", project_dir)
        _print_diagnostics(validation_result.info, "INFO", project_dir)

        if until_phase is not None and not any(
            getattr(e, "CODE", "") == "SYNESIS_E169" for e in validation_result.errors
        ):
            from synesis.ast.results import PendingPhaseFields

            pending = sum(1 for e in validation_result.info if isinstance(e, PendingPhaseFields))
            click.echo(click.style(
                f"Partial validation: until phase {until_phase}; {pending} pending field(s)", fg="yellow",
            ))

        if stats:
            click.echo("")
            _print_stats(result_stats, linked_project)

        # Perfil estrutural (Spec ROLE/EXPORT §7): sempre que o template declara
        # ROLE; com --stats, em qualquer projeto.
        from synesis.semantic.roles import has_roles

        if linked_project is not None and (stats or has_roles(template)):
            from synesis.semantic.hierarchy import structural_profile

            click.echo("")
            profile = structural_profile(linked_project, template, validation_result)
            artifacts = _artifact_profiles(linked_project, template)
            # Os artefatos entram antes da nota, logo abaixo do modelo organizador.
            profile = profile[:-1] + artifacts + profile[-1:]
            _print_profile(profile)

        has_errors = validation_result.has_errors()
        has_warnings = validation_result.has_warnings()
        exit_code = 1 if has_errors or (strict and has_warnings) else 0

        if (force or exit_code == 0) and linked_project:
            if json_path:
                export_json(linked_project, Path(json_path), template, bibliography, dataset,
                            until_phase=until_phase)
            if csv_dir:
                export_csv(linked_project, template, Path(csv_dir), bibliography, dataset)
            if xls_path:
                export_xls(linked_project, template, Path(xls_path), bibliography, dataset)
            if alpaca_path:
                from synesis.semantic.project_blocks import legacy_alpaca_notices

                _print_diagnostics(
                    legacy_alpaca_notices(template, "--alpaca", getattr(linked_project.project, "location", None)),
                    "INFO", project_dir,
                )
                export_alpaca(linked_project, Path(alpaca_path), template, bibliography)
            if okf_dir:
                _export_okf_cli(linked_project, Path(okf_dir), template, bibliography, dataset, okf_generated_at)

        report.write(validation_result, exit_code=exit_code)
        raise SystemExit(exit_code)

    except SystemExit:
        raise
    except SynesisSyntaxError as exc:
        spinner.fail()
        click.echo(click.style(str(exc), fg="red"), err=True)
        report.write_failure("SynesisSyntaxError", str(exc), getattr(exc, "location", None))
        raise SystemExit(1)
    except Exception as exc:
        spinner.fail()
        click.echo(click.style(f"error: unexpected failure during compilation: {exc}", fg="red"), err=True)
        report.write_failure("UnexpectedFailure", str(exc), None)
        if click.get_current_context().obj and click.get_current_context().obj.get("debug"):
            raise
        raise SystemExit(1)


@main.command("export", cls=_SynesisCommand)
@click.argument("project", type=click.Path(exists=True))
@click.argument("selector", required=False)
@click.option("--check-codes", is_flag=True,
              help="Check every code occurrence against the ontology (as in compile)")
@click.option("--force", is_flag=True,
              help="Run the EXPORT blocks even if the project has errors")
@click.option("--publish", is_flag=True,
              help="SKOS: add the exported concept IRIs to the block's REGISTRY (published IRIs never vanish)")
def export(project: str, selector: str | None, check_codes: bool, force: bool, publish: bool = False) -> None:
    """Run the EXPORT blocks of a project (.synp).

    \b
    Without SELECTOR, every block runs, in file order. SELECTOR is a block name
    (EXPORT JSON painel -> painel) or a format (json, csv, xls, alpaca, okf).
    The project is compiled once. A project error stops every block; an error in
    one block stops only that block. Relative OUTPUT paths are resolved from the
    folder of the .synp.
    """
    from synesis.ast.results import ExportBlockError
    from synesis.semantic.project_blocks import (
        export_block_errors,
        export_block_notices,
        select_exports,
    )

    click.echo(click.style(f"SYNESIS v{VERSION}", bold=True) + f" {_TAGLINE}")
    project_path = Path(project)
    project_dir = project_path.parent
    compiler = SynesisCompiler(project_path, check_codes=check_codes)

    try:
        project_node, _ = compiler.parse_project()
    except SynesisSyntaxError as exc:
        click.echo(click.style(str(exc), fg="red"), err=True)
        raise SystemExit(1)

    if not project_node.exports:
        click.echo(f"{project_path.name}: no EXPORT block; nothing to export.")
        raise SystemExit(0)
    blocks = select_exports(project_node, selector)
    if not blocks:
        click.echo(click.style(
            f"error: no EXPORT block with name or format `{selector}` in {project_path.name}",
            fg="red"), err=True)
        raise SystemExit(1)

    result = compiler.compile()
    core_errors = [e for e in result.validation_result.errors if not isinstance(e, ExportBlockError)]
    _print_diagnostics(core_errors, "ERROR", project_dir)
    _print_diagnostics(
        [w for w in result.validation_result.warnings if not isinstance(w, ExportBlockError)],
        "WARNING", project_dir,
    )
    if result.linked_project is None or (core_errors and not force):
        click.echo(click.style("error: the project has errors; no EXPORT block ran "
                               "(use --force to export anyway)", fg="red"), err=True)
        raise SystemExit(1)

    # Erros locais: os de forma do proprio bloco e os de nome entre blocos.
    local = [w for w in result.validation_result.warnings if isinstance(w, ExportBlockError)]
    exit_code = 0
    seen_warnings: dict = {}  # (titulo, item) -> nome do primeiro bloco que o mostrou
    for position, block in enumerate(blocks):
        if position:
            click.echo()
            click.echo(_paint("-" * 72, "dim"))
        name = block.name or "(unnamed)"
        click.echo()
        click.echo(_paint(f"Exporting {block.format}:", "title") + " " + _paint(name, "name")
                   + _paint(f" ({project_path.name}:{block.location.line})", "dim"))
        errors: list = [e for e in local if e.block == block.label]
        errors += [e for e in export_block_errors(block, result.template) if e not in errors]
        # Informativos (ExportBlockNotice) sao mostrados e nunca impedem o bloco.
        _print_diagnostics(export_block_notices(block, result.template), "INFO", project_dir)
        if errors:
            _print_diagnostics(errors, "ERROR", project_dir)
            click.echo(_c(f"  ✖ {block.label}: not exported", fg="red"), err=True)
            exit_code = 1
            continue
        try:
            written, details = _run_export_block(block, result, project_dir, publish=publish)
        except (OSError, FileExistsError, ValueError) as exc:
            click.echo(_c(f"  ✖ {block.label}: {exc}", fg="red"), err=True)
            exit_code = 1
            continue
        extra = (f"  ({_paint(f'{details.triple_count:,}', 'total')} triples)"
                 if details is not None else "")
        click.echo(f"  {_paint('✔', 'ok')} Wrote {_paint(str(written), 'value')}{extra}")
        if details is not None:
            from synesis.exporters.skos_export import report_lines

            click.echo()
            for line in report_lines(details, written, style=_paint):
                click.echo(f"  {line}" if line else "")
            _print_grouped_warnings(details.warnings, seen_warnings, name)
    raise SystemExit(exit_code)


def _print_grouped_warnings(warnings: list, seen: dict, block_name: str) -> None:
    """Avisos de um bloco EXPORT agrupados por tipo, sem caminho nem linha.

    O bloco ja esta no cabecalho da secao. Um aviso identico ao de um bloco
    anterior (TOPIC unidos valem para o projeto inteiro) nao e repetido: o
    grupo vira uma linha de referencia ao primeiro bloco que o mostrou.
    """
    if not warnings:
        return
    groups: dict = {}
    for warning in warnings:
        title, item = warning.cli_group()
        groups.setdefault(title, []).append(item)
    click.echo()
    click.echo("  " + _paint(f"⚠ Warnings ({len(warnings)}):", "title"))
    for title, items in groups.items():
        keys = [(title, item) for item in items]
        earlier = {seen[k] for k in keys if k in seen}
        if len(earlier) == 1 and all(k in seen for k in keys):
            click.echo(f"    {_paint(title, 'warn')}: "
                       + _paint(f"same {len(items)} as in `{earlier.pop()}`", "dim"))
            continue
        for key in keys:
            seen.setdefault(key, block_name)
        if len(items) == 1 and not items[0]:
            click.echo(f"    {_paint(title, 'warn')}")
            continue
        click.echo(f"    {_paint(title, 'warn')}:")
        for item in items:
            click.echo(f"      • {item}")


def _run_export_block(block, result, project_dir: Path, publish: bool = False):
    """Executa um bloco EXPORT ja validado: (caminho escrito, SkosResult ou None)."""
    output = Path(block.prop("OUTPUT") or "")
    if not output.is_absolute():
        output = project_dir / output
    generated_at = block.prop("GENERATED_AT")
    linked, template = result.linked_project, result.template
    bib, dataset = result.bibliography, result.dataset

    details = None
    if block.format == "SKOS":
        from synesis.exporters.skos_export import export_skos

        registry = None
        if block.prop("REGISTRY"):
            registry = Path(block.prop("REGISTRY").strip().strip('"'))
            if not registry.is_absolute():
                registry = project_dir / registry
        elif publish:
            raise ValueError("--publish needs REGISTRY in the EXPORT SKOS block (the file of published IRIs)")
        skos = export_skos(linked, template, block, output, registry=registry, publish=publish)
        if skos.errors:
            _print_diagnostics(skos.errors, "ERROR", project_dir)
            _print_diagnostics(skos.warnings, "WARNING", project_dir)
            raise ValueError("SKOS file not written (errors above)")
        details = skos
    elif block.format == "CSV":
        output.mkdir(parents=True, exist_ok=True)
        export_csv(linked, template, output, bib, dataset)
    elif block.format == "OKF":
        output.parent.mkdir(parents=True, exist_ok=True)
        export_okf(linked, output, template, bib, dataset, generated_at=generated_at)
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        if block.format == "JSON":
            export_json(linked, output, template, bib, dataset, generated_at=generated_at)
        elif block.format == "XLS":
            export_xls(linked, template, output, bib, dataset)
        elif block.format == "ALPACA":
            from synesis.semantic.project_blocks import is_alpaca_declared

            if is_alpaca_declared(block):
                from synesis.exporters.alpaca_mapped import export_alpaca_mapped

                export_alpaca_mapped(linked, output, template, block)
            else:
                export_alpaca(linked, output, template, bib)
        else:  # pragma: no cover - formatos validados antes
            raise ValueError(f"format without an exporter: {block.format}")
    return output, details


def _export_okf_cli(linked_project, path: Path, template, bibliography, dataset, generated_at: str | None) -> None:
    """--okf: bundle OKF (experimental). Pasta com conteudo ou data invalida viram erro claro."""
    try:
        count = export_okf(linked_project, path, template, bibliography, dataset, generated_at=generated_at)
    except (FileExistsError, ValueError) as exc:
        click.echo(click.style(f"error: --okf: {exc}", fg="red"), err=True)
        raise SystemExit(1)
    click.echo(f"OKF: {count} file(s) in {path} (experimental, OKF v0.2)")


def _member_label_field(template) -> str | None:
    """Campo SCOPE SOURCE que serve de rotulo humano do membro no links.xlsx.

    Uma tabela de arestas so com bibrefs e chaves estrangeiras exige abrir os
    outros arquivos para ser lida. Escolhe-se o primeiro campo TEXT de SCOPE
    SOURCE que NAO seja a propria chave do link (IDENTIFIES/REFERS TO) — em
    lattes.synt isso da `nome`; em abstracts.synt, `description`. Heuristica
    deliberadamente simples: quando erra, degrada para coluna vazia, nunca
    para dado errado.
    """
    from synesis.ast.nodes import FieldType, Scope

    if template is None:
        return None
    for name, spec in template.field_specs.items():
        if spec.scope != Scope.SOURCE:
            continue
        if getattr(spec, "identifies", None) or getattr(spec, "refers_to", None):
            continue
        if spec.type == FieldType.TEXT:
            return name
    return None


def _sheet_rows(ws) -> list[tuple]:
    """Conteudo de uma worksheet como lista de tuplas (cabecalho incluido)."""
    return [tuple(row) for row in ws.iter_rows(values_only=True)]


def _shares_ontology(project_path: Path) -> bool:
    """True se o .synp declara INCLUDE SHARED ONTOLOGY.

    O `shared` do IncludeNode e a declaracao explicita do autor de que aquela
    ontologia e comum a varios projetos (D13 autoriza o escape de pasta so
    nesse caso). E o sinal correto para fundir as abas de ontologia no
    workbook unificado — sem ele, duas ontologias iguais por coincidencia
    seriam fundidas e a coincidencia viraria contrato silencioso.
    """
    try:
        node, _ = SynesisCompiler(project_path).parse_project()
    except Exception:  # noqa: BLE001 - projeto ja compilou antes; aqui e best-effort
        return False
    return any(
        inc.include_type.upper() == "ONTOLOGY" and getattr(inc, "shared", False)
        for inc in node.includes
    )


def _collapse_identical_sheets(wb, aliases: list[str], bases: tuple[str, ...]) -> list[str]:
    """Funde abas identicas entre TODOS os membros que compartilham ontologia.

    `INCLUDE SHARED ONTOLOGY` faz os membros carregarem o mesmo `.syno`, entao
    `ontologies`/`topics` saem repetidas uma vez por membro — no corpus real
    isso e metade das celulas do arquivo. Fundidas, viram uma aba sem prefixo
    (`ontologies`) valida para todos.

    Duas condicoes, ambas necessarias:
      1. todos os membros declaram INCLUDE SHARED ONTOLOGY — a intencao do
         autor de que a ontologia seja comum;
      2. o conteudo exportado coincide de fato.
    A (1) sozinha nao basta porque a ontologia pode ter sido editada entre
    compilacoes; a (2) sozinha fundiria por coincidencia dois projetos que
    apenas por acaso tem a mesma ontologia. Divergindo, as abas por membro
    permanecem — redundancia visivel e melhor que fusao que esconde diferenca.
    """
    collapsed: list[str] = []
    if len(aliases) < 2:
        return collapsed

    for base in bases:
        names = [f"{alias}_{base}" for alias in aliases]
        if not all(n in wb.sheetnames for n in names):
            continue

        reference = _sheet_rows(wb[names[0]])
        if not all(_sheet_rows(wb[n]) == reference for n in names[1:]):
            continue  # divergem: mantem uma aba por membro

        # Renomeia a primeira para o nome sem prefixo e descarta as demais.
        wb[names[0]].title = base
        for n in names[1:]:
            wb.remove(wb[n])
        collapsed.append(base)

    # As abas fundidas valem para todos os membros, entao nao pertencem ao
    # bloco de nenhum deles: vao para o fim, logo antes de `links` (que a
    # chamadora cria depois). Sem isto ficariam no meio das abas do primeiro
    # membro, sugerindo que sao dele.
    for base in collapsed:
        wb.move_sheet(base, offset=len(wb.sheetnames) - wb.sheetnames.index(base) - 1)

    return collapsed


def _export_unified_workbook(link_result, members, member_results, path: Path) -> list[str]:
    """Um unico .xlsx com as abas de todos os membros, prefixadas por alias.

    Cada membro mantem seu proprio esquema numa aba propria
    (`lattes_sources`, `abstracts_sources`, ...) — nao se tenta fundir colunas
    incompativeis (§6). O que a unificacao resolve e a circulacao (um anexo em
    vez de N) e a ligacao: dentro de um workbook, referencias entre abas sao
    estaveis, ao contrario de vinculos externos entre arquivos, que dependem
    de caminho absoluto e quebram ao mover o arquivo.

    Abas identicas entre todos os membros (tipicamente as da ontologia
    compartilhada) sao fundidas numa so — ver _collapse_identical_sheets.

    A aba `links` fecha o circuito: alem dos bibrefs qualificados, traz o
    rotulo legivel de cada lado como VALOR (nao formula) — legivel por humano e
    por pandas/openpyxl, que nao calculam formulas.

    Returns:
        Nomes das abas fundidas (vazio quando nenhuma coincidiu).
    """
    from synesis.exporters.xls_export import build_xls_workbook

    wb = None
    for m in members:
        res = member_results[m.alias]
        wb = build_xls_workbook(
            res.linked_project, res.template,
            res.bibliography, res.dataset,
            workbook=wb, prefix=m.alias,
        )

    # Candidatas a fusao: abas cujo conteudo deriva da ontologia, nao das
    # anotacoes do membro. `chains`/`code_frequency`/`items`/`sources` sao
    # dados proprios de cada membro e nunca coincidem — nem se tenta.
    # So quando TODOS os membros declaram INCLUDE SHARED ONTOLOGY.
    collapsed: list[str] = []
    if all(_shares_ontology(m.path) for m in members):
        collapsed = _collapse_identical_sheets(
            wb, [m.alias for m in members], ("ontologies", "topics")
        )

    _fill_links_sheet(link_result, members, member_results, wb.create_sheet("links"))
    wb.save(path)
    return collapsed


def _links_rows(link_result, members, member_results):
    """Linhas da tabela de arestas: cabecalho + arestas resolvidas + orfaos."""
    from synesis.exporters._helpers import _get_source_field_value

    label_field = {m.alias: _member_label_field(m.template) for m in members}

    def _label(alias: str, qualified_bibref: str) -> str:
        field = label_field.get(alias)
        res = member_results.get(alias)
        if not field or res is None or res.linked_project is None:
            return ""
        bibref = qualified_bibref.split(":@", 1)[-1]
        source = res.linked_project.sources.get(bibref.lower())
        if source is None:
            source = res.linked_project.sources.get(bibref)
        if source is None:
            return ""
        value = _get_source_field_value(
            source, field, res.template, res.bibliography, res.dataset
        )
        text = "" if value is None else str(value)
        return text[:200]

    yield [
        "entity", "value",
        "from_member", "from_bibref", "from_label",
        "to_member", "to_bibref", "to_label",
    ]
    for e in link_result.edges:
        yield [
            e.entity, e.value,
            e.from_member, e.from_bibref, _label(e.from_member, e.from_bibref),
            e.to_member, e.to_bibref, _label(e.to_member, e.to_bibref),
        ]
    for ent, val, mem in link_result.orphans:
        yield [ent, val, mem, "", "", "(orphan)", "", ""]


def _fill_links_sheet(link_result, members, member_results, ws) -> None:
    """Preenche uma worksheet `links` e ajusta a largura das colunas."""
    for row in _links_rows(link_result, members, member_results):
        ws.append(row)
    for column in ws.columns:
        width = max((len(str(c.value)) for c in column if c.value), default=0)
        ws.column_dimensions[column[0].column_letter].width = min(width + 2, 50)


def _write_links_xlsx(link_result, members, member_results, path: Path) -> None:
    """Escreve links.xlsx: arestas resolvidas + orfaos, com rotulo de cada lado.

    Espelha o links.csv, mas acrescenta as colunas `from_label`/`to_label` —
    sem elas a tabela e uma lista de chaves estrangeiras, ilegivel sem abrir os
    .xlsx dos membros.
    """
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "links"
    _fill_links_sheet(link_result, members, member_results, ws)
    wb.save(path)


def _link_projects(projects: tuple[str, ...], json_path: str | None, csv_dir: str | None, xls_path: str | None, alpaca_path: str | None, strict: bool, stats: bool, force: bool, check_codes: bool = False, *, okf_dir: str | None = None) -> None:
    """Link step: compila N projetos isolados e resolve IDENTIFIES/REFERS TO entre eles.

    Modelo do linker C/C++ (D2): a agregacao e modo de CLI, nunca de LSP. Cada
    membro compila isolado; este passo resolve os simbolos entre unidades.
    """
    import csv as _csv
    import json as _json

    from synesis.semantic.link_step import Member, link_members

    click.echo(click.style(f"SYNESIS v{VERSION}", bold=True) + " — Linking projects.")

    members: list[Member] = []
    member_stats: list[tuple[str, CompilationStats, set]] = []
    member_results: dict[str, object] = {}  # alias -> CompilationResult (para export por membro)
    member_errors = False
    for proj in projects:
        proj_path = Path(proj)
        alias = proj_path.stem
        click.echo(f"  compiling {click.style(alias, bold=True)} …")
        result = SynesisCompiler(proj_path, check_codes=check_codes).compile()
        if result.has_errors():
            member_errors = True
            _print_diagnostics(result.validation_result.errors, "ERROR", proj_path.parent)
            continue
        if result.linked_project is None or result.template is None:
            member_errors = True
            click.echo(click.style(f"error: `{alias}` did not produce a linkable artifact.", fg="red"), err=True)
            continue
        members.append(Member(
            alias=alias,
            template=result.template,
            sources=result.linked_project.sources,
            path=proj_path,
            bibliography=result.bibliography or {},
            dataset=result.dataset or {},
        ))
        # Conjunto de conceitos/codigos deste membro — chave para deduplicar
        # a ontologia compartilhada no agregado (INCLUDE SHARED ONTOLOGY faz
        # membros distintos carregarem os mesmos conceitos).
        concept_keys = set(result.linked_project.ontology_index.keys())
        member_stats.append((alias, result.stats, concept_keys))
        member_results[alias] = result

    if member_errors:
        click.echo(click.style("error: at least one member failed to compile — linking aborted.", fg="red"), err=True)
        raise SystemExit(1)

    # --alpaca ainda nao tem exportador por membro no link step. Avisar em vez
    # de ignorar em silencio — o usuario pedir e nao ver arquivo nenhum e pior
    # que um erro claro. (--xls e exportado por membro mais abaixo, §6.)
    if alpaca_path:
        click.echo(click.style(
            "warning: --alpaca is not yet supported in the linking step (multiple projects) "
            "— no dataset was generated. Export each project separately.",
            fg="yellow",
        ), err=True)

    if okf_dir:
        click.echo(click.style(
            "warning: --okf is not yet supported in the linking step (multiple projects) "
            "— no bundle was generated. Export each project separately.",
            fg="yellow",
        ), err=True)

    link_result = link_members(members)
    vr = link_result.validation

    click.echo("")
    _print_diagnostics(vr.errors, "ERROR")
    _print_diagnostics(vr.warnings, "WARNING")

    n_edges = len(link_result.edges)
    n_orphans = len(link_result.orphans)
    if not vr.has_errors():
        entities = sorted({e.entity for e in link_result.edges})
        ent_part = ", ".join(f"'{e}'" for e in entities) if entities else "none"
        click.echo("")
        click.echo(click.style(f"✓ {len(members)} projects linked.", fg="green") +
                   f" {n_edges} edge(s) resolved [{ent_part}].")
        if n_orphans:
            click.echo(click.style(f"⚠ {n_orphans} orphan REFERS TO value(s) (no matching IDENTIFIES).", fg="yellow"))

        # Rotulos declarados que nao produziram nenhuma aresta. Sem isto o `✓`
        # acima le como sucesso pleno mesmo quando a maior parte da ligacao
        # projetada nao existe (projetos de origem ainda sem dados).
        declared_entities = {row[0] for row in _link_declarations(members)}
        if declared_entities:
            resolved_entities = {e.entity for e in link_result.edges}
            unresolved = sorted(declared_entities - resolved_entities)
            if unresolved:
                labels = ", ".join(f"'{e}'" for e in unresolved)
                click.echo(click.style(
                    f"⚠ {len(unresolved)} of {len(declared_entities)} labels without any edge: {labels}.",
                    fg="yellow",
                ))

        click.echo("")
        _print_link_topology(members)
        click.echo("")
        _print_link_resolution(members, link_result)

        if stats:
            click.echo("")
            _print_link_stats(member_stats, n_edges, n_orphans)

    has_errors = vr.has_errors()
    has_warnings = vr.has_warnings()
    exit_code = 1 if has_errors or (strict and has_warnings) else 0

    if (force or exit_code == 0) and not has_errors:
        if json_path:
            payload = {
                "schema_version": "3.1",
                "kind": "link",
                "members": [m.alias for m in members],
                "entity_owners": link_result.entity_owners,
                "links": {
                    "edges": [
                        {
                            "entity": e.entity,
                            "value": e.value,
                            "from": {"member": e.from_member, "bibref": e.from_bibref},
                            "to": {"member": e.to_member, "bibref": e.to_bibref},
                        }
                        for e in link_result.edges
                    ],
                    "orphans": [
                        {"entity": ent, "value": val, "member": mem}
                        for ent, val, mem in link_result.orphans
                    ],
                },
            }
            Path(json_path).write_text(_json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            click.echo(f"  aggregate JSON v3.1 -> {json_path}")

        if csv_dir:
            out_dir = Path(csv_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            links_csv = out_dir / "links.csv"
            with links_csv.open("w", encoding="utf-8", newline="") as fh:
                w = _csv.writer(fh)
                w.writerow(["entity", "value", "from_member", "from_bibref", "to_member", "to_bibref"])
                for e in link_result.edges:
                    w.writerow([e.entity, e.value, e.from_member, e.from_bibref, e.to_member, e.to_bibref])
                for ent, val, mem in link_result.orphans:
                    w.writerow([ent, val, mem, "", "(orphan)", ""])
            click.echo(f"  links.csv -> {links_csv}")

        if xls_path:
            # §6: tabular POR MEMBRO — os SOURCE FIELDS de membros distintos sao
            # incompativeis, entao nao ha TABELA unica coerente. Dois formatos,
            # escolhidos pela extensao do argumento:
            #   --xls saida.xlsx  -> ARQUIVO unico, abas prefixadas por membro
            #                        (lattes_sources, abstracts_sources, ...)
            #                        + aba links. Um anexo so; permite PROCV
            #                        entre abas sem vinculo externo quebradico.
            #   --xls saida/      -> DIRETORIO: um .xlsx por membro + links.xlsx.
            # Em ambos cada membro mantem seu proprio esquema — o que se unifica
            # e o arquivo, nunca as colunas.
            target = Path(xls_path)
            if target.suffix.lower() in (".xlsx", ".xls"):
                collapsed = _export_unified_workbook(
                    link_result, members, member_results, target
                )
                click.echo(f"  unified workbook -> {target}")
                if collapsed:
                    click.echo(
                        "    shared sheets (identical in every member): "
                        + ", ".join(collapsed)
                    )
            else:
                target.mkdir(parents=True, exist_ok=True)
                for m in members:
                    res = member_results[m.alias]
                    member_dir = target / m.alias
                    member_dir.mkdir(parents=True, exist_ok=True)
                    member_xlsx = member_dir / f"{m.alias}.xlsx"
                    export_xls(
                        res.linked_project, res.template, member_xlsx,
                        res.bibliography, res.dataset,
                    )
                    click.echo(f"  {m.alias}.xlsx -> {member_xlsx}")

                links_xlsx = target / "links.xlsx"
                _write_links_xlsx(link_result, members, member_results, links_xlsx)
                click.echo(f"  links.xlsx -> {links_xlsx}")

    raise SystemExit(exit_code)


@main.command(cls=_SynesisCommand, epilog=_EPILOG_CHECK)
@click.argument("file", type=click.Path(exists=True))
def check(file: str) -> None:
    """Validate the syntax and integrity of a single Synesis file."""
    try:
        parse_file(Path(file))
        click.echo(click.style("OK", fg="green"))
        raise SystemExit(0)
    except SynesisSyntaxError as exc:
        click.echo(_format_syntax_error(exc), err=True)
        raise SystemExit(1)


@main.command(cls=_SynesisCommand, epilog=_EPILOG_VALIDATE_TEMPLATE)
@click.argument("template", type=click.Path(exists=True))
def validate_template(template: str) -> None:
    """Verify the structure and consistency of a template file."""
    try:
        load_template(Path(template))
        click.echo(click.style("OK", fg="green"))
        raise SystemExit(0)
    except (SynesisSyntaxError, TemplateLoadError) as exc:
        click.echo(str(exc), err=True)
        raise SystemExit(1)


@main.command(name="help-field", cls=_SynesisCommand, epilog=_EPILOG_HELP_FIELD)
@click.argument("field_type", required=False)
def help_field(field_type: str | None) -> None:
    """Show which properties a field type accepts, requires or forbids."""
    from synesis.language_info import (
        field_type_names,
        get_field_type_info,
        get_linkage_info,
    )

    if not field_type:
        click.echo("")
        click.echo(click.style("Available field types:", bold=True))
        click.echo("")
        for name in field_type_names():
            click.echo("  " + click.style(name, fg="green"))
        click.echo("")
        click.echo(click.style(
            "Use 'synesis help-field <TYPE>' to see what each one requires and accepts.",
            fg="bright_black",
        ))
        click.echo("")
        return

    info = get_field_type_info(field_type)
    if info is None:
        click.echo(click.style(
            f"error: unknown field type: `{field_type}`", fg="red"), err=True)
        click.echo("Valid types: " + ", ".join(field_type_names()), err=True)
        raise SystemExit(1)

    _print_field_type_help(info, get_linkage_info())


@main.command(name="export-snippets", cls=_SynesisCommand,
              epilog=_EPILOG_EXPORT_SNIPPETS)
@click.option("-o", "--output", type=click.Path(),
              help="Write to this file instead of stdout.")
def export_snippets(output: str | None) -> None:
    """Generate editor snippets (VS Code format) from the language rules."""
    import json as _json

    from synesis.language_info import build_editor_snippets

    payload = _json.dumps(build_editor_snippets(), indent=2, ensure_ascii=False)
    # Cabecalho para que ninguem edite o arquivo a mao: o conteudo e derivado
    # do compilador e qualquer ajuste local se perde na proxima geracao.
    header = (
        "// GENERATED by `synesis export-snippets` — DO NOT EDIT BY HAND.\n"
        f"// Source: synesis {VERSION}, module language_info.\n"
        "// The properties in each snippet are derived from the validator;\n"
        "// to regenerate after a language change, run the command again.\n"
    )
    content = header + payload + "\n"

    if output:
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")
        n = len(build_editor_snippets())
        click.echo(click.style(f"{n} snippets written to {out_path}", fg="green"))
    else:
        click.echo(content, nl=False)


@main.command(cls=_SynesisCommand, epilog=_EPILOG_INIT)
def init() -> None:
    """Create the minimal structure for a new project in the current directory."""
    cwd = Path.cwd()
    project_path = cwd / "project.synp"
    template_path = cwd / "template.synt"
    bibliography_path = cwd / "references.bib"
    annotations_path = cwd / "annotations.syn"
    ontology_path = cwd / "ontology.syno"

    if not project_path.exists():
        project_path.write_text(
            "PROJECT demo\n"
            '    TEMPLATE "template.synt"\n'
            '    INCLUDE BIBLIOGRAPHY "references.bib"\n'
            '    INCLUDE ANNOTATIONS "annotations.syn"\n'
            '    INCLUDE ONTOLOGY "ontology.syno"\n'
            "END PROJECT\n",
            encoding="utf-8",
        )

    if not template_path.exists():
        template_path.write_text(
            "# =================================================================\n"
            "# DATA SOURCES (Interviews, Articles, Field Notes, etc.)\n"
            "# =================================================================\n"
            "\n"
            "SOURCE FIELDS\n"
            "    OPTIONAL description\n"
            "END SOURCE FIELDS\n"
            "\n"
            "FIELD description TYPE TEXT\n"
            "    SCOPE SOURCE\n"
            "    DESCRIPTION General context, summary, or bibliographic details of the data source\n"
            "    GUIDELINES\n"
            "        Summarize the source purpose and context in 1-2 sentences.\n"
            "        Use only information supported by the source.\n"
            "        Do not add analytical interpretation.\n"
            "    END GUIDELINES\n"
            "END FIELD\n"
            "\n"
            "\n"
            "# =================================================================\n"
            "# DATA EXCERPTS & ANALYSIS (Quotes, Memos, and Codes)\n"
            "# =================================================================\n"
            "\n"
            "ITEM FIELDS\n"
            "    REQUIRED citation, note, code\n"
            "END ITEM FIELDS\n"
            "\n"
            "FIELD citation TYPE QUOTATION\n"
            "    SCOPE ITEM\n"
            "    DESCRIPTION Direct quote or selected excerpt from the data source\n"
            "    GUIDELINES\n"
            "        Extract a complete, self-contained excerpt of 1-3 sentences.\n"
            "        Preserve the original wording and punctuation.\n"
            "        Provide enough context for the excerpt to be understood independently.\n"
            "        Do not paraphrase.\n"
            "    END GUIDELINES\n"
            "END FIELD\n"
            "\n"
            "FIELD note TYPE MEMO\n"
            "    SCOPE ITEM\n"
            "    DESCRIPTION Analytical memo recording interpretations, emerging patterns, or causal reasoning\n"
            "    GUIDELINES\n"
            "        Explain the analytical significance of the excerpt in 1-3 sentences.\n"
            "        Identify patterns, mechanisms, or relevant interpretations.\n"
            "        Do not merely restate the citation.\n"
            "        Distinguish textual evidence from your interpretation.\n"
            "    END GUIDELINES\n"
            "END FIELD\n"
            "\n"
            "FIELD code TYPE CODE\n"
            "    SCOPE ITEM\n"
            "    DESCRIPTION Codes or descriptors applied to this specific excerpt (tags)\n"
            "    GUIDELINES\n"
            "        Apply one or more ontology codes directly supported by the excerpt.\n"
            "        Prefer existing codes and avoid redundant synonyms.\n"
            "        Add a new code only for a distinct and analytically relevant concept.\n"
            "        Every code must have a corresponding ONTOLOGY entry.\n"
            "    END GUIDELINES\n"
            "END FIELD\n"
            "\n"
            "\n"
            "# =================================================================\n"
            "# CODEBOOK & THEMES (Coding Framework and Thematic Categories)\n"
            "# =================================================================\n"
            "\n"
            "ONTOLOGY FIELDS\n"
            "    REQUIRED definition, group\n"
            "END ONTOLOGY FIELDS\n"
            "\n"
            "FIELD definition TYPE TEXT\n"
            "    SCOPE ONTOLOGY\n"
            "    DESCRIPTION Clear definition of the code, indicating inclusion/exclusion criteria for when to apply it\n"
            "    GUIDELINES\n"
            "        Define the code in 1-3 sentences.\n"
            "        State when the code should be applied and, when useful, when it should not.\n"
            "        Distinguish it from closely related codes.\n"
            "    END GUIDELINES\n"
            "END FIELD\n"
            "\n"
            "FIELD group TYPE TOPIC\n"
            "    SCOPE ONTOLOGY\n"
            "    DESCRIPTION Broader theme, category, or thematic domain that groups these codes together\n"
            "    GUIDELINES\n"
            "        Assign one broad parent-level thematic category.\n"
            "        Reuse an existing group whenever possible.\n"
            "        Avoid creating a group that applies to only one narrowly defined code.\n"
            "    END GUIDELINES\n"
            "END FIELD\n",
            encoding="utf-8",
        )

    if not bibliography_path.exists():
        bibliography_path.write_text(
            "@article{smith2024,\n"
            "    author = {Smith, Jane},\n"
            "    title = {Understanding Community Resilience},\n"
            "    journal = {Journal of Social Research},\n"
            "    year = {2024},\n"
            "    volume = {12},\n"
            "    pages = {45--67}\n"
            "}\n",
            encoding="utf-8",
        )

    if not annotations_path.exists():
        annotations_path.write_text(
            "SOURCE @smith2024\n"
            "    description: Qualitative study on community resilience strategies in urban contexts.\n"
            "END SOURCE\n"
            "\n"
            "ITEM @smith2024\n"
            "    citation: \"People here look out for each other. When the flood came, nobody waited\n"
            "        for official help — neighbors just organized themselves.\"\n"
            "\n"
            "    note: Participant describes spontaneous collective action as a primary resilience\n"
            "        mechanism, bypassing formal institutions. Suggests strong bonding social capital.\n"
            "\n"
            "    code: Social_Cohesion, Collective_Action\n"
            "END ITEM\n",
            encoding="utf-8",
        )

    if not ontology_path.exists():
        ontology_path.write_text(
            "ONTOLOGY Social_Cohesion\n"
            "    definition: The degree to which community members trust, support, and cooperate\n"
            "        with one another. Applies when participants describe solidarity, mutual aid,\n"
            "        or a shared sense of belonging.\n"
            "    group: Community_Resilience\n"
            "END ONTOLOGY\n"
            "\n"
            "ONTOLOGY Collective_Action\n"
            "    definition: Coordinated efforts by community members to address shared challenges\n"
            "        without formal institutional direction. Applies when groups self-organize in\n"
            "        response to a problem or crisis.\n"
            "    group: Community_Resilience\n"
            "END ONTOLOGY\n",
            encoding="utf-8",
        )

    click.echo(click.style("Basic project initialized.", fg="green"))


#: A partir de quantas repeticoes da MESMA mensagem o bloco e colapsado. Abaixo
#: disso, listar tudo e mais util que resumir: o pesquisador ve cada local.
_REPEAT_COLLAPSE_THRESHOLD = 4

#: Quantos locais sao exibidos antes do "... e mais N".
_REPEAT_LOCATIONS_SHOWN = 3


class _DiagnosticsReport:
    """`--diagnostics-json`: every diagnostic as JSON, written on every exit path.

    Machine-readable twin of the terminal output, for tools that must show the
    problems (dashboards, CI, the Claude skill). It is written even when the
    project has errors or `--strict` blocks the exports, and never raises: a
    failure to write the report must not change the compiler's exit code.
    Paths are relative to the project folder.
    """

    FORMAT = "synesis-diagnostics"
    VERSION = 1

    def __init__(self, path: str | None, project_path: Path) -> None:
        self.path = Path(path) if path else None
        self.project_path = project_path
        self.base = project_path.resolve().parent

    def _rel(self, file) -> str | None:
        if file is None:
            return None
        try:
            return Path(file).resolve().relative_to(self.base).as_posix()
        except (ValueError, OSError):
            pass
        # Fora da pasta do projeto (INCLUDE SHARED ONTOLOGY): caminho relativo com `..`,
        # ou absoluto se em outro disco. Antes ficava so o nome, e um homonimo dentro do
        # projeto levava a ferramenta ao arquivo errado.
        try:
            import os

            return Path(os.path.relpath(Path(file).resolve(), self.base)).as_posix()
        except (ValueError, OSError):
            return Path(file).resolve().as_posix()

    def _record(self, err, severity: str) -> dict:
        loc = getattr(err, "location", None)
        try:
            message = err.to_diagnostic()
        except Exception:
            message = str(err)
        return {
            "severity": severity,
            "code": type(err).__name__,
            "file": self._rel(getattr(loc, "file", None)) if loc else None,
            "line": getattr(loc, "line", None) if loc else None,
            "column": getattr(loc, "column", None) if loc else None,
            "message": message,
        }

    def _dump(self, records: list, exit_code: int) -> None:
        if self.path is None:
            return
        import json

        records.sort(key=lambda r: (r["file"] or "", r["line"] or 0, r["column"] or 0, r["code"]))
        counts = {s: sum(1 for r in records if r["severity"] == s) for s in ("error", "warning", "info")}
        payload = {
            "format": self.FORMAT,
            "version": self.VERSION,
            "synesis": VERSION,
            "project": self.project_path.name,
            "exit_code": exit_code,
            "errors": counts["error"],
            "warnings": counts["warning"],
            "info": counts["info"],
            "diagnostics": records,
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2, sort_keys=True)
                fh.write("\n")
        except OSError as exc:
            click.echo(click.style(f"warning: could not write --diagnostics-json: {exc}", fg="yellow"), err=True)

    def write(self, validation_result, exit_code: int) -> None:
        records = [self._record(e, sev) for sev, errs in (
            ("error", validation_result.errors),
            ("warning", validation_result.warnings),
            ("info", validation_result.info),
        ) for e in errs]
        self._dump(records, exit_code)

    def write_failure(self, code: str, message: str, location) -> None:
        self._dump([{
            "severity": "error",
            "code": code,
            "file": self._rel(getattr(location, "file", None)) if location else None,
            "line": getattr(location, "line", None) if location else None,
            "column": getattr(location, "column", None) if location else None,
            "message": message,
        }], exit_code=1)


def _print_diagnostics(errors: Iterable, severity_label: str, base_dir: Path | None = None) -> None:
    """Imprime diagnosticos, colapsando mensagens identicas repetidas.

    Um defeito sistematico (ex.: todo um `.syno` gravado na forma errada) produz
    centenas de linhas identicas que rolam o terminal e escondem os demais
    diagnosticos. Mensagens iguais sao agrupadas com a contagem e uma amostra de
    locais — mesmo principio ja adotado em `ValidationResult._to_diagnostics_compact`,
    que agrupa `UndefinedCode` por codigo.

    Mensagens que se repetem pouco continuam listadas uma a uma: resumir cedo
    demais esconderia informacao util.
    """
    label_color = {"ERROR": "red", "WARNING": "yellow", "INFO": "cyan"}.get(severity_label, "yellow")

    def _fmt_location(loc) -> str:
        try:
            rel = Path(loc.file).relative_to(base_dir) if base_dir else Path(loc.file)
        except ValueError:
            rel = Path(loc.file).name
        return f"{rel}:{loc.line}:{loc.column}"

    formatted = [
        (_fmt_location(err.location), err.to_cli_line())
        for err in errors
    ]
    if not formatted:
        return

    # Agrupa por mensagem; dict preserva a ordem de primeira aparicao.
    by_message: dict[str, list[str]] = {}
    for loc_str, msg in formatted:
        by_message.setdefault(msg, []).append(loc_str)

    # A primeira coluna acomoda o que sera de fato impresso: o local, nas
    # mensagens listadas uma a uma, ou o contador ("45x"), nas colapsadas.
    printed_labels: list[str] = []
    for locs in by_message.values():
        if len(locs) < _REPEAT_COLLAPSE_THRESHOLD:
            printed_labels.extend(locs)
        else:
            printed_labels.append(f"{len(locs)}x")
    col_width = max(len(label) for label in printed_labels) + 2
    label_part = click.style(f"[{severity_label}]", fg=label_color, bold=True)
    indent = " " * (col_width + len(f"[{severity_label}]") + 2)

    for msg, locations in by_message.items():
        if len(locations) < _REPEAT_COLLAPSE_THRESHOLD:
            for loc_str in locations:
                loc_part = click.style(loc_str.ljust(col_width), fg="cyan")
                click.echo(f"{loc_part}{label_part}  {msg}", err=True)
            continue

        # Bloco colapsado: contagem + amostra de locais.
        count_part = click.style(f"{len(locations)}x".ljust(col_width), fg="cyan", bold=True)
        click.echo(f"{count_part}{label_part}  {msg}", err=True)

        shown = locations[:_REPEAT_LOCATIONS_SHOWN]
        remaining = len(locations) - len(shown)
        sample = ", ".join(shown)
        if remaining:
            sample += f", ... and {remaining} more"
        click.echo(click.style(f"{indent}at {sample}", fg="cyan"), err=True)


def _active_codes(linked) -> int:
    """Conceitos citados nas anotacoes (CODE e CHAIN), pela identidade resolvida (USE)."""
    from synesis.semantic.hierarchy import used_concept_keys

    return len(used_concept_keys(linked))


def _artifact_profiles(linked, template) -> list:
    """Perfil de cada artefato EXPORT SKOS do projeto, como `synesis export` o gera."""
    from synesis.exporters.skos_export import build_skos
    from synesis.semantic.project_blocks import export_block_errors

    out = []
    for block in getattr(linked.project, "exports", None) or []:
        if block.format != "SKOS":
            continue
        if export_block_errors(block, template):
            out.append(f"{block.label}: not generated (block errors; see synesis export)")
            continue
        result = build_skos(linked, template, block)
        if result.errors:
            out.append(f"{block.label}: not generated ({len(result.errors)} error(s); see synesis export)")
        else:
            out.append(f"{block.label}: {result.report['profile']}")
    return out


def _print_stats(stats, linked=None) -> None:
    """Compilation Summary: entradas do modelo organizador (blocos ONTOLOGY)
    separadas em conceitos e preteridos (USE); codigos ativos = citados."""
    aliases = len(getattr(linked, "aliases", None) or {}) if linked is not None else 0
    concepts = stats.ontology_count - aliases
    detail = f"({concepts:,} concept{'s' if concepts != 1 else ''}"
    detail += f", {aliases:,} alias{'es' if aliases != 1 else ''})" if aliases else ")"
    rows = [
        ("Sources",       stats.source_count, ""),
        ("Items",         stats.item_count, ""),
        ("Model entries", stats.ontology_count, detail),
    ]
    if linked is not None:
        rows.append(("Active codes", _active_codes(linked), ""))
    rows.append(("Chains", stats.chain_count, ""))
    label_width = max(len(label) for label, _, _ in rows)
    num_width = max(len(f"{n:,}") for _, n, _ in rows)

    click.echo(_paint("Compilation Summary:", "title"))
    for label, n, extra in rows:
        line = f"  {label:<{label_width}}  " + _paint(f"{n:>{num_width},}", "total")
        click.echo(line + (f"  {_paint(extra, 'dim')}" if extra else ""))


def _print_profile(lines) -> None:
    """Structural Profile: linhas `Rotulo: valor` alinhadas; a nota no fim, quebrada."""
    import textwrap

    note = [line for line in lines if line.startswith("Note:")]
    rows = [line.split(": ", 1) for line in lines if not line.startswith("Note:")]
    width = max((len(label) for label, _ in rows), default=0) + 1
    click.echo(_paint("Structural Profile:", "title"))
    for label, value in rows:
        # Perfis (modelo organizador, artefatos) em ciano; contagens em negrito.
        role = ("ok" if "✓" in value else "value"
                if ("Terminological:" in value or value.startswith("none")) else "total")
        click.echo(f"  {(label + ':'):<{width}}  {_paint(value, role)}")
    for text in note:
        click.echo("")
        for wrapped in textwrap.wrap(text, width=76):
            click.echo(f"  {_paint(wrapped, 'dim')}")


#: Ordem de exibicao das propriedades — as especificas de tipo primeiro, as
#: universais depois. Nomes fora da lista vao para o fim.
_PROPERTY_DISPLAY_ORDER = (
    "ARITY", "FORMAT", "RELATIONS", "VALUES",
    "DESCRIPTION", "GUIDELINES", "CONTEXT FROM DATASET",
)


def _print_field_type_help(info, linkage_by_scope) -> None:
    """Renderiza `synesis help-field <TIPO>`.

    Todo o conteudo vem de `language_info` (derivado do compilador por
    sondagem) — esta funcao so decide ordem, cor, rotulos e espacamento.

    Publico-alvo e o pesquisador qualitativo, nao o programador: por isso o
    codigo de erro sai contextualizado ("erro E047 se ausente") em vez de
    solto numa coluna, e os rotulos evitam abreviacao tecnica.
    """
    def _rank(prop) -> int:
        try:
            return _PROPERTY_DISPLAY_ORDER.index(prop.name)
        except ValueError:
            return len(_PROPERTY_DISPLAY_ORDER)

    click.echo("")
    click.echo(
        _safe_glyph("\U0001f4e6 ", "")
        + click.style(f"FIELD TYPE {info.name}", fg="green", bold=True)
    )

    def _section(icon: str, title: str, items, color: str,
                 marker: str, condition: str) -> None:
        if not items:
            return
        ordered = sorted(items, key=_rank)
        # Alinha o codigo de erro apenas entre os itens que o possuem; sem
        # isso, linhas sem codigo ficariam com espacos sobrando a direita.
        width = max((len(p.name) for p in ordered if p.error_code), default=0)
        click.echo("")
        click.echo("  " + _safe_glyph(icon + " ", "") + click.style(title, bold=True))
        for prop in ordered:
            if prop.error_code:
                short = prop.error_code.replace("SYNESIS_", "")
                tail = click.style(f"   (error {short} {condition})", fg="bright_black")
                name = prop.name.ljust(width)
            else:
                tail = ""
                name = prop.name
            click.echo(f"    {click.style(marker, fg=color)} {name}{tail}")

    _section("\U0001f4cc", "REQUIRED PROPERTIES",
             info.required, "yellow", "*", "if missing")
    _section("✨", "OPTIONAL PROPERTIES",
             info.allowed, "green", "+", "")
    _section("\U0001f6ab", "NOT APPLICABLE TO THIS TYPE",
             info.forbidden, "red", "-", "if declared")

    # Texto didatico do proprio compilador — a mesma prosa que o pesquisador
    # veria ao errar. Reaproveitar garante que ajuda e diagnostico nunca
    # divirjam.
    for prop in sorted(info.required, key=_rank):
        if not prop.explanation:
            continue
        click.echo("")
        click.echo(
            "  " + _safe_glyph("\U0001f4a1 ", "")
            + click.style(f"WHY IS {prop.name} REQUIRED?", bold=True)
        )
        for line in prop.explanation.splitlines():
            click.echo("    " + click.style(line.strip(), fg="bright_black"))

    scopes_allowing_linkage = [
        scope for scope, props in linkage_by_scope.items()
        if all(p.requirement.value == "allowed" for p in props)
    ]
    if scopes_allowing_linkage:
        click.echo("")
        click.echo(
            "  " + _safe_glyph("\U0001f517 ", "")
            + click.style("LINKING BETWEEN PROJECTS", bold=True)
        )
        click.echo(
            "    " + click.style(
                "IDENTIFIES / REFERS TO: only in SCOPE "
                + ", ".join(scopes_allowing_linkage),
                fg="bright_black",
            )
        )
    click.echo("")


def _safe_glyph(preferred: str, fallback: str) -> str:
    """Retorna `preferred` se o stdout atual conseguir codifica-lo.

    Terminais legados (cp437/cp1252 no Windows) nao aceitam box-drawing e
    quebrariam a saida com UnicodeEncodeError.
    """
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        preferred.encode(encoding)
    except (UnicodeEncodeError, LookupError):
        return fallback
    return preferred


def _link_declarations(members) -> list[tuple[str, str, str, str, str]]:
    """Extrai as ligacoes DECLARADAS nos templates dos membros.

    Retorna tuplas (entity, owner_alias, owner_field, ref_alias, ref_field),
    uma por par IDENTIFIES/REFERS TO, ordenadas por entidade e projeto.

    Deriva dos TEMPLATES, nao do LinkResult: uma referencia declarada aparece
    aqui mesmo que nao resolva nenhuma aresta (projeto sem dados ainda). E o
    mapa de estrutura, nao de estado — ver Secao 1 vs Secao 2 na saida.

    `owner_alias` fica vazio quando nenhum membro declara IDENTIFIES para a
    entidade: e a falha estrutural que a tabela torna visivel (coluna vazia).
    """
    owners: dict[str, tuple[str, str]] = {}       # entity -> (alias, field)
    refs: list[tuple[str, str, str]] = []          # (entity, alias, field)
    for m in members:
        for fname, spec in m.template.field_specs.items():
            if getattr(spec, "identifies", None):
                owners.setdefault(spec.identifies, (m.alias, fname))
            if getattr(spec, "refers_to", None):
                refs.append((spec.refers_to, m.alias, fname))

    rows: list[tuple[str, str, str, str, str]] = []
    for entity, ref_alias, ref_field in refs:
        owner_alias, owner_field = owners.get(entity, ("", ""))
        rows.append((entity, owner_alias, owner_field, ref_alias, ref_field))
    rows.sort(key=lambda r: (r[0], r[3], r[4]))
    return rows


def _print_link_topology(members) -> None:
    """Secao 1 — ESTRUTURA: como os projetos se ligam (sem numeros).

    IDENTIFIES e REFERS TO sao propriedades de um FIELD, e o que vem depois
    delas e o rotulo da entidade — nunca um projeto. Por isso a keyword vira
    cabecalho de GRUPO sobre o par (PROJETO, CAMPO), em vez de nome de coluna:
    nomear uma coluna `IDENTIFIES` com um projeto embaixo inverteria a relacao
    que o template expressa.
    """
    rows = _link_declarations(members)
    if not rows:
        return

    # Placeholders de entidade sem IDENTIFIES entram no calculo de largura:
    # '(nenhum)' e mais longo que muitos nomes de projeto e desalinharia a
    # tabela se so os valores reais fossem medidos.
    no_owner, no_field = "(none)", "-"
    display = [
        (
            entity,
            owner_alias or no_owner,
            owner_field or no_field,
            ref_alias,
            ref_field,
        )
        for entity, owner_alias, owner_field, ref_alias, ref_field in rows
    ]

    headers = ("ENTITY", "PROJECT", "FIELD", "PROJECT", "FIELD")
    widths = [
        max(len(headers[i]), max(len(r[i]) for r in display))
        for i in range(5)
    ]

    click.echo(click.style("Links between projects:", bold=True))
    click.echo("")

    # Cabecalho de grupo: a regua tambem separa cabecalho de dados, dispensando
    # uma linha divisoria propria. Degrada para '-' em terminal que nao aceite
    # o box-drawing (mesma limitacao dos glifos ✓/⚠ ja usados na saida).
    rule = _safe_glyph("─", "-")
    g_ident = widths[1] + widths[2] + 2
    g_refs = widths[3] + widths[4] + 2
    click.echo(
        "  " + " " * widths[0] + "  "
        + click.style("IDENTIFIES".center(g_ident, rule), fg="yellow", bold=True)
        + "  "
        + click.style("REFERS TO".center(g_refs, rule), fg="yellow", bold=True)
    )
    click.echo(
        "  " + "  ".join(
            click.style(h.ljust(widths[i]), bold=True) for i, h in enumerate(headers)
        ).rstrip()
    )

    colors = ["yellow", "cyan", None, "cyan", None]
    previous_entity = None
    for row in display:
        entity = row[0]
        # Entidade sem IDENTIFIES declarado: nenhum REFERS TO dela resolvera.
        orphan_label = row[1] == no_owner
        cells_raw = ["" if entity == previous_entity else entity, *row[1:]]
        previous_entity = entity
        cells = []
        for i, raw in enumerate(cells_raw):
            color = "red" if (orphan_label and i in (1, 2)) else colors[i]
            padded = raw.ljust(widths[i])
            cells.append(click.style(padded, fg=color) if color else padded)
        click.echo("  " + "  ".join(cells).rstrip())


def _print_link_resolution(members, link_result) -> None:
    """Secao 2 — ESTADO: quanto cada ligacao resolveu (numeros).

    Separada da topologia porque responde outra pergunta e muda por outro
    motivo: a estrutura muda quando alguem edita um .synt; a resolucao muda a
    cada coleta. `orphans` do LinkResult nao guarda o campo de origem, entao a
    agregacao usa (entity, member) — chave suficiente porque um mesmo projeto
    nao declara dois REFERS TO para a mesma entidade.
    """
    rows = _link_declarations(members)
    if not rows:
        return

    edges: dict[tuple[str, str], int] = {}
    for e in link_result.edges:
        edges[(e.entity, e.from_member)] = edges.get((e.entity, e.from_member), 0) + 1
    orphans: dict[tuple[str, str], int] = {}
    for entity, _value, member in link_result.orphans:
        orphans[(entity, member)] = orphans.get((entity, member), 0) + 1

    empty_projects = [m.alias for m in members if not m.sources]

    origins = [f"{ref_alias} ({ref_field})" for _e, _oa, _of, ref_alias, ref_field in rows]
    entities = [r[0] for r in rows]
    w_origin = max(len(o) for o in origins)
    w_entity = max(len(e) for e in entities)

    click.echo(click.style("Link resolution:", bold=True))
    click.echo("")
    for (entity, _oa, _of, ref_alias, ref_field), origin in zip(rows, origins):
        n_edges = edges.get((entity, ref_alias), 0)
        n_orphans = orphans.get((entity, ref_alias), 0)
        if n_edges or n_orphans:
            status = click.style(f"{n_edges:>3d} resolved", fg="green")
            if n_orphans:
                total = n_edges + n_orphans
                status += (
                    click.style(f"   {n_orphans:>2d} orphans", fg="yellow")
                    + f"  ({100 * n_edges / total:.0f}%)"
                )
        elif ref_alias in empty_projects:
            # Distingue "ainda nao coletou" de "coletou e nada casou": um zero
            # cru trataria as duas como falha.
            status = "awaiting collection"
        else:
            status = f"{0:>3d} resolved"
        # Padding calculado sobre o texto sem cor: click.style acrescenta
        # escapes ANSI que quebrariam um ljust() aplicado depois.
        padding = " " * (w_origin - len(f"{ref_alias} ({ref_field})"))
        click.echo(
            "  " + click.style(ref_alias, fg="cyan") + f" ({ref_field})" + padding
            + "  ->  " + click.style(entity.ljust(w_entity), fg="yellow")
            + "   " + status
        )

    if empty_projects:
        click.echo("")
        click.echo(
            "  Projects without SOURCEs: "
            + click.style(", ".join(empty_projects), fg="red")
            + "  (no edge can resolve)"
        )


def _print_link_stats(
    member_stats: list[tuple[str, CompilationStats, set]], n_edges: int, n_orphans: int
) -> None:
    """Estatisticas do passo de linkagem: por membro + ontologia + agregado.

    Sources/Items/Chains sao PROPRIOS de cada membro -> soma simples e tabela
    por projeto. Ja a ontologia e tipicamente compartilhada (INCLUDE SHARED
    ONTOLOGY): repeti-la em cada linha da tabela seria a mesma contagem
    impressa N vezes, sem informacao nova. Por isso ela sai da tabela e vira um
    bloco proprio, deduplicado pela uniao dos conjuntos de conceitos.
    """
    own_fields = [
        ("SOURCES", "source_count"),
        ("ITEMS",   "item_count"),
        ("CHAINS",  "chain_count"),
    ]

    # --- Tabela por membro: colunas alinhadas a direita (numeros comparaveis) ---
    headers = ("PROJECT", *(label for label, _ in own_fields))
    body = [
        (alias, *(f"{getattr(s, attr):,}" for _label, attr in own_fields))
        for alias, s, _keys in member_stats
    ]
    totals = tuple(
        f"{sum(getattr(s, attr) for _a, s, _k in member_stats):,}"
        for _label, attr in own_fields
    )
    widths = [
        max(len(headers[i]), len("TOTAL") if i == 0 else len(totals[i - 1]),
            max(len(r[i]) for r in body))
        for i in range(len(headers))
    ]

    click.echo(click.style("Per-member statistics:", bold=True))
    click.echo("")
    click.echo(
        "  " + click.style(headers[0].ljust(widths[0]), bold=True) + "  "
        + "  ".join(click.style(headers[i].rjust(widths[i]), bold=True)
                    for i in range(1, len(headers)))
    )
    for row in body:
        # Projeto ainda sem SOURCEs: linha inteira em cinza — os zeros sao
        # ausencia de coleta, nao resultado de compilacao.
        dim = row[1] == "0"
        click.echo(
            "  " + click.style(row[0].ljust(widths[0]), fg="bright_black" if dim else "cyan")
            + "  " + "  ".join(
                click.style(row[i].rjust(widths[i]), fg="bright_black") if dim
                else row[i].rjust(widths[i])
                for i in range(1, len(headers))
            )
        )
    rule = _safe_glyph("─", "-")
    click.echo(
        "  " + click.style(rule * widths[0], fg="bright_black") + "  "
        + "  ".join(click.style(rule * widths[i], fg="bright_black")
                    for i in range(1, len(headers)))
    )
    click.echo(
        "  " + click.style("TOTAL".ljust(widths[0]), bold=True) + "  "
        + "  ".join(click.style(totals[i - 1].rjust(widths[i]), bold=True)
                    for i in range(1, len(headers)))
    )

    # --- Ontologia: uniao deduplicada dos conceitos de todos os membros ---
    all_concepts: set = set()
    for _alias, _s, keys in member_stats:
        all_concepts |= keys
    unique_ontology = len(all_concepts)
    summed_ontology = sum(s.ontology_count for _a, s, _k in member_stats)
    shared = summed_ontology > unique_ontology  # ha sobreposicao entre membros

    if unique_ontology or summed_ontology:
        click.echo("")
        click.echo(click.style(
            "Shared organizing model:" if shared else "Organizing model:", bold=True))
        click.echo("")
        n_members = len(member_stats)
        if shared:
            detail = f"identical in the {n_members} projects"
            suffix = click.style("  (INCLUDE SHARED ONTOLOGY)", fg="bright_black")
        else:
            detail = f"in {n_members} project(s)"
            suffix = ""
        # Nao ha caso a reportar de blocos != conceitos: conceito duplicado
        # (mesmo diferindo so em caixa) e erro duro E068, detectado inclusive
        # entre arquivos, e aborta a compilacao antes de chegar aqui.
        click.echo(
            f"  {unique_ontology:,}"
            + f" concepts, {detail}" + suffix
        )

    rows: list[tuple[str, int]] = [
        (label.capitalize(), sum(getattr(s, attr) for _a, s, _k in member_stats))
        for label, attr in own_fields
    ]
    rows.append(("Shared organizing model" if shared else "Organizing model", unique_ontology))
    rows.append(("Edges", n_edges))
    rows.append(("Orphans", n_orphans))

    label_width = max(len(label) for label, _ in rows)
    num_width = max(len(f"{n:,}") for _, n in rows)

    click.echo("")
    click.echo(click.style("Aggregate statistics (link step):", bold=True))
    for label, n in rows:
        formatted_n = f"{n:,}"
        click.echo(f"  {label:<{label_width}}  {formatted_n:>{num_width}}")


def _format_syntax_error(error: SynesisSyntaxError) -> str:
    return f"{error.location}: [ERROR] {error.message}"


if __name__ == "__main__":
    main()
