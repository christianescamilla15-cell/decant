"""El cotejo: renglón por renglón y columna por columna, y al final una prueba de que la comparación sabe reprobar."""
from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Hashable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from cotejo.reglas import FALTA, SOBRA, Columna, Ilegible, Reglas, numero

EJEMPLOS = 5


class ArchivoInvalido(Exception):
    """La exportación no se puede comparar tal como viene."""


@dataclass
class Grupo:
    """Diferencias de una misma columna, o renglones que están en un solo lado."""

    cuantas: int = 0
    ejemplos: list[dict[str, str]] = field(default_factory=list)
    pistas: Counter[str] = field(default_factory=Counter)

    def suma(self, llave: str, viejo: str = "", nuevo: str = "") -> None:
        self.cuantas += 1
        if len(self.ejemplos) < EJEMPLOS:
            self.ejemplos.append({"llave": llave, "viejo": viejo, "nuevo": nuevo})


@dataclass
class Resultado:
    renglones: dict[str, int]
    columnas: list[str]
    iguales: int = 0
    aceptados: int = 0
    """Renglones que no son idénticos, pero cuyas diferencias ya aceptó alguien."""
    grupos: dict[str, Grupo] = field(default_factory=dict)
    explicadas: list[int] = field(default_factory=list)
    """Cuántas diferencias cubrió cada explicación, en el orden del archivo de reglas."""
    avisos: list[str] = field(default_factory=list)
    """Lo que impide dar por buena la comparación aunque no haya diferencias."""
    ignoradas: dict[str, str] = field(default_factory=dict)

    @property
    def cuadra(self) -> bool:
        return not self.grupos and not self.avisos


class Tabla:
    """Una exportación. Un renglón con más o menos campos que el encabezado detiene todo: leerlo a medias engaña."""

    def __init__(self, ruta: Path, opciones: dict[str, str]):
        self.ruta = ruta
        self._archivo = ruta.open(encoding=opciones.get("codificacion", "utf-8-sig"), newline="")
        self._lector = csv.reader(self._archivo, delimiter=opciones.get("separador", ","), strict=True)
        try:
            self.columnas = next(self._lector, [])
        except (UnicodeDecodeError, csv.Error) as error:
            self._archivo.close()
            raise ArchivoInvalido(f"{ruta.name}: {error}") from error
        if repetidas := [c for c, n in Counter(self.columnas).items() if n > 1]:
            raise ArchivoInvalido(f"{ruta.name}: la columna {', '.join(repetidas)} viene dos veces")

    def posicion(self, columna: str) -> int:
        try:
            return self.columnas.index(columna)
        except ValueError:
            raise ArchivoInvalido(f"{self.ruta.name}: no trae la columna «{columna}». "
                                  f"Trae: {', '.join(self.columnas) or 'nada'}") from None

    def renglones(self) -> Iterator[list[str]]:
        ancho = len(self.columnas)
        try:
            for renglon in self._lector:
                if len(renglon) != ancho:
                    raise ArchivoInvalido(f"{self.ruta.name}, línea {self._lector.line_num}: {len(renglon)} campos, "
                                          f"y el encabezado tiene {ancho}")
                yield renglon
        except (UnicodeDecodeError, csv.Error) as error:
            raise ArchivoInvalido(f"{self.ruta.name}, línea {self._lector.line_num}: {error}") from error
        finally:
            self._archivo.close()


def _pista(viejo: str, nuevo: str) -> str:
    """Qué forma de leer la columna haría desaparecer la diferencia. Se sugiere; no se aplica sola."""
    if viejo.strip() == nuevo.strip():
        return "sólo cambian los espacios de las orillas"
    if viejo.strip().casefold() == nuevo.strip().casefold():
        return "sólo cambian las mayúsculas"
    if numero(viejo) == numero(nuevo):
        return "es el mismo número escrito distinto; si la columna es un número, dilo en [leer]"
    return ""


def _alterado(columna: Columna, texto: str) -> str:
    """El valor nuevo con un cambio que la comparación tiene que notar."""
    valor = columna.lee_nuevo(texto)
    if isinstance(valor, Decimal):
        return f"{valor + (columna.tolerancia + 1) * (1 if valor >= 0 else -1):f}"
    if isinstance(valor, datetime):
        # Cambia del año al minuto: alguno sale en el formato. Y el 31-dic-9999 de los sistemas viejos no se desborda.
        otro = valor + timedelta(days=400, hours=1, minutes=1) * (1 if valor.year < 5000 else -1)
        return otro.strftime(columna.lee_nuevo.__wrapped__.keywords["formato"])
    return texto + "≠"


