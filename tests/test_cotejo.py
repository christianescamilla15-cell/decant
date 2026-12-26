"""El cotejo de dos exportaciones: que encuentre cada diferencia y que no diga «cuadra» sin haber mirado."""
from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from cotejo.__main__ import main
from cotejo.motor import ArchivoInvalido, Cotejo, Resultado
from cotejo.reglas import FALTA, SOBRA, Columna, ReglaInvalida, leer_reglas, numero

EJEMPLO = Path(__file__).parent.parent / "cotejo" / "ejemplo"


@pytest.fixture
def cotejar(tmp_path):
    def corre(viejo: str, nuevo: str, reglas: str = "") -> Resultado:
        for nombre, texto in (("v.csv", viejo), ("n.csv", nuevo), ("r.toml", 'llave = ["id"]\n' + reglas)):
            (tmp_path / nombre).write_text(texto, encoding="utf-8")
        return Cotejo(leer_reglas(tmp_path / "r.toml"), tmp_path / "v.csv", tmp_path / "n.csv").corre()

    return corre


def acepta(que: str, mas: str = "") -> str:
    return f'[[explicado]]\nque = "{que}"\nporque = "porque sí"\nacepto = "Tesorería"\n{mas}\n'


def test_el_ejemplo_encuentra_lo_sembrado_y_nada_mas(tmp_path, capsys):
    salida = tmp_path / "r.json"
    rutas = [str(EJEMPLO / n) for n in ("viejo.csv", "nuevo.csv", "reglas.toml")]
    assert main([*rutas, "--json", str(salida)]) == 1
    dado = json.loads(salida.read_text(encoding="utf-8"))
    assert {que: d["cuantas"] for que, d in dado["diferencias"].items()} == {"fec_pago": 1, SOBRA: 1}
    volteada = {"llave": "1044", "viejo": "06/11/2026", "nuevo": "2026-06-11"}
    assert dado["diferencias"]["fec_pago"]["ejemplos"] == [volteada]
    assert [a["cuantas"] for a in dado["aceptadas"]] == [4, 2]
    assert dado["aceptados"] == 5 and dado["avisos"] == [] and not dado["cuadra"]
    assert "NO CUADRA" in capsys.readouterr().out


def test_dos_exportaciones_iguales_cuadran(cotejar):
    assert cotejar("id,a\n1,x\n2,y\n", "id,a\n2,y\n1,x\n").cuadra


def test_una_sola_celda_alterada_siempre_aparece(cotejar):
    """300 tablas al azar con una celda cambiada: la encuentra en su renglón y su columna, y no señala otra."""
    azar = random.Random(20261226)
    for _ in range(300):
        filas = [[str(i), *(str(azar.randrange(3)) for _ in range(4))] for i in range(azar.randrange(1, 12))]
        fila, col = azar.randrange(len(filas)), azar.randrange(4)
        otras = [f[:] for f in filas]
        otras[fila][col + 1] = "7"
        azar.shuffle(otras)
        r = cotejar(*("id,a,b,c,d\n" + "".join(",".join(f) + "\n" for f in t) for t in (filas, otras)))
        assert {q: [e["llave"] for e in g.ejemplos] for q, g in r.grupos.items()} == {"abcd"[col]: [str(fila)]}


def test_lo_que_falta_y_lo_que_sobra(cotejar):
    r = cotejar("id,a\n1,x\n2,x\n3,x\n", "id,a\n1,x\n4,x\n")
    assert {q: [e["llave"] for e in g.ejemplos] for q, g in r.grupos.items()} == {FALTA: ["2", "3"], SOBRA: ["4"]}


@pytest.mark.parametrize(("viejo", "nuevo", "regla", "cuadra"), [
    ('"1,250.00"', "1250", 'a = "numero"', True),
    ("1.10", "1.1", 'a = "numero"', True),
    ("1.10", "1.1", "", False),                                                    # sin decirlo, es texto
    ("$5", "5", 'a = "numero"', True),
    ('"1.250,50"', "1250.50", 'a = { tipo = "numero", coma_decimal = "viejo" }', True),
    ('"1,5"', "15", 'a = "numero"', False),                                        # ni 1.5 ni 15: no se adivina
    ("0.30", "0.31", 'a = { tipo = "numero", tolerancia = "0.01" }', True),
    ("0.30", "0.32", 'a = { tipo = "numero", tolerancia = "0.01" }', False),
    ("05/11/2026", "2026-11-05", 'a = { tipo = "fecha", viejo = "%d/%m/%Y" }', True),
    ("05/11/2026", "05/11/2026", 'a = { tipo = "fecha", viejo = "%d/%m/%Y", nuevo = "%m/%d/%Y" }', False),
    ("9999-12-31", "9999-12-31", 'a = "fecha"', True),
    ("", "", 'a = { tipo = "fecha", viejo = "%d/%m/%Y" }', True),                  # sin fecha en los dos lados
    ("", "2026-11-05", 'a = "fecha"', False),
    ("nada", "nada", 'a = "numero"', True),
    ("nada", "otra", 'a = "numero"', False),
])
def test_como_se_lee_cada_columna(cotejar, viejo, nuevo, regla, cuadra):
    assert cotejar(f"id,a\n1,{viejo}\n", f"id,a\n1,{nuevo}\n", f"[leer]\n{regla}\n").cuadra is cuadra


