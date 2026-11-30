"""Cambiar el @ de un canal (`robot/cambio_arroba.py`, docs/canales.md §7.1): la propuesta mueve la carpeta entera, la
identidad del canal es su `uid` y la hora de cada cambio es la de su fusión (el historial de `main`)."""

import dataclasses
import datetime
import hashlib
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
import particion  # noqa: E402
import permisos as permisos_mod  # noqa: E402
import publicar  # noqa: E402
import solicitudes  # noqa: E402
import sueltos  # noqa: E402
import version_equipo  # noqa: E402
from permisos import Cambio, Permisos, Rol, comprobar  # noqa: E402
from test_fase_d_canales import OTRO, PARCHE_ES, canal_json, main_con_dos_canales  # noqa: E402
from test_fase_d_listas import canales_bloqueados  # noqa: E402
from test_sueltos import CATALOGO, EDICION, HOY, JUEGO, YO, Propuesta, main_migrado  # noqa: E402

NUEVO = "rance_ib"
LOGO = "logo.png"
RUTA_PARCHEADOR = "programa/parcheador.json"
FALTA = object()


def utc(texto):
    return datetime.datetime.fromisoformat(texto).replace(tzinfo=datetime.timezone.utc)


AHORA = utc("2026-11-24T12:00:00")


def altas(*sucesos):
    """Las altas de `main`: (@, «aaaa-mm-ddThh:mm:ss») en el orden en que se fusionaron."""
    return cambio_arroba.Altas([(arroba, utc(cuando)) for arroba, cuando in sucesos])


def con_minima(archivos, minima="0.4.4"):
    """`archivos` con esa `launcher.versionMinima` en `programa/parcheador.json` (`FALTA`: sin el campo)."""
    programa = json.loads(archivos[RUTA_PARCHEADOR])
    if minima is FALTA:
        programa["launcher"].pop("versionMinima", None)
    else:
        programa["launcher"]["versionMinima"] = minima
    archivos[RUTA_PARCHEADOR] = particion.texto_json(programa)
    return archivos


def miembros(*filas):
    return {"esquema": 1, "miembros": list(filas) or [
        {"id": YO, "cuenta": "yo", "rol": "propietario", "desde": "2026-11-21", "estado": "activo"}]}


def main_base(anteriores=None, minima="0.4.4", **campos):
    archivos = con_minima(main_con_dos_canales(), minima)
    canal = canal_json()
    canal["logo"] = LOGO
    if anteriores is not None:
        canal["idAnteriores"] = anteriores
    canal.update(campos)
    archivos[f"canales/{OTRO}/canal.json"] = particion.texto_json(canal)
    archivos[f"canales/{OTRO}/miembros.json"] = particion.texto_json(miembros())
    archivos[f"canales/{OTRO}/ficha.json"] = particion.texto_json({"esquema": 1, "descripcion": "Hola"})
    archivos[f"canales/{OTRO}/{LOGO}"] = b"\x89PNG\r\n\x1a\nlogo"
    return archivos


def mover(main=None, viejo=OTRO, nuevo=NUEVO, fila=None, en_canal=None):
    """La propuesta que hace la app: borra la carpeta vieja y la pone entera en la nueva, con el `uid` escrito (el
    que ya tenía o, en un canal de antes de los uid, su @ viejo) y una fila más en `idAnteriores`, sin fechas."""
    p = Propuesta(main if main is not None else main_base())
    for ruta in [r for r in p.antes if r.startswith(f"canales/{viejo}/")]:
        datos = p.despues.pop(ruta)
        resto = ruta[len(f"canales/{viejo}/"):]
        if resto == "canal.json":
            canal = json.loads(datos)
            canal["id"] = nuevo
            canal.setdefault("uid", viejo)
            canal["idAnteriores"] = list(canal.get("idAnteriores", [])) + [fila if fila is not None else {"id": viejo}]
            if en_canal:
                en_canal(canal)
            datos = particion.texto_json(canal)
        p.despues[f"canales/{nuevo}/{resto}"] = datos
    return p


def blob(datos: bytes) -> str:
    """El SHA de git de un blob con esos bytes (el que da `git diff --raw`)."""
    return hashlib.sha1(b"blob %d\0" % len(datos) + datos).hexdigest()


def con_sha(p, cambios):
    """Los cambios con el SHA de su blob a cada lado, como los da `permisos.leer_propuesta`."""
    cero = "0" * 40
    return [dataclasses.replace(c, sha_antes=blob(p.antes[c.ruta]) if c.ruta in p.antes else cero,
                                sha_despues=blob(p.despues[c.ruta]) if c.ruta in p.despues else cero) for c in cambios]


def leer_con_tope(lados):
    """Como `leer_archivo` de `permisos.leer_propuesta`: lo que pasa de su tope sale como espacios (sin leerlo)."""
    def leer(ruta, lado):
        datos = lados[lado].get(ruta)
        tope = permisos_mod.tope_de_lectura(ruta)
        return b" " * (tope + 1) if datos is not None and len(datos) > tope else datos
    return leer


PROPIETARIO = Permisos(Rol.NINGUNO, por_canal={OTRO: Rol.PROPIETARIO}, cuenta_id=YO)
DUENO = Permisos(Rol.DUENO, cuenta_id=1)
ADMIN = Permisos(Rol.NINGUNO, por_canal={OTRO: Rol.ADMINISTRADOR}, cuenta_id=YO)


def juzgar(p, permisos=None, etiquetas=None, ahora=AHORA, altas=None, sha=True, listar=True, hoy=HOY, **mas):
    """`altas`: las de `main` (`cambio_arroba.Altas`). `sha`: los cambios llevan el SHA de su blob; `listar`: se pasa
    la lista de rutas de tras la propuesta."""
    texto = particion.texto_json(CATALOGO).decode("utf-8")
    lados = {"antes": dict(p.antes), "despues": p.despues}
    return comprobar(con_sha(p, p.cambios()) if sha else p.cambios(), texto, texto.encode(), permisos or PROPIETARIO,
                     leer_archivo=leer_con_tope(lados), leer_sueltos=lambda lado: lados[lado],
                     hoy=hoy, ahora=ahora, altas=altas,
                     listar_main=lambda carpeta: {r: d for r, d in (etiquetas or {}).items() if r.startswith(carpeta)},
                     listar_despues=(lambda carpeta: [r for r in p.despues if r.startswith(carpeta)]) if listar else None,
                     **mas)


def hay(motivos, texto):
    return any(texto in m for m in motivos)


def con_orn_viejo(main=None):
    """`main` donde el canal oficial dejó @orn_viejo (lo dice su `idAnteriores`; cuándo, las altas)."""
    main = main if main is not None else main_base()
    main["canales/ornizen/canal.json"] = particion.texto_json(
        {**json.loads(main["canales/ornizen/canal.json"]), "idAnteriores": [{"id": "orn_viejo"}]})
    return main


# El canal oficial llegó a @ornizen (dejó @orn_viejo) el 24 a las 10:00.
ALTAS_ORN = altas(("orn_viejo", "2026-01-01T00:00:00"), ("ornizen", "2026-11-24T10:00:00"))


class Detectar(unittest.TestCase):
    def test_solo_una_carpeta_que_se_va_y_otra_que_llega_con_su_canal_json(self):
        self.assertEqual((OTRO, NUEVO), cambio_arroba.detectar(mover().cambios()))
        # Algo fuera de `canales/`, tres carpetas o una carpeta tocada a medias: no es un cambio de @.
        self.assertIsNone(cambio_arroba.detectar(mover().cambios([Cambio("juegos/x/juego.json", "M")])))
        self.assertIsNone(cambio_arroba.detectar(mover().cambios([Cambio("canales/otro/canal.json", "A")])))
        self.assertIsNone(cambio_arroba.detectar([Cambio(f"canales/{OTRO}/canal.json", "M")]))
        self.assertIsNone(cambio_arroba.detectar([Cambio(f"canales/{OTRO}/miembros.json", "D"),
                                                  Cambio(f"canales/{NUEVO}/miembros.json", "A")]))
        self.assertIsNone(cambio_arroba.detectar([]))


