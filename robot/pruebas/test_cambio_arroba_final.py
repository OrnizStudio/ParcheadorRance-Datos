"""Cambio de @, revisión final (docs/canales.md §7.1): lo que la app necesita para pasar a su `uid` lo instalado de
antes de los `uid` sin dárselo a otro canal (regla P1).

- `anterioresIncompletos` en la raíz de `catalogo/canales.json`: la app no puede fiarse de ver ahí todos los @ dejados.
- `arrobaReusada` en la fila de un canal cuyo @ ya existió en `main` antes de él.
- Las 24 h de un @ dejado valen también para el Dueño cuando crea un canal a mano.
- El `uid` de un `canal.json` va escrito tal cual, sin escapes JSON.

Los dos campos son booleanos `true`; si no toca, no van (ausente = `false`).
"""

import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import cambio_arroba  # noqa: E402
import canales  # noqa: E402
import lector_app  # noqa: E402
import particion  # noqa: E402
import permisos as permisos_mod  # noqa: E402
import publicar  # noqa: E402
import test_fase_d_solicitudes as sol  # noqa: E402
from test_cambio_arroba import (ADMIN, AHORA, ALTAS_ORN, DUENO, NUEVO, Mundo, altas, base_canales,  # noqa: E402
                                canal_bytes, con_orn_viejo, hay, juzgar, main_base, miembros, mover, utc)
from test_fase_d_canales import OTRO, canal_json, main_con_dos_canales  # noqa: E402
from test_sueltos import CATALOGO, Propuesta  # noqa: E402

RUTA = publicar.RUTA_CANALES_MAIN
UID = "c-0123456789ab"
BARRA = chr(92)
# Un `0` y una `u` escritos con escapes JSON (la barra invertida no se escribe aquí tal cual a propósito).
CERO_ESCAPADO = (BARRA + "u0030").encode()
U_ESCAPADA = (BARRA + "u0075").encode()
ENE_ESCAPADA = (BARRA + "u00f1").encode()


def limpio(**carpetas):
    """`main` con el oficial y esos canales, todos con un `canal.json` que sale como canal."""
    return base_canales(ornizen=canal_bytes("ornizen"), **carpetas)


def historial_de(archivos, *mas):
    """Unas altas en las que cada canal de `archivos` se añadió una sola vez (y luego `mas`)."""
    arrobas = sorted(publicar.arrobas_con_canal_json(archivos))
    return altas(*[(a, "2026-01-01T00:00:00") for a in arrobas], *mas)


def publicado(archivos, historial, previo=None, avisos=None, ahora=AHORA, **mas):
    """(bytes, objeto) del `catalogo/canales.json` que se escribiría, o None si no hay nada que escribir."""
    hechos = publicar.regenerados(archivos, particion.texto_json(CATALOGO), previo,
                                  avisos if avisos is not None else [], ahora=ahora, altas=historial, **mas)
    if hechos is None or RUTA not in hechos:
        return None
    return hechos[RUTA], json.loads(hechos[RUTA])


def filas(objeto):
    return {c["id"]: c for c in objeto["canales"]}


def reusados(objeto):
    return sorted(c["id"] for c in objeto["canales"] if "arrobaReusada" in c)


