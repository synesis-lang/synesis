"""
normalize.py - Funcoes de normalizacao compartilhadas do Synesis

Proposito:
    Centralizar a normalizacao de codigos e bibrefs usada pelo compilador
    e pelo LSP. Substitui as 9 copias independentes de _norm_code dispersas
    entre validator.py, linker.py e modulos do synesis-lsp.

Funcoes:
    - normalize_code: colapsa whitespace e converte para lowercase
    - normalize_bibref: remove @ e converte para lowercase
    - normalize_item_label: converte para lowercase o rotulo de `ITEM @ref AS rotulo`
    - normalize_label: casefold + remocao de acento, para comparar rotulos

Uso:
    from synesis.ast.normalize import normalize_code, normalize_bibref

    norm = normalize_code("  FOO  BAR  ")          # -> "foo bar"
    norm = normalize_code("A201", cache)            # -> "a201" (com cache)
    ref  = normalize_bibref("@Smith2024")           # -> "smith2024"
    lbl  = normalize_label("Econômico")             # -> "economico"
"""

from __future__ import annotations

import unicodedata


def normalize_code(code: str, cache: dict | None = None) -> str:
    """Normaliza codigo: NFC, colapsa whitespace e converte para lowercase.

    E o UNICO normalizador de identidade do ecossistema (Spec ROLE/EXPORT §4):
    exportadores, coder, LSP e grafo delegam a ele. O NFC faz uma forma
    composta e uma decomposta do mesmo nome (`ç` como um caractere ou como
    `c` + cedilha combinante) serem o mesmo conceito. `_`, `-` e espaco NAO
    sao equivalentes, e acentos distinguem identidades.

    Args:
        code: Codigo bruto (ex: "  FOO  BAR  " ou "A201")
        cache: Dict opcional para cache entre chamadas (mutable, modificado in-place)

    Returns:
        Codigo normalizado (ex: "foo bar" ou "a201")
    """
    if cache is not None and code in cache:
        return cache[code]
    result = " ".join(unicodedata.normalize("NFC", code).strip().split()).lower()
    if cache is not None:
        cache[code] = result
    return result


def normalize_bibref(bibref: str) -> str:
    """Normaliza bibref: remove @ e converte para lowercase.

    Args:
        bibref: Referencia bibliografica bruta (ex: "@Smith2024" ou "smith2024")

    Returns:
        Bibref normalizada (ex: "smith2024")
    """
    return bibref.lstrip("@").strip().lower()


def normalize_item_label(label: str) -> str:
    """Normaliza o rotulo de um ITEM (`ITEM @ref AS rotulo`) para lowercase.

    Mesma regra da bibref: `Q7K2` e `q7k2` sao o mesmo rotulo.

    Args:
        label: Rotulo como escrito (ex: "Q7K2")

    Returns:
        Rotulo normalizado (ex: "q7k2")
    """
    return label.strip().lower()


def normalize_label(label: str) -> str:
    """Normaliza rotulo de ORDERED/ENUMERATED para comparacao tolerante.

    Aplica casefold e remove acentuacao, de modo que as variantes de grafia que
    um LLM produz ("Economico", "ECONOMICO", "econômico") colapsem no mesmo
    valor de comparacao que o rotulo declarado ("Econômico").

    Usada apenas para COMPARAR; o valor emitido continua sendo o declarado no
    template (no caso de ORDERED, o indice).

    Args:
        label: Rotulo bruto (ex: "Econômico")

    Returns:
        Rotulo normalizado para comparacao (ex: "economico")
    """
    decomposed = unicodedata.normalize("NFD", label.strip().casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))