class CambioDeArroba(unittest.TestCase):
    def test_bien_hecho_lo_acepta_el_robot(self):
        self.assertEqual([], juzgar(mover()))
        self.assertEqual([], juzgar(mover(), DUENO))

    def test_solo_el_propietario_o_el_dueno(self):
        self.assertTrue(hay(juzgar(mover(), ADMIN), "solo lo cambia su Propietario"))
        self.assertTrue(hay(juzgar(mover(), Permisos(Rol.ADMINISTRADOR, cuenta_id=YO)), "solo lo cambia su Propietario"))
        self.assertTrue(hay(juzgar(mover(), Permisos(Rol.NINGUNO, por_canal={OTRO: Rol.PROPIETARIO})), "una sola cuenta"))

    def test_una_vez_cada_30_dias_desde_la_fusion_del_anterior(self):
        # El canal dejó @rance_viejo cuando su carpeta de ahora llegó a `main`: eso es lo que cuenta, al segundo.
        main = main_base([{"id": "rance_viejo", "hasta": "2020-01-01"}])
        historial = altas(("rance_viejo", "2026-01-01T00:00:00"), (OTRO, "2026-10-25T12:00:00"))
        motivos = juzgar(mover(main), altas=historial, ahora=utc("2026-11-24T11:59:59"))
        self.assertTrue(hay(motivos, "una vez cada 30 días"), motivos)
        self.assertTrue(hay(motivos, "cambió de @ el 2026-10-25 a las 12:00:00 (UTC)"), motivos)
        self.assertTrue(hay(motivos, "desde el 2026-11-24 a las 12:00:00 (UTC)"), motivos)
        self.assertEqual([], juzgar(mover(main), altas=historial, ahora=utc("2026-11-24T12:00:00")))
        self.assertEqual([], juzgar(mover(main), DUENO, altas=historial, ahora=utc("2026-10-25T12:00:01")))
        # Lo que diga `hasta` en el `canal.json` no cuenta: ni una fecha vieja abre la mano ni una futura la cierra.
        futuro = main_base([{"id": "rance_viejo", "hasta": "2999-01-01"}])
        self.assertEqual([], juzgar(mover(futuro), altas=historial, ahora=utc("2026-11-24T12:00:00")))
        # Sin el historial (o si no dice cuándo llegó a su @) no se sabe cuándo fue: cuenta como recién hecho.
        self.assertTrue(hay(juzgar(mover(main)), "una vez cada 30 días"))
        self.assertTrue(hay(juzgar(mover(main), altas=altas()), "una vez cada 30 días"))
        self.assertEqual([], juzgar(mover(main), DUENO))
        # Un canal que nunca ha cambiado no tiene límite, ni recién creado.
        self.assertEqual([], juzgar(mover(), altas=altas((OTRO, "2026-11-24T11:59:59"))))

    def test_el_limite_cuenta_bajo_cualquiera_de_sus_arrobas(self):
        # A→B hace 40 días y B→C hace 10: el último es el de hace 10, aunque fuera con otro @.
        main = main_base([{"id": "rance_a"}, {"id": "rance_b"}])
        historial = altas(("rance_a", "2026-01-01T00:00:00"), ("rance_b", "2026-10-15T12:00:00"),
                          (OTRO, "2026-11-14T12:00:00"))
        self.assertTrue(hay(juzgar(mover(main), altas=historial), "cambió de @ el 2026-11-14"))
        self.assertEqual([], juzgar(mover(main), altas=historial, ahora=utc("2026-12-14T12:00:00")))
        self.assertEqual([("rance_b", utc("2026-11-14T12:00:00")), ("rance_a", utc("2026-10-15T12:00:00"))],
                         [(a, t) for a, _, t, _ in cambio_arroba.cambios_del_canal(
                             OTRO, json.loads(main[f"canales/{OTRO}/canal.json"]), historial, AHORA)])

    def test_el_arroba_de_otro_canal_no(self):
        # Encima de una carpeta que existe: ni siquiera tiene forma de cambio de @ (su canal.json cambia), y no pasa.
        self.assertIsNone(cambio_arroba.detectar(mover(nuevo="ornizen").cambios()))
        self.assertTrue(juzgar(mover(nuevo="ornizen")))
        # Dos canales que piden a la vez el mismo @ libre: el primero que se fusiona crea la carpeta; el segundo choca
        # con ella (ya no es un cambio de @) y no pasa.
        main = main_base()
        main["canales/libre_ya/canal.json"] = particion.texto_json(canal_json("libre_ya", nombre="Libre"))
        self.assertTrue(juzgar(mover(main, nuevo="libre_ya")))

    def test_uno_que_ha_dejado_otro_canal_queda_bloqueado_24_horas(self):
        main = con_orn_viejo()
        # Justo antes de las 24 h, bloqueado (con el día y la hora en que queda libre); a las 24 h en punto, libre.
        motivos = juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T09:59:59"), altas=ALTAS_ORN)
        self.assertTrue(hay(motivos, "bloqueado 24 horas"), motivos)
        self.assertTrue(hay(motivos, "2026-11-25 a las 10:00:00 (UTC)"), motivos)
        self.assertEqual([], juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T10:00:00"), altas=ALTAS_ORN))
        # Su parecido también: mientras está bloqueado, «orn_vlejo» se confunde con él; después, no.
        self.assertTrue(juzgar(mover(main, nuevo="orn_vlejo"), ahora=utc("2026-11-24T11:00:00"), altas=ALTAS_ORN))
        self.assertEqual([], juzgar(mover(main, nuevo="orn_vlejo"), ahora=utc("2026-11-26T00:00:00"), altas=ALTAS_ORN))
        # Sin el historial no se sabe cuándo lo dejó: bloqueado (de más, nunca de menos). También para el Dueño.
        for sin in (None, altas(), altas(("orn_viejo", "2026-01-01T00:00:00"))):
            self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2027-01-01T00:00:00"), altas=sin),
                                "bloqueado 24 horas"))
        self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), DUENO, ahora=utc("2026-11-25T09:59:59"),
                                   altas=ALTAS_ORN), "bloqueado 24 horas"))
        # Una hora del futuro (un reloj adelantado): cuenta desde ella, así que sigue bloqueado.
        futuro = altas(("orn_viejo", "2026-01-01T00:00:00"), ("ornizen", "2027-01-01T00:00:00"))
        self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-30T00:00:00"), altas=futuro),
                            "bloqueado"))
        # El `canales.json` de `main` no pinta nada: aunque diga otra hora (o esté roto), manda el historial.
        for canales_main in (b"{ roto", particion.texto_json({"esquema": 1, "canales": [
                {"id": "ornizen", "redirige": [{"id": "orn_viejo", "hasta": "2020-01-01",
                                                "cambio": "2020-01-01T00:00:00Z"}]}]})):
            main["catalogo/canales.json"] = canales_main
            self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T09:59:59"),
                                       altas=ALTAS_ORN), "bloqueado 24 horas"))

    def test_volver_a_su_arroba_de_antes(self):
        # A→B→A: el Propietario no puede antes de 30 días (su límite); pasados, sí: las 24 h ya han pasado.
        main = main_base([{"id": "rance_viejo"}])
        historial = altas(("rance_viejo", "2026-01-01T00:00:00"), (OTRO, "2026-11-01T12:00:00"))

        def volver(cuando, permisos=None):
            return juzgar(mover(main, nuevo="rance_viejo"), permisos, ahora=utc(cuando), altas=historial)
        self.assertTrue(hay(volver("2026-11-06T12:00:00"), "una vez cada 30 días"))
        self.assertEqual([], volver("2026-12-01T12:00:00"))
        # El Dueño no tiene el límite, pero sí las 24 h, como todos.
        self.assertTrue(hay(volver("2026-11-01T12:00:01", DUENO), "bloqueado 24 horas"))
        self.assertTrue(hay(volver("2026-11-02T11:59:59", DUENO), "bloqueado"))
        self.assertEqual([], volver("2026-11-02T12:00:00", DUENO))

    def test_reservado_confundible_o_que_no_vale(self):
        self.assertTrue(hay(juzgar(mover(nuevo="programa")), "reservado por el programa"))
        self.assertTrue(juzgar(mover(nuevo="orniz_fans")))  # «orniz…» es del Dueño
        self.assertTrue(hay(juzgar(mover(nuevo="0rnizen")), "@0rnizen"))
        for malo in ("Rance-IB", "ab", "a" * 21, "rance ib", "ránce", "x" * 10_000, "../fuera", "c-0123456789ab"):
            with self.subTest(malo=malo[:30]):
                self.assertTrue(juzgar(mover(nuevo=malo)))
        # Parecido a sí mismo no cuenta: su @ de ahora y su nombre no se comparan con el nuevo.
        self.assertEqual([], juzgar(mover(nuevo="rance_e5")))

    def test_el_oficial_un_bloqueado_o_uno_retirado_no(self):
        self.assertTrue(hay(juzgar(mover(viejo="ornizen", nuevo="ornizen2"), DUENO), "canal oficial"))
        bloqueado = main_base()
        bloqueado.update(canales_bloqueados(OTRO))
        self.assertTrue(hay(juzgar(mover(bloqueado)), "bloqueado"))
        self.assertTrue(hay(juzgar(mover(main_base(estado="retirado"))), "no está activo"))

    def test_la_carpeta_se_mueve_entera_y_sin_cambiar(self):
        # Un archivo que se queda en la vieja.
        p = mover()
        p.despues[f"canales/{OTRO}/miembros.json"] = p.antes[f"canales/{OTRO}/miembros.json"]
        del p.despues[f"canales/{NUEVO}/miembros.json"]
        self.assertTrue(juzgar(p))
        # Un parche que se queda (se borra sin llegar a la nueva).
        p = mover()
        del p.despues[PARCHE_ES.replace(OTRO, NUEVO)]
        self.assertTrue(hay(juzgar(p), "la carpeta se mueve entera"))
        # Un byte cambiado, en el logo o en los miembros.
        for resto in (LOGO, "miembros.json", "ficha.json", "parches/rance.json"):
            with self.subTest(resto=resto):
                p = mover()
                p.despues[f"canales/{NUEVO}/{resto}"] += b" "
                self.assertTrue(hay(juzgar(p), "no es igual que"))
        # Un archivo de más en la nueva.
        p = mover()
        p.despues[f"canales/{NUEVO}/parches/otro.json"] = b"{}"
        self.assertTrue(hay(juzgar(p), "no se añade nada"))

    def test_en_canal_json_solo_cambian_id_e_id_anteriores(self):
        self.assertTrue(hay(juzgar(mover(en_canal=lambda c: c.update(nombre="Otro nombre"))), "solo cambian `id`"))
        self.assertTrue(juzgar(mover(en_canal=lambda c: c.update(verificacion={"verificado": True}))))
        self.assertTrue(juzgar(mover(en_canal=lambda c: c.update(id="otro_id"))))
        self.assertTrue(juzgar(mover(en_canal=lambda c: c.update(campoRaro=1))))

    def test_la_fila_de_id_anteriores(self):
        # No lleva fechas: el día y la hora del cambio los pone el robot con la fusión. Si trae `hasta` o `desde`,
        # valen con cualquier día (no se miran).
        for fila in ({"id": OTRO}, {"id": OTRO, "hasta": HOY.isoformat()}, {"id": OTRO, "hasta": "2020-02-29"},
                     {"id": OTRO, "hasta": "2999-12-31"}, {"id": OTRO, "desde": "2026-11-21", "hasta": HOY.isoformat()},
                     {"id": OTRO, "desde": "2027-01-01", "hasta": "2026-01-01"}, {"id": OTRO, "desde": "2026-11-21"}):
            with self.subTest(fila=fila):
                self.assertEqual([], juzgar(mover(fila=fila)))
        malas = [
            {"id": "otro"}, {"id": "otro", "hasta": HOY.isoformat()}, {"id": 5}, {"id": None}, {}, {"hasta": HOY.isoformat()},
            {"id": [OTRO]}, {"id": OTRO.upper()}, {"id": OTRO + " "}, {"id": OTRO, "extra": 1},
            # Si trae una fecha, que sea una fecha (va a quedarse escrita en `canal.json`).
            {"id": OTRO, "hasta": "2026-11-31"}, {"id": OTRO, "hasta": HOY.isoformat() + "T00:00:00Z"},
            {"id": OTRO, "hasta": ""}, {"id": OTRO, "hasta": 20261124}, {"id": OTRO, "hasta": [HOY.isoformat()]},
            {"id": OTRO, "hasta": {"dia": HOY.isoformat()}}, {"id": OTRO, "hasta": None},
            {"id": OTRO, "hasta": "no es fecha"}, {"id": OTRO, "desde": 5}, {"id": OTRO, "hasta": "x" * 100_000},
            "texto", 5, [], [{"id": OTRO}], True,
        ]
        for fila in malas:
            with self.subTest(fila=str(fila)[:60]):
                self.assertTrue(juzgar(mover(fila=fila)))
        # Sin fila nueva, con las de antes cambiadas o quitadas, o con dos filas nuevas.
        main = main_base([{"id": "rance_viejo", "hasta": "2026-01-01"}])
        historial = altas(("rance_viejo", "2026-01-01T00:00:00"), (OTRO, "2026-02-01T00:00:00"))
        self.assertEqual([], juzgar(mover(main), altas=historial))
        self.assertTrue(juzgar(mover(main, en_canal=lambda c: c.update(idAnteriores=c["idAnteriores"][-1:])),
                               altas=historial))
        self.assertTrue(juzgar(mover(main, en_canal=lambda c: c["idAnteriores"][0].update(hasta="2026-01-02")),
                               altas=historial))
        self.assertTrue(juzgar(mover(en_canal=lambda c: c.pop("idAnteriores"))))
        self.assertTrue(juzgar(mover(en_canal=lambda c: c["idAnteriores"].append({"id": OTRO}))))
        self.assertTrue(juzgar(mover(en_canal=lambda c: c.update(idAnteriores=[]))))
        # Muchísimas: no caben en los 16 KB de `canal.json` (y el robot tiene además su tope de filas).
        muchas = [{"id": f"c{i:05}"} for i in range(cambio_arroba.TOPE_ANTERIORES)]
        self.assertTrue(hay(juzgar(mover(main_base(muchas))), "el máximo son"))
        # Un `idAnteriores` de `main` que no es una lista: se rechaza sin caerse.
        for anteriores in (5, "x", {"id": "a"}, True, None):
            with self.subTest(anteriores=anteriores):
                p = mover()
                ruta = f"canales/{OTRO}/canal.json"
                p.antes[ruta] = particion.texto_json({**json.loads(p.antes[ruta]), "idAnteriores": anteriores})
                self.assertTrue(hay(juzgar(p), "idAnteriores"))

    def test_con_una_solicitud_sin_resolver_no(self):
        main = main_base()
        main[f"solicitudes/verificacion/{OTRO}.json"] = particion.texto_json({"esquema": 1, "canal": OTRO})
        self.assertTrue(hay(juzgar(mover(main)), "la verificación"))
        main[f"solicitudes/verificacion/{OTRO}.json"] = b"{ roto"
        self.assertTrue(hay(juzgar(mover(main)), "la verificación"))
        main[f"solicitudes/verificacion/{OTRO}.json"] = particion.texto_json(
            {"esquema": 1, "canal": OTRO, "estado": "aceptada", "respuesta": "Sí", "resuelta": "2026-11-01"})
        self.assertEqual([], juzgar(mover(main)))
        etiqueta = {"solicitudes/etiquetas/beta.json": particion.texto_json({"esquema": 1, "canal": OTRO, "nombre": "Beta"})}
        self.assertTrue(hay(juzgar(mover(), etiquetas=etiqueta), "la etiqueta"))
        otra = {"solicitudes/etiquetas/beta.json": particion.texto_json({"esquema": 1, "canal": "ornizen", "nombre": "B"})}
        self.assertEqual([], juzgar(mover(), etiquetas=otra))

    def test_dos_carpetas_nuevas_o_una_movida_y_otra_tocada_no_pasan(self):
        p = mover()
        p.despues["canales/ornizen/ficha.json"] = b"{}"
        self.assertTrue(juzgar(p))


class Uid(unittest.TestCase):
    """La identidad de un canal es su `uid`: fijo desde que se crea, único, y nadie lo cambia ni lo reutiliza."""

    UID = "c-0123456789ab"
    RUTA = f"canales/{OTRO}/canal.json"

    def test_un_arroba_nunca_tiene_forma_de_uid(self):
        for uid in ("c-0123456789ab", "c-000000000000", "c-ffffffffffff", "c-abcdefabcdef"):
            self.assertTrue(canales.UID_NUEVO.match(uid))
            self.assertIsNone(canales.ID_CANAL.match(uid))
            self.assertTrue(canales.uid_valido(uid))
        for malo in ("c-", "c-0123456789a", "c-0123456789abc", "c-0123456789aB", "C-0123456789ab", "c-0123456789ag",
                     "c-0123456789ab\n", "\nc-0123456789ab", " c-0123456789ab", "c-0123456789ab ", "c--123456789ab",
                     "c-0123-56789ab", "c-０１２３４５６７８９ab", "c-" + "a" * 100_000, ""):
            self.assertIsNone(canales.UID_NUEVO.match(malo), malo[:30])
        # Lo que vale como @ no lleva `-`: no hay @ que sea un uid nuevo, por largo o corto que sea.
        for arroba in ("c_0123456789ab", "c0123456789ab", "ccc", "c" * 20, "ornizen", "0123456789ab"):
            self.assertTrue(canales.ID_CANAL.match(arroba))
            self.assertIsNone(canales.UID_NUEVO.match(arroba))
        for con_guion in ("a-b", "c-0", "abc-", "-abc", "a-b-c", "c-" + "0" * 12):
            self.assertIsNone(canales.ID_CANAL.match(con_guion))

    def test_uid_de(self):
        self.assertEqual("rance_es", canales.uid_de("rance_es", {"id": "rance_es"}))
        self.assertEqual(self.UID, canales.uid_de("rance_es", {"uid": self.UID}))
        self.assertEqual("rance_v", canales.uid_de("rance_w", {"uid": "rance_v"}))
        for raro in (None, 5, True, [], {}, "", "C-0123456789AB", "x" * 100_000, ["c-0123456789ab"], "a b"):
            self.assertEqual("rance_es", canales.uid_de("rance_es", {"uid": raro}))
        for raro in (None, 5, "x", [], True):
            self.assertEqual("rance_es", canales.uid_de("rance_es", raro))
        archivos = {"canales/aaa/canal.json": b"{ roto", "canales/bbb/canal.json": json.dumps({"uid": self.UID}).encode(),
                    "canales/ccc/canal.json": b"[]", "canales/ddd/otro.json": b"{}", "canales/eee/a/canal.json": b"{}",
                    "juegos/x/juego.json": b"{}", "canales/fff/canal.json": b"\xff\xfe", "canales/ggg/canal.json": b""}
        self.assertEqual({"aaa": "aaa", "bbb": self.UID, "ccc": "ccc", "fff": "fff", "ggg": "ggg"}, canales.uids_de(archivos))
        self.assertEqual({}, canales.uids_de({}))

    def test_validar_canal(self):
        def errores(**campos):
            return canales.validar_canal({**canal_json(), **campos}, OTRO, self.RUTA)
        self.assertEqual([], errores())
        self.assertEqual([], errores(uid=self.UID))
        self.assertEqual([], errores(uid="rance_viejo"))  # el de un canal de antes de los uid que cambió de @
        for malo in ("", "c-", "C-0123456789AB", "c-0123456789ab ", 5, None, True, [self.UID], {}, "x" * 100_000,
                     "Rance", "a-b"):
            self.assertTrue(hay(errores(uid=malo), "`uid`"), malo)

    def test_el_cambio_de_arroba_escribe_el_de_siempre(self):
        # Un canal de antes de los uid: al cambiar de @ escribe `uid` = su @ viejo.
        p = mover()
        self.assertEqual(OTRO, json.loads(p.despues[f"canales/{NUEVO}/canal.json"])["uid"])
        self.assertEqual([], juzgar(p))
        for permisos in (PROPIETARIO, DUENO):
            for cambio in (lambda c: c.pop("uid"), lambda c: c.update(uid=NUEVO), lambda c: c.update(uid=self.UID),
                           lambda c: c.update(uid="ornizen"), lambda c: c.update(uid=None), lambda c: c.update(uid=5),
                           lambda c: c.update(uid=""), lambda c: c.update(uid=[OTRO]), lambda c: c.update(uid="X" * 9999)):
                motivos = juzgar(mover(en_canal=cambio), permisos)
                self.assertTrue(hay(motivos, "`uid`"), motivos)
        self.assertTrue(hay(juzgar(mover(en_canal=lambda c: c.update(uid=self.UID))), "no cambia nunca"))
        # Uno que ya lo lleva escrito: el mismo, sea nuevo (`c-…`) o el @ que tuvo.
        for uid in (self.UID, "rance_de_antes"):
            main = main_base(uid=uid)
            self.assertEqual(uid, json.loads(mover(main).despues[f"canales/{NUEVO}/canal.json"])["uid"])
            self.assertEqual([], juzgar(mover(main)))
            for otro in (OTRO, NUEVO, "c-ffffffffffff"):
                self.assertTrue(hay(juzgar(mover(main, en_canal=lambda c, o=otro: c.update(uid=o))), "no cambia nunca"))
            self.assertTrue(hay(juzgar(mover(main, en_canal=lambda c: c.pop("uid"))), "`uid`"))

    def test_fuera_de_un_cambio_de_arroba_no_lo_cambia_nadie(self):
        def editar(cambio, permisos=None, main=None):
            p = Propuesta(main if main is not None else main_base())
            p.cambiar(self.RUTA, cambio)
            return juzgar(p, permisos)
        self.assertEqual([], editar(lambda c: c.update(descripcion="Hola")))
        for cambio in (lambda c: c.update(uid=self.UID), lambda c: c.update(uid=OTRO), lambda c: c.update(uid="ornizen")):
            motivos = editar(cambio)
            self.assertTrue(hay(motivos, "`uid`: lo cambia el Dueño del programa"), motivos)
        con_uid = main_base(uid=self.UID)
        for cambio in (lambda c: c.pop("uid"), lambda c: c.update(uid="c-ffffffffffff"), lambda c: c.update(uid=OTRO)):
            motivos = editar(cambio, main=con_uid)
            self.assertTrue(hay(motivos, "`uid`: lo cambia el Dueño del programa"), motivos)
            # Tampoco el Dueño: el uid de un canal que existe no cambia.
            self.assertTrue(hay(editar(cambio, DUENO, con_uid), "no cambia nunca"))
        for cambio in (lambda c: c.update(uid=self.UID), lambda c: c.update(uid="ornizen"), lambda c: c.update(uid="otro_uid")):
            self.assertTrue(hay(editar(cambio, DUENO), "tiene que seguir siendo `rance_es`"))
        # Lo único que puede hacer el Dueño a mano es escribir el que ya tenía (su @, en un canal de antes de los uid).
        self.assertEqual([], editar(lambda c: c.update(uid=OTRO), DUENO))
        self.assertEqual([], editar(lambda c: c.update(uid=self.UID, descripcion="Hola"), DUENO, con_uid))
        # Uno con forma rara cuenta como no escrito (y `validar_canal` ya lo rechaza).
        self.assertTrue(editar(lambda c: c.update(uid=5), DUENO))

    def test_un_canal_que_el_dueno_crea_a_mano_lleva_un_uid_nuevo(self):
        def crear(uid=None, main=None, uid_usado=None):
            p = Propuesta(main if main is not None else main_base())
            canal = canal_json("hecho_a_mano", nombre="A mano", paquetes=())
            if uid is not None:
                canal["uid"] = uid
            p.poner("canales/hecho_a_mano/canal.json", canal)
            p.poner("canales/hecho_a_mano/miembros.json", miembros())
            return juzgar(p, DUENO, uid_usado=uid_usado)
        self.assertEqual([], crear(self.UID))
        self.assertEqual([], crear(self.UID, uid_usado=lambda uid: False))
        self.assertTrue(hay(crear(), "un canal nuevo lleva su `uid`"))
        # Ni el @ de nadie, ni el uid de un canal de antes (así no se «crea» en otro @ un canal que se acaba de borrar).
        for malo in ("hecho_a_mano", OTRO, "ornizen", "de_uno_borrado", "", 5, ["x"], "C-0123456789AB", "x" * 100_000):
            self.assertTrue(hay(crear(malo), "`uid`"), malo)
        self.assertTrue(hay(crear(self.UID, main_base(uid=self.UID)), "ya es de otro canal"))
        self.assertTrue(hay(crear(self.UID, uid_usado=lambda uid: True), "no se reutiliza"))