class AnterioresIncompletos(unittest.TestCase):
    def test_con_todo_en_orden_no_va_ninguno_de_los_dos_campos(self):
        archivos = limpio(rance_a=canal_bytes("rance_a", uid=UID), rance_b=canal_bytes("rance_b"))
        avisos = []
        datos, objeto = publicado(archivos, historial_de(archivos), avisos=avisos)
        self.assertEqual([], avisos)
        self.assertEqual(["esquema", "versionCatalogo", "canales"], list(objeto))
        self.assertNotIn(b"anterioresIncompletos", datos)
        self.assertNotIn(b"arrobaReusada", datos)
        self.assertEqual({"ornizen", "rance_a", "rance_b"}, set(filas(objeto)))
        # Un `canal.json` que no es el de un canal (dentro de `parches/`, o fuera de `canales/`) no cuenta.
        archivos["canales/rance_a/parches/canal.json"] = b"{ roto"
        archivos["otra/rance_z/canal.json"] = b"{ roto"
        self.assertNotIn(b"anterioresIncompletos", publicado(archivos, historial_de(archivos))[0])

    def test_sin_ningun_canal(self):
        archivos = {r: d for r, d in limpio().items() if not r.endswith("/canal.json")}
        self.assertEqual(set(), publicar.arrobas_con_canal_json(archivos))
        datos, objeto = publicado(archivos, cambio_arroba.Altas())
        self.assertEqual([], objeto["canales"])
        self.assertNotIn("anterioresIncompletos", objeto)
        # Sin historial, ni siquiera vacío se fía.
        self.assertIs(True, publicado(archivos, None)[1]["anterioresIncompletos"])

    def test_sin_el_historial(self):
        archivos = limpio(rance_a=canal_bytes("rance_a"))
        avisos = []
        datos, objeto = publicado(archivos, None, avisos=avisos)
        self.assertIs(True, objeto["anterioresIncompletos"])
        self.assertEqual(["esquema", "versionCatalogo", "anterioresIncompletos", "canales"], list(objeto))
        self.assertTrue(any("anterioresIncompletos" in a and "historial" in a for a in avisos), avisos)
        self.assertEqual(["ornizen", "rance_a"], reusados(objeto))
        # Un historial vacío (no dice nada de nadie) no es «sin historial», pero cada @ cuenta como reusado.
        _, objeto = publicado(archivos, cambio_arroba.Altas())
        self.assertNotIn("anterioresIncompletos", objeto)
        self.assertEqual(["ornizen", "rance_a"], reusados(objeto))

    def test_un_canal_json_que_no_sale_como_fila(self):
        casos = {
            "ilegible": b"{ roto",
            "vacio": b"",
            "no_es_un_objeto": b"[1, 2]",
            "el_id_no_es_el_suyo": canal_bytes("otro_id"),
            "estado_raro": canal_bytes("estado_raro", estado="de_vacaciones"),
            "sin_estado": particion.texto_json({"esquema": 1, "id": "sin_estado", "nombre": "X"}),
            "enorme": b" " * (canales.TOPES["canal.json"] + 1),   # como lo deja `archivos_sueltos` si pasa del tope
            "binario": bytes(range(256)) * 8,
            "claves_repetidas": b'{"id": "claves_repetidas", "id": "claves_repetidas", "estado": "activo"}',
        }
        for nombre, datos in casos.items():
            with self.subTest(nombre):
                archivos = limpio(rance_a=canal_bytes("rance_a"), **{nombre: datos})
                avisos = []
                _, objeto = publicado(archivos, historial_de(archivos), avisos=avisos)
                self.assertIs(True, objeto["anterioresIncompletos"])
                self.assertEqual({"ornizen", "rance_a"}, set(filas(objeto)))
                self.assertTrue(any(f"@{nombre}" in a and "anterioresIncompletos" in a for a in avisos), avisos)
                # Lo demás no cambia: los otros canales no pasan a ser «reusados» por eso.
                self.assertEqual([], reusados(objeto))

    def test_dos_canales_con_el_mismo_uid(self):
        archivos = limpio(rance_a=canal_bytes("rance_a", uid=UID), rance_b=canal_bytes("rance_b", uid=UID),
                          rance_c=canal_bytes("rance_c"))
        _, objeto = publicado(archivos, historial_de(archivos))
        self.assertIs(True, objeto["anterioresIncompletos"])
        self.assertEqual({"ornizen", "rance_c"}, set(filas(objeto)))

    def test_una_carpeta_que_no_vale_como_arroba(self):
        for carpeta in ("No Vale", "ab", "x" * 21, "con-guion", "..", "c-0123456789ab"):
            with self.subTest(carpeta):
                archivos = limpio()
                archivos[f"canales/{carpeta}/canal.json"] = canal_bytes("rance_a")
                avisos = []
                _, objeto = publicado(archivos, historial_de(limpio()), avisos=avisos)
                self.assertIs(True, objeto["anterioresIncompletos"])
                # El nombre de la carpeta, que no vale como @, no llega al aviso.
                self.assertFalse(any(carpeta in a for a in avisos if carpeta != ".."), avisos)
                self.assertTrue(any("no vale como @" in a for a in avisos), avisos)

    def test_uno_que_no_es_un_archivo_normal_lo_dicen_las_rutas_del_arbol(self):
        archivos = limpio(rance_a=canal_bytes("rance_a"))
        historial = historial_de(archivos)
        self.assertNotIn("anterioresIncompletos", publicado(archivos, historial, rutas_canales=[])[1])
        self.assertNotIn("anterioresIncompletos", publicado(archivos, historial, rutas_canales=list(archivos))[1])
        for ruta in ("canales/enlace/canal.json", "canales/carpeta/canal.json/dentro.txt",
                     "canales/rance_z/canal.json"):
            with self.subTest(ruta):
                _, objeto = publicado(archivos, historial, rutas_canales=[*archivos, ruta])
                self.assertIs(True, objeto["anterioresIncompletos"])
        # Lo que no es el `canal.json` de una carpeta de `canales/`, o no es una ruta, no cuenta ni tumba nada.
        raras = ["canales/rance_a/parches/canal.json", "canales/canal.json", "canal.json", "", "canales//", None, 5,
                 b"canales/x/canal.json", "x" * 100_000]
        self.assertNotIn("anterioresIncompletos", publicado(archivos, historial, rutas_canales=raras)[1])

    def test_si_no_caben_los_id_anteriores(self):
        anteriores = [f"rance_c{i}" for i in range(6)]
        archivos = limpio(rance_c=canal_bytes("rance_c", [{"id": a} for a in anteriores], uid="rance_c0"))
        historial = historial_de(archivos, ("rance_c0", "2026-01-01T00:00:00"))
        _, completo = publicado(archivos, historial)
        self.assertNotIn("anterioresIncompletos", completo)
        self.assertEqual(anteriores, filas(completo)["rance_c"]["idAnteriores"])
        tope = publicar.TOPE_CANALES_MAIN
        try:
            sin = publicar.canales_para_main(archivos, con_anteriores=False, altas=historial)
            justo = len(publicar._json({"esquema": 1, "versionCatalogo": lector_app.VERSION_MAXIMA,
                                        "anterioresIncompletos": True, "canales": sin}))
            publicar.TOPE_CANALES_MAIN = justo
            avisos = []
            datos, objeto = publicado(archivos, historial, avisos=avisos)
            self.assertLessEqual(len(datos), justo)
            self.assertIs(True, objeto["anterioresIncompletos"])
            self.assertNotIn("idAnteriores", filas(objeto)["rance_c"])
            self.assertTrue(any("no caben" in a for a in avisos), avisos)
            # Un byte menos y ya no cabe ni sin ellos: no se escribe (y no sale un `canales.json` a medias).
            publicar.TOPE_CANALES_MAIN = justo - 1
            self.assertIsNone(publicado(archivos, historial))
        finally:
            publicar.TOPE_CANALES_MAIN = tope

    def test_la_comparacion_con_el_anterior(self):
        archivos = limpio(rance_a=canal_bytes("rance_a"))
        historial = historial_de(archivos)
        def paso(de, canales_main, catalogo_main):
            """Lo que se escribiría con ese `main` (los dos archivos), o None si no hay nada que escribir."""
            return publicar.regenerados(de, catalogo_main, canales_main, [], ahora=AHORA, altas=historial)
        primero = paso(archivos, None, particion.texto_json(CATALOGO))
        catalogo, datos = primero[permisos_mod.RUTA_CATALOGO], primero[RUTA]
        objeto = json.loads(datos)
        self.assertNotIn("anterioresIncompletos", objeto)
        self.assertIsNone(paso(archivos, datos, catalogo))
        # Aparece un `canal.json` roto: las filas son las mismas, pero la raíz cambia, así que se reescribe (y con
        # el catálogo, que sube de versión: la app solo usa `canales.json` si es de la versión de su catálogo).
        rotos = dict(archivos, **{"canales/roto/canal.json": b"{"})
        segundo = paso(rotos, datos, catalogo)
        con_marca = json.loads(segundo[RUTA])
        self.assertEqual(objeto["canales"], con_marca["canales"])
        self.assertIs(True, con_marca["anterioresIncompletos"])
        self.assertEqual(objeto["versionCatalogo"] + 1, con_marca["versionCatalogo"])
        self.assertEqual(con_marca["versionCatalogo"],
                         json.loads(segundo[permisos_mod.RUTA_CATALOGO])["versionCatalogo"])
        # Sigue igual: nada que escribir (si no, subiría la versión en cada publicación).
        self.assertIsNone(paso(rotos, segundo[RUTA], segundo[permisos_mod.RUTA_CATALOGO]))
        # Se arregla: la marca se quita (otra escritura).
        tercero = paso(archivos, segundo[RUTA], segundo[permisos_mod.RUTA_CATALOGO])
        self.assertNotIn("anterioresIncompletos", json.loads(tercero[RUTA]))
        self.assertEqual(con_marca["versionCatalogo"] + 1, json.loads(tercero[RUTA])["versionCatalogo"])
        # Un anterior con la marca escrita de otra forma (a mano) no cuenta como igual: se reescribe bien.
        for raro in (1, 0, "true", "sí", None, [], {"x": 1}):
            with self.subTest(raro=raro):
                a_mano = particion.texto_json(dict(con_marca, anterioresIncompletos=raro))
                hecho = paso(rotos, a_mano, segundo[permisos_mod.RUTA_CATALOGO])
                self.assertIs(True, json.loads(hecho[RUTA])["anterioresIncompletos"])
                a_mano = particion.texto_json(dict(objeto, anterioresIncompletos=raro))
                self.assertNotIn("anterioresIncompletos", json.loads(paso(archivos, a_mano, catalogo)[RUTA]))
        # Un `false` escrito es lo mismo que no llevarlo.
        self.assertIsNone(paso(archivos, particion.texto_json(dict(objeto, anterioresIncompletos=False)), catalogo))
        # Un anterior ilegible, vacío o que no es un objeto: se escribe de nuevo.
        for previo in (b"", b"{ roto", b"[]", b"null", b"\xff\xfe"):
            self.assertIsNotNone(paso(archivos, previo, catalogo))

    def test_lo_lee_el_lector_de_la_app(self):
        archivos = limpio(rance_a=canal_bytes("rance_a"), roto=b"{")
        datos, _ = publicado(archivos, None)
        leido = lector_app.leer(datos)
        self.assertIs(True, leido["anterioresIncompletos"])
        self.assertTrue(all(c["arrobaReusada"] is True for c in leido["canales"]))
        self.assertEqual(1, datos.count(b'"anterioresIncompletos":true,'))
        self.assertLessEqual(len(datos), permisos_mod.tope_de_lectura(RUTA))

    def test_muchos_rotos_no_hinchan_el_aviso(self):
        archivos = limpio()
        for i in range(300):
            archivos[f"canales/roto_{i:04}/canal.json"] = b"{"
        avisos = []
        _, objeto = publicado(archivos, historial_de(limpio()), avisos=avisos)
        self.assertIs(True, objeto["anterioresIncompletos"])
        self.assertEqual(["ornizen"], list(filas(objeto)))
        aviso = next(a for a in avisos if "anterioresIncompletos" in a)
        self.assertIn("300 `canal.json`", aviso)
        self.assertIn("…", aviso)
        self.assertLess(len(aviso), 500)