class Cotejo:
    def __init__(self, reglas: Reglas, viejo: Path, nuevo: Path):
        self.reglas = reglas
        self.tv, self.tn = Tabla(viejo, reglas.archivo_viejo), Tabla(nuevo, reglas.archivo_nuevo)
        al_nuevo = reglas.nombres
        for nombre in (*reglas.llave, *al_nuevo, *reglas.leer):
            self.tv.posicion(nombre)
            self.tn.posicion(al_nuevo.get(nombre, nombre))
        comunes = [c for c in self.tv.columnas if al_nuevo.get(c, c) in self.tn.columnas and c not in reglas.ignorar]
        self.columnas = [reglas.columna(c) for c in comunes if c not in reglas.llave]
        self.llave = [reglas.columna(c) for c in reglas.llave]
        en_nuevo = {c.nuevo for c in (*self.columnas, *self.llave)}
        self.resultado = r = Resultado({}, [c.viejo for c in self.columnas], explicadas=[0] * len(reglas.explicadas),
                                       ignoradas=reglas.ignorar)
        for quien, solas in (("viejo", [c for c in self.tv.columnas if c not in (*comunes, *reglas.ignorar)]),
                             ("nuevo", [c for c in self.tn.columnas if c not in (*en_nuevo, *reglas.ignorar)
                                        and c not in {al_nuevo.get(i) for i in reglas.ignorar}])):
            if solas:
                r.avisos.append(f"Sólo el {quien} trae {', '.join(solas)}: no se comparó. "
                                "Di con cuál va, o por qué se ignora")
        conocidas = {FALTA, SOBRA, *r.columnas}
        for e in reglas.explicadas:
            if e.que not in conocidas:
                raise ArchivoInvalido(f"explicado: «{e.que}» no es una columna que se compare, ni {FALTA}, ni {SOBRA}")

    @staticmethod
    def _llave(valores: list[Hashable]) -> str:
        """Los valores de la llave ya leídos, para que 007 y 7 se encuentren si la regla dice que es un número."""
        textos = []
        for v in valores:
            t = f"{v:f}" if isinstance(v, Decimal) else str(v)
            textos.append(t.rstrip("0").rstrip(".") if isinstance(v, Decimal) and "." in t else t)
        return textos[0] if len(textos) == 1 else "|".join(t.replace("|", "||") for t in textos)

    def _explicacion(self, que: str, llave: str, viejo: str = "", nuevo: str = "") -> int | None:
        return next((i for i, e in enumerate(self.reglas.explicadas) if e.cubre(que, llave, viejo, nuevo)), None)

    def _anota(self, que: str, llave: str, viejo: str = "", nuevo: str = "") -> bool:
        """Cuenta la diferencia. Dice si ya estaba aceptada."""
        if (i := self._explicacion(que, llave, viejo, nuevo)) is not None:
            self.resultado.explicadas[i] += 1
            return True
        grupo = self.resultado.grupos.setdefault(que, Grupo())
        grupo.suma(llave, viejo, nuevo)
        if que not in (FALTA, SOBRA) and (pista := _pista(viejo, nuevo)):
            grupo.pistas[pista] += 1
        return False

    def _por_llave(self, tabla: Tabla, lado: str) -> Iterator[tuple[str, tuple[str, ...]]]:
        de_llave = [(tabla.posicion(getattr(c, lado)), getattr(c, f"lee_{lado}")) for c in self.llave]
        donde = [tabla.posicion(getattr(c, lado)) for c in self.columnas]
        vacio = self.reglas.vacio
        cuantos = 0
        for renglon in tabla.renglones():
            cuantos += 1
            partes = [lee(renglon[i]) for i, lee in de_llave]
            if malas := [p.texto for p in partes if isinstance(p, Ilegible)]:
                raise ArchivoInvalido(f"{tabla.ruta.name}, renglón {cuantos}: no se puede leer la llave «{malas[0]}»")
            yield self._llave(partes), tuple("" if (v := renglon[i]) in vacio else v for i in donde)
        self.resultado.renglones[lado] = cuantos

    def corre(self) -> Resultado:
        r, viejos, repetidas = self.resultado, {}, {"viejo": 0, "nuevo": 0}
        for llave, valores in self._por_llave(self.tv, "viejo"):
            repetidas["viejo"] += llave in viejos
            viejos[llave] = valores
        vistas: set[str] = set()
        muestra: tuple[str, tuple[str, ...], tuple[str, ...]] | None = None
        for llave, nuevos in self._por_llave(self.tn, "nuevo"):
            if llave in vistas:
                repetidas["nuevo"] += 1
                continue
            vistas.add(llave)
            if (de_antes := viejos.get(llave)) is None:
                self._anota(SOBRA, llave)
                continue
            distintas = [(c, a, b) for c, a, b in zip(self.columnas, de_antes, nuevos) if not c.iguales(a, b)]
            if all([self._anota(c.viejo, llave, a, b) for c, a, b in distintas]):  # la lista completa: se anotan todas
                r.iguales += not distintas
                r.aceptados += bool(distintas)
                muestra = muestra or (llave, de_antes, nuevos)
        for llave in viejos:
            if llave not in vistas:
                self._anota(FALTA, llave)
        for lado, n in repetidas.items():
            if n:
                r.avisos.append(f"En el {lado} la llave se repite ({n:,}): así no se sabe cuál va con cuál")
        for e, n in zip(self.reglas.explicadas, r.explicadas):
            if e.cuantas is not None and n != e.cuantas:
                r.avisos.append(f"Se aceptaron {e.cuantas:,} diferencias en «{e.que}» y hoy son {n:,}: {e.porque}")
        self._sabe_reprobar(muestra)
        return r

    def _sabe_reprobar(self, muestra: tuple[str, tuple[str, ...], tuple[str, ...]] | None) -> None:
        """Se altera un renglón que coincidió, columna por columna: si nadie lo nota, esa columna no se vigila."""
        if muestra is None:
            if not self.resultado.grupos:
                self.resultado.avisos.append("Ningún renglón está en los dos archivos: no se comparó nada")
            return
        llave, viejos, nuevos = muestra
        intentos = [(FALTA, "", ""), (SOBRA, "", "")]
        for c, a, b in zip(self.columnas, viejos, nuevos):
            malo = _alterado(c, b)
            if c.iguales(a, malo):
                self.resultado.avisos.append(f"Cambié «{b}» por «{malo}» en {c.viejo} y la comparación no lo notó")
                continue
            intentos.append((c.viejo, a, malo))
        for que, a, malo in intentos:
            i = self._explicacion(que, llave, a, malo)
            if i is not None and self.reglas.explicadas[i].cuantas is None:
                self.resultado.avisos.append(f"La explicación de «{que}» es tan amplia que taparía un error nuevo. "
                                             "Di qué valores cubre, qué llaves o cuántas son")