class OtrosCaminos(unittest.TestCase):
    """R1: mover un canal de cualquier otra forma (también el Dueño) pasa por las mismas reglas, o no pasa."""

    VA_SOLO = "un cambio de @ va solo"
    CERRADO = "todavía no está abierto"

    def formas(self, main):
        """Propuestas que mueven @rance_es a @rance_ib sin la forma exacta de un cambio de @."""
        con_otro_cambio = mover(main)
        con_otro_cambio.cambiar("canales/ornizen/canal.json", lambda c: c.update(descripcion="De paso"))
        con_un_juego = mover(main)
        con_un_juego.cambiar(JUEGO, lambda j: j.update(sinopsis="De paso"))
        con_una_tercera = mover(main)
        con_una_tercera.poner("canales/tercero/canal.json", {**canal_json("tercero", "Tercero", ()), "uid": "c-00000000aaaa"})
        con_una_tercera.poner("canales/tercero/miembros.json", miembros())
        modificado_en_la_nueva = mover(main)
        modificado_en_la_nueva.antes = dict(main, **{f"canales/{NUEVO}/notas.txt": b"a"})
        modificado_en_la_nueva.despues[f"canales/{NUEVO}/notas.txt"] = b"b"
        return {"con otro canal tocado": con_otro_cambio, "con un juego tocado": con_un_juego,
                "con una tercera carpeta": con_una_tercera,
                "con un archivo modificado en la nueva": modificado_en_la_nueva}

    def test_ninguna_forma_rara_pasa_ni_al_dueno_ni_con_la_version_abierta(self):
        for minima in ("0.4.3", "0.4.4", FALTA):
            for nombre, p in self.formas(main_base(minima=minima)).items():
                for permisos in (DUENO, PROPIETARIO):
                    with self.subTest(forma=nombre, minima=str(minima), dueno=permisos is DUENO):
                        self.assertIsNone(cambio_arroba.detectar(p.cambios()))
                        motivos = juzgar(p, permisos)
                        self.assertEqual(1, len(motivos), motivos)
                        self.assertIn(self.VA_SOLO, motivos[0])
                        self.assertIn(f"@{OTRO}", motivos[0])

    def test_con_la_forma_de_un_cambio_el_dueno_cumple_todas_las_reglas(self):
        # Renombrar la carpeta sin más (sin `idAnteriores`, sin escribir el `uid`): tiene la forma, y se juzga entero.
        def renombrar(main, en_canal=None):
            p = Propuesta(main)
            for ruta in [r for r in p.antes if r.startswith(f"canales/{OTRO}/")]:
                datos = p.despues.pop(ruta)
                if ruta.endswith("/canal.json"):
                    canal = {**json.loads(datos), "id": NUEVO}
                    (en_canal or (lambda c: None))(canal)
                    datos = particion.texto_json(canal)
                p.despues[ruta.replace(f"canales/{OTRO}/", f"canales/{NUEVO}/")] = datos
            return p
        cerrado = main_base(minima="0.4.3")
        self.assertIn(self.CERRADO, juzgar(renombrar(cerrado), DUENO)[0])
        self.assertIn(self.CERRADO, juzgar(mover(cerrado), DUENO)[0])
        abierto = main_base()
        motivos = juzgar(renombrar(abierto), DUENO)
        self.assertTrue(hay(motivos, "`idAnteriores`: tiene que ser el de antes con una fila más"), motivos)
        self.assertTrue(hay(motivos, f"`uid`: tiene que ser `{OTRO}`"), motivos)
        self.assertTrue(hay(juzgar(renombrar(abierto, lambda c: c.update(uid="c-0123456789ab")), DUENO), "no cambia nunca"))
        # Un canal retirado o bloqueado tampoco lo mueve el Dueño; ni a un @ recién dejado, ni a uno reservado.
        self.assertTrue(hay(juzgar(mover(main_base(estado="retirado")), DUENO), "no está activo"))
        bloqueado = main_base()
        bloqueado.update(canales_bloqueados(OTRO))
        self.assertTrue(hay(juzgar(mover(bloqueado), DUENO), "bloqueado"))
        self.assertTrue(hay(juzgar(mover(con_orn_viejo(), nuevo="orn_viejo"), DUENO, ahora=utc("2026-11-25T09:59:59"),
                                   altas=ALTAS_ORN), "bloqueado 24 horas"))
        self.assertTrue(hay(juzgar(mover(nuevo="programa"), DUENO), "reservado por el programa"))
        # Solo el `canal.json` de un @ a otro, un archivo que se queda, o borrar un canal y crear «otro» en la misma
        # propuesta: tienen la forma de un cambio de @ y no cumplen sus reglas.
        solo_canal_json = Propuesta(main_base())
        solo_canal_json.despues[f"canales/{NUEVO}/canal.json"] = particion.texto_json(
            {**json.loads(solo_canal_json.despues.pop(f"canales/{OTRO}/canal.json")), "id": NUEVO, "uid": OTRO})
        se_queda_uno = mover(main_base())
        se_queda_uno.despues[f"canales/{OTRO}/ficha.json"] = se_queda_uno.antes[f"canales/{OTRO}/ficha.json"]
        borrar_y_crear_otro = Propuesta(main_base())
        for ruta in [r for r in borrar_y_crear_otro.despues if r.startswith(f"canales/{OTRO}/")]:
            del borrar_y_crear_otro.despues[ruta]
        borrar_y_crear_otro.poner(f"canales/{NUEVO}/canal.json", {**canal_json(NUEVO, "Otro", ()), "uid": "c-00000000bbbb"})
        borrar_y_crear_otro.poner(f"canales/{NUEVO}/miembros.json", miembros())
        for p in (solo_canal_json, se_queda_uno, borrar_y_crear_otro):
            self.assertIsNotNone(cambio_arroba.detectar(p.cambios()))
            self.assertTrue(juzgar(p, DUENO))
            cerrada = Propuesta(con_minima(dict(p.antes), "0.4.3"))
            cerrada.despues = con_minima(dict(p.despues), "0.4.3")
            self.assertIn(self.CERRADO, juzgar(cerrada, DUENO)[0])
        # De los 30 días sí está exento (y solo de eso).
        main = main_base([{"id": "rance_viejo"}])
        historial = altas(("rance_viejo", "2026-01-01T00:00:00"), (OTRO, "2026-11-20T12:00:00"))
        self.assertEqual([], juzgar(mover(main), DUENO, altas=historial))
        self.assertTrue(hay(juzgar(mover(main), altas=historial), "una vez cada 30 días"))

    def test_en_dos_pasos_tampoco(self):
        # Paso 1: el Dueño borra el canal. Paso 2: lo «crea» en otro @ con su uid de siempre. El paso 2 no pasa.
        main = main_base(uid="c-0123456789ab")
        sin_canal = {r: d for r, d in main.items() if not r.startswith(f"canales/{OTRO}/")}

        def crear(uid, uid_usado=lambda uid: uid == "c-0123456789ab", sobre=sin_canal):
            p = Propuesta(dict(sobre))
            canal = canal_json(NUEVO, nombre="El mismo de antes", paquetes=())
            if uid is not None:
                canal["uid"] = uid
            p.poner(f"canales/{NUEVO}/canal.json", canal)
            p.poner(f"canales/{NUEVO}/miembros.json", miembros())
            return juzgar(p, DUENO, uid_usado=uid_usado)
        self.assertTrue(hay(crear("c-0123456789ab"), "no se reutiliza"))
        # El de un canal de antes de los uid (su @) tampoco: un canal nuevo solo lleva un `c-…` sin estrenar.
        for viejo in (OTRO, NUEVO, None):
            self.assertTrue(hay(crear(viejo), "`uid`"), viejo)
        self.assertEqual([], crear("c-00000000ffff"))
        # Y con la versión cerrada el canal nuevo de verdad sigue pudiéndose crear (no es un cambio de @).
        self.assertEqual([], crear("c-00000000ffff", sobre=con_minima(dict(sin_canal), "0.4.0")))

    def test_movida_a_medias(self):
        def cambios(*pares):
            return [Cambio(ruta, estado) for ruta, estado in pares]
        self.assertIsNone(cambio_arroba.movida_a_medias([]))
        self.assertIsNone(cambio_arroba.movida_a_medias(cambios(("canales/aaa/canal.json", "D"))))
        self.assertIsNone(cambio_arroba.movida_a_medias(cambios(("canales/aaa/canal.json", "A"))))
        self.assertIsNone(cambio_arroba.movida_a_medias(cambios(("canales/aaa/canal.json", "M"), ("canales/bbb/canal.json", "A"))))
        self.assertIsNone(cambio_arroba.movida_a_medias(cambios(("canales/aaa/miembros.json", "D"), ("canales/bbb/miembros.json", "A"),
                                                                ("canales/aaa/parches/canal.json", "D"), ("otra/bbb/canal.json", "A"))))
        self.assertEqual(("aaa", "bbb"), cambio_arroba.movida_a_medias(cambios(
            ("canales/zzz/canal.json", "D"), ("canales/aaa/canal.json", "D"), ("canales/ccc/canal.json", "A"),
            ("canales/bbb/canal.json", "A"), ("juegos/x/juego.json", "M"))))
        muchos = cambios(*[(f"canales/v{i:05}/canal.json", "D") for i in range(5000)],
                         *[(f"canales/n{i:05}/canal.json", "A") for i in range(5000)])
        self.assertEqual(("v00000", "n00000"), cambio_arroba.movida_a_medias(muchos))

    def test_muchos_canales_movidos_a_la_vez(self):
        main = main_base(minima="0.4.0")
        p = Propuesta(main)
        for i in range(200):
            p.antes[f"canales/v{i:03}/canal.json"] = particion.texto_json(canal_json(f"v{i:03}", f"Canal {i}", ()))
        p.despues = {r: d for r, d in p.antes.items() if not r.startswith("canales/v")}
        for i in range(200):
            p.despues[f"canales/n{i:03}/canal.json"] = particion.texto_json(
                {**canal_json(f"n{i:03}", f"Canal {i}", ()), "uid": f"v{i:03}"})
        motivos = juzgar(p, DUENO)
        self.assertEqual(1, len(motivos), motivos[:3])
        self.assertIn(self.VA_SOLO, motivos[0])


class CarpetaNuevaLibre(unittest.TestCase):
    """R2: `canales/<nuevo>/` no existe en `main`, con ningún archivo dentro (no solo sin `canal.json`)."""

    def test_con_cualquier_archivo_dentro_no(self):
        for resto in ("lista-negra.json", "parches/otro.json", "notas.txt", "a/b/c/d.bin", ".oculto", "vacío"):
            for permisos in (PROPIETARIO, DUENO):
                with self.subTest(resto=resto, dueno=permisos is DUENO):
                    main = main_base()
                    main[f"canales/{NUEVO}/{resto}"] = b"" if resto == "vacío" else b"{}"
                    self.assertEqual((OTRO, NUEVO), cambio_arroba.detectar(mover(main).cambios()))
                    motivos = juzgar(mover(main), permisos)
                    self.assertEqual(1, len(motivos), motivos)
                    self.assertIn(f"`canales/{NUEVO}/{resto}` ya está en `main`", motivos[0])
        self.assertEqual([], juzgar(mover(main_base())))
        # Si lo que hay se llama como algo de lo que llega, ya no es un archivo añadido: ni tiene forma de cambio de @.
        for resto in ("miembros.json", "ficha.json", "parches/rance.json", LOGO):
            main = main_base()
            main[f"canales/{NUEVO}/{resto}"] = b"{}"
            for permisos in (PROPIETARIO, DUENO):
                self.assertTrue(juzgar(mover(main), permisos), resto)

    def test_sin_la_lista_de_rutas_tambien_lo_ve_en_lo_que_sabe_leer(self):
        # Sin `listar_despues` (llamadas antiguas): los archivos fijos y los sueltos (parches) se ven igual.
        for resto in ("lista-negra.json", "parches/otro.json"):
            main = main_base()
            main[f"canales/{NUEVO}/{resto}"] = b"{}"
            self.assertTrue(hay(juzgar(mover(main), listar=False), "ya está en `main`"), resto)

    def test_muchos_o_una_carpeta_parecida(self):
        main = main_base()
        for i in range(3000):
            main[f"canales/{NUEVO}/restos/{i:05}.bin"] = b"x"
        motivos = juzgar(mover(main), DUENO)
        self.assertEqual(1, len(motivos))
        self.assertIn(f"`canales/{NUEVO}/restos/00000.bin` ya está", motivos[0])
        # Otra carpeta que empieza igual no es la suya.
        main = main_base()
        main[f"canales/{NUEVO}x/notas.txt"] = b"x"
        main[f"canales/{NUEVO[:-1]}/notas.txt"] = b"x"
        self.assertEqual([], juzgar(mover(main)))


