"""Valores literais: o valor escrito chega ao JSON sem ser reinterpretado.

Defeitos D1-D5 do estudo `synesis-planning/synesis/Estudo_Pacote_Correcoes_Fases_Observatorio.md`
(2026-12-15). Principio: o valor conserva o texto escrito ate o compilador conhecer
o TIPO declarado do campo; nada e decidido pelo conteudo nem pelo nome do campo.
"""

import pytest

import synesis
from synesis.parser.lexer import SynesisSyntaxError

PROJECT = """\
PROJECT t
    TEMPLATE "t.synt"
    INCLUDE BIBLIOGRAPHY "r.bib"
    INCLUDE ANNOTATIONS "a.syn"
END PROJECT
"""

TEMPLATE = """\
TEMPLATE t

SOURCE FIELDS
    OPTIONAL metodo
END SOURCE FIELDS

ITEM FIELDS
    REQUIRED trecho
    OPTIONAL conceitos, code, nota, chain, relacoes, quote, memo
END ITEM FIELDS

FIELD metodo TYPE TEXT
    SCOPE SOURCE
END FIELD

FIELD trecho TYPE QUOTATION
    SCOPE ITEM
END FIELD

FIELD conceitos TYPE CODE
    SCOPE ITEM
END FIELD

FIELD code TYPE TEXT
    SCOPE ITEM
END FIELD

FIELD nota TYPE TEXT
    SCOPE ITEM
END FIELD

FIELD chain TYPE TEXT
    SCOPE ITEM
END FIELD

FIELD relacoes TYPE CHAIN
    SCOPE ITEM
    ARITY >= 2
END FIELD

FIELD quote TYPE CODE
    SCOPE ITEM
END FIELD

FIELD memo TYPE QUOTATION
    SCOPE ITEM
END FIELD
"""

BIB = "@article{s1,\n  title={T},\n  year={2024}\n}\n"


def _compile(item_lines: str, source_lines: str = ""):
    ann = f"SOURCE @s1\n{source_lines}END SOURCE\n\nITEM @s1\n{item_lines}END ITEM\n"
    return synesis.load(PROJECT, TEMPLATE, {"a.syn": ann}, bibliography_content=BIB)


def _item_value(item_lines: str, field: str):
    result = _compile(item_lines)
    assert not result.has_errors(), result.get_diagnostics()
    return result.to_json_dict()["corpus"][0]["data"][field]


# --- D1: algarismo no inicio do valor --------------------------------------

@pytest.mark.parametrize("valor", [
    "2.000 entrevistados mostram isso.",
    "0800-025-9666 - disponivel 24h",
    "01/02/2026 foi a data.",
    "2000",
    "2.50",
    "007",
    "1990s marcaram a virada.",
])
def test_d1_quotation_comecando_com_algarismo_fica_literal(valor):
    assert _item_value(f"    trecho: {valor}\n", "trecho") == valor


def test_d1_text_de_source_comecando_com_algarismo_fica_literal():
    result = _compile("    trecho: ok\n", "    metodo: 2.000 entrevistas por survey\n")
    assert not result.has_errors()
    assert result.to_json_dict()["bibliography"]["s1"]["metodo"] == "2.000 entrevistas por survey"


def test_d1_contorno_valor_recuado_ja_funciona():
    """Valor na linha seguinte, recuado: caminho de text_block (sem NUMBER)."""
    assert _item_value("    trecho:\n        2.000 entrevistados.\n", "trecho") == "2.000 entrevistados."


# --- D2: `->` em campo que nao e CHAIN --------------------------------------

def test_d2_seta_em_quotation_fica_texto():
    assert _item_value("    trecho: Menu A -> B.\n", "trecho") == "Menu A -> B."


def test_d2_seta_depois_de_algarismo_fica_texto():
    """O ramo sem Token (valor que passou por D1) tambem nao vira cadeia."""
    assert _item_value("    trecho: 2 opcoes -> menu\n", "trecho") == "2 opcoes -> menu"


def test_d2_chain_declarado_continua_cadeia():
    data = _compile("    trecho: ok\n    relacoes: alfa -> beta\n").to_json_dict()
    valor = data["corpus"][0]["data"]["relacoes"]
    assert "alfa" in str(valor) and "beta" in str(valor)
    assert valor != "alfa -> beta"


# --- D3: `:` no inicio do valor ---------------------------------------------

@pytest.mark.parametrize("valor", [": comeca assim.", "12:30 horas"])
def test_d3_dois_pontos_no_inicio_fica_literal(valor):
    try:
        got = _item_value(f"    trecho: {valor}\n", "trecho")
    except SynesisSyntaxError as exc:  # comportamento da 0.17.1
        pytest.fail(f"syntax error: {exc}")
    assert got == valor


# --- D4: `#` no fim da linha (comportamento documentado) ---------------------

def test_d4_cerquilha_no_fim_fica_no_valor_de_texto():
    assert _item_value("    trecho: ok\n    nota: texto # revisar\n", "nota") == "texto # revisar"


