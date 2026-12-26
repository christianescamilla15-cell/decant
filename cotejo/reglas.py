"""Las reglas del cotejo: cómo se llama y cómo se lee cada columna, y qué diferencias ya aceptó alguien."""
from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from functools import lru_cache, partial
from pathlib import Path

FALTA, SOBRA = "falta", "sobra"
_NUMERO = re.compile(r"-?\$?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?")
_CAMPOS = {"separador", "codificacion"}


class ReglaInvalida(Exception):
    """El archivo de reglas tiene algo que no se entiende: se dice qué, no se adivina."""


@dataclass(frozen=True)
class Ilegible:
    """Un valor que no se pudo leer como dice su regla. Nunca es igual a otro, ni siquiera a sí mismo."""

    texto: str

    def __eq__(self, otro: object) -> bool:
        return False

    __hash__ = object.__hash__


def numero(texto: str, coma_decimal: bool = False) -> Hashable:
    limpio = texto.strip().replace(" ", "")
    if coma_decimal:
        limpio = limpio.translate(str.maketrans(",.", ".,"))
    return Decimal(limpio.replace("$", "").replace(",", "")) if _NUMERO.fullmatch(limpio) else Ilegible(texto)


def fecha(texto: str, formato: str) -> Hashable:
    try:
        return datetime.strptime(texto.strip(), formato)
    except ValueError:
        return Ilegible(texto)


@dataclass(frozen=True)
class Columna:
    """Una columna que se compara. Sin regla de lectura es texto, y el texto se compara letra por letra."""

    viejo: str
    nuevo: str
    lee_viejo: Callable[[str], Hashable] = str
    lee_nuevo: Callable[[str], Hashable] = str
    misma_lectura: bool = True
    """Si los dos lados se leen igual, dos textos iguales valen lo mismo. Con formatos distintos no: 01/02 y 01/02."""
    tolerancia: Decimal = Decimal(0)

    def iguales(self, viejo: str, nuevo: str) -> bool:
        if viejo == nuevo and (self.misma_lectura or not viejo):
            return True
        a, b = self.lee_viejo(viejo), self.lee_nuevo(nuevo)
        if self.tolerancia and isinstance(a, Decimal) and isinstance(b, Decimal):
            return abs(a - b) <= self.tolerancia
        return a == b


@dataclass(frozen=True)
class Explicada:
    """Una diferencia aceptada: qué cubre, por qué y quién la aceptó."""

    que: str
    porque: str
    acepto: str
    viejo: str | None = None
    nuevo: str | None = None
    llaves: frozenset[str] = frozenset()
    cuantas: int | None = None

    def cubre(self, que: str, llave: str, viejo: str = "", nuevo: str = "") -> bool:
        return (
            self.que == que
            and self.viejo in (None, viejo)
            and self.nuevo in (None, nuevo)
            and (not self.llaves or llave in self.llaves)
        )


@dataclass(frozen=True)
class Reglas:
    llave: tuple[str, ...]
    nombres: dict[str, str] = field(default_factory=dict)
    leer: dict[str, str | dict[str, object]] = field(default_factory=dict)
    ignorar: dict[str, str] = field(default_factory=dict)
    vacio: frozenset[str] = frozenset({""})
    explicadas: tuple[Explicada, ...] = ()
    archivo_viejo: dict[str, str] = field(default_factory=dict)
    archivo_nuevo: dict[str, str] = field(default_factory=dict)

    def columna(self, nombre: str) -> Columna:
        nuevo, regla = self.nombres.get(nombre, nombre), self.leer.get(nombre, {})
        regla = {"tipo": regla} if isinstance(regla, str) else dict(regla)
        tipo = regla.pop("tipo", "texto")
        if tipo == "numero":
            coma, tolerancia = regla.pop("coma_decimal", ""), str(regla.pop("tolerancia", "0"))
            _sobrantes(f"leer.{nombre}", regla, set())
            if coma not in ("", "viejo", "nuevo", "ambos") or not re.fullmatch(r"\d+(\.\d+)?", tolerancia):
                raise ReglaInvalida(f"leer.{nombre}: coma_decimal es viejo, nuevo o ambos, y tolerancia un número")
            lee_viejo, lee_nuevo = (lru_cache(65536)(partial(numero, coma_decimal=coma in (lado, "ambos")))
                                    for lado in ("viejo", "nuevo"))
            return Columna(nombre, nuevo, lee_viejo, lee_nuevo, coma in ("", "ambos"), Decimal(tolerancia))
        if tipo == "fecha":
            formatos = [str(regla.pop(lado, "%Y-%m-%d")) for lado in ("viejo", "nuevo")]
            _sobrantes(f"leer.{nombre}", regla, set())
            return Columna(nombre, nuevo, *(lru_cache(65536)(partial(fecha, formato=f)) for f in formatos),
                           formatos[0] == formatos[1])
        _sobrantes(f"leer.{nombre}", regla, set())
        if tipo != "texto":
            raise ReglaInvalida(f"leer.{nombre}: no conozco el tipo «{tipo}»; son texto, numero y fecha")
        return Columna(nombre, nuevo)


def _sobrantes(donde: str, dado: dict, conocidos: set[str]) -> None:
    if de_mas := sorted(dado.keys() - conocidos):
        raise ReglaInvalida(f"{donde}: no conozco {', '.join(de_mas)}")


def _explicada(i: int, dada: dict) -> Explicada:
    donde = f"explicado[{i}]"
    _sobrantes(donde, dada, set(Explicada.__dataclass_fields__))
    if faltan := [c for c in ("que", "porque", "acepto") if not str(dada.get(c, "")).strip()]:
        raise ReglaInvalida(f"{donde}: le falta {', '.join(faltan)}. "
                            "Una diferencia sin motivo ni responsable no está aceptada")
    return Explicada(**{**dada, "llaves": frozenset(dada.get("llaves", ()))})


def leer_reglas(ruta: Path) -> Reglas:
    try:
        dado = tomllib.loads(ruta.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ReglaInvalida(f"{ruta.name}: {error}") from error
    _sobrantes(ruta.name, dado, {"llave", "nombres", "leer", "ignorar", "vacio", "explicado", "archivo"})
    llave = dado.get("llave")
    if not isinstance(llave, list) or not llave:
        raise ReglaInvalida(f"{ruta.name}: falta la llave, las columnas que distinguen un renglón de otro")
    if sin_motivo := [c for c, motivo in dado.get("ignorar", {}).items() if not str(motivo).strip()]:
        raise ReglaInvalida(f"ignorar: {', '.join(sin_motivo)} sin motivo")
    archivo = dado.get("archivo", {})
    _sobrantes("archivo", archivo, {"viejo", "nuevo"})
    for lado, opciones in archivo.items():
        _sobrantes(f"archivo.{lado}", opciones, _CAMPOS)
    return Reglas(
        llave=tuple(llave), nombres=dado.get("nombres", {}), leer=dado.get("leer", {}), ignorar=dado.get("ignorar", {}),
        vacio=frozenset(dado.get("vacio", [""])) | {""}, archivo_viejo=archivo.get("viejo", {}),
        archivo_nuevo=archivo.get("nuevo", {}),
        explicadas=tuple(_explicada(i, e) for i, e in enumerate(dado.get("explicado", []))),
    )