class UltimoCambio(unittest.TestCase):
    """R4: cada fila de `catalogo/canales.json` de un canal que ha cambiado de @ lleva `ultimoCambio`."""

    def test_el_instante_de_la_fusion_aunque_otro_tome_el_arroba_dejado(self):
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        m.crear("ttt", "2026-06-01T00:00:00")
        m.crear("quieto", "2026-06-01T00:00:00")
        self.assertTrue(all("ultimoCambio" not in e for e in m.publicar("2026-06-02T00:00:00").values()))
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        self.assertEqual("2026-07-01T10:00:00Z", m.publicar("2026-07-01T10:05:00")["www"]["ultimoCambio"])
        self.assertEqual([], m.cambiar("ttt", "vvv", "2026-07-03T09:00:00"))
        entradas = m.publicar("2026-07-03T09:05:00")
        # @vvv ya es de T: V deja de redirigir, pero su último cambio sigue ahí (con él cuenta la app sus 30 días).
        self.assertNotIn("redirige", entradas["www"])
        self.assertEqual("2026-07-01T10:00:00Z", entradas["www"]["ultimoCambio"])
        self.assertEqual("2026-07-03T09:00:00Z", entradas["vvv"]["ultimoCambio"])
        self.assertNotIn("ultimoCambio", entradas["quieto"])
        # Es el mismo dato con que el robot mide los 30 días.
        for arroba in ("www", "vvv"):
            canal = json.loads(m.archivos[f"canales/{arroba}/canal.json"])
            self.assertEqual(entradas[arroba]["ultimoCambio"],
                             cambio_arroba.texto_hora(cambio_arroba.ultimo_cambio(arroba, canal, m.altas(), AHORA)))
        self.assertTrue(hay(m.cambiar("www", "zzz_v", "2026-07-31T09:59:59"), "cambió de @ el 2026-07-01 a las 10:00:00"))
        self.assertEqual([], m.cambiar("vvv", "aaa", "2026-08-03T09:00:00"))
        self.assertEqual([], m.cambiar("www", "vvv", "2026-08-05T09:00:00"))
        entradas = m.publicar("2026-08-05T09:05:00")
        self.assertEqual(("2026-08-05T09:00:00Z", "2026-08-03T09:00:00Z"),
                         (entradas["vvv"]["ultimoCambio"], entradas["aaa"]["ultimoCambio"]))
        # Años después (ya no redirige nada) sigue saliendo; con un `canales.json` anterior roto, también.
        lejos = m.publicar("2030-01-01T00:00:00", b"{ roto")
        self.assertNotIn("redirige", lejos["vvv"])
        self.assertEqual("2026-08-05T09:00:00Z", lejos["vvv"]["ultimoCambio"])

    def test_sin_historial_o_con_filas_raras_no_sale(self):
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        for historial in (None, cambio_arroba.Altas(), altas(("vvv", "2026-06-01T00:00:00"))):
            _, entradas = publicar_canales(m.archivos, None, AHORA, historial)
            self.assertNotIn("ultimoCambio", entradas["www"])
        self.assertIsNone(cambio_arroba.ultimo_cambio_sabido("www", None, m.altas()))
        for raro in (5, "x", [], {}, [5], [{"id": 5}], [{"id": None}], None):
            self.assertIsNone(cambio_arroba.ultimo_cambio_sabido("www", {"idAnteriores": raro}, m.altas()))
        self.assertEqual(utc("2026-07-01T10:00:00"),
                         cambio_arroba.ultimo_cambio_sabido("www", {"idAnteriores": [{"id": "vvv"}]}, m.altas()))
        # El formato exacto: 20 caracteres, UTC, con Z.
        entrada = m.publicar("2026-07-01T10:05:00")["www"]
        self.assertRegex(entrada["ultimoCambio"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")


class VersionMinima(unittest.TestCase):
    """Ningún cambio de @ (ni del Dueño) mientras la versión mínima del parcheador no conozca los uid."""

    CERRADO = "todavía no está abierto"

    def test_la_constante(self):
        self.assertEqual("0.4.4", cambio_arroba.VERSION_CON_UID)

    def test_falta_mal_escrita_o_anterior(self):
        for minima in (FALTA, "", " ", None, 44, 0.44, True, [], ["0.4.4"], {"v": "0.4.4"}, "cero", "0.4.x", "0,4,4",
                       "0.4.4.0.0", "0.4.-4", "0..4", "٠.٤.٤", "0.4.4 beta", "x" * 100_000, "0", "0.4", "0.4.3",
                       "v0.4.3", "0.4.3.9", "0.3.99", "0.04.03", "0.4.4-beta.1", "0.4.4-rc", "0.0.0", "0.4.3+0.4.4"):
            with self.subTest(minima=str(minima)[:30]):
                main = main_base(minima=minima)
                for permisos in (PROPIETARIO, DUENO):
                    motivos = juzgar(mover(main), permisos)
                    self.assertEqual(1, len(motivos), motivos)
                    self.assertIn(self.CERRADO, motivos[0])
                    self.assertIn("v0.4.4", motivos[0])

    def test_la_justa_o_posterior(self):
        for minima in ("0.4.4", "v0.4.4", "V0.4.4", " 0.4.4 ", "0.4.4.0", "0.4.4+abc", "0.4.5", "0.4.5-beta", "0.4.10",
                       "0.5", "0.5.0", "0.10.0", "1", "1.0", "2.0.0", "10.0.0"):
            with self.subTest(minima=minima):
                main = main_base(minima=minima)
                self.assertEqual([], juzgar(mover(main)))
                self.assertEqual([], juzgar(mover(main), DUENO))

    def test_dice_cual_es_la_de_ahora(self):
        self.assertTrue(hay(juzgar(mover(main_base(minima="0.4.3"))), "ahora es la v0.4.3"))
        self.assertTrue(hay(juzgar(mover(main_base(minima="v0.4.3"))), "ahora es la v0.4.3"))
        self.assertTrue(hay(juzgar(mover(main_base(minima=""))), "ahora no hay ninguna"))

    def test_sin_archivo_o_ilegible(self):
        grande = particion.texto_json({"esquema": 1, "launcher": {"versionMinima": "0.4.4"}, "relleno": "x" * 5_000_000})
        self.assertGreater(len(grande), permisos_mod.tope_de_lectura(RUTA_PARCHEADOR))
        for datos in (None, b"", b"{ roto", b"[]", b"null", b"5", b'"0.4.4"', b"\xff\xfe", b'{"launcher": "0.4.4"}',
                      b'{"launcher": ["0.4.4"]}', b'{"versionMinima": "0.4.4"}', b'{"launcher": null}',
                      b'{"launcher": {"versionminima": "0.4.4"}}', b'{"launcher": {"versionMinimaOtra": "0.4.4"}}',
                      b"\xef\xbb\xbf" + b'{"launcher": {"versionMinima": "0.4.4"}}', b"[" * 100_000, grande):
            with self.subTest(datos=str(datos)[:40]):
                main = main_base()
                if datos is None:
                    del main[RUTA_PARCHEADOR]
                else:
                    main[RUTA_PARCHEADOR] = datos
                for permisos in (PROPIETARIO, DUENO):
                    self.assertTrue(hay(juzgar(mover(main), permisos), self.CERRADO))

    def test_la_del_modo_equipo_o_la_ultima_no_cuentan(self):
        main = main_base(minima="0.4.3")
        programa = json.loads(main[RUTA_PARCHEADOR])
        programa["launcher"].update(versionMinimaEquipo="0.4.4", ultimaVersion="0.9.0")
        main[RUTA_PARCHEADOR] = particion.texto_json(programa)
        self.assertTrue(hay(juzgar(mover(main), DUENO), self.CERRADO))

    def test_lo_que_no_es_un_cambio_de_arroba_sigue_igual(self):
        p = Propuesta(main_base(minima="0.4.0"))
        p.cambiar(f"canales/{OTRO}/canal.json", lambda c: c.update(descripcion="Hola"))
        self.assertEqual([], juzgar(p))

    def test_minima_del_programa(self):
        def minima(valor):
            return version_equipo.minima_del_programa(json.dumps({"launcher": {"versionMinima": valor}}))
        self.assertEqual("0.4.4", minima("0.4.4"))
        self.assertEqual("0.10.0", minima(" 0.10.0 "))
        for malo in ("", None, 5, "x", [], {}):
            self.assertIsNone(minima(malo))
        for texto in (None, 5, b"\xff", "", "{", b'{"launcher": {"versionMinima": "0.4.4"}', []):
            self.assertIsNone(version_equipo.minima_del_programa(texto))
        self.assertEqual("1.2.3", version_equipo.minima_del_programa(b'{"launcher": {"versionMinima": "1.2.3"}}'))
        self.assertIsNone(cambio_arroba.motivo_de_version('{"launcher": {"versionMinima": "0.4.4"}}'))
        self.assertIn(self.CERRADO, cambio_arroba.motivo_de_version(None))


class Medianoche(unittest.TestCase):
    """N6: la propuesta no escribe fechas que el robot compare con el día: cruzar la medianoche (UTC) no la tumba."""

    def test_hecha_antes_y_juzgada_despues_de_medianoche(self):
        for fila in ({"id": OTRO}, {"id": OTRO, "hasta": "2026-11-23"}, {"id": OTRO, "hasta": "2026-11-24"},
                     {"id": OTRO, "hasta": "2026-11-25"}, {"id": OTRO, "hasta": "2026-11-22", "desde": "2026-11-21"}):
            for cuando in ("2026-11-23T23:59:59", "2026-11-24T00:00:00", "2026-11-24T00:00:01", "2026-11-24T23:59:59",
                           "2026-11-25T00:00:00", "2026-12-31T23:59:59", "2027-01-01T00:00:00"):
                with self.subTest(fila=fila, cuando=cuando):
                    ahora = utc(cuando)
                    self.assertEqual([], juzgar(mover(fila=fila), ahora=ahora, hoy=ahora.date()))
                    # Tampoco si el día que recibe el robot y el instante no casan (se relanza al día siguiente).
                    self.assertEqual([], juzgar(mover(fila=fila), ahora=ahora, hoy=HOY))
                    self.assertEqual([], juzgar(mover(fila=fila), ahora=ahora, hoy=None))

    def test_el_dia_del_cambio_es_el_de_la_fusion(self):
        # Propuesta hecha el 23 a las 23:59 con `hasta` del 23, fusionada el 24 a las 00:00:05: sale con el 24.
        mundo = Mundo()
        mundo.crear("vvv", "2026-06-01T00:00:00")
        p = mover(mundo.archivos, "vvv", "www", fila={"id": "vvv", "hasta": "2026-11-23"})
        self.assertEqual([], mundo.fusionar(p, "vvv", "www", "2026-11-24T00:00:05"))
        entrada = mundo.publicar("2026-11-24T00:01:00")["www"]
        self.assertEqual([{"id": "vvv", "hasta": "2026-11-24", "cambio": "2026-11-24T00:00:05Z"}], entrada["redirige"])
        # Y las 24 h cuentan desde la fusión, no desde el día que escribió la propuesta.
        self.assertEqual({"vvv": utc("2026-11-25T00:00:05")},
                         cambio_arroba.bloqueados_por_cambio(mundo.archivos, mundo.altas(), utc("2026-11-25T00:00:04")))
        self.assertEqual({}, cambio_arroba.bloqueados_por_cambio(mundo.archivos, mundo.altas(), utc("2026-11-25T00:00:05")))


def canal_bytes(cid, anteriores=None, **campos):
    canal = canal_json(cid, nombre=f"Canal {cid}", paquetes=(f"{cid.replace('_', '-')}/parches",))
    if anteriores is not None:
        canal["idAnteriores"] = anteriores
    canal.update(campos)
    return particion.texto_json(canal)


def base_canales(**carpetas):
    """`main` con el canal oficial y los canales de `carpetas` ({@: canal.json en bytes})."""
    archivos = con_minima(main_migrado())
    for cid, datos in carpetas.items():
        archivos[f"canales/{cid}/canal.json"] = datos
    return archivos


def publicar_canales(archivos, previo=None, ahora=None, historial=None, avisos=None):
    """(bytes de `catalogo/canales.json`, {id: entrada}) tras publicar con el `canales.json` anterior `previo`."""
    previo = previo if previo is None or isinstance(previo, bytes) else particion.texto_json(previo)
    hechos = publicar.regenerados(archivos, particion.texto_json(CATALOGO), previo, avisos if avisos is not None else [],
                                  ahora=ahora, altas=historial)
    datos = hechos[publicar.RUTA_CANALES_MAIN] if hechos else previo
    return datos, {e["id"]: e for e in json.loads(datos)["canales"]}


class Mundo:
    """Un `main` de mentira con su historial: cada cambio de @ pasa por el robot (`comprobar`) y, si lo acepta, se
    «fusiona» (la propuesta pasa a ser `main` y el historial apunta el alta de la carpeta nueva)."""

    def __init__(self):
        self.archivos = con_minima(main_migrado())
        self.sucesos = [("ornizen", utc("2026-01-01T00:00:00"))]

    def altas(self):
        return cambio_arroba.Altas(self.sucesos)

    def crear(self, arroba, cuando, uid=None, nombre=None):
        campos = {"uid": uid} if uid is not None else {}
        canal = canal_json(arroba, nombre=nombre or f"Grupo {arroba}",
                           paquetes=(f"{arroba.replace('_', '-')}/parches",))
        self.archivos[f"canales/{arroba}/canal.json"] = particion.texto_json({**canal, **campos})
        self.archivos[f"canales/{arroba}/miembros.json"] = particion.texto_json(miembros())
        self.sucesos.append((arroba, utc(cuando)))

    def borrar(self, arroba):
        self.archivos = {r: d for r, d in self.archivos.items() if not r.startswith(f"canales/{arroba}/")}

    def fusionar(self, p, viejo, nuevo, cuando, permisos=None):
        motivos = juzgar(p, permisos or Permisos(Rol.NINGUNO, por_canal={viejo: Rol.PROPIETARIO}, cuenta_id=YO),
                         ahora=utc(cuando), altas=self.altas(), hoy=utc(cuando).date())
        if not motivos:
            self.archivos = dict(p.despues)
            self.sucesos.append((nuevo, utc(cuando)))
        return motivos

    def cambiar(self, viejo, nuevo, cuando, permisos=None):
        return self.fusionar(mover(self.archivos, viejo, nuevo), viejo, nuevo, cuando, permisos)

    def publicar(self, cuando, previo=None):
        return publicar_canales(self.archivos, previo, utc(cuando), self.altas())[1]

    def uids(self):
        return {a: u for a, u in canales.uids_de(self.archivos).items() if a != "ornizen"}

    def relacionados(self, alta, ed_alta=None):
        archivos = dict(self.archivos)
        juego = json.loads(archivos[JUEGO])
        juego["alta"] = alta
        archivos[JUEGO] = particion.texto_json(juego)
        if ed_alta is not None:
            edicion = json.loads(archivos[EDICION])
            edicion["alta"] = ed_alta
            archivos[EDICION] = particion.texto_json(edicion)
        entrada = publicar.indice_por_juego(archivos)["rance"]
        return {r["canal"]: r["como"] for r in entrada["relacionados"] if r["canal"] != "ornizen"}


def alta_de(canal, uid=None, fecha="2026-06-15"):
    alta = {"canal": canal, "cuenta": None, "fecha": fecha}
    if uid is not None:
        alta["uid"] = uid
    return alta


class Secuencias(unittest.TestCase):
    """N1 y N2: un @ que pasa por un tercero. V (@vvv) → @www; T (@ttt) → @vvv; T → @aaa; V vuelve a @vvv. Con la
    identidad por fechas, lo de V acababa atribuido a T. Con el `uid`, cada canal es siempre el mismo."""

    def hasta_n1(self):
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        m.crear("ttt", "2026-06-01T00:00:00")
        self.assertEqual({"vvv": "vvv", "ttt": "ttt"}, m.uids())
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))            # d0: V deja @vvv
        self.assertTrue(hay(m.cambiar("ttt", "vvv", "2026-07-01T11:00:00"), "bloqueado 24 horas"))
        self.assertTrue(hay(m.cambiar("ttt", "vvv", "2026-07-02T09:59:59"), "bloqueado 24 horas"))
        self.assertEqual([], m.cambiar("ttt", "vvv", "2026-07-03T09:00:00"))            # d2: T toma @vvv
        return m

    def test_t_toma_el_arroba_de_v_y_es_otro_canal(self):
        m = self.hasta_n1()
        self.assertEqual({"www": "vvv", "vvv": "ttt"}, m.uids())
        entradas = m.publicar("2026-07-03T09:05:00")
        self.assertEqual("vvv", entradas["www"]["uid"])
        self.assertEqual("ttt", entradas["vvv"]["uid"])
        # @vvv ya es de un canal: gana el canal, V deja de redirigir desde él (pero lo sigue teniendo en su lista).
        self.assertEqual(["vvv"], entradas["www"]["idAnteriores"])
        self.assertNotIn("redirige", entradas["www"])
        self.assertEqual([{"id": "ttt", "hasta": "2026-07-03", "cambio": "2026-07-03T09:00:00Z"}],
                         entradas["vvv"]["redirige"])
        # Lo que V registró cuando era @vvv es de V (hoy @www), no del que hoy se llama @vvv.
        self.assertEqual({"www": ["alta"]}, m.relacionados(alta_de("vvv")))
        self.assertEqual({"www": ["alta", "edicion"]}, m.relacionados(alta_de("vvv"), alta_de("vvv", "vvv")))
        # Lo que registra T siendo @vvv lleva su uid y es de T.
        self.assertEqual({"vvv": ["alta"]}, m.relacionados(alta_de("vvv", "ttt", "2026-07-10")))
        self.assertEqual({"vvv": ["alta"], "www": ["edicion"]},
                         m.relacionados(alta_de("ttt"), alta_de("www", "vvv", "2026-07-10")))

    def test_n1_t_deja_el_arroba_que_fue_de_v(self):
        m = self.hasta_n1()
        self.assertTrue(hay(m.cambiar("vvv", "aaa", "2026-08-02T08:59:59"), "una vez cada 30 días"))
        self.assertEqual([], m.cambiar("vvv", "aaa", "2026-08-03T09:00:00"))            # d33: T deja @vvv
        self.assertEqual({"www": "vvv", "aaa": "ttt"}, m.uids())
        entradas = m.publicar("2026-08-03T09:05:00")
        self.assertEqual(("vvv", "ttt"), (entradas["www"]["uid"], entradas["aaa"]["uid"]))
        # @vvv redirige a uno solo, el último que lo tuvo (T), con la hora de SU cambio; la fila de V no se reescribe
        # ni empata con nadie (antes ganaba @aaa «por orden alfabético» con la hora de V).
        self.assertEqual([{"id": "vvv", "hasta": "2026-08-03", "cambio": "2026-08-03T09:00:00Z"},
                          {"id": "ttt", "hasta": "2026-07-03", "cambio": "2026-07-03T09:00:00Z"}],
                         entradas["aaa"]["redirige"])
        self.assertNotIn("redirige", entradas["www"])
        self.assertEqual(["vvv"], entradas["www"]["idAnteriores"])
        self.assertEqual(1, sum(r["id"] == "vvv" for e in entradas.values() for r in e.get("redirige", [])))
        # El bloqueo de 24 h de @vvv cuenta desde que lo dejó T, no desde que lo dejó V.
        self.assertEqual({"vvv": utc("2026-08-04T09:00:00")},
                         cambio_arroba.bloqueados_por_cambio(m.archivos, m.altas(), utc("2026-08-04T08:59:59")))
        self.assertEqual({}, cambio_arroba.bloqueados_por_cambio(m.archivos, m.altas(), utc("2026-08-04T09:00:00")))
        # Lo de V sigue siendo de V; lo de T, de T; con el @ que sea.
        self.assertEqual({"www": ["alta"]}, m.relacionados(alta_de("vvv")))
        self.assertEqual({"aaa": ["alta"]}, m.relacionados(alta_de("vvv", "ttt", "2026-07-10")))
        self.assertEqual({"aaa": ["alta"]}, m.relacionados(alta_de("ttt")))

    def test_n2_v_recupera_su_arroba_despues_de_un_tercero(self):
        m = self.hasta_n1()
        self.assertEqual([], m.cambiar("vvv", "aaa", "2026-08-03T09:00:00"))
        self.assertTrue(hay(m.cambiar("www", "vvv", "2026-08-04T08:59:59"), "bloqueado 24 horas"))
        self.assertEqual([], m.cambiar("www", "vvv", "2026-08-05T09:00:00"))            # d35: V vuelve a @vvv
        self.assertEqual({"vvv": "vvv", "aaa": "ttt"}, m.uids())
        canal_v = json.loads(m.archivos["canales/vvv/canal.json"])
        self.assertEqual(["vvv", "www"], [f["id"] for f in canal_v["idAnteriores"]])
        entradas = m.publicar("2026-08-05T09:05:00")
        self.assertEqual(("vvv", "ttt"), (entradas["vvv"]["uid"], entradas["aaa"]["uid"]))
        self.assertEqual(["www"], entradas["vvv"]["idAnteriores"])
        self.assertEqual([{"id": "www", "hasta": "2026-08-05", "cambio": "2026-08-05T09:00:00Z"}],
                         entradas["vvv"]["redirige"])
        # @vvv vuelve a ser de un canal: T ya no redirige desde él.
        self.assertEqual([{"id": "ttt", "hasta": "2026-07-03", "cambio": "2026-07-03T09:00:00Z"}],
                         entradas["aaa"]["redirige"])
        # N2: lo de V es de V (antes se atribuía a @aaa), de cualquier fecha; lo que T registró como @vvv, de T.
        for fecha in ("2026-06-15", "2026-07-01", "2026-07-10", "2026-08-03", "2026-08-05", None, "ayer", 5):
            self.assertEqual({"vvv": ["alta"]}, m.relacionados(alta_de("vvv", fecha=fecha)), fecha)
            self.assertEqual({"aaa": ["alta"]}, m.relacionados(alta_de("vvv", "ttt", fecha)), fecha)
        self.assertEqual({"vvv": ["alta"]}, m.relacionados(alta_de("www", "vvv")))
        self.assertEqual({"vvv": ["alta", "edicion"]}, m.relacionados(alta_de("www", "vvv"), alta_de("vvv")))
        # Los 30 días de V cuentan desde su vuelta; los de T, desde que dejó @vvv.
        self.assertTrue(hay(m.cambiar("vvv", "zzz_v", "2026-09-04T08:59:59"), "cambió de @ el 2026-08-05"))
        self.assertTrue(hay(m.cambiar("aaa", "zzz_t", "2026-09-02T08:59:59"), "cambió de @ el 2026-08-03"))
        self.assertEqual([], m.cambiar("aaa", "zzz_t", "2026-09-02T09:00:00"))

    def test_a_b_a(self):
        m = Mundo()
        m.crear("aaa_grupo", "2026-01-10T00:00:00", uid="c-0000000000aa")
        self.assertEqual([], m.cambiar("aaa_grupo", "bbb_grupo", "2026-03-01T00:00:00"))
        self.assertEqual([{"id": "aaa_grupo", "hasta": "2026-03-01", "cambio": "2026-03-01T00:00:00Z"}],
                         m.publicar("2026-03-01T00:01:00")["bbb_grupo"]["redirige"])
        self.assertTrue(hay(m.cambiar("bbb_grupo", "aaa_grupo", "2026-03-30T23:59:59"), "una vez cada 30 días"))
        self.assertEqual([], m.cambiar("bbb_grupo", "aaa_grupo", "2026-03-31T00:00:00"))
        self.assertEqual({"aaa_grupo": "c-0000000000aa"}, m.uids())
        entrada = m.publicar("2026-03-31T00:01:00")["aaa_grupo"]
        self.assertEqual("c-0000000000aa", entrada["uid"])
        self.assertEqual(["bbb_grupo"], entrada["idAnteriores"])  # sin el suyo de ahora
        self.assertEqual([{"id": "bbb_grupo", "hasta": "2026-03-31", "cambio": "2026-03-31T00:00:00Z"}], entrada["redirige"])
        # Y otra vuelta más: A→B→A→B. La hora de cada fila es la suya, no la de la vuelta anterior.
        self.assertEqual([], m.cambiar("aaa_grupo", "bbb_grupo", "2026-05-01T00:00:00"))
        entrada = m.publicar("2026-05-01T00:01:00")["bbb_grupo"]
        self.assertEqual([{"id": "aaa_grupo", "hasta": "2026-05-01", "cambio": "2026-05-01T00:00:00Z"}], entrada["redirige"])
        canal = json.loads(m.archivos["canales/bbb_grupo/canal.json"])
        self.assertEqual([("aaa_grupo", utc("2026-05-01T00:00:00")), ("bbb_grupo", utc("2026-03-31T00:00:00")),
                          ("aaa_grupo", utc("2026-03-01T00:00:00"))],
                         [(a, t) for a, _, t, _ in cambio_arroba.cambios_del_canal("bbb_grupo", canal, m.altas(), AHORA)])
        self.assertEqual("c-0000000000aa", canal["uid"])

    def test_dos_fusiones_en_el_mismo_segundo(self):
        # V deja @vvv y, en el mismo segundo según el reloj, el Dueño mueve a T allí y luego fuera: manda el orden de
        # `main`, no la hora.
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        m.crear("ttt", "2026-06-01T00:00:00")
        instante = "2026-07-01T10:00:00"
        self.assertEqual([], m.cambiar("vvv", "www", instante))
        m.sucesos += [("vvv", utc(instante)), ("aaa", utc(instante))]  # T: ttt → vvv → aaa, a mano
        m.archivos = {r.replace("canales/ttt/", "canales/aaa/"): d for r, d in m.archivos.items()}
        m.archivos["canales/aaa/canal.json"] = particion.texto_json(
            {**json.loads(m.archivos["canales/aaa/canal.json"]), "id": "aaa", "uid": "ttt",
             "idAnteriores": [{"id": "ttt"}, {"id": "vvv"}]})
        entradas = m.publicar("2026-07-01T10:01:00")
        self.assertEqual(["vvv", "ttt"], [r["id"] for r in entradas["aaa"]["redirige"]])
        self.assertNotIn("redirige", entradas["www"])
        self.assertEqual(("vvv", "ttt"), (entradas["www"]["uid"], entradas["aaa"]["uid"]))

    def test_un_canal_nuevo_en_un_arroba_dejado_no_hereda_nada(self):
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        m.crear("vvv", "2026-07-05T00:00:00", uid="c-00000000beef", nombre="Otros")
        self.assertEqual({"www": "vvv", "vvv": "c-00000000beef"}, m.uids())
        entradas = m.publicar("2026-07-05T00:01:00")
        self.assertEqual(("vvv", "c-00000000beef"), (entradas["www"]["uid"], entradas["vvv"]["uid"]))
        self.assertNotIn("redirige", entradas["www"])
        self.assertNotIn("idAnteriores", entradas["vvv"])
        self.assertEqual({"www": ["alta"]}, m.relacionados(alta_de("vvv")))
        self.assertEqual({"vvv": ["alta"]}, m.relacionados(alta_de("vvv", "c-00000000beef")))
        # Si el que lo dejó ya no existe, lo suyo no pasa al nuevo: no es de nadie.
        m.borrar("www")
        self.assertEqual({}, m.relacionados(alta_de("vvv")))
        # (Registrado ya como @www: se queda con ese @, que no es de nadie; tampoco pasa al nuevo @vvv.)
        self.assertEqual({"www": ["alta"]}, m.relacionados(alta_de("www", "vvv")))
        # Y sin nadie en ese @ ni con ese uid, se queda como estaba (un canal que ya no existe).
        self.assertEqual({"fantasma": ["alta"]}, m.relacionados(alta_de("fantasma")))
        # Un `alta` rara no tumba nada.
        for rara in ({"canal": "vvv", "uid": 5}, {"canal": "vvv", "uid": None}, {"canal": "vvv", "uid": ["x"]},
                     {"canal": "vvv", "uid": "x" * 100_000}):
            m.relacionados({"cuenta": None, "fecha": None, **rara})

    def test_noventa_dias_y_como_mucho_cuatro(self):
        m = Mundo()
        m.crear("can_0", "2026-01-01T00:00:00")
        for i in range(1, 7):  # un cambio cada 30 días justos
            cuando = (utc("2026-01-01T00:00:00") + datetime.timedelta(days=30 * i)).strftime("%Y-%m-%dT%H:%M:%S")
            self.assertEqual([], m.cambiar(f"can_{i - 1}", f"can_{i}", cuando))
        entrada = m.publicar("2026-06-30T00:00:01")["can_6"]
        self.assertEqual([f"can_{i}" for i in range(6)], entrada["idAnteriores"])
        # Dejados hace menos de 90 días: can_5 (hace 0), can_4 (30), can_3 (60). can_2, hace 90 justos: ya no.
        self.assertEqual(["can_5", "can_4", "can_3"], [r["id"] for r in entrada["redirige"]])
        self.assertEqual(["can_5", "can_4", "can_3", "can_2"],
                         [r["id"] for r in m.publicar("2026-06-29T23:59:59")["can_6"]["redirige"]])
        self.assertNotIn("redirige", m.publicar("2027-06-30T00:00:00")["can_6"])
        # El Dueño cambia cinco veces en un día: como mucho 4.
        m = Mundo()
        m.crear("can_0", "2026-01-01T00:00:00")
        for i in range(1, 7):
            self.assertEqual([], m.cambiar(f"can_{i - 1}", f"can_{i}", f"2026-02-0{i}T00:00:00", DUENO))
        self.assertEqual(["can_5", "can_4", "can_3", "can_2"],
                         [r["id"] for r in m.publicar("2026-02-06T00:00:01")["can_6"]["redirige"]])
        self.assertEqual(cambio_arroba.MAX_REDIRIGE, 4)


