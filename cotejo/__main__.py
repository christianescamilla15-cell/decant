"""Compara dos exportaciones. Sale 0 si cuadran, 1 si no, y 2 si algo no se pudo leer."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cotejo.motor import ArchivoInvalido, Cotejo, Resultado
from cotejo.reglas import FALTA, SOBRA, ReglaInvalida, Reglas, leer_reglas

NOMBRES = {FALTA: "Renglones del viejo que no están en el nuevo", SOBRA: "Renglones del nuevo que no están en el viejo"}


def texto(r: Resultado, reglas: Reglas) -> str:
    lineas = [f"Viejo: {r.renglones['viejo']:,} renglones · Nuevo: {r.renglones['nuevo']:,}",
              f"Idénticos: {r.iguales:,} · Con diferencias ya aceptadas: {r.aceptados:,}",
              f"Columnas comparadas: {', '.join(r.columnas) or 'ninguna'}"]
    for que, g in sorted(r.grupos.items(), key=lambda par: -par[1].cuantas):
        lineas += ["", f"{NOMBRES.get(que, f'Distintos en {que}')}: {g.cuantas:,}"]
        for e in g.ejemplos:
            lineas.append(f"  {e['llave']}" + ("" if que in NOMBRES else f": «{e['viejo']}» → «{e['nuevo']}»"))
        lineas += [f"  Pista para {n:,}: {pista}" for pista, n in g.pistas.most_common()]
    aceptadas = list(zip(reglas.explicadas, r.explicadas))
    if any(r.explicadas):
        lineas += ["", "Diferencias aceptadas"]
        lineas += [f"  {n:,} en {e.que}: {e.porque} (aceptó {e.acepto})" for e, n in aceptadas if n]
    if viejas := [e for e, n in aceptadas if not n]:
        lineas += ["", "Explicaciones que ya no hacen falta", *(f"  {e.que}: {e.porque}" for e in viejas)]
    if r.ignoradas:
        lineas += ["", "Columnas que no se compararon a propósito"]
        lineas += [f"  {c}: {motivo}" for c, motivo in r.ignoradas.items()]
    if r.avisos:
        lineas += ["", "Antes de dar esto por bueno", *(f"  {a}" for a in r.avisos)]
    return "\n".join([*lineas, "", "CUADRA" if r.cuadra else "NO CUADRA"])


def datos(r: Resultado, reglas: Reglas) -> dict:
    return {
        "cotejo": 1, "cuadra": r.cuadra, "renglones": r.renglones, "identicos": r.iguales,
        "aceptados": r.aceptados, "columnas": r.columnas,
        "diferencias": {que: {"cuantas": g.cuantas, "ejemplos": g.ejemplos, "pistas": dict(g.pistas)}
                        for que, g in r.grupos.items()},
        "aceptadas": [{"que": e.que, "porque": e.porque, "acepto": e.acepto, "cuantas": n}
                      for e, n in zip(reglas.explicadas, r.explicadas)],
        "ignoradas": r.ignoradas, "avisos": r.avisos,
    }


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cotejo", description=__doc__)
    parser.add_argument("viejo", type=Path)
    parser.add_argument("nuevo", type=Path)
    parser.add_argument("reglas", type=Path)
    parser.add_argument("--json", type=Path, help="guarda también el resultado para otro programa")
    a = parser.parse_args(argumentos)
    try:
        reglas = leer_reglas(a.reglas)
        r = Cotejo(reglas, a.viejo, a.nuevo).corre()
    except (ArchivoInvalido, ReglaInvalida, OSError, LookupError) as error:
        print(f"cotejo: {error}", file=sys.stderr)
        return 2
    print(texto(r, reglas))
    if a.json:
        a.json.write_text(json.dumps(datos(r, reglas), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0 if r.cuadra else 1


if __name__ == "__main__":
    sys.exit(main())