class ArrobaReusada(unittest.TestCase):
    def mundo(self):
        m = Mundo()
        m.archivos["canales/ornizen/canal.json"] = canal_bytes("ornizen")
        return m

    def publicar(self, m, cuando="2026-12-01T00:00:00", **mas):
        return publicado(m.archivos, m.altas(), ahora=utc(cuando), **mas)[1]

    def test_el_dueno_borra_un_canal_y_otro_pide_ese_arroba(self):
        m = self.mundo()
        m.crear("kkk", "2026-06-01T00:00:00")
        m.crear("otro", "2026-06-01T00:00:00")
        self.assertEqual([], reusados(self.publicar(m)))
        m.borrar("kkk")
        self.assertEqual([], reusados(self.publicar(m)))
        m.crear("kkk", "2026-08-01T00:00:00", uid="c-00000000beef", nombre="Otros")
        objeto = self.publicar(m)
        self.assertEqual(["kkk"], reusados(objeto))
        self.assertIs(True, filas(objeto)["kkk"]["arrobaReusada"])
        self.assertEqual("c-00000000beef", filas(objeto)["kkk"]["uid"])
        self.assertNotIn("anterioresIncompletos", objeto)
        # Y otra vez más (tres altas): sigue siendo solo `true`.
        m.borrar("kkk")
        m.crear("kkk", "2026-09-01T00:00:00", uid="c-00000000cafe")
        self.assertIs(True, filas(self.publicar(m))["kkk"]["arrobaReusada"])

    def test_alguien_toma_un_arroba_dejado(self):
        m = self.mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        m.crear("ttt", "2026-06-01T00:00:00")
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        self.assertEqual([], reusados(self.publicar(m)))      # @www es nuevo; @vvv quedó libre
        self.assertEqual([], m.cambiar("ttt", "vvv", "2026-07-03T09:00:00"))
        objeto = self.publicar(m)
        self.assertEqual(["vvv"], reusados(objeto))           # T tiene hoy @vvv, que fue de V
        self.assertEqual("ttt", filas(objeto)["vvv"]["uid"])
        self.assertNotIn("arrobaReusada", filas(objeto)["www"])
        # Tampoco con un canal nuevo en el @ que dejó T.
        m.crear("ttt", "2026-07-10T00:00:00", uid="c-00000000beef")
        self.assertEqual(["ttt", "vvv"], reusados(self.publicar(m)))

    def test_a_b_a_no_se_distingue(self):
        m = self.mundo()
        m.crear("aaa", "2026-06-01T00:00:00")
        self.assertEqual([], m.cambiar("aaa", "bbb", "2026-07-01T00:00:00"))
        self.assertEqual([], m.cambiar("bbb", "aaa", "2026-08-01T00:00:00"))
        objeto = self.publicar(m)
        # Es el mismo canal (mismo uid), pero su carpeta se ha creado dos veces: lleva la marca. La app busca antes
        # por `uid`, así que no pierde nada.
        self.assertEqual(["aaa"], reusados(objeto))
        self.assertEqual("aaa", filas(objeto)["aaa"]["uid"])

    def test_va_con_o_sin_los_anteriores(self):
        m = self.mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        m.borrar("vvv")
        m.crear("vvv", "2026-08-01T00:00:00", uid="c-00000000beef")
        for con_anteriores in (True, False):
            entradas = {e["id"]: e for e in publicar.canales_para_main(m.archivos, con_anteriores, AHORA, m.altas())}
            self.assertIs(True, entradas["vvv"]["arrobaReusada"])
            self.assertNotIn("arrobaReusada", entradas["ornizen"])

    def test_sin_historial_seguro_la_llevan_todas(self):
        archivos = limpio(rance_a=canal_bytes("rance_a"), rance_b=canal_bytes("rance_b"))
        for historial in (None, cambio_arroba.Altas(), altas(("otro_canal", "2026-01-01T00:00:00"))):
            entradas = publicar.canales_para_main(archivos, altas=historial)
            self.assertEqual([True] * 3, [e.get("arrobaReusada") for e in entradas])
        # Con el historial de uno solo, los demás (de los que no dice nada) la llevan.
        entradas = {e["id"]: e for e in publicar.canales_para_main(
            archivos, altas=altas(("rance_a", "2026-01-01T00:00:00")))}
        self.assertEqual(["ornizen", "rance_b"], sorted(c for c, e in entradas.items() if "arrobaReusada" in e))

    def test_cuantas(self):
        historial = altas(("aaa", "2026-01-01T00:00:00"), ("bbb", "2026-01-02T00:00:00"),
                          ("aaa", "2026-01-03T00:00:00"))
        self.assertEqual((2, 1, 0), (historial.cuantas("aaa"), historial.cuantas("bbb"), historial.cuantas("ccc")))
        self.assertEqual(0, cambio_arroba.Altas().cuantas("aaa"))
        for raro in ("", None, 5, ("aaa",), ["aaa"], {"a": 1}, "x" * 100_000):
            self.assertEqual(0, historial.cuantas(raro), raro)
        # Un @ añadido muchísimas veces.
        muchas = cambio_arroba.Altas([("aaa", utc("2026-01-01T00:00:00"))] * 50_000)
        self.assertEqual(50_000, muchas.cuantas("aaa"))