# --- D5: forma do valor pelo TIPO, nunca pelo nome ---------------------------

@pytest.mark.parametrize("campo,valor,esperado", [
    ("code", "a, b", "a, b"),                    # TEXT chamado code -> texto
    ("conceitos", "alfa, beta", ["alfa", "beta"]),  # CODE de nome livre -> lista
    ("chain", "x -> y", "x -> y"),               # TEXT chamado chain -> texto
    ("quote", "alfa, beta", ["alfa", "beta"]),   # CODE chamado quote -> lista
])
def test_d5_matriz_nome_por_tipo(campo, valor, esperado):
    assert _item_value(f"    trecho: ok\n    {campo}: {valor}\n", campo) == esperado


# --- Fase 1A: o numero e lido pelo TIPO (SCALE, ORDERED), em todos os escopos --

TEMPLATE_NUMERICO = """\
TEMPLATE n

SOURCE FIELDS
    OPTIONAL nivel_fonte
END SOURCE FIELDS

ITEM FIELDS
    REQUIRED trecho
    OPTIONAL grau, ordem, anotacao
END ITEM FIELDS

ONTOLOGY FIELDS
    OPTIONAL grau_conceito, definicao
END ONTOLOGY FIELDS

FIELD nivel_fonte TYPE SCALE
    SCOPE SOURCE
    FORMAT [1..5]
END FIELD

FIELD trecho TYPE QUOTATION
    SCOPE ITEM
END FIELD

FIELD grau TYPE SCALE
    SCOPE ITEM
    FORMAT [0.5..5.5]
END FIELD

FIELD ordem TYPE ORDERED
    SCOPE ITEM
    VALUES
        [1] Baixa: baixa
        [2] Alta: alta
    END VALUES
END FIELD

FIELD anotacao TYPE TEXT
    SCOPE ITEM
END FIELD

FIELD grau_conceito TYPE SCALE
    SCOPE ONTOLOGY
    FORMAT [1..5]
END FIELD

FIELD definicao TYPE TEXT
    SCOPE ONTOLOGY
END FIELD
"""

PROJECT_N = PROJECT.replace('INCLUDE ANNOTATIONS "a.syn"', 'INCLUDE ANNOTATIONS "a.syn"\n    INCLUDE ONTOLOGY "o.syno"')


def _compile_n(item_lines, source_lines="", ontology=""):
    ann = f"SOURCE @s1\n{source_lines}END SOURCE\n\nITEM @s1\n    trecho: ok\n{item_lines}END ITEM\n"
    return synesis.load(
        PROJECT_N, TEMPLATE_NUMERICO, {"a.syn": ann},
        ontology_contents={"o.syno": ontology} if ontology else None,
        bibliography_content=BIB,
    )


@pytest.mark.parametrize("escrito,esperado", [("3", 3), ("2.5", 2.5)])
def test_scale_de_item_sai_como_numero(escrito, esperado):
    result = _compile_n(f"    grau: {escrito}\n")
    assert not result.has_errors(), result.get_diagnostics()
    got = result.to_json_dict()["corpus"][0]["data"]["grau"]
    assert got == esperado and type(got) is type(esperado)


def test_scale_de_source_sai_como_numero():
    result = _compile_n("", "    nivel_fonte: 4\n")
    assert not result.has_errors(), result.get_diagnostics()
    assert result.to_json_dict()["bibliography"]["s1"]["nivel_fonte"] == 4


def test_scale_fora_do_intervalo_continua_erro():
    assert _compile_n("    grau: 9\n").has_errors()


def test_scale_com_texto_continua_erro():
    assert _compile_n("    grau: 3 pontos\n").has_errors()


def test_ordered_de_item_sai_como_indice():
    result = _compile_n("    ordem: 2\n")
    assert not result.has_errors(), result.get_diagnostics()
    assert result.to_json_dict()["corpus"][0]["data"]["ordem"] == 2


def test_texto_numerico_em_campo_text_nao_vira_numero():
    result = _compile_n("    anotacao: 2000\n")
    assert not result.has_errors(), result.get_diagnostics()
    assert result.to_json_dict()["corpus"][0]["data"]["anotacao"] == "2000"


# --- Fidelidade: grafia nao canonica volta exatamente como foi escrita --------

@pytest.mark.parametrize("campo,valor", [
    ("trecho", "A->B sem espacos"),
    ("trecho", "A  ->  B com espacos duplos"),
    ("trecho", "2->3 comecando com algarismo"),
    ("nota", "x->y->z"),
    ("code", "a,b ,c"),          # TEXT chamado code: virgulas e espacos intactos
    ("code", "Resumo, com virgula"),
    ("chain", "x->y"),           # TEXT chamado chain
])
def test_grafia_nao_canonica_volta_como_escrita(campo, valor):
    extra = "" if campo == "trecho" else f"    {campo}: {valor}\n"
    trecho = valor if campo == "trecho" else "ok"
    result = _compile(f"    trecho: {trecho}\n{extra}")
    assert not result.has_errors(), result.get_diagnostics()
    assert result.to_json_dict()["corpus"][0]["data"][campo] == valor