class CanalesJsonAnterior(unittest.TestCase):
    """N3: un `catalogo/canales.json` anterior ilegible (o ausente, o enorme, o mentiroso) no reinicia nada."""

    def test_ni_los_uid_ni_las_horas_salen_de_el(self):
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        m.crear("ttt", "2026-06-01T00:00:00", uid="c-00000000cafe")
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        self.assertEqual([], m.cambiar("ttt", "vvv", "2026-07-03T09:00:00"))
        bueno = m.publicar("2026-07-04T00:00:00")
        self.assertEqual(("vvv", "c-00000000cafe"), (bueno["www"]["uid"], bueno["vvv"]["uid"]))
        mentira = {"esquema": 1, "versionCatalogo": 3, "canales": [
            {"id": "www", "uid": "c-ffffffffffff", "arrobaDesde": "2020-01-01T00:00:00Z",
             "redirige": [{"id": "vvv", "hasta": "2020-01-01", "cambio": "2020-01-01T00:00:00Z"}]},
            {"id": "vvv", "uid": "vvv", "redirige": [{"id": "ttt", "hasta": "2099-01-01", "cambio": "2099-01-01T00:00:00Z"}]},
            5, None, {"id": 5}, {"id": "vvv", "uid": 5, "redirige": "x"}]}
        for previo in (None, b"", b"{ roto", b"\xff\xfe", b"[]", b"null", b"[" * 100_000,
                       particion.texto_json({"esquema": 1, "canales": "no es una lista"}),
                       particion.texto_json({"esquema": 1, "canales": [{"id": "x" * 1000}] * 5000}),
                       particion.texto_json(mentira), b"x" * (5 * 1024 * 1024)):
            with self.subTest(previo=str(previo)[:40]):
                self.assertEqual(bueno, m.publicar("2026-07-04T00:00:00", previo))
        # Años después y sin `canales.json`: los mismos uid, y las horas (las que aún se publican) son las de entonces.
        self.assertEqual(("vvv", "c-00000000cafe"),
                         tuple(m.publicar("2030-01-01T00:00:00", b"{ roto")[c]["uid"] for c in ("www", "vvv")))
        self.assertEqual(bueno["vvv"]["redirige"], m.publicar("2026-09-30T00:00:00", b"{ roto")["vvv"]["redirige"])

    def test_publicar_dos_veces_da_lo_mismo(self):
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        datos, _ = publicar_canales(m.archivos, None, utc("2026-07-01T10:05:00"), m.altas())
        # Con lo ya escrito y más tarde (dentro de los 90 días): nada que cambiar en los canales.
        otra, _ = publicar_canales(m.archivos, datos, utc("2026-08-15T00:00:00"), m.altas())
        self.assertEqual(json.loads(datos)["canales"], json.loads(otra)["canales"])

    def test_sin_el_historial_no_hay_redirige_pero_si_uid(self):
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        for historial in (None, cambio_arroba.Altas()):
            _, entradas = publicar_canales(m.archivos, None, utc("2026-07-01T10:05:00"), historial)
            self.assertEqual("vvv", entradas["www"]["uid"])
            self.assertEqual(["vvv"], entradas["www"]["idAnteriores"])
            self.assertNotIn("redirige", entradas["www"])
        # Sin `ahora` (llamadas antiguas) salen todos los que diga el historial.
        _, entradas = publicar_canales(m.archivos, None, None, m.altas())
        self.assertEqual("2026-07-01T10:00:00Z", entradas["www"]["redirige"][0]["cambio"])

    def test_dos_canales_con_el_mismo_uid_no_entran(self):
        # El robot no lo acepta; solo podría llegar con un arreglo a mano en `main`.
        archivos = base_canales(rance_a=canal_bytes("rance_a", uid="c-0123456789ab"),
                                rance_b=canal_bytes("rance_b", uid="c-0123456789ab"),
                                rance_c=canal_bytes("rance_c", uid="rance_d"), rance_d=canal_bytes("rance_d"),
                                rance_e=canal_bytes("rance_e"))
        avisos = []
        _, entradas = publicar_canales(archivos, None, AHORA, None, avisos)
        self.assertEqual({"rance_e"}, set(entradas) - {"ornizen"})
        self.assertEqual(4, sum("mismo `uid`" in a for a in avisos))

    def test_todas_las_filas_llevan_uid_y_no_arroba_desde(self):
        archivos = base_canales(rance_a=canal_bytes("rance_a", uid="c-0123456789ab"), rance_b=canal_bytes("rance_b"),
                                rance_c=canal_bytes("rance_c", [{"id": "rance_c0", "hasta": "2026-01-01"}], uid="rance_c0"),
                                rance_raro=canal_bytes("rance_raro", uid=5))
        for con_anteriores in (True, False):
            entradas = {e["id"]: e for e in publicar.canales_para_main(archivos, con_anteriores, AHORA,
                                                                       altas(("rance_c", "2026-11-01T00:00:00")))}
            self.assertEqual({"rance_a": "c-0123456789ab", "rance_b": "rance_b", "rance_c": "rance_c0",
                              "rance_raro": "rance_raro"},
                             {cid: e["uid"] for cid, e in entradas.items() if cid != "ornizen"})
            for e in entradas.values():
                self.assertNotIn("arrobaDesde", e)
                self.assertLessEqual(set(e), {"id", "uid", "estado", "verificado", "paquetes", "adultos",
                                              "idAnteriores", "redirige", "ultimoCambio", "arrobaReusada"})
            # `ultimoCambio` va también sin `idAnteriores` (si no cabe con ellos), y solo en quien ha cambiado.
            self.assertEqual({"rance_c": "2026-11-01T00:00:00Z"},
                             {cid: e["ultimoCambio"] for cid, e in entradas.items() if "ultimoCambio" in e})
            self.assertEqual(con_anteriores, "redirige" in entradas["rance_c"])
        self.assertEqual([{"id": "rance_c0", "hasta": "2026-11-01", "cambio": "2026-11-01T00:00:00Z"}],
                         {e["id"]: e for e in publicar.canales_para_main(
                             archivos, True, AHORA, altas(("rance_c", "2026-11-01T00:00:00")))}["rance_c"]["redirige"])