def test_un_numero_largo_no_pierde_digitos():
    largo = "9" * 40
    assert numero(largo) != numero(largo[:-1] + "8")


def test_la_llave_se_encuentra_aunque_se_escriba_distinto(cotejar):
    regla = '[leer]\nid = "numero"\n'
    assert cotejar("id,a\n007,x\n10.0,y\n100,z\n", "id,a\n7,x\n10,y\n100,z\n", regla).cuadra
    with pytest.raises(ArchivoInvalido, match="no se puede leer la llave «A7»"):
        cotejar("id,a\nA7,x\n", "id,a\n7,x\n", regla)


def test_una_llave_de_dos_columnas_no_confunde_renglones(tmp_path):
    (tmp_path / "v.csv").write_text("a,b,c\nx|y,z,1\nx,y|z,2\n", encoding="utf-8")
    (tmp_path / "r.toml").write_text('llave = ["a", "b"]', encoding="utf-8")
    r = Cotejo(leer_reglas(tmp_path / "r.toml"), tmp_path / "v.csv", tmp_path / "v.csv").corre()
    assert r.cuadra and r.iguales == 2


def test_los_vacios_del_viejo_se_declaran(cotejar):
    assert not cotejar("id,a\n1,NULL\n", "id,a\n1,\n").cuadra
    assert cotejar("id,a\n1,NULL\n", "id,a\n1,\n", 'vacio = ["NULL"]\n').cuadra


@pytest.mark.parametrize(("viejo", "nuevo", "pista"), [
    ("1.10", "1.1", "mismo número"), (" x", "x", "espacios"), ("Pagada", "PAGADA", "mayúsculas"),
])
def test_dice_como_se_quitaria_la_diferencia_pero_no_la_quita(cotejar, viejo, nuevo, pista):
    r = cotejar(f"id,a\n1,{viejo}\n", f"id,a\n1,{nuevo}\n")
    assert not r.cuadra
    assert [pista in p for p in r.grupos["a"].pistas] == [True]


def test_una_diferencia_aceptada_cuadra_y_dice_cuantas(cotejar):
    r = cotejar("id,a\n1,P\n2,P\n", "id,a\n1,PAGADA\n2,PAGADA\n", acepta("a", 'viejo = "P"\nnuevo = "PAGADA"'))
    assert r.cuadra and r.explicadas == [2] and (r.iguales, r.aceptados) == (0, 2)


def test_una_explicacion_por_llaves_no_cubre_otras(cotejar):
    r = cotejar("id,a\n1,x\n2,x\n", "id,a\n1,y\n2,y\n", acepta("a", 'llaves = ["1"]'))
    assert [e["llave"] for e in r.grupos["a"].ejemplos] == ["2"]


@pytest.mark.parametrize(("que", "nuevo"), [
    ("a", "id,a\n1,x\n2,y\n"), (FALTA, "id,a\n1,x\n"), (SOBRA, "id,a\n1,x\n2,x\n3,x\n"),
])
def test_una_explicacion_que_lo_tapa_todo_no_deja_cuadrar(cotejar, que, nuevo):
    viejo = "id,a\n1,x\n2,x\n"
    r = cotejar(viejo, nuevo, acepta(que))
    assert not r.grupos and "taparía un error nuevo" in " ".join(r.avisos)
    assert cotejar(viejo, nuevo, acepta(que, "cuantas = 1")).cuadra
    assert "Se aceptaron 5 diferencias" in cotejar(viejo, nuevo, acepta(que, "cuantas = 5")).avisos[0]


@pytest.mark.parametrize(("viejo", "nuevo", "aviso"), [
    ("id,a,b\n1,x,y\n", "id,a\n1,x\n", "Sólo el viejo trae b"),
    ("id,a\n1,x\n", "id,a,b\n1,x,y\n", "Sólo el nuevo trae b"),
    ("id,a\n1,x\n1,x\n", "id,a\n1,x\n", "En el viejo la llave se repite (1)"),
    ("id,a\n1,x\n", "id,a\n1,x\n1,z\n", "En el nuevo la llave se repite (1)"),
    ("id,a\n", "id,a\n", "no se comparó nada"),
])
def test_lo_que_no_se_miro_impide_decir_que_cuadra(cotejar, viejo, nuevo, aviso):
    r = cotejar(viejo, nuevo)
    assert not r.grupos and not r.cuadra
    assert aviso in " ".join(r.avisos)


def test_un_archivo_vacio_no_cuadra_aunque_alguien_haya_aceptado_lo_que_falta(cotejar):
    assert not cotejar("id,a\n1,x\n", "id,a\n", acepta(FALTA, "cuantas = 1")).cuadra