class Tamano(unittest.TestCase):
    PEOR = {"id": "a" * 20, "uid": "u" * 20, "estado": "bloqueado", "verificado": False,
            "paquetes": [f"{'o' * 38}{i}/{'r' * 100}" for i in range(3)], "adultos": False,
            "arrobaReusada": True, "ultimoCambio": "2026-11-29T12:00:00Z"}

    def test_lo_que_pesa_cada_campo(self):
        sin = {k: v for k, v in self.PEOR.items() if k != "arrobaReusada"}
        self.assertEqual(21, len(publicar._json(self.PEOR)) - len(publicar._json(sin)))
        self.assertEqual(21, len('"arrobaReusada":true,'))
        raiz = {"esquema": 1, "versionCatalogo": 7, "canales": []}
        con = {"esquema": 1, "versionCatalogo": 7, "anterioresIncompletos": True, "canales": []}
        self.assertEqual(29, len(publicar._json(con)) - len(publicar._json(raiz)))
        self.assertEqual(29, len('"anterioresIncompletos":true,'))

    def test_cuantos_canales_caben_en_el_peor_caso(self):
        por_canal = len(publicar._json(self.PEOR)) + 1  # con su coma
        self.assertLessEqual(por_canal, 625)
        self.assertGreaterEqual(por_canal, 605)

        def pesa(cuantos):
            lista = [dict(self.PEOR, id=f"{i:020}") for i in range(cuantos)]
            return len(publicar._json({"esquema": 1, "versionCatalogo": lector_app.VERSION_MAXIMA,
                                       "anterioresIncompletos": True, "canales": lista}))
        # Con todo en contra (sin historial: todas con `arrobaReusada`, uid de 20, `ultimoCambio`), caben 6 700.
        self.assertLessEqual(pesa(6700), publicar.TOPE_CANALES_MAIN)
        self.assertGreater(pesa(7000), publicar.TOPE_CANALES_MAIN)
        self.assertGreater(publicar.TOPE_CANALES_MAIN // por_canal, 5000)

    def test_cinco_mil_canales_sin_historial(self):
        archivos = limpio()
        for i in range(5000):
            cid = f"canal_{i:05}_largo"
            canal = canal_json(cid, nombre=f"Grupo {i}", paquetes=(
                f"{'o' * 33}{i:05}/{'r' * 100}", f"{'p' * 33}{i:05}/{'r' * 100}", f"{'q' * 33}{i:05}/{'r' * 100}"))
            canal["uid"] = f"c-{i:012x}"
            archivos[f"canales/{cid}/canal.json"] = particion.texto_json(canal)
        inicio = time.perf_counter()
        avisos = []
        datos, objeto = publicado(archivos, None, avisos=avisos)
        tarda = time.perf_counter() - inicio
        self.assertLess(tarda, 60, f"publicar 5 000 canales tardó {tarda:.1f} s")
        self.assertLessEqual(len(datos), publicar.TOPE_CANALES_MAIN)
        self.assertEqual(5001, len(objeto["canales"]))
        self.assertIs(True, objeto["anterioresIncompletos"])
        self.assertEqual(5001, len(reusados(objeto)))
        self.assertFalse(any("pasaría de" in a for a in avisos), avisos)
        # Con el historial en orden, ninguna.
        _, objeto = publicado(archivos, historial_de(archivos))
        self.assertEqual([], reusados(objeto))
        self.assertNotIn("anterioresIncompletos", objeto)


class VeinticuatroHorasParaElDueno(unittest.TestCase):
    """El oficial dejó @orn_viejo el 24 a las 10:00 (`ALTAS_ORN`): libre el 25 a las 10:00:00 en punto."""

    ANTES, EN_PUNTO = "2026-11-25T09:59:59", "2026-11-25T10:00:00"

    def a_mano(self, arroba="orn_viejo", solo=None, main=None):
        p = Propuesta(main if main is not None else con_orn_viejo())
        canal = canal_json(arroba, nombre="Hecho a mano", paquetes=())
        canal["uid"] = "c-00000000aaaa"
        if solo is None or solo == "canal.json":
            p.poner(f"canales/{arroba}/canal.json", canal)
        if solo is None or solo == "miembros.json":
            p.poner(f"canales/{arroba}/miembros.json", miembros())
        return p

    def test_el_dueno_a_las_23_59_59_no_y_a_las_24_00_00_si(self):
        motivos = juzgar(self.a_mano(), DUENO, ahora=utc(self.ANTES), altas=ALTAS_ORN)
        self.assertTrue(hay(motivos, "bloqueado 24 horas"), motivos)
        self.assertTrue(hay(motivos, "2026-11-25 a las 10:00:00 (UTC)"), motivos)
        self.assertTrue(hay(motivos, "también para el Dueño"), motivos)
        self.assertEqual([], juzgar(self.a_mano(), DUENO, ahora=utc(self.EN_PUNTO), altas=ALTAS_ORN))
        self.assertEqual([], juzgar(self.a_mano(), DUENO, ahora=utc("2027-01-01T00:00:00"), altas=ALTAS_ORN))
        # Recién dejado (el mismo segundo de la fusión): bloqueado.
        self.assertTrue(hay(juzgar(self.a_mano(), DUENO, ahora=utc("2026-11-24T10:00:00"), altas=ALTAS_ORN),
                            "bloqueado 24 horas"))

    def test_quien_no_es_el_dueno_a_las_23_59_59_no_y_a_las_24_00_00_si(self):
        def pedir():
            return sol.nuevo_canal(con_orn_viejo(main_con_dos_canales()), canal="orn_viejo")
        motivos = sol.juzgar(pedir(), ahora=utc(self.ANTES), altas=ALTAS_ORN)
        self.assertTrue(hay(motivos, "bloqueado 24 horas"), motivos)
        self.assertEqual([], sol.juzgar(pedir(), ahora=utc(self.EN_PUNTO), altas=ALTAS_ORN))
        # Y sin solicitud (un `canal.json` suelto en ese @): no es del Dueño, así que no pasa ni antes ni después.
        suelto = self.a_mano(solo="canal.json")
        for cuando in (self.ANTES, self.EN_PUNTO):
            self.assertTrue(juzgar(suelto, ADMIN, ahora=utc(cuando), altas=ALTAS_ORN))

    def test_tampoco_un_archivo_suelto_en_esa_carpeta(self):
        for solo in ("canal.json", "miembros.json"):
            p = self.a_mano(solo=solo)
            self.assertTrue(hay(juzgar(p, DUENO, ahora=utc(self.ANTES), altas=ALTAS_ORN), "bloqueado 24 horas"), solo)
        p = Propuesta(con_orn_viejo())
        p.poner("canales/orn_viejo/logo.png", b"\x89PNG\r\n\x1a\nlogo")
        self.assertTrue(hay(juzgar(p, DUENO, ahora=utc(self.ANTES), altas=ALTAS_ORN), "bloqueado 24 horas"))

    def test_sin_historial_bloqueado_de_mas(self):
        for sin in (None, altas(), altas(("orn_viejo", "2026-01-01T00:00:00"))):
            self.assertTrue(hay(juzgar(self.a_mano(), DUENO, ahora=utc("2027-06-01T00:00:00"), altas=sin),
                                "bloqueado 24 horas"))

    def test_lo_demas_del_dueno_sigue_igual(self):
        # Otro @ (uno que nadie ha dejado), a cualquier hora.
        self.assertEqual([], juzgar(self.a_mano("hecho_a_mano"), DUENO, ahora=utc(self.ANTES), altas=ALTAS_ORN))
        # Cambiar otro canal mientras ese @ está bloqueado.
        p = Propuesta(con_orn_viejo())
        p.cambiar(f"canales/{OTRO}/canal.json", lambda c: c.update(descripcion="Otra"))
        self.assertEqual([], juzgar(p, DUENO, ahora=utc(self.ANTES), altas=ALTAS_ORN))
        # Sin ningún canal que haya cambiado de @, el historial ni se pide.
        def no_se_pide():
            raise AssertionError("no hacía falta el historial")
        self.assertEqual([], juzgar(self.a_mano(main=main_base()), DUENO, ahora=utc(self.ANTES), altas=no_se_pide))

    def test_muchos_dejados_a_la_vez(self):
        main = main_base()
        sucesos = []
        for i in range(300):
            cid = f"canal_{i:04}"
            main[f"canales/{cid}/canal.json"] = canal_bytes(cid, [{"id": f"viejo_{i:04}"}], uid=f"viejo_{i:04}")
            sucesos += [(f"viejo_{i:04}", "2026-01-01T00:00:00"), (cid, "2026-11-24T10:00:00")]
        historial = altas(*sucesos)
        p = Propuesta(main)
        for i in range(300):
            p.poner(f"canales/viejo_{i:04}/miembros.json", miembros())
        motivos = juzgar(p, DUENO, ahora=utc(self.ANTES), altas=historial)
        self.assertTrue(hay(motivos, "bloqueado 24 horas"))
        self.assertLessEqual(len(motivos), 400)


def con_uid_escapado(datos: bytes) -> bytes:
    """El mismo `canal.json`, con el primer `0` de su `uid` escrito con un escape JSON (dice lo mismo al leerlo)."""
    assert datos.count(b'"uid": "c-0') == 1
    return datos.replace(b'"uid": "c-0', b'"uid": "c-' + CERO_ESCAPADO, 1)


def con_clave_escapada(datos: bytes) -> bytes:
    assert b'"uid"' in datos
    return datos.replace(b'"uid"', b'"' + U_ESCAPADA + b'id"', 1)


class UidSinEscapes(unittest.TestCase):
    def canal(self, **campos):
        return particion.texto_json({**canal_json("rance_fr", nombre="Galos", paquetes=()), "uid": UID, **campos})

    def test_el_escape_dice_lo_mismo_al_leerlo(self):
        normal = self.canal()
        for escapado in (con_uid_escapado(normal), con_clave_escapada(normal)):
            self.assertNotEqual(normal, escapado)
            self.assertEqual(json.loads(normal), json.loads(escapado))
            self.assertEqual(UID, canales.leer_json_estricto(escapado, "x")["uid"])

    def test_uid_escrito_tal_cual(self):
        vale = canales.uid_escrito_tal_cual
        normal = self.canal()
        objeto = json.loads(normal)
        self.assertTrue(vale(normal, objeto))
        self.assertFalse(vale(con_uid_escapado(normal), objeto))
        self.assertFalse(vale(con_clave_escapada(normal), objeto))
        # Escapes en otras claves o en otros valores: no molestan.
        otros = self.canal(nombre="Espaaol").replace(b"Espaaol", b"Espa" + ENE_ESCAPADA + b"ol")
        self.assertEqual("Espa" + chr(0xf1) + "ol", json.loads(otros)["nombre"])
        self.assertTrue(vale(otros, json.loads(otros)))
        otra_clave = normal.replace(b'"nombre"', b'"nom' + (BARRA + "u0062").encode() + b're"', 1)
        self.assertEqual(objeto, json.loads(otra_clave))
        self.assertTrue(vale(otra_clave, objeto))
        # Con espacios o saltos alrededor de los dos puntos, o todo en una línea.
        for forma in (b'{"uid":"%s"}', b'{ "uid" : "%s" }', b'{\r\n\t"uid"\r\n:\r\n\t"%s"\r\n}', b'{"a":1,"uid": "%s"}'):
            datos = forma % UID.encode()
            self.assertTrue(vale(datos, json.loads(datos)), forma)
        # El uid citado tal cual en otro campo no vale por el del campo `uid` escapado.
        citado = con_uid_escapado(self.canal(descripcion=f'El "uid": "{UID}" es nuestro', nombre=UID))
        self.assertEqual(UID, json.loads(citado)["uid"])
        self.assertFalse(vale(citado, json.loads(citado)))
        # Un canal de antes de los uid (su uid es un @): la misma regla.
        viejo = b'{"uid": "rance_es"}'
        self.assertTrue(vale(viejo, json.loads(viejo)))
        escapado = b'{"uid": "rance_' + (BARRA + "u0065").encode() + b's"}'
        self.assertEqual({"uid": "rance_es"}, json.loads(escapado))
        self.assertFalse(vale(escapado, json.loads(escapado)))
        # Sin `uid`, o con uno que no vale (eso lo dice `validar_canal`), no hay nada que exigir aquí.
        for sin in ({}, {"uid": None}, {"uid": 5}, {"uid": ["x"]}, {"uid": "NO VALE"}, {"uid": ""}, None, [], "x"):
            self.assertTrue(vale(b"{}", sin), sin)
        # Sin el texto, o vacío, o enorme sin el uid: no está.
        for datos in (None, "texto", b"", b" " * 1_000_000, b'"uid"' * 100_000):
            self.assertFalse(vale(datos, objeto), str(datos)[:20])
        grande = b'{"relleno": "' + b"x" * 1_000_000 + b'", "uid": "' + UID.encode() + b'"}'
        self.assertTrue(vale(grande, {"uid": UID}))
        self.assertTrue(vale(bytearray(normal), objeto))

    def test_el_dueno_a_mano(self):
        def crear(datos):
            p = Propuesta(main_base())
            p.poner("canales/rance_fr/canal.json", datos)
            p.poner("canales/rance_fr/miembros.json", miembros())
            return juzgar(p, DUENO)
        self.assertEqual([], crear(self.canal()))
        for escapado in (con_uid_escapado(self.canal()), con_clave_escapada(self.canal())):
            motivos = crear(escapado)
            self.assertTrue(hay(motivos, "sin escapes JSON"), motivos)
            self.assertTrue(hay(motivos, "`canales/rance_fr/canal.json` › `uid`"), motivos)

    def test_una_solicitud_de_canal_nuevo(self):
        self.assertEqual([], sol.juzgar(sol.nuevo_canal()))
        for escapar in (con_uid_escapado, con_clave_escapada):
            p = sol.nuevo_canal()
            p.despues[sol.CANAL_NUEVO] = escapar(p.despues[sol.CANAL_NUEVO])
            self.assertEqual(sol.UID_NUEVO, json.loads(p.despues[sol.CANAL_NUEVO])["uid"])
            self.assertTrue(hay(sol.juzgar(p), "sin escapes JSON"), sol.juzgar(p))
            # Aunque el historial diga que ese uid no se ha usado (justo lo que no vería con escapes).
            self.assertTrue(hay(sol.juzgar(p, uid_usado=lambda uid: False), "sin escapes JSON"))

    def test_un_cambio_de_arroba(self):
        ruta = f"canales/{NUEVO}/canal.json"
        self.assertEqual([], juzgar(mover(main_base(uid=UID))))
        for escapar in (con_uid_escapado, con_clave_escapada):
            for permisos in (None, DUENO):
                p = mover(main_base(uid=UID))
                p.despues[ruta] = escapar(p.despues[ruta])
                self.assertEqual(UID, json.loads(p.despues[ruta])["uid"])
                motivos = juzgar(p, permisos)
                self.assertTrue(hay(motivos, "sin escapes JSON"), motivos)

    def test_al_cambiar_un_canal_que_existe(self):
        ruta = f"canales/{OTRO}/canal.json"
        p = Propuesta(main_base(uid=UID))
        p.cambiar(ruta, lambda c: c.update(descripcion="Otra descripción"))
        self.assertEqual([], juzgar(p, ADMIN))
        p.despues[ruta] = con_uid_escapado(p.despues[ruta])
        for permisos in (ADMIN, DUENO):
            self.assertTrue(hay(juzgar(p, permisos), "sin escapes JSON"), permisos)
        # Si el de `main` ya lo llevaba escapado (de antes de esta regla, o puesto a mano), el siguiente cambio lo
        # tiene que dejar escrito tal cual: es el mismo `uid`, así que se acepta.
        main = main_base(uid=UID)
        main[ruta] = con_uid_escapado(main[ruta])
        p = Propuesta(main)
        p.despues[ruta] = p.despues[ruta].replace(b'"descripcion": ""', b'"descripcion": "Otra"')
        self.assertNotEqual(main[ruta], p.despues[ruta])
        self.assertTrue(hay(juzgar(p, ADMIN), "sin escapes JSON"))
        p.poner(ruta, {**json.loads(main[ruta]), "descripcion": "Otra"})
        self.assertEqual([], juzgar(p, ADMIN))


class ConGit(unittest.TestCase):
    """Con git de verdad: el historial dice qué @ se han reusado, y `git log -G` encuentra un `uid` escrito tal cual."""

    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.carpeta.name)
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *argumentos, cuando=None, entrada=None):
        entorno = {**os.environ, "GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@p", "GIT_COMMITTER_NAME": "p",
                   "GIT_COMMITTER_EMAIL": "p@p", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        if cuando is not None:
            entorno["GIT_COMMITTER_DATE"] = entorno["GIT_AUTHOR_DATE"] = cuando + "+00:00"
        return subprocess.run(["git", "-c", "core.autocrlf=false", *argumentos], check=True, capture_output=True,
                              env=entorno, input=entrada).stdout.decode().strip()

    def escribir(self, ruta, datos):
        destino = pathlib.Path(self.carpeta.name, ruta)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)

    def commit(self, cuando):
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", "cambio", cuando=cuando)
        return self.git("rev-parse", "HEAD")

    def canal(self, arroba, **campos):
        self.escribir(f"canales/{arroba}/canal.json", canal_bytes(arroba, **campos))

    def test_un_arroba_borrado_y_vuelto_a_crear(self):
        self.canal("ornizen")
        self.canal("kkk")
        self.canal("otro")
        self.commit("2026-06-01T00:00:00")
        self.git("rm", "-r", "--quiet", "canales/kkk")
        self.commit("2026-07-01T00:00:00")
        self.canal("kkk", uid="c-00000000beef")
        # `otro` se muda a @nuevo (una carpeta que no había existido): no es un @ reusado.
        self.git("mv", "canales/otro", "canales/nuevo")
        self.canal("nuevo", uid="otro", idAnteriores=[{"id": "otro"}])
        cabeza = self.commit("2026-08-01T00:00:00")
        historial = permisos_mod.altas_de_canales(cabeza)
        self.assertEqual((1, 2, 1, 1), tuple(historial.cuantas(a) for a in ("ornizen", "kkk", "otro", "nuevo")))
        archivos = base_canales()
        for ruta in publicar._rutas_de_canal_json(cabeza):
            archivos[ruta] = self.git("show", f"{cabeza}:{ruta}").encode() + b"\n"
        _, objeto = publicado(archivos, historial, ahora=utc("2026-08-02T00:00:00"),
                              rutas_canales=publicar._rutas_de_canal_json(cabeza))
        self.assertEqual(["kkk"], reusados(objeto))
        self.assertNotIn("anterioresIncompletos", objeto)
        self.assertEqual(["otro"], filas(objeto)["nuevo"]["idAnteriores"])
        # Un clon superficial no tiene el historial: todas con la marca y la raíz incompleta.
        origen = pathlib.Path(self.carpeta.name).as_uri()
        with tempfile.TemporaryDirectory() as copia:
            self.git("clone", "--quiet", "--depth", "1", origen, copia)
            os.chdir(copia)
            try:
                self.assertIsNone(permisos_mod.altas_de_canales(cabeza))
            finally:
                os.chdir(self.carpeta.name)
        _, objeto = publicado(archivos, None)
        self.assertEqual(["kkk", "nuevo", "ornizen"], reusados(objeto))
        self.assertIs(True, objeto["anterioresIncompletos"])

    def test_las_rutas_del_arbol_ven_lo_que_no_es_un_archivo_normal(self):
        self.canal("ornizen")
        self.escribir("canales/ornizen/parches/canal.json", b"{}")
        self.escribir("canales/carpeta/canal.json/dentro.txt", b"x")
        self.escribir("otra/zzz/canal.json", b"{}")
        self.escribir("canales/suelto.json", b"{}")
        self.git("add", "-A")
        blob = self.git("hash-object", "-w", "--stdin", entrada=b"../ornizen/canal.json")
        self.git("update-index", "--add", "--cacheinfo", f"120000,{blob},canales/enlace/canal.json")
        normal = self.git("hash-object", "-w", "--stdin", entrada=canal_bytes("ejecutable"))
        self.git("update-index", "--add", "--cacheinfo", f"100755,{normal},canales/ejecutable/canal.json")
        self.git("commit", "--quiet", "-m", "raros", cuando="2026-06-01T00:00:00")
        cabeza = self.git("rev-parse", "HEAD")
        rutas = publicar._rutas_de_canal_json(cabeza)
        self.assertEqual(["canales/carpeta/canal.json/dentro.txt", "canales/ejecutable/canal.json",
                          "canales/enlace/canal.json", "canales/ornizen/canal.json"], sorted(rutas))
        # `archivos_sueltos` solo lee el archivo normal: sin las rutas del árbol, los otros no se echarían de menos.
        leidos = permisos_mod.archivos_sueltos(cabeza)
        self.assertEqual({"ornizen"}, publicar.arrobas_con_canal_json(leidos))
        self.assertEqual({"ornizen", "carpeta", "ejecutable", "enlace"}, publicar.arrobas_con_canal_json(leidos, rutas))
        archivos = base_canales(ornizen=leidos["canales/ornizen/canal.json"])
        historial = permisos_mod.altas_de_canales(cabeza)
        self.assertNotIn("anterioresIncompletos", publicado(archivos, historial)[1])
        avisos = []
        _, objeto = publicado(archivos, historial, avisos=avisos, rutas_canales=rutas)
        self.assertIs(True, objeto["anterioresIncompletos"])
        self.assertTrue(any("3 `canal.json`" in a for a in avisos), avisos)
        # Una revisión que no existe: git falla y no se publica a ciegas.
        with self.assertRaises(subprocess.CalledProcessError):
            publicar._rutas_de_canal_json("no-existe")

    def test_git_encuentra_el_uid_escrito_tal_cual_y_no_el_escapado(self):
        self.canal("ornizen")
        self.canal("normal", uid="c-0000000000aa")
        self.escribir("canales/escapado/canal.json", con_uid_escapado(canal_bytes("escapado", uid="c-0000000000bb")))
        self.commit("2026-06-01T00:00:00")
        self.git("rm", "-r", "--quiet", "canales/normal", "canales/escapado")
        cabeza = self.commit("2026-07-01T00:00:00")
        self.assertTrue(permisos_mod.uid_usado_en(cabeza, "c-0000000000aa"))
        # Por esto se exige que vaya escrito tal cual: uno con escapes no se ve en el historial.
        self.assertFalse(permisos_mod.uid_usado_en(cabeza, "c-0000000000bb"))
        self.assertFalse(canales.uid_escrito_tal_cual(
            con_uid_escapado(canal_bytes("escapado", uid="c-0000000000bb")), {"uid": "c-0000000000bb"}))


if __name__ == "__main__":
    unittest.main()