class SolicitudesPorUid(unittest.TestCase):
    """R5: las solicitudes de verificación y de etiqueta, y el `alta` de juegos y ediciones, son del canal por su
    `uid`: el canal que toma un @ dejado no hereda las del anterior."""

    def mundo(self):
        """V dejó @vvv (hoy es @www, uid `vvv`) y T lo tomó (hoy @vvv, uid `ttt`)."""
        m = Mundo()
        m.crear("vvv", "2026-06-01T00:00:00")
        m.crear("ttt", "2026-06-01T00:00:00")
        self.assertEqual([], m.cambiar("vvv", "www", "2026-07-01T10:00:00"))
        self.assertEqual([], m.cambiar("ttt", "vvv", "2026-07-03T09:00:00"))
        return m

    def pedir(self, m, ruta, objeto, canal, etiquetas=None):
        p = Propuesta(m.archivos)
        p.poner(ruta, objeto)
        return juzgar(p, Permisos(Rol.NINGUNO, por_canal={canal: Rol.PROPIETARIO}, cuenta_id=YO),
                      etiquetas=etiquetas, altas=m.altas())

    def test_la_verificacion_lleva_el_uid_del_canal(self):
        m = self.mundo()
        ruta = "solicitudes/verificacion/vvv.json"
        base = {"esquema": 1, "canal": "vvv", "motivo": "Somos de fiar.", "pedidaPor": YO, "fecha": HOY.isoformat()}
        self.assertFalse(hay(self.pedir(m, ruta, {**base, "uid": "ttt"}, "vvv"), "› `uid`"))
        for malo in ({}, {"uid": "vvv"}, {"uid": "c-0123456789ab"}, {"uid": None}, {"uid": 5}, {"uid": ""},
                     {"uid": ["ttt"]}, {"uid": "x" * 10_000}):
            motivos = self.pedir(m, ruta, {**base, **malo}, "vvv")
            self.assertTrue(hay(motivos, "› `uid`: tiene que ser `ttt`"), (malo, motivos))
        # V, hoy @www: el suyo es `vvv`.
        ruta_w = "solicitudes/verificacion/www.json"
        self.assertFalse(hay(self.pedir(m, ruta_w, {**base, "canal": "www", "uid": "vvv"}, "www"), "› `uid`"))
        self.assertTrue(hay(self.pedir(m, ruta_w, {**base, "canal": "www"}, "www"), "› `uid`: tiene que ser `vvv`"))
        # Un canal que nunca ha cambiado (uid = @) puede no llevarlo: las apps de antes siguen valiendo.
        m.crear("quieto", "2026-06-01T00:00:00")
        ruta_q = "solicitudes/verificacion/quieto.json"
        self.assertFalse(hay(self.pedir(m, ruta_q, {**base, "canal": "quieto"}, "quieto"), "› `uid`"))
        self.assertFalse(hay(self.pedir(m, ruta_q, {**base, "canal": "quieto", "uid": "quieto"}, "quieto"), "› `uid`"))
        self.assertTrue(hay(self.pedir(m, ruta_q, {**base, "canal": "quieto", "uid": "ttt"}, "quieto"), "› `uid`"))

    def test_la_etiqueta_lleva_el_uid_y_las_pendientes_se_cuentan_por_uid(self):
        m = self.mundo()
        ruta = "solicitudes/etiquetas/beta.json"
        base = {"esquema": 1, "canal": "vvv", "nombre": "Beta", "paraQue": "Para marcar betas.", "pedidaPor": YO,
                "fecha": HOY.isoformat()}
        self.assertEqual([], self.pedir(m, ruta, {**base, "uid": "ttt"}, "vvv"))
        self.assertTrue(hay(self.pedir(m, ruta, base, "vvv"), "› `uid`: tiene que ser `ttt`"))
        self.assertTrue(hay(self.pedir(m, ruta, {**base, "uid": "vvv"}, "vvv"), "› `uid`: tiene que ser `ttt`"))
        # V dejó 10 pendientes pedidas como @vvv (sin uid: son de V). T, hoy @vvv, no las hereda.
        de_v = {f"solicitudes/etiquetas/v{i}.json": particion.texto_json({"esquema": 1, "canal": "vvv", "nombre": f"V{i}"})
                for i in range(solicitudes.TOPE_ABIERTAS)}
        self.assertEqual([], self.pedir(m, ruta, {**base, "uid": "ttt"}, "vvv", de_v))
        # V sí las tiene, con el @ que tenga.
        motivos = self.pedir(m, ruta, {**base, "canal": "www", "uid": "vvv"}, "www", de_v)
        self.assertTrue(hay(motivos, "solicitudes de etiqueta pendientes"), motivos)
        # Y las de T (con su uid) cuentan para T.
        de_t = {f"solicitudes/etiquetas/t{i}.json": particion.texto_json(
            {"esquema": 1, "canal": "vvv" if i % 2 else "ttt", "uid": "ttt", "nombre": f"T{i}"})
            for i in range(solicitudes.TOPE_ABIERTAS)}
        self.assertTrue(hay(self.pedir(m, ruta, {**base, "uid": "ttt"}, "vvv", de_t), "solicitudes de etiqueta pendientes"))

    def test_una_solicitud_abierta_de_otro_no_frena_el_cambio(self):
        m = self.mundo()
        cuando = "2026-08-10T00:00:00"

        def cambiar(etiquetas=None, **archivos):
            copia = Mundo()
            copia.archivos, copia.sucesos = {**m.archivos, **archivos}, list(m.sucesos)
            p = mover(copia.archivos, "vvv", "aaa")
            return juzgar(p, Permisos(Rol.NINGUNO, por_canal={"vvv": Rol.PROPIETARIO}, cuenta_id=YO), etiquetas=etiquetas,
                          ahora=utc(cuando), altas=copia.altas())
        self.assertEqual([], cambiar())
        ruta = "solicitudes/verificacion/vvv.json"
        # Una sin resolver que quedó de V con ese @ (sin uid, o con el de V): no es de T.
        self.assertEqual([], cambiar(**{ruta: particion.texto_json({"esquema": 1, "canal": "vvv"})}))
        self.assertEqual([], cambiar(**{ruta: particion.texto_json({"esquema": 1, "canal": "vvv", "uid": "vvv"})}))
        # La de T sí. Y una ilegible, por si acaso, también.
        self.assertTrue(hay(cambiar(**{ruta: particion.texto_json({"esquema": 1, "canal": "vvv", "uid": "ttt"})}),
                            "la verificación"))
        self.assertTrue(hay(cambiar(**{ruta: b"{ roto"}), "la verificación"))
        # Etiquetas: la de V (pedida como @vvv) no; la de T (la pidiera como @ttt o como @vvv) sí.
        def etiqueta(**campos):
            return {"solicitudes/etiquetas/beta.json": particion.texto_json({"esquema": 1, "nombre": "Beta", **campos})}
        self.assertEqual([], cambiar(etiqueta(canal="vvv")))
        self.assertEqual([], cambiar(etiqueta(canal="vvv", uid="vvv")))
        self.assertEqual([], cambiar(etiqueta(canal="www", uid="vvv")))
        self.assertTrue(hay(cambiar(etiqueta(canal="ttt")), "la etiqueta"))
        self.assertTrue(hay(cambiar(etiqueta(canal="vvv", uid="ttt")), "la etiqueta"))
        self.assertEqual([], cambiar(etiqueta(canal="vvv", uid="ttt", estado="aceptada")))
        for raro in (5, None, [], "texto"):
            self.assertEqual([], cambiar({"solicitudes/etiquetas/beta.json": json.dumps(raro).encode()}))

    def test_uid_de_solicitud(self):
        self.assertEqual("ttt", solicitudes.uid_de_solicitud({"canal": "vvv", "uid": "ttt"}))
        self.assertEqual("vvv", solicitudes.uid_de_solicitud({"canal": "vvv"}))
        self.assertEqual("vvv", solicitudes.uid_de_solicitud({"canal": "vvv", "uid": 5}))
        for raro in ({}, {"canal": 5}, {"uid": None}, None, 5, [], "x"):
            self.assertIsNone(solicitudes.uid_de_solicitud(raro))

    def test_el_alta_de_un_juego_o_una_edicion_lleva_el_uid(self):
        uids = {"vvv": "ttt", "www": "vvv", "quieto": "quieto"}

        def reglas(alta, tipo=("juego", "nuevo")):
            return sueltos._reglas("juegos/nuevo/juego.json", tipo, None, {"alta": alta}, {"vvv": 4, "www": 4, "quieto": 4},
                                   YO, HOY, uids)

        def alta(canal, **mas):
            return {"canal": canal, "cuenta": YO, "fecha": HOY.isoformat(), **mas}
        self.assertEqual([], reglas(alta("vvv", uid="ttt")))
        self.assertEqual([], reglas(alta("www", uid="vvv")))
        self.assertEqual([], reglas(alta("quieto")))
        self.assertEqual([], reglas(alta("quieto", uid="quieto")))
        self.assertEqual([], reglas(alta("vvv", uid="ttt"), ("edicion", "nuevo", "steam")))
        for mala in (alta("vvv"), alta("vvv", uid="vvv"), alta("www"), alta("www", uid="ttt"), alta("quieto", uid="ttt")):
            self.assertTrue(hay(reglas(mala), "`alta.uid`"), mala)
        # Con otra forma, el `alta` entera no vale.
        for raro in (5, None, "", "C-0123456789AB", ["ttt"], "x" * 10_000, "a b"):
            self.assertFalse(sueltos._alta_bien_formada(alta("vvv", uid=raro)), raro)
            self.assertTrue(hay(reglas(alta("vvv", uid=raro)), "le falta `alta`"))
        self.assertTrue(sueltos._alta_bien_formada(alta("vvv", uid="c-0123456789ab")))
        self.assertFalse(sueltos._alta_bien_formada({**alta("vvv"), "otra": 1}))
        # Sin saber los uid (llamadas antiguas) no se mira.
        self.assertEqual([], sueltos._reglas("juegos/nuevo/juego.json", ("juego", "nuevo"), None, {"alta": alta("vvv")},
                                             {"vvv": 4}, YO, HOY))

    def test_la_linea_del_historial_global_lleva_el_uid(self):
        sol = solicitudes.Solicitud("juego", "vvv", "rance", uid="ttt")
        linea = solicitudes.linea_historial(sol, "yo", YO, 7)
        self.assertEqual({"canal": "vvv", "uid": "ttt", "cuenta": "yo", "cuentaId": YO, "tipo": "juego", "juego": "rance",
                          "directa": False, "propuesta": 7}, publicar.fila_de_la_linea(linea))
        # Sin uid (las de antes, o si no se sabe): la fila de siempre.
        vieja = solicitudes.linea_historial(solicitudes.Solicitud("juego", "vvv", "rance"), "yo", YO, 7)
        self.assertNotIn("uid", vieja)
        self.assertNotIn("uid", publicar.fila_de_la_linea(vieja))
        # Un uid que no vale escrito a mano en la línea: la línea no se entiende.
        for raro in ('"X Y"', "5", "null", '["ttt"]', '"' + "x" * 500 + '"'):
            self.assertIsNone(publicar.fila_de_la_linea(vieja[:-1] + ',"uid":' + raro + "}"))
        self.assertEqual("c-0123456789ab", publicar.fila_de_la_linea(vieja[:-1] + ',"uid":"c-0123456789ab"}')["uid"])