def test_lo_que_se_ignora_lleva_motivo(cotejar):
    r = cotejar("id,a,b\n1,x,y\n", "id,a\n1,x\n", '[ignorar]\nb = "ya no se usa"\n')
    assert r.cuadra and r.ignoradas == {"b": "ya no se usa"}
    with pytest.raises(ReglaInvalida, match="b sin motivo"):
        cotejar("id,a\n", "id,a\n", '[ignorar]\nb = ""\n')


@pytest.mark.parametrize("columna", ["x", "05/11/2026", "11/2026", "10:30", "-5", "$0"])
def test_la_prueba_de_si_mismo_no_da_falsas_alarmas(cotejar, columna):
    """Cambiar el valor tiene que notarse con cualquier lectura, también si el formato no trae día o no trae año."""
    lecturas = {"05/11/2026": "%d/%m/%Y", "11/2026": "%m/%Y", "10:30": "%H:%M"}
    formato = lecturas.get(columna)
    regla = f'a = {{ tipo = "fecha", viejo = "{formato}", nuevo = "{formato}" }}' if formato else 'a = "numero"'
    assert cotejar(f"id,a\n1,{columna}\n", f"id,a\n1,{columna}\n", f"[leer]\n{regla}\n").avisos == []


def test_si_la_comparacion_se_descompone_lo_dice(cotejar, monkeypatch):
    monkeypatch.setattr(Columna, "iguales", lambda *_: True)
    r = cotejar("id,a\n1,x\n", "id,a\n1,y\n")
    assert not r.cuadra and "la comparación no lo notó" in r.avisos[0]


@pytest.mark.parametrize(("viejo", "error"), [
    ("id,a\n1,x\n2\n", "línea 3: 1 campos, y el encabezado tiene 2"),
    ("id,a,a\n1,x,x\n", "la columna a viene dos veces"),
    ('id,a\n1,"x\n', "v.csv"),
    ("otro,a\n1,x\n", "no trae la columna «id»"),
])
def test_un_archivo_a_medias_detiene_todo(cotejar, viejo, error):
    with pytest.raises(ArchivoInvalido, match=error):
        cotejar(viejo, "id,a\n1,x\n")


@pytest.mark.parametrize(("reglas", "error"), [
    ("[leer]\na = \"fechas\"\n", "no conozco el tipo «fechas»"),
    ("[leer]\na = { tipo = \"numero\", redondeo = 2 }\n", "no conozco redondeo"),
    ("[leer]\na = { tipo = \"numero\", tolerancia = \"poca\" }\n", "tolerancia un número"),
    ("colores = 1\n", "no conozco colores"),
    ("[archivo.viejo]\nhoja = \"1\"\n", "no conozco hoja"),
    ("[[explicado]]\nque = \"a\"\nporque = \"así es\"\n", "le falta acepto"),
    ("[leer\n", "r.toml"),
])
def test_una_regla_que_no_se_entiende_se_dice(cotejar, reglas, error):
    with pytest.raises(ReglaInvalida, match=error):
        cotejar("id,a\n1,x\n", "id,a\n1,x\n", reglas)


def test_explicar_una_columna_que_no_se_compara_es_un_error(cotejar):
    with pytest.raises(ArchivoInvalido, match="«z» no es una columna"):
        cotejar("id,a\n1,x\n", "id,a\n1,x\n", acepta("z"))


def test_el_comando_sale_dos_si_no_pudo_leer(tmp_path, capsys):
    reglas = tmp_path / "r.toml"
    assert main([str(EJEMPLO / "viejo.csv"), str(EJEMPLO / "nuevo.csv"), str(reglas)]) == 2
    reglas.write_text("", encoding="utf-8")
    assert main([str(EJEMPLO / "viejo.csv"), str(EJEMPLO / "nuevo.csv"), str(reglas)]) == 2
    assert "falta la llave" in capsys.readouterr().err
    reglas.write_text('llave = ["folio"]\n[archivo.viejo]\ncodificacion = "marciana"\n', encoding="utf-8")
    assert main([str(EJEMPLO / "viejo.csv"), str(EJEMPLO / "nuevo.csv"), str(reglas)]) == 2


def test_un_archivo_de_excel_en_espanol(tmp_path):
    """Lo que guarda Excel en México: punto y coma o coma, y acentos en cp1252."""
    (tmp_path / "v.csv").write_bytes("id;a\n1;Peña\n".encode("cp1252"))
    (tmp_path / "n.csv").write_text("id,a\n1,Peña\n", encoding="utf-8-sig")
    (tmp_path / "r.toml").write_text('llave = ["id"]\narchivo.viejo = { separador = ";", codificacion = "cp1252" }\n')
    assert Cotejo(leer_reglas(tmp_path / "r.toml"), tmp_path / "v.csv", tmp_path / "n.csv").corre().cuadra
