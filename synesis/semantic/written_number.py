"""Numero escrito como texto, lido pelo TIPO do campo.

O parser entrega o valor que comeca com algarismo como foi escrito ("2.50",
"007"). Onde o tipo do campo pede um numero (SCALE), o validador e o linker leem
o texto com esta regra, que e a do terminal NUMBER da gramatica: digitos, com
parte decimal opcional.
"""

import re
from typing import Any

_NUMBER = re.compile(r"[0-9]+(\.[0-9]+)?")


def read_written_number(value: Any) -> int | float | None:
    """Numero que o texto escrito representa; None se o valor nao e um numero.

    Um int ou float ja numerico volta igual (valores montados em memoria).
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not _NUMBER.fullmatch(text):
        return None
    return int(text) if text.isdigit() else float(text)