class ShaDelBlob(unittest.TestCase):
    """R1: lo que se mueve se compara por el SHA de su blob, sin el tope de lectura."""

    GRANDE = f"canales/{OTRO}/parches/grande.json"

    def con_grande(self, datos):
        main = main_base()
        main[self.GRANDE] = datos
        return main

    def test_un_archivo_grande_igual_pasa_y_uno_distinto_no(self):
        grande = b"{" + b" " * (1024 * 1024) + b"}"
        self.assertGreater(len(grande), permisos_mod.tope_de_lectura(self.GRANDE))
        self.assertEqual([], juzgar(mover(self.con_grande(grande))))
        p = mover(self.con_grande(grande))
        nueva = self.GRANDE.replace(OTRO, NUEVO)
        p.despues[nueva] = grande[:-2] + b"x}"  # mismo tamaño, un byte distinto al final
        self.assertTrue(hay(juzgar(p), "no es igual que"))
        # Uno solo un byte más largo, o vacío: tampoco.
        for otro in (grande + b"\n", b""):
            with self.subTest(largo=len(otro)):
                p = mover(self.con_grande(grande))
                p.despues[nueva] = otro
                self.assertTrue(hay(juzgar(p), "no es igual que"))

    def test_vacio_igual_pasa_y_sin_sha_se_compara_leyendo(self):
        self.assertEqual([], juzgar(mover(self.con_grande(b""))))
        p = mover(self.con_grande(b""))
        p.despues[self.GRANDE.replace(OTRO, NUEVO)] = b" "
        self.assertTrue(hay(juzgar(p), "no es igual que"))
        self.assertTrue(hay(juzgar(p, sha=False), "no es igual que"))
        self.assertEqual([], juzgar(mover(), sha=False))
        # Un SHA que no vale (todo ceros, corto, mayúsculas, otro tipo): se compara leyendo.
        ruta = f"canales/{OTRO}/ficha.json"
        borrado = Cambio(ruta, "D", sha_antes=blob(b"a"))
        for malo in ("0" * 40, "abc", "A" * 40, None, 5):
            with self.subTest(malo=malo):
                anadido = Cambio(ruta.replace(OTRO, NUEVO), "A", sha_despues=malo)
                self.assertTrue(cambio_arroba._iguales(borrado, anadido, lambda r, lado: b"igual", ruta, ruta))
                self.assertFalse(cambio_arroba._iguales(borrado, anadido, lambda r, lado: lado.encode(), ruta, ruta))


class Topes(unittest.TestCase):
    def test_el_tope_de_lectura(self):
        self.assertEqual(4 * 1024 * 1024, permisos_mod.tope_de_lectura("catalogo/canales.json"))
        self.assertEqual(publicar.TOPE_CANALES_MAIN, permisos_mod.TOPE_CANALES_MAIN)
        self.assertEqual(16 * 1024, permisos_mod.tope_de_lectura(f"canales/{OTRO}/canal.json"))
        self.assertEqual(512 * 1024, permisos_mod.tope_de_lectura(f"canales/{OTRO}/{LOGO}"))
        self.assertEqual(512 * 1024, permisos_mod.tope_de_lectura("otra/canales.json"))

    def test_cuantos_canales_caben_en_canales_json(self):
        # El peor caso del comentario de `TOPE_CANALES_MAIN`: unos 590 bytes por canal y 7 000 canales caben.
        peor = {"id": "a" * 20, "uid": "c-0123456789ab", "estado": "bloqueado", "verificado": False,
                "paquetes": [f"{'o' * 38}{i}/{'r' * 100}" for i in range(3)], "adultos": False,
                "ultimoCambio": "2026-11-29T12:00:00Z"}
        por_canal = len(publicar._json(peor)) + 1
        self.assertLessEqual(por_canal, 597)
        self.assertGreaterEqual(por_canal, 580)
        self.assertEqual(38, por_canal - len(publicar._json({k: v for k, v in peor.items() if k != "ultimoCambio"})) - 1)

        def pesa(cuantos):
            lista = [dict(peor, id=f"{i:020}") for i in range(cuantos)]
            return len(publicar._json({"esquema": 1, "versionCatalogo": 2 ** 53, "canales": lista}))
        self.assertLessEqual(pesa(7000), publicar.TOPE_CANALES_MAIN)
        self.assertGreater(pesa(7300), publicar.TOPE_CANALES_MAIN)
        # Con un uid de los de antes (un @ de 20) son 6 bytes más por canal: siguen cabiendo 6 950.
        self.assertEqual(por_canal + 6, len(publicar._json(dict(peor, uid="u" * 20))) + 1)
        self.assertLessEqual(6950 * (por_canal + 6) + 100, publicar.TOPE_CANALES_MAIN)

    def test_si_no_cabe_con_los_anteriores_sale_sin_ellos_pero_con_ultimo_cambio(self):
        archivos = base_canales(rance_c=canal_bytes("rance_c", [{"id": "rance_c0"}], uid="rance_c0"))
        historial = altas(("rance_c0", "2026-01-01T00:00:00"), ("rance_c", "2026-11-01T00:00:00"))
        _, completas = publicar_canales(archivos, None, AHORA, historial)
        self.assertIn("redirige", completas["rance_c"])
        tope = publicar.TOPE_CANALES_MAIN
        try:
            # Un tope en el que cabe sin `idAnteriores`/`redirige` y no con ellos.
            sin = publicar.canales_para_main(archivos, con_anteriores=False, altas=historial)
            # (Sin ellos lleva `anterioresIncompletos`, que también cuenta.)
            publicar.TOPE_CANALES_MAIN = len(publicar._json(
                {"esquema": 1, "versionCatalogo": publicar.lector_app.VERSION_MAXIMA, "anterioresIncompletos": True,
                 "canales": sin}))
            avisos = []
            datos, entradas = publicar_canales(archivos, None, AHORA, historial, avisos)
        finally:
            publicar.TOPE_CANALES_MAIN = tope
        self.assertTrue(any("sin ellos" in a for a in avisos), avisos)
        self.assertIs(True, json.loads(datos)["anterioresIncompletos"])
        self.assertNotIn("idAnteriores", entradas["rance_c"])
        self.assertNotIn("redirige", entradas["rance_c"])
        self.assertEqual("2026-11-01T00:00:00Z", entradas["rance_c"]["ultimoCambio"])
        self.assertEqual("rance_c0", entradas["rance_c"]["uid"])


class TiposRaros(unittest.TestCase):
    """R4: un `id`, `hasta`, `uid` o `cambio` de otro tipo no tumba el robot."""

    RAROS = [5, 1.5, True, None, [], ["2026-11-24"], {}, {"a": 1}, "", "x" * 100_000]

    def test_bloqueados_y_redirecciones(self):
        filas = [{"id": "orn_ok", "hasta": HOY.isoformat()}, "texto", 5, None, [], {}]
        filas += [{"id": "orn_raro", "hasta": raro} for raro in self.RAROS]
        filas += [{"id": raro, "hasta": HOY.isoformat()} for raro in self.RAROS]
        archivos = {"canales/ornizen/canal.json": json.dumps({"id": "ornizen", "idAnteriores": filas}).encode()}
        historial = altas(("ornizen", "2026-11-24T10:00:00"))
        # Las filas con un @ que vale cuentan (traigan la fecha que traigan); las demás, no.
        self.assertEqual({"orn_ok", "orn_raro"}, set(cambio_arroba.bloqueados_por_cambio(archivos, historial, AHORA)))
        self.assertEqual({"orn_ok", "orn_raro"}, set(cambio_arroba.bloqueados_por_cambio(archivos, None, AHORA)))
        self.assertEqual({}, cambio_arroba.redirecciones(archivos, None, AHORA))
        cambio_arroba.redirecciones(archivos, historial, AHORA)
        for anteriores in (5, "x", {}, None, True, [[]], [None], [{"id": None}], [{"id": 5}], [{"id": ["a"]}]):
            with self.subTest(anteriores=anteriores):
                archivos = {"canales/ornizen/canal.json": json.dumps({"idAnteriores": anteriores}).encode()}
                for historial in (None, altas(("ornizen", "2026-11-24T10:00:00"))):
                    self.assertEqual({}, cambio_arroba.bloqueados_por_cambio(archivos, historial, AHORA))
                    self.assertEqual({}, cambio_arroba.redirecciones(archivos, historial, AHORA))
        for datos in (b"", b"{ roto", b"[]", b"5", b"\xff", b"[" * 100_000, None, 5):
            archivos = {"canales/ornizen/canal.json": datos}
            self.assertEqual({}, cambio_arroba.bloqueados_por_cambio(archivos, None, AHORA))
            self.assertEqual({}, cambio_arroba.redirecciones(archivos, altas(), AHORA))
        self.assertEqual({}, cambio_arroba.bloqueados_por_cambio({}, None, AHORA))
        self.assertEqual({}, cambio_arroba.redirecciones({}, None, None))

    def test_publicar(self):
        filas = [{"id": "rance_ok", "hasta": "2026-11-01"}] + [{"id": "rance_raro", "hasta": raro} for raro in self.RAROS]
        filas += [{"id": raro, "hasta": "2026-11-02"} for raro in self.RAROS]
        for uid in self.RAROS:
            archivos = base_canales(rance_x=canal_bytes("rance_x", filas, uid=uid))
            _, entradas = publicar_canales(archivos, None, utc("2026-11-29T12:00:00"), altas(("rance_x", "2026-11-20T00:00:00")))
            self.assertEqual("rance_x", entradas["rance_x"]["uid"])
            self.assertEqual(["rance_ok", "rance_raro"], entradas["rance_x"]["idAnteriores"])

    def test_las_altas(self):
        vacias = cambio_arroba.Altas()
        self.assertIsNone(vacias.ultima("x"))
        self.assertIsNone(vacias.ultima("x", 0))
        unas = altas(("aaa", "2026-01-01T00:00:00"), ("bbb", "2026-01-02T00:00:00"), ("aaa", "2026-01-03T00:00:00"))
        self.assertEqual((2, utc("2026-01-03T00:00:00")), unas.ultima("aaa"))
        self.assertEqual((0, utc("2026-01-01T00:00:00")), unas.ultima("aaa", 2))
        self.assertEqual((0, utc("2026-01-01T00:00:00")), unas.ultima("aaa", 1))
        self.assertIsNone(unas.ultima("aaa", 0))
        self.assertIsNone(unas.ultima("ccc"))
        self.assertEqual([], list(cambio_arroba.cambios_del_canal("aaa", {}, unas, AHORA)))
        self.assertIsNone(cambio_arroba.ultimo_cambio("aaa", None, unas, AHORA))
        # Una fila escrita a mano sin que la carpeta se moviera: su hora es la de la carpeta; lo de antes, no se sabe.
        self.assertEqual([("zzz", 1, utc("2026-01-02T00:00:00"), True), ("yyy", 1, utc("2026-01-02T00:00:00"), False)],
                         list(cambio_arroba.cambios_del_canal("bbb", {"idAnteriores": [{"id": "yyy"}, {"id": "zzz"}]},
                                                              unas, AHORA)))


class NadaEnLaCarpetaVieja(unittest.TestCase):
    """R6: cualquier archivo que siga en `canales/<viejo>/` tras la propuesta, aunque nadie lo nombre."""

    def test_un_archivo_suelto_que_se_queda(self):
        for resto in ("notas.txt", "a/b/c/d.bin", "parches/.oculto", "vacío"):
            with self.subTest(resto=resto):
                main = main_base()
                main[f"canales/{OTRO}/{resto}"] = b"" if resto == "vacío" else b"hola"
                p = mover(main)
                p.despues[f"canales/{OTRO}/{resto}"] = main[f"canales/{OTRO}/{resto}"]
                del p.despues[f"canales/{NUEVO}/{resto}"]
                motivos = juzgar(p)
                self.assertTrue(hay(motivos, f"`canales/{OTRO}/{resto}` sigue en la carpeta vieja"), motivos)

    def test_muchos_que_se_quedan_o_una_lista_rara(self):
        main = main_base()
        for i in range(5000):
            main[f"canales/{OTRO}/basura/{i:05}.txt"] = b"x"
        p = mover(main)
        for i in range(5000):
            ruta = f"canales/{OTRO}/basura/{i:05}.txt"
            p.despues[ruta] = b"x"
            del p.despues[ruta.replace(OTRO, NUEVO)]
        motivos = juzgar(p)
        self.assertTrue(hay(motivos, f"`canales/{OTRO}/basura/00000.txt` sigue"), motivos)
        self.assertEqual(1, sum("sigue en la carpeta vieja" in m for m in motivos))
        # Una lista vacía, o que trae rutas de fuera de la carpeta: no cuenta nada de más.
        texto = particion.texto_json(CATALOGO).decode("utf-8")
        p = mover()
        lados = {"antes": p.antes, "despues": p.despues}
        for lista in ([], [f"canales/{NUEVO}/canal.json", "juegos/rance/juego.json", f"canales/{OTRO}x/a"]):
            with self.subTest(lista=lista):
                self.assertEqual([], comprobar(
                    con_sha(p, p.cambios()), texto, texto.encode(), PROPIETARIO,
                    leer_archivo=lambda ruta, lado: lados[lado].get(ruta), leer_sueltos=lambda lado: lados[lado],
                    hoy=HOY, listar_despues=lambda carpeta, lista=lista: lista))