def test_chain_declarado_aceita_seta_sem_espacos():
    result = _compile("    trecho: ok\n    relacoes: alfa->beta\n")
    assert not result.has_errors(), result.get_diagnostics()
    valor = result.to_json_dict()["corpus"][0]["data"]["relacoes"]
    assert valor and valor[0]["from"] == "alfa" and valor[0]["to"] == "beta"


def test_code_em_text_nao_polui_o_indice_de_codigos():
    """Um TEXT chamado `code` nao entra no indice de codigos do projeto."""
    result = _compile("    trecho: ok\n    code: a, b\n")
    assert not result.has_errors(), result.get_diagnostics()
    frequencia = result.to_json_dict()["indices"]["code_frequency"]
    assert "a" not in frequencia and "b" not in frequencia


def test_memo_roteado_mantem_o_formato_legado_de_lista():
    """note/memo guardam a lista de textos por compatibilidade (texto intacto)."""
    assert _item_value("    trecho: ok\n    memo: Texto literal, com virgula.\n", "memo") == [
        "Texto literal, com virgula."
    ]


# --- D3: bordas do `:` no inicio ---------------------------------------------

@pytest.mark.parametrize("valor", [":", ":sem espaco", "12:30", "3:1 versiculo", "10:00 - 12:00"])
def test_d3_bordas_do_dois_pontos(valor):
    assert _item_value(f"    trecho: {valor}\n", "trecho") == valor


def test_d3_linha_de_continuacao_comecando_com_dois_pontos():
    texto = _item_value("    trecho:\n        primeira linha\n        : segunda linha\n", "trecho")
    assert texto == "primeira linha\n: segunda linha"


def test_d3_nao_confunde_campo_seguinte():
    """`campo: valor` na linha seguinte continua sendo um campo, nao texto."""
    result = _compile("    trecho: 12:30 horas\n    nota: depois\n")
    assert not result.has_errors(), result.get_diagnostics()
    data = result.to_json_dict()["corpus"][0]["data"]
    assert data["trecho"] == "12:30 horas" and data["nota"] == "depois"


# --- D4: `#` no fim de uma linha de CODE -------------------------------------

def test_d4_cerquilha_no_fim_de_code_explica_a_regra_do_comentario():
    result = _compile("    trecho: ok\n    conceitos: alfa, beta  # revisar\n")
    assert result.has_errors()
    texto = result.get_diagnostics()
    assert "starts a comment only on a line of its own" in texto


# --- Q9 (SEP-0003), decidida em 2026-12-16: o JSON segue o TIPO declarado do campo ------------------

TEMPLATE_TIPOS = """\
TEMPLATE t

ITEM FIELDS
    REQUIRED trecho
    OPTIONAL txt, memo2, data, topico, cod, escala, ordem, enum
END ITEM FIELDS

FIELD trecho TYPE QUOTATION
    SCOPE ITEM
END FIELD

FIELD txt TYPE TEXT
    SCOPE ITEM
END FIELD

FIELD memo2 TYPE MEMO
    SCOPE ITEM
END FIELD

FIELD data TYPE DATE
    SCOPE ITEM
END FIELD

FIELD topico TYPE TOPIC
    SCOPE ITEM
END FIELD

FIELD cod TYPE CODE
    SCOPE ITEM
END FIELD

FIELD escala TYPE SCALE
    SCOPE ITEM
    FORMAT [0.5..5.5]
END FIELD

FIELD ordem TYPE ORDERED
    SCOPE ITEM
    VALUES
        [1] Baixa: baixa
        [2] Alta: alta
    END VALUES
END FIELD

FIELD enum TYPE ENUMERATED
    SCOPE ITEM
    VALUES
        A: um
        B: dois
    END VALUES
END FIELD
"""


@pytest.mark.parametrize("campo,esperado", [
    ("trecho", "2024"), ("txt", "2024"), ("memo2", "2024"), ("data", "2024"), ("topico", "2024"),  # texto
    ("cod", ["2024"]),                                                                              # lista de textos
    ("escala", 2), ("ordem", 2),                                                                    # numericos
])
def test_o_json_segue_o_tipo_declarado_do_campo(campo, esperado):
    """TEXT e os tipos de texto saem como texto, mesmo escritos só com algarismos; SCALE e ORDERED, como número."""
    ann = ("SOURCE @s1\nEND SOURCE\n\nITEM @s1\n    trecho: 2024\n    txt: 2024\n    memo2: 2024\n"
           "    data: 2024\n    topico: 2024\n    cod: 2024\n    escala: 2\n    ordem: 2\n    enum: A\nEND ITEM\n")
    result = synesis.load(PROJECT, TEMPLATE_TIPOS, {"a.syn": ann}, bibliography_content=BIB)
    assert not result.has_errors(), result.get_diagnostics()
    valor = result.to_json_dict()["corpus"][0]["data"][campo]
    assert valor == esperado and type(valor) is type(esperado)
