# Synesis

![Synesis: connect knowledge and computation. Knowledge sources (interviews, documents, articles, records) pass through Synesis (represent, validate, integrate) to target systems (graphs, ontologies, AI agents, data).](https://raw.githubusercontent.com/synesis-lang/synesis/main/.github/assets/synesis-banner.png)

Synesis is an open declarative language for knowledge produced by people or by AI. You declare
your project's rules: fields, relations, constraints and the guidelines of your method. The
compiler checks every representation against them and produces traceable structures for analysis,
graphs and AI applications.

[![PyPI version](https://img.shields.io/pypi/v/synesis)](https://pypi.org/project/synesis/)
[![Python 3.10+](https://img.shields.io/pypi/pyversions/synesis)](https://pypi.org/project/synesis/)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3%20%2B%20exception-blue.svg)](https://github.com/synesis-lang/synesis/blob/main/LICENSE)

[Website](https://synesis-lang.org) · [Documentation](https://synesis-lang.org/en/) ·
[Get started](https://synesis-lang.org/en/tutorials/getting-started.html) ·
[Install the assistant](https://github.com/synesis-lang/synesis-skill)

Synesis sits between natural-language knowledge and the systems that compute with it. AI
interprets; Synesis structures and validates; the result stays traceable to its source and
independent of the model, the database or the platform that produced or stores it.

---

## Applied in research projects at three universities

Public dashboards built on Synesis knowledge bases. Every statement traces back to its source.

| Project | Institution | Domain |
|---|---|---|
| [Face85](https://face85-web.srv1940185.hstgr.cloud) | Universidade Federal de Minas Gerais (UFMG) | Knowledge base of the Face85 project, at FACE/UFMG |
| [Digital fraud](https://onto-dash.daurora.inf.ufg.br/) | Universidade Federal de Goiás (UFG) | Literature on phishing and digital fraud, organized into concepts and relations |
| [Social Acceptance](https://social-acceptance.srv1940185.hstgr.cloud) | Universidade de São Paulo (USP) | Social acceptance of energy-transition technologies, with empirical evidence |

More example projects (education, sociology, theology) in
[case-studies](https://github.com/synesis-lang/case-studies).

---

## Why Synesis?

Scientific articles, legislation, technical documents and historical records form a vast
heritage, almost all of it in natural language. AI has expanded our ability to access, interpret
and produce it. But an interpretation is not, by itself, persistent, standardized or verifiable.

What remains open is preserving the link to the sources, making conceptual structures explicit,
establishing semantic relations and integrating knowledge produced in different contexts.
Retrieving information is not enough: it must be structured so that it can be examined,
reviewed, shared and reused.

Instead of tying knowledge to a platform, Synesis represents it in plain-text files: an
independent, declarative and configurable structure that people, models and programs can all read.

1. **Define the structure.** Categories, relation types, fields, constraints and guidelines. Each
   domain defines its own representation model.
2. **Structure the knowledge.** Turn content into explicit representations, preserving sources
   and contexts. Experts, AI models, or both.
3. **Compile and validate.** The compiler checks structural conformity, referential integrity
   and the project's constraints before failures spread.
4. **Integrate and explore.** Graphs, ontologies, AI agents, analytical environments. One
   knowledge base, many ways to explore it.

---

## From excerpt to traceable output

An excerpt from a (fictional) interview, annotated in `annotations.syn`:

```synesis
SOURCE @interview_john2026
END SOURCE

ITEM @interview_john2026
    quote: "The upfront cost is prohibitive for our scale of operation"
    memo: The interviewee presents an economic barrier to AI adoption
    code: cost, ai_adoption
    chain: cost -> INHIBITS -> ai_adoption
END ITEM
```

The compiler checks that `@interview_john2026` exists in the bibliography, that `cost` and
`ai_adoption` exist in the ontology and that `INHIBITS` is a declared relation. Then every
output keeps the trail back to the source (an excerpt of the compiled JSON):

```json
{ "from": "cost",
  "relation": "INHIBITS",
  "to": "ai_adoption",
  "source_item": "interview_john2026_item0001",
  "location": { "file": "annotations.syn", "line": 8, "column": 5 } }
```

The same project becomes an Excel workbook, a SKOS vocabulary, a graph or a fine-tuning dataset,
each row or edge carrying the same trail. The example comes from the
[getting-started tutorial](https://synesis-lang.org/en/tutorials/getting-started.html).

---

## Quick start

**With the assistant.** Say what you want to study, in your own language: the assistant installs
the tools, builds the template with you, codes the sources, checks that every excerpt exists in
its source and opens the project in reading pages. It runs in
[OpenCode Desktop](https://synesis-lang.org/en/tutorials/synesis_opencode.html) (any model,
local included) or in [Claude](https://synesis-lang.org/en/tutorials/synesis_claude_desktop.html).
See [synesis-skill](https://github.com/synesis-lang/synesis-skill).

**By hand.**

```bash
pip install synesis
synesis init                                   # a small example project that compiles
synesis compile project.synp --json out.json --xls out.xlsx
```

Requires Python 3.10+. A complete minimal project is shown [below](#a-complete-example), and the
[getting-started tutorial](https://synesis-lang.org/en/tutorials/getting-started.html) walks
through one.

---

## Agents don't just query. They run the pipeline.

**Probabilistic interpretation. Deterministic validation.** The compiler, the coder and the
assistant are designed to be driven by AI agents with fine-grained control: each module declares
what it accepts, what it returns and when it fails, in formats a machine reads without guessing.
The agent interprets and proposes; conformity is decided by the project's rules.

| | |
|---|---|
| **MCP** | Agents run batch extractions through `synesis-coder mcp`, with a spending cap you set; `synesis-graph` serves the graph to MCP clients. |
| **JSON schemas** | The coder's outputs and errors have published schemas (`synesis-coder schema`). |
| **Structured diagnostics** | `synesis compile --diagnostics-json` writes errors and warnings with a code, a location and, when there is one, a suggested fix: ready for automated correction loops. |
| **Agent collaboration** | An agent can answer in place of the model, through a file queue. |
| **The assistant** | [synesis-skill](https://github.com/synesis-lang/synesis-skill) guides a project step by step and organizes human review. |

A researcher does not need to write Synesis by hand: they can work on the method, the
structures and the review of interpretations, while the language remains the shared, checkable
record between people, agents and programs.

---

## The method lives in the template, not in the language

Synesis does not impose a theory, a methodology or an ontology. Each project declares in its
template (`.synt`) the fields, relations, constraints and interpretation guidelines its method
requires. The core stays the same; what you declare changes.

Templates combine structure, constraints and interpretive guidelines (`GUIDELINES`, read by human
annotators and by AI models alike). It is this combination, validated by a compiler, that sets
Synesis apart from stand-alone prompts, JSON schemas or ontologies used in isolation, and it
coexists with them. Classic qualitative analysis, from sources to coding, relations and ontology,
works end to end today; Grounded Theory and other traditions are practiced by declaring their
fields, relations and guidelines.

---

## One representation, many outputs

One compilation produces the artifacts you ask for. A project with errors writes nothing
(unless you force it), so no output is built on a broken representation.

| Output | For |
|---|---|
| JSON | applications and agents |
| CSV, Excel | analysis; every row carries its source file and line |
| Alpaca and enriched Alpaca (JSONL) | fine-tuning language models |
| SKOS (Turtle) | controlled vocabularies and knowledge organization systems |
| OKF | a folder of Markdown files an agent reads by browsing (experimental) |
| Graph databases | Neo4j and ArcadeDB, through [synesis-graph](https://github.com/synesis-lang/synesis-graph) |
| Python | `pandas` DataFrames and dictionaries, in memory |

---

## Language and compiler

### Five file types separate sources, rules and knowledge

| Extension | Holds |
|---|---|
| `.bib` | Sources: the documentary origins (standard BibTeX) |
| `.synt` | Template: fields, relations, constraints and the method's guidelines |
| `.syn` | Representations: evidence, interpretations and relations |
| `.syno` | Ontologies: concepts and their properties |
| `.synp` | Project: coordinates the components of a knowledge base |

### What the compiler checks

- **Sources.** Every annotation points to a BibTeX reference; each `@key` is checked against the bibliography.
- **Templates.** Field types (`QUOTATION`, `MEMO`, `CODE`, `CHAIN`, `TEXT`, `SCALE`, `TOPIC`...), rules
  (`REQUIRED`, `OPTIONAL`, `FORBIDDEN`) and constraints (`ARITY`, `BUNDLE`, `VALUES`). The template is
  the contract between the researcher and the compiler.
- **Ontologies.** Every code must exist in the declared ontology: typos and orphaned concepts are
  caught at the source, before any output exists.
- **Chains.** Relations such as `Trust -> ENABLES -> Acceptance`, checked against the declared
  `RELATIONS` and `ARITY`.
- **GUIDELINES.** Instructions embedded in each field, read by human annotators and AI models,
  never parsed as data.

### CLI

```bash
synesis init                                  # minimal project in the current folder
synesis compile project.synp --json out.json --csv out_csv/ --xls out.xlsx --alpaca dataset.jsonl
synesis compile project.synp --diagnostics-json diagnostics.json   # machine-readable diagnostics
synesis export project.synp                   # runs the EXPORT blocks declared in the project (SKOS, ...)
synesis check annotations.syn                 # one file: syntax and integrity
synesis validate-template template.synt       # the template's structure and consistency
synesis help-field CHAIN                      # what a field type accepts, requires or forbids
synesis --credits                             # intellectual genealogy
```

### Python API

Compile in memory, without touching the disk:

```python
import synesis

result = synesis.load(
    project_content      = open("project.synp").read(),
    template_content     = open("template.synt").read(),
    annotation_contents  = {"annotations.syn": open("annotations.syn").read()},
    ontology_contents    = {"ontology.syno": open("ontology.syno").read()},
    bibliography_content = open("references.bib").read(),
)

if result.success:
    items  = result.to_dataframe("items")    # also: sources, ontologies, codes, chains
    data   = result.to_json_dict()
else:
    for diagnostic in result.get_diagnostics():
        print(diagnostic)
```

### A complete example

<details>
<summary>Template, annotations, ontology, bibliography and project of a minimal study</summary>

### `references.bib`
```bibtex
@article{smith2024,
    author  = {Smith, Jane},
    title   = {Understanding Community Resilience},
    journal = {Journal of Social Research},
    year    = {2024},
    volume  = {12},
    pages   = {45--67}
}
```

### `template.synt` — field schema and validation rules
```synesis
SOURCE FIELDS
    OPTIONAL description
END SOURCE FIELDS

FIELD description TYPE TEXT
    SCOPE SOURCE
    DESCRIPTION General context or summary of the data source
    GUIDELINES
        Summarize the source purpose in 1-2 sentences.
        Do not add analytical interpretation.
    END GUIDELINES
END FIELD

ITEM FIELDS
    REQUIRED citation, note, code
END ITEM FIELDS

FIELD citation TYPE QUOTATION
    SCOPE ITEM
    DESCRIPTION Direct quote or selected excerpt from the data source
    GUIDELINES
        Extract a complete, self-contained excerpt of 1-3 sentences.
        Preserve the original wording. Do not paraphrase.
    END GUIDELINES
END FIELD

FIELD note TYPE MEMO
    SCOPE ITEM
    DESCRIPTION Analytical memo recording interpretations or causal reasoning
    GUIDELINES
        Explain the analytical significance in 1-3 sentences.
        Distinguish textual evidence from your interpretation.
    END GUIDELINES
END FIELD

FIELD code TYPE CODE
    SCOPE ITEM
    DESCRIPTION Ontology codes applied to this excerpt
    GUIDELINES
        Apply only codes supported by the excerpt.
        Every code must have a corresponding ONTOLOGY entry.
    END GUIDELINES
END FIELD

ONTOLOGY FIELDS
    REQUIRED definition, group
END ONTOLOGY FIELDS

FIELD definition TYPE TEXT
    SCOPE ONTOLOGY
    DESCRIPTION Clear definition of the code with inclusion/exclusion criteria
END FIELD

FIELD group TYPE TOPIC
    SCOPE ONTOLOGY
    DESCRIPTION Broader thematic domain that groups related codes
END FIELD
```

### `annotations.syn` — your research data
```synesis
SOURCE @smith2024
    description: Qualitative study on community resilience strategies in urban contexts.
END SOURCE

ITEM @smith2024
    citation: "People here look out for each other. When the flood came, nobody waited
        for official help — neighbors just organized themselves."

    note: Participant describes spontaneous collective action as a primary resilience
        mechanism, bypassing formal institutions. Suggests strong bonding social capital.

    code: Social_Cohesion, Collective_Action
END ITEM
```

In the JSON export, an ITEM is identified by its position in the source (`smith2024_item0001`). To keep the same
id when other ITEMs are inserted or moved, give it an ITEM label: `ITEM @smith2024 AS q7k2` becomes
`smith2024.q7k2`.

### `ontology.syno` — controlled vocabulary
```synesis
ONTOLOGY Social_Cohesion
    definition: The degree to which community members trust, support, and cooperate
        with one another. Applies when participants describe solidarity or mutual aid.
    group: Community_Resilience
END ONTOLOGY

ONTOLOGY Collective_Action
    definition: Coordinated efforts by community members to address shared challenges
        without formal institutional direction.
    group: Community_Resilience
END ONTOLOGY
```

### `project.synp` — the entry point
```synesis
PROJECT demo
    TEMPLATE "template.synt"
    INCLUDE BIBLIOGRAPHY "references.bib"
    INCLUDE ANNOTATIONS "annotations.syn"
    INCLUDE ONTOLOGY    "ontology.syno"
END PROJECT
```

Every `INCLUDE` accepts a file, a glob or a folder, and several lines of the
same type add up. A folder is searched recursively for the type's extension
(`.bib`, `.syn`, `.syno`, `.toml`). This is how a large corpus is organized in
batches:

```synesis
PROJECT corpus
    TEMPLATE "template.synt"
    INCLUDE BIBLIOGRAPHY "Sources"              # one .bib per author
    INCLUDE ANNOTATIONS  "annotations_*/*.syn"  # one folder per coding run
    INCLUDE ONTOLOGY     "ontology.syno"
END PROJECT
```

The same key in two `.bib` files is an error (`SYNESIS_E089`).

</details>

---

## Formal conformity is not epistemic validity

A correctly compiled Synesis project may still contain a mistaken interpretation of its sources.
The compiler decides whether a representation follows the declared rules; it cannot decide, by
that alone, whether the interpretation is right. What Synesis offers is making the interpretation
explicit, structured and auditable, by people and by machines.

Synesis does not replace databases, research tools or AI systems. It is an intermediate language
that eases the integration among them.

---

## Ecosystem

| Module | Role | Repository |
|---|---|---|
| **Compiler** ← you are here | Validates a project against its template and exports the knowledge | [synesis](https://github.com/synesis-lang/synesis) |
| Coder | Method-guided AI extraction; agents drive it over MCP | [synesis-coder](https://github.com/synesis-lang/synesis-coder) |
| Skill | The assistant: teaches the language and runs a project with you, in Claude or OpenCode | [synesis-skill](https://github.com/synesis-lang/synesis-skill) |
| Graph | Materializes the knowledge in graph databases for queries, metrics and AI agents | [synesis-graph](https://github.com/synesis-lang/synesis-graph) |
| Explorer | VS Code extension: editing, validation, conceptual navigation, relation views | [synesis-vscode](https://github.com/synesis-lang/synesis-vscode) |
| LSP | Language server: the compiler's diagnostics in any editor | [synesis-lsp](https://github.com/synesis-lang/synesis-lsp) |
| Help | Offline language reference for people and agents | [synesis-help](https://github.com/synesis-lang/synesis-help) |
| Zotero | Sources, highlights and notes enter the project | [zotero-synesis-export](https://github.com/synesis-lang/zotero-synesis-export) |

| Package | Latest | Requires synesis | Python |
|---|---|---|---|
| synesis | 0.19.0 | — | ≥ 3.10 |
| synesis-coder | 0.17.0 | ≥ 0.18.0 | ≥ 3.10 |
| synesis-lsp | 0.25.1 | ≥ 0.16.0 | ≥ 3.10 |
| synesis-graph | 0.13.1 | ≥ 0.16.0 | ≥ 3.10 |

---

## Documentation

- [synesis-lang.org](https://synesis-lang.org): the language in one page
- [Documentation](https://synesis-lang.org/en/) (English) · [Documentação](https://synesis-lang.org/pt/) (Português)
- [Getting started](https://synesis-lang.org/en/tutorials/getting-started.html)
- `pip install synesis-help` and `synesis-help`: the language reference offline, for people and agents

---

## Intellectual genealogy

Synesis is the formal culmination of a research and development trajectory spanning more than a
decade. Its architecture, domain vocabulary and methodological requirements emerged from
successive implementations across qualitative research, professional consultancy and biblical
hermeneutics:

| Period | Work | Contribution |
|---|---|---|
| 2011–2013 | BDM — Banco de Dados Multimodal | First definition of sources, items, factors, relations, ontology and knowledge graph as an integrated structure |
| 2016–2018 | SocioAtlas | CAQDAS ecosystem integrating annotations, audit trails, Zotero and graph visualization |
| 2019–2020 | DSAP annotation pipeline | Professional validation of the corpus → item → summary → theme → score audit trail |
| 2022 | SocioAtlas para Google Sheets | Collaborative access; first systematic theological annotation in the same framework |
| 2024 | DGT7 | Text-file knowledge representation; exposed the need for a formal, verifiable syntax |

All prior works are authored by Christian Maciel de Britto. The `NOTICE` file records the formal
copyright notices for each predecessor work. The name comes from the Greek *σύνεσις*:
understanding, synthesis.

---

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](https://github.com/synesis-lang/synesis/blob/main/CONTRIBUTING.md)
and the [Contributor License Agreement](https://github.com/synesis-lang/synesis/blob/main/CLA.md).

## Citation

If you use Synesis in research, please cite it: GitHub's "Cite this repository" button reads
[CITATION.cff](https://github.com/synesis-lang/synesis/blob/main/CITATION.cff).

## License

This program is distributed under the **GNU Affero General Public License,
version 3 only (AGPL-3.0-only), with the Synesis Data-Output Exception** — see
[LICENSE](https://github.com/synesis-lang/synesis/blob/main/LICENSE) and
[LICENSE.exception](https://github.com/synesis-lang/synesis/blob/main/LICENSE.exception).

SPDX identifier: `LicenseRef-Synesis-AGPL-3.0-with-Data-Output-Exception`

**Your research data and compiled outputs are yours.** The files you feed to
Synesis and the artifacts it produces from them — JSON, CSV, Excel, Alpaca JSONL,
SKOS, OKF and knowledge-graph exports — are **not** covered by the
AGPL and carry no copyleft obligation toward Synesis. You may license and use
those outputs however you wish. This holds even when an output carries
Synesis's own runtime material, such as the JavaScript and CSS embedded in a
generated graph visualization. See `LICENSE.exception` for the terms.

The AGPL applies to Synesis itself: if you modify Synesis and distribute it, or
run it as a network service, you must share your changes under the AGPL.

Releases published before this change remain available under the MIT license
they were issued under. This change does not affect any existing user's right
to use outputs they have already compiled.

This license grants no rights to the "Synesis" name or logo.

---

## Author

**Dr. Christian Maciel de Britto**
Researcher · Software author · Knowledge engineer

[GitHub](https://github.com/synesis-lang) · [ORCID](https://orcid.org/0000-0003-1431-3924) · [Lattes](https://lattes.cnpq.br/2334832147379385)

*"True σύνεσις — the convergence of evidence fragments into an intelligible, auditable, and technically rigorous whole."*