class Volumen(unittest.TestCase):
    """1 000 canales (todos con cambios de @ recientes): el robot juzga y publica en un tiempo razonable y
    `catalogo/canales.json` respeta su tope de 4 MB."""

    CUANTOS = 1000

    @classmethod
    def setUpClass(cls):
        cls.archivos = con_minima(main_migrado())
        # El oficial, con un `canal.json` que sale como canal (si no, `canales.json` avisa de que está incompleto).
        cls.archivos["canales/ornizen/canal.json"] = canal_bytes("ornizen")
        sucesos = [("ornizen", utc("2026-01-01T00:00:00"))]
        base = utc("2026-09-01T00:00:00")
        for i in range(cls.CUANTOS):
            # Cada canal: a{i} → b{i} → c{i} → d{i}, el último hace menos de 90 días (y unos pocos, hace menos de 24 h).
            for paso, letra in enumerate("abcd"):
                sucesos.append((f"{letra}{i:04}_canal_largo", base + datetime.timedelta(days=28 * paso, seconds=i)))
            cid = f"d{i:04}_canal_largo"
            canal = canal_json(cid, nombre=f"Grupo número {i}", paquetes=(
                f"{'o' * 34}{i:04}/{'r' * 100}", f"{'p' * 34}{i:04}/{'r' * 100}", f"{'q' * 34}{i:04}/{'r' * 100}"))
            canal.update(uid=f"c-{i:012x}" if i % 2 else f"a{i:04}_canal_largo",
                         idAnteriores=[{"id": f"{letra}{i:04}_canal_largo"} for letra in "abc"])
            cls.archivos[f"canales/{cid}/canal.json"] = particion.texto_json(canal)
            cls.archivos[f"canales/{cid}/miembros.json"] = particion.texto_json(miembros())
        cls.sucesos = sucesos
        cls.ahora = base + datetime.timedelta(days=86)

    def test_publicar(self):
        historial = cambio_arroba.Altas(self.sucesos)
        avisos = []
        inicio = time.perf_counter()
        datos, entradas = publicar_canales(self.archivos, None, self.ahora, historial, avisos)
        tarda = time.perf_counter() - inicio
        self.assertEqual([], avisos)
        self.assertEqual(self.CUANTOS, len(set(entradas) - {"ornizen"}))
        self.assertLess(tarda, 30, f"publicar {self.CUANTOS} canales tardó {tarda:.1f} s")
        self.assertLessEqual(len(datos), publicar.TOPE_CANALES_MAIN)
        self.assertLess(len(datos), 1024 * 1024)  # con todo (`idAnteriores` y `redirige` de 3 @ cada uno), menos de 1 MB
        uids = [e["uid"] for e in entradas.values()]
        self.assertEqual(len(uids), len(set(uids)))
        entrada = entradas["d0007_canal_largo"]
        self.assertEqual("c-000000000007", entrada["uid"])
        self.assertEqual(["c0007_canal_largo", "b0007_canal_largo", "a0007_canal_largo"],
                         [r["id"] for r in entrada["redirige"]])
        self.assertEqual("2026-11-24T00:00:07Z", entrada["redirige"][0]["cambio"])
        self.assertEqual("2026-11-24T00:00:07Z", entrada["ultimoCambio"])
        self.assertEqual(self.CUANTOS, sum("ultimoCambio" in e for e in entradas.values()))
        self.assertEqual("a0008_canal_largo", entradas["d0008_canal_largo"]["uid"])
        # Otra pasada con lo ya escrito: los mismos canales.
        otra, _ = publicar_canales(self.archivos, datos, self.ahora, historial)
        self.assertEqual(json.loads(datos)["canales"], json.loads(otra)["canales"])

    def test_juzgar_un_cambio_y_un_alta(self):
        historial = cambio_arroba.Altas(self.sucesos)
        llamadas = []

        def dar():
            llamadas.append(1)
            return historial
        inicio = time.perf_counter()
        bloqueados = cambio_arroba.bloqueados_por_cambio(self.archivos, historial, self.ahora)
        self.assertEqual({}, bloqueados)  # el último cambio de todos fue hace dos días
        # El canal i dejó su @ el día 84 a las 00:00 + i segundos: 24 h y 10 min después siguen bloqueados 399.
        reciente = utc("2026-11-24T00:10:00")
        self.assertEqual(399, len(cambio_arroba.bloqueados_por_cambio(self.archivos, historial,
                                                                      reciente + datetime.timedelta(hours=24))))
        viejo = "d0500_canal_largo"
        permisos = Permisos(Rol.NINGUNO, por_canal={viejo: Rol.PROPIETARIO}, cuenta_id=YO)
        p = mover(self.archivos, viejo, "nuevo_arroba")
        motivos = juzgar(p, permisos, ahora=self.ahora, altas=dar)
        self.assertTrue(hay(motivos, "una vez cada 30 días"), motivos)
        self.assertEqual([], juzgar(p, permisos, ahora=self.ahora + datetime.timedelta(days=30), altas=dar))
        self.assertTrue(hay(juzgar(mover(self.archivos, viejo, "c0001_canal_largo"), permisos, ahora=reciente, altas=dar),
                            "bloqueado 24 horas"))
        tarda = time.perf_counter() - inicio
        self.assertLess(tarda, 60, f"juzgar con {self.CUANTOS} canales tardó {tarda:.1f} s")
        self.assertEqual(3, len(llamadas))  # el historial se pide una vez por propuesta

    def test_mil_filas_en_un_canal(self):
        # El tope de filas de `idAnteriores` (no caben en los 16 KB de un `canal.json` real, pero por si acaso).
        filas = [{"id": f"x{i:05}"} for i in range(5000)]
        archivos = {"canales/zzz/canal.json": json.dumps({"id": "zzz", "idAnteriores": filas}).encode()}
        sucesos = [(f"x{i:05}", utc("2026-01-01T00:00:00") + datetime.timedelta(seconds=i)) for i in range(5000)]
        sucesos.append(("zzz", utc("2026-01-02T00:00:00")))
        historial = cambio_arroba.Altas(sucesos)
        self.assertEqual(2 * cambio_arroba.TOPE_ANTERIORES, len(cambio_arroba.anteriores(json.loads(
            archivos["canales/zzz/canal.json"]))))
        inicio = time.perf_counter()
        self.assertEqual(cambio_arroba.MAX_REDIRIGE, len(cambio_arroba.redirecciones(archivos, historial, None)["zzz"]))
        self.assertEqual(2 * cambio_arroba.TOPE_ANTERIORES, len(cambio_arroba.bloqueados_por_cambio(
            archivos, historial, utc("2026-01-01T00:00:00"))))
        self.assertLess(time.perf_counter() - inicio, 5)


class HistorialDeGit(unittest.TestCase):
    """Las altas y el «uid ya usado» salen del historial de `main` con git de verdad."""

    def setUp(self):
        self.carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(self.carpeta.cleanup)
        self.anterior = os.getcwd()
        self.addCleanup(os.chdir, self.anterior)
        os.chdir(self.carpeta.name)
        self.git("init", "--quiet", "--initial-branch=main")
        self.segundo = 0

    def git(self, *argumentos, cuando=None):
        entorno = {**os.environ, "GIT_AUTHOR_NAME": "p", "GIT_AUTHOR_EMAIL": "p@p", "GIT_COMMITTER_NAME": "p",
                   "GIT_COMMITTER_EMAIL": "p@p", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        if cuando is not None:
            entorno["GIT_COMMITTER_DATE"] = entorno["GIT_AUTHOR_DATE"] = cuando + "+00:00"
        return subprocess.run(["git", "-c", "core.autocrlf=false", *argumentos], check=True, capture_output=True,
                              env=entorno).stdout.decode().strip()

    def escribir(self, ruta, texto):
        destino = pathlib.Path(self.carpeta.name, ruta)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(texto, encoding="utf-8")

    def commit(self, cuando, mensaje="cambio"):
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", mensaje, cuando=cuando)
        return self.git("rev-parse", "HEAD")

    def canal(self, arroba, **campos):
        self.escribir(f"canales/{arroba}/canal.json", json.dumps({"id": arroba, **campos}))
        self.escribir(f"canales/{arroba}/miembros.json", "{}")

    def test_altas_de_canales_y_uid_usado(self):
        self.canal("ornizen")
        self.canal("vvv")
        self.escribir("canales/vvv/parches/canal.json", "{}")  # no es el `canal.json` de un canal
        self.escribir("otra/vvv/canal.json", "{}")
        self.commit("2026-06-01T00:00:00")
        self.canal("ttt", uid="c-00000000cafe")
        self.commit("2026-06-02T00:00:00")
        # V: vvv → www (con `git mv`: aunque git lo vería como un renombrado, cuenta como alta de `www`).
        self.git("mv", "canales/vvv", "canales/www")
        self.escribir("canales/www/canal.json", json.dumps({"id": "www", "uid": "vvv", "idAnteriores": [{"id": "vvv"}]}))
        self.commit("2026-07-01T10:00:00")
        # Un cambio que no añade ningún `canal.json` (solo lo modifica) no es un alta.
        self.escribir("canales/www/canal.json", json.dumps({"id": "www", "uid": "vvv", "idAnteriores": [{"id": "vvv"}],
                                                            "nombre": "W"}))
        self.commit("2026-07-02T00:00:00")
        # T: ttt → vvv, fusionado con un commit de fusión: cuenta la hora de la fusión en `main`, no la de la rama.
        self.git("checkout", "--quiet", "-b", "rama")
        self.git("mv", "canales/ttt", "canales/vvv")
        self.escribir("canales/vvv/canal.json", json.dumps({"id": "vvv", "uid": "c-00000000cafe",
                                                            "idAnteriores": [{"id": "ttt"}]}))
        self.commit("2020-01-01T00:00:00", "en la rama, con una fecha falsa")
        self.git("checkout", "--quiet", "main")
        self.git("merge", "--quiet", "--no-ff", "-m", "fusión", "rama", cuando="2026-07-03T09:00:00")
        # Un canal que se crea y se borra: su uid queda usado para siempre.
        self.canal("efimero", uid="c-0000000dead0")
        self.commit("2026-07-04T00:00:00")
        self.git("rm", "-r", "--quiet", "canales/efimero")
        cabeza = self.commit("2026-07-05T00:00:00")

        historial = permisos_mod.altas_de_canales(cabeza)
        self.assertEqual(utc("2026-06-01T00:00:00"), historial.ultima("ornizen")[1])
        self.assertEqual(utc("2026-07-01T10:00:00"), historial.ultima("www")[1])
        self.assertEqual(utc("2026-07-03T09:00:00"), historial.ultima("vvv")[1])
        self.assertEqual(utc("2026-06-01T00:00:00"), historial.ultima("vvv", historial.ultima("vvv")[0])[1])
        self.assertEqual(utc("2026-06-02T00:00:00"), historial.ultima("ttt")[1])
        self.assertEqual(utc("2026-07-04T00:00:00"), historial.ultima("efimero")[1])
        self.assertIsNone(historial.ultima("parches"))
        self.assertIsNone(historial.ultima("otra"))
        orden = [historial.ultima(a)[0] for a in ("ornizen", "ttt", "www", "vvv", "efimero")]
        self.assertEqual(sorted(orden), orden)
        # Con el historial de verdad: cuándo dejó cada uno su @.
        www = json.loads(self.git("show", f"{cabeza}:canales/www/canal.json"))
        vvv = json.loads(self.git("show", f"{cabeza}:canales/vvv/canal.json"))
        self.assertEqual(utc("2026-07-01T10:00:00"), cambio_arroba.ultimo_cambio("www", www, historial, AHORA))
        self.assertEqual(utc("2026-07-03T09:00:00"), cambio_arroba.ultimo_cambio("vvv", vvv, historial, AHORA))

        usado = permisos_mod.uid_usado_en
        self.assertTrue(usado(cabeza, "c-00000000cafe"))   # el de un canal que existe
        self.assertTrue(usado(cabeza, "c-0000000dead0"))   # el de uno que ya no existe
        self.assertFalse(usado(cabeza, "c-000000000001"))  # uno que no ha estado nunca
        self.assertFalse(usado(cabeza, "c-00000000caf0"))
        # Antes de que existiera, no estaba usado (se mira el historial de esa revisión).
        self.assertFalse(usado(self.git("rev-parse", "HEAD~2"), "c-0000000dead0"))
        # Lo que no tiene forma de uid nuevo cuenta como usado (ni se busca); una revisión que no existe, también.
        for raro in ("vvv", "", "-S", "--all", "c-0000000DEAD0", "c-0000000dead0 ", "c-00000000cafe\n"):
            self.assertTrue(usado(cabeza, raro), raro)
        self.assertTrue(usado("no-existe", "c-000000000001"))
        self.assertIsNone(permisos_mod.altas_de_canales("no-existe"))

    def test_un_uid_citado_en_otro_campo_no_cuenta_como_usado(self):
        citado, propio, borrado, movido = "c-00000000c17a", "c-0000000000aa", "c-0000000dead0", "c-00000000d0d0"
        self.canal("ornizen", descripcion=f"Nuestro amigo es {citado}", nombre=citado, uid=propio,
                   contacto={"web": f"https://ejemplo.test/{citado}"}, idAnteriores=[{"id": "x", "nota": citado}],
                   uids=[citado], otro={"uid": citado})
        self.escribir("canales/ornizen/miembros.json", json.dumps({"uid": citado}))
        self.escribir("canales/ornizen/parches/canal.json", json.dumps({"uid": citado}))
        self.escribir("otra/ornizen/canal.json", json.dumps({"uid": citado}))
        self.commit("2026-06-01T00:00:00")
        # Muchos commits que lo citan, lo quitan y lo vuelven a citar: sigue sin usarse, y no tarda.
        for i in range(40):
            self.canal("ornizen", descripcion=f"{citado} {i}" if i % 2 else "nada", uid=propio)
            self.commit(f"2026-06-02T00:00:{i:02}")
        # Uno que fue el `uid` de un canal borrado, y uno que fue el de un canal que luego «cambió» de uid a mano.
        self.canal("efimero", uid=borrado)
        self.canal("mudado", uid=movido)
        self.commit("2026-06-03T00:00:00")
        self.git("rm", "-r", "--quiet", "canales/efimero")
        self.canal("mudado", uid="c-00000000d1d1", descripcion=f"antes era {movido}")
        cabeza = self.commit("2026-06-04T00:00:00")
        usado = permisos_mod.uid_usado_en
        inicio = time.perf_counter()
        self.assertFalse(usado(cabeza, citado))
        self.assertLess(time.perf_counter() - inicio, 20)
        for uid in (propio, borrado, movido, "c-00000000d1d1"):
            self.assertTrue(usado(cabeza, uid), uid)
        self.assertFalse(usado(cabeza, "c-000000000001"))
        # Pasó de estar citado a ser el `uid` en el mismo archivo (el texto no aparece ni desaparece): usado.
        self.canal("ornizen", descripcion="nada", uid=propio, nota=citado)
        self.commit("2026-06-05T00:00:00")
        self.canal("ornizen", descripcion="nada", uid=citado, nota=propio)
        cabeza = self.commit("2026-06-06T00:00:00")
        self.assertTrue(usado(cabeza, citado))
        self.assertTrue(usado(cabeza, propio))

    def test_ante_la_duda_cuenta_como_usado(self):
        raro = "c-00000000bad0"
        self.canal("ornizen")
        self.commit("2026-06-01T00:00:00")
        # Un `canal.json` que no se puede leer y lleva ese texto: no se sabe, así que usado.
        self.escribir("canales/roto/canal.json", '{ "uid": "' + raro + '", roto')
        self.commit("2026-06-02T00:00:00")
        self.git("rm", "-r", "--quiet", "canales/roto")
        self.escribir("canales/lista/canal.json", json.dumps([{"uid": "c-00000000bad1"}]))
        cabeza = self.commit("2026-06-03T00:00:00")
        self.assertTrue(permisos_mod.uid_usado_en(cabeza, raro))
        self.assertTrue(permisos_mod.uid_usado_en(cabeza, "c-00000000bad1"))
        # Demasiados candidatos: usado.
        citado = "c-00000000c17a"
        for i in range(4):
            self.canal(f"canal{i}", descripcion=citado)
        cabeza = self.commit("2026-06-04T00:00:00")
        self.assertFalse(permisos_mod.uid_usado_en(cabeza, citado))
        tope = permisos_mod.TOPE_CANDIDATOS_UID
        try:
            permisos_mod.TOPE_CANDIDATOS_UID = 0
            self.assertTrue(permisos_mod.uid_usado_en(cabeza, citado))
        finally:
            permisos_mod.TOPE_CANDIDATOS_UID = tope
        for raro in (None, 5, ["c-000000000001"], b"c-000000000001"):
            self.assertTrue(permisos_mod.uid_usado_en(cabeza, raro))

    def test_un_clon_superficial_no_vale(self):
        self.canal("ornizen")
        self.commit("2026-06-01T00:00:00")
        self.canal("vvv", uid="c-00000000cafe")
        cabeza = self.commit("2026-06-02T00:00:00")
        origen = pathlib.Path(self.carpeta.name).as_uri()
        with tempfile.TemporaryDirectory() as copia:
            self.git("clone", "--quiet", "--depth", "1", origen, copia)
            os.chdir(copia)
            try:
                self.assertIsNone(permisos_mod.altas_de_canales(cabeza))
                self.assertTrue(permisos_mod.uid_usado_en(cabeza, "c-000000000001"))
            finally:
                os.chdir(self.carpeta.name)

    def test_sin_canales(self):
        cabeza = self.commit("2026-06-01T00:00:00")
        historial = permisos_mod.altas_de_canales(cabeza)
        self.assertIsNone(historial.ultima("ornizen"))
        self.assertFalse(permisos_mod.uid_usado_en(cabeza, "c-000000000001"))


if __name__ == "__main__":
    unittest.main()
