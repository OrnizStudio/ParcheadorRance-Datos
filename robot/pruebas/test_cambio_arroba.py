"""Cambiar el @ de un canal (`robot/cambio_arroba.py`, docs/canales.md §7.1): la propuesta mueve la carpeta entera."""

import dataclasses
import datetime
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import cambio_arroba  # noqa: E402
import particion  # noqa: E402
import permisos as permisos_mod  # noqa: E402
import publicar  # noqa: E402
from permisos import Cambio, Permisos, Rol, comprobar  # noqa: E402
from test_fase_d_canales import OTRO, PARCHE_ES, canal_json, main_con_dos_canales  # noqa: E402
from test_fase_d_listas import canales_bloqueados  # noqa: E402
from test_sueltos import CATALOGO, EDICION, HOY, JUEGO, YO, Propuesta, main_migrado  # noqa: E402

NUEVO = "rance_ib"
LOGO = "logo.png"


def miembros(*filas):
    return {"esquema": 1, "miembros": list(filas) or [
        {"id": YO, "cuenta": "yo", "rol": "propietario", "desde": "2026-11-21", "estado": "activo"}]}


def main_base(anteriores=None, **campos):
    archivos = main_con_dos_canales()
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
    """La propuesta que hace la app: borra la carpeta vieja y la pone entera en la nueva."""
    p = Propuesta(main if main is not None else main_base())
    for ruta in [r for r in p.antes if r.startswith(f"canales/{viejo}/")]:
        datos = p.despues.pop(ruta)
        resto = ruta[len(f"canales/{viejo}/"):]
        if resto == "canal.json":
            canal = json.loads(datos)
            canal["id"] = nuevo
            canal["idAnteriores"] = list(canal.get("idAnteriores", [])) + [
                fila if fila is not None else {"id": viejo, "desde": "2026-11-21", "hasta": HOY.isoformat()}]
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


def juzgar(p, permisos=None, etiquetas=None, ahora=None, canales_main=None, sha=True, listar=True):
    """`canales_main`: el `catalogo/canales.json` de `main` (objeto), con las horas de los cambios de @. `sha`: los
    cambios llevan el SHA de su blob; `listar`: se pasa la lista de rutas de tras la propuesta."""
    texto = particion.texto_json(CATALOGO).decode("utf-8")
    lados = {"antes": dict(p.antes), "despues": p.despues}
    if canales_main is not None:
        lados["antes"]["catalogo/canales.json"] = particion.texto_json(canales_main)
    return comprobar(con_sha(p, p.cambios()) if sha else p.cambios(), texto, texto.encode(),
                     permisos or Permisos(Rol.NINGUNO, por_canal={OTRO: Rol.PROPIETARIO}, cuenta_id=YO),
                     leer_archivo=leer_con_tope(lados), leer_sueltos=lambda lado: lados[lado],
                     hoy=HOY, ahora=ahora, listar_main=lambda carpeta: {r: d for r, d in (etiquetas or {}).items()
                                                                        if r.startswith(carpeta)},
                     listar_despues=(lambda carpeta: [r for r in p.despues if r.startswith(carpeta)]) if listar else None)


def utc(texto):
    return datetime.datetime.fromisoformat(texto).replace(tzinfo=datetime.timezone.utc)


def con_hora(canal, arroba, hasta, cambio):
    """Un `catalogo/canales.json` de `main` con la hora del cambio de `canal` de `arroba` apuntada."""
    return {"esquema": 1, "canales": [{"id": canal, "redirige": [{"id": arroba, "hasta": hasta, "cambio": cambio}]}]}


DUENO = Permisos(Rol.DUENO, cuenta_id=1)
ADMIN = Permisos(Rol.NINGUNO, por_canal={OTRO: Rol.ADMINISTRADOR}, cuenta_id=YO)


def hay(motivos, texto):
    return any(texto in m for m in motivos)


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
        # Sin `desde` también vale; y el Dueño puede.
        self.assertEqual([], juzgar(mover(fila={"id": OTRO, "hasta": HOY.isoformat()})))
        self.assertEqual([], juzgar(mover(), DUENO))

    def test_solo_el_propietario_o_el_dueno(self):
        self.assertTrue(hay(juzgar(mover(), ADMIN), "solo lo cambia su Propietario"))
        self.assertTrue(hay(juzgar(mover(), Permisos(Rol.ADMINISTRADOR, cuenta_id=YO)), "solo lo cambia su Propietario"))
        self.assertTrue(hay(juzgar(mover(), Permisos(Rol.NINGUNO, por_canal={OTRO: Rol.PROPIETARIO})), "una sola cuenta"))

    def test_una_vez_cada_30_dias(self):
        def con_ultimo(dias):
            hasta = (HOY - datetime.timedelta(days=dias)).isoformat()
            return mover(main_base([{"id": "rance_viejo", "hasta": hasta}]),
                         fila={"id": OTRO, "desde": hasta, "hasta": HOY.isoformat()})
        motivos = juzgar(con_ultimo(29))
        self.assertTrue(hay(motivos, "una vez cada 30 días"), motivos)
        self.assertTrue(hay(motivos, f"desde el {(HOY + datetime.timedelta(days=1)).isoformat()}"), motivos)
        self.assertTrue(hay(juzgar(con_ultimo(0)), "una vez cada 30 días"))
        self.assertEqual([], juzgar(con_ultimo(30)))
        self.assertEqual([], juzgar(con_ultimo(29), DUENO))  # el Dueño lo arregla si hace falta
        # Una fecha de `idAnteriores` del futuro también cuenta como reciente.
        self.assertTrue(hay(juzgar(con_ultimo(-400)), "una vez cada 30 días"))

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
        main = main_base()
        main["canales/ornizen/canal.json"] = particion.texto_json(
            {**json.loads(main["canales/ornizen/canal.json"]),
             "idAnteriores": [{"id": "orn_viejo", "hasta": HOY.isoformat()}]})
        hora = con_hora("ornizen", "orn_viejo", HOY.isoformat(), "2026-11-24T10:00:00Z")
        # Justo antes de las 24 h, bloqueado (con el día y la hora en que queda libre); a las 24 h en punto, libre.
        motivos = juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T09:59:59"), canales_main=hora)
        self.assertTrue(hay(motivos, "bloqueado 24 horas"), motivos)
        self.assertTrue(hay(motivos, "2026-11-25 a las 10:00:00 (UTC)"), motivos)
        self.assertEqual([], juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T10:00:00"),
                                    canales_main=hora))
        # Su parecido también: mientras está bloqueado, «orn_vlejo» se confunde con él; después, no.
        self.assertTrue(juzgar(mover(main, nuevo="orn_vlejo"), ahora=utc("2026-11-24T11:00:00"), canales_main=hora))
        self.assertEqual([], juzgar(mover(main, nuevo="orn_vlejo"), ahora=utc("2026-11-26T00:00:00"),
                                    canales_main=hora))
        # Sin la hora (el robot aún no la ha apuntado: se acaba de fusionar), bloqueado hasta las 00:00 de `hasta` + 3
        # días; con una hora que no se puede leer, igual.
        for sin_hora in (None, con_hora("ornizen", "orn_viejo", HOY.isoformat(), "ayer"),
                         con_hora("ornizen", "orn_viejo", "2026-11-23", "2026-11-24T10:00:00Z"),
                         {"canales": "no es una lista"}, ["raro"]):
            with self.subTest(sin_hora=sin_hora):
                self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-26T23:59:59"),
                                           canales_main=sin_hora), "2026-11-27 a las 00:00:00"))
                self.assertEqual([], juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-27T00:00:00"),
                                            canales_main=sin_hora))
        # Una hora del futuro (un reloj adelantado): cuenta desde ella, así que sigue bloqueado.
        futuro = con_hora("ornizen", "orn_viejo", HOY.isoformat(), "2027-01-01T00:00:00Z")
        self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-30T00:00:00"),
                                   canales_main=futuro), "bloqueado"))
        # Uno dejado hace mucho: libre para cualquiera.
        main["canales/ornizen/canal.json"] = particion.texto_json(
            {**json.loads(main["canales/ornizen/canal.json"]),
             "idAnteriores": [{"id": "orn_viejo", "hasta": "2026-01-01"}]})
        self.assertEqual([], juzgar(mover(main, nuevo="orn_viejo")))

    def test_volver_a_su_arroba_de_antes(self):
        # A→B→A: el Propietario no puede antes de 30 días (su límite); pasados, sí: las 24 h ya han pasado.
        def volver(dias, permisos=None, ahora=None):
            hasta = (HOY - datetime.timedelta(days=dias)).isoformat()
            return juzgar(mover(main_base([{"id": "rance_viejo", "hasta": hasta}]), nuevo="rance_viejo",
                                fila={"id": OTRO, "hasta": HOY.isoformat()}), permisos, ahora=ahora)
        self.assertTrue(hay(volver(5), "una vez cada 30 días"))
        self.assertEqual([], volver(30))
        # El Dueño no tiene el límite, pero sí las 24 h, como todos.
        self.assertTrue(hay(volver(0, DUENO), "bloqueado 24 horas"))
        self.assertTrue(hay(volver(1, DUENO, utc("2026-11-24T23:59:59")), "bloqueado"))
        self.assertTrue(hay(volver(2, DUENO, utc("2026-11-24T23:59:59")), "bloqueado"))  # sin hora: `hasta` + 3 días
        self.assertEqual([], volver(2, DUENO, utc("2026-11-25T00:00:00")))
        self.assertEqual([], volver(3, DUENO))

    def test_reservado_confundible_o_que_no_vale(self):
        self.assertTrue(hay(juzgar(mover(nuevo="programa")), "reservado por el programa"))
        self.assertTrue(juzgar(mover(nuevo="orniz_fans")))  # «orniz…» es del Dueño
        self.assertTrue(hay(juzgar(mover(nuevo="0rnizen")), "@0rnizen"))
        for malo in ("Rance-IB", "ab", "a" * 21, "rance ib", "ránce", "x" * 10_000, "../fuera"):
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
        malas = [
            {"id": "otro", "hasta": HOY.isoformat()},
            {"id": OTRO, "hasta": "2026-01-01"},
            # `hasta` es hoy exactamente (UTC): ni ayer ni mañana, ni un día raro.
            {"id": OTRO, "hasta": (HOY - datetime.timedelta(days=1)).isoformat()},
            {"id": OTRO, "hasta": (HOY + datetime.timedelta(days=1)).isoformat()},
            {"id": OTRO, "hasta": "2026-11-31"},
            {"id": OTRO, "hasta": HOY.isoformat() + "T00:00:00Z"},
            {"id": OTRO, "hasta": ""},
            {"id": OTRO, "hasta": 20261124}, {"id": OTRO, "hasta": [HOY.isoformat()]},
            {"id": OTRO, "hasta": {"dia": HOY.isoformat()}}, {"id": OTRO, "hasta": None},
            {"id": 5, "hasta": HOY.isoformat()}, {"id": None, "hasta": HOY.isoformat()},
            {"id": OTRO, "desde": 5, "hasta": HOY.isoformat()},
            {"id": OTRO, "hasta": "no es fecha"},
            {"id": OTRO},
            {"id": OTRO, "desde": "2027-01-01", "hasta": HOY.isoformat()},
            {"id": OTRO, "hasta": HOY.isoformat(), "extra": 1},
        ]
        for fila in malas:
            with self.subTest(fila=fila):
                self.assertTrue(juzgar(mover(fila=fila)))
        # Sin fila nueva, con las de antes cambiadas o quitadas.
        main = main_base([{"id": "rance_viejo", "hasta": "2026-01-01"}])
        self.assertTrue(juzgar(mover(main, en_canal=lambda c: c.update(idAnteriores=c["idAnteriores"][-1:]))))
        self.assertTrue(juzgar(mover(en_canal=lambda c: c.pop("idAnteriores"))))
        # Muchísimas: no caben en los 16 KB de `canal.json` (y el robot tiene además su tope de filas).
        muchas = [{"id": f"c{i:05}", "hasta": "2000-01-01"} for i in range(cambio_arroba.TOPE_ANTERIORES)]
        self.assertTrue(hay(juzgar(mover(main_base(muchas))), "el máximo son"))

    def test_con_una_solicitud_sin_resolver_no(self):
        main = main_base()
        main[f"solicitudes/verificacion/{OTRO}.json"] = particion.texto_json({"esquema": 1, "canal": OTRO})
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



class Redirige(unittest.TestCase):
    """`catalogo/canales.json` lleva los últimos @ con su `hasta`, para que la app redirija 90 días."""

    def entrada(self, anteriores):
        import publicar
        archivos = main_base(anteriores)
        return next(c for c in publicar.canales_para_main(archivos) if c["id"] == OTRO)

    def test_los_ultimos_con_su_fecha_del_mas_reciente_al_mas_antiguo(self):
        filas = [{"id": f"rance_{i}", "hasta": f"2026-0{i}-01"} for i in range(1, 7)]
        entrada = self.entrada(filas)
        self.assertEqual([f"rance_{i}" for i in range(1, 7)], entrada["idAnteriores"])
        self.assertEqual([{"id": f"rance_{i}", "hasta": f"2026-0{i}-01"} for i in (6, 5, 4, 3)], entrada["redirige"])

    def test_lo_que_no_vale_no_redirige(self):
        filas = [{"id": "rance_ok", "hasta": "2026-11-01"}, {"id": "Mal", "hasta": "2026-11-02"},
                 {"id": "sin_fecha"}, {"id": "fecha_mala", "hasta": "ayer"}, {"id": OTRO, "hasta": "2026-11-03"},
                 {"id": "rance_ok", "hasta": "2026-11-04"}, "no es un objeto"]
        self.assertEqual([{"id": "rance_ok", "hasta": "2026-11-04"}], self.entrada(filas)["redirige"])
        self.assertNotIn("redirige", self.entrada(None))
        self.assertNotIn("redirige", self.entrada([{"id": "sin_fecha"}]))

    def test_la_hora_del_cambio_se_apunta_una_vez_y_se_guarda(self):
        import publicar
        archivos = main_base([{"id": "rance_a", "hasta": "2026-11-01"}, {"id": "rance_b", "hasta": "2026-11-24"}])
        avisos = []
        primera = json.loads(publicar.regenerados(archivos, particion.texto_json(CATALOGO), None, avisos, ahora=utc("2026-11-24T10:00:00"))
                             [publicar.RUTA_CANALES_MAIN])
        entrada = next(c for c in primera["canales"] if c["id"] == OTRO)
        self.assertEqual([{"id": "rance_b", "hasta": "2026-11-24", "cambio": "2026-11-24T10:00:00Z"},
                          {"id": "rance_a", "hasta": "2026-11-01", "cambio": "2026-11-24T10:00:00Z"}],
                         entrada["redirige"])
        # La siguiente vez, la hora es la de antes, no la nueva.
        segunda = publicar.regenerados(archivos, particion.texto_json(CATALOGO), particion.texto_json(primera), avisos,
                                       ahora=utc("2026-11-30T00:00:00"))
        otra = next(c for c in json.loads(segunda[publicar.RUTA_CANALES_MAIN])["canales"] if c["id"] == OTRO)
        self.assertEqual(entrada["redirige"], otra["redirige"])
        # Un cambio nuevo lleva la hora nueva; los de antes, la suya.
        archivos[f"canales/{OTRO}/canal.json"] = particion.texto_json({**json.loads(archivos[f"canales/{OTRO}/canal.json"]),
            "idAnteriores": [{"id": "rance_a", "hasta": "2026-11-01"}, {"id": "rance_b", "hasta": "2026-11-24"},
                             {"id": "rance_c", "hasta": "2026-11-30"}]})
        tercera = publicar.regenerados(archivos, particion.texto_json(CATALOGO), segunda[publicar.RUTA_CANALES_MAIN],
                                       avisos, ahora=utc("2026-11-30T08:00:00"))
        otra = next(c for c in json.loads(tercera[publicar.RUTA_CANALES_MAIN])["canales"] if c["id"] == OTRO)
        self.assertEqual(["2026-11-30T08:00:00Z", "2026-11-24T10:00:00Z", "2026-11-24T10:00:00Z"],
                         [r["cambio"] for r in otra["redirige"]])
        # Sin `ahora` (llamadas antiguas), sin hora.
        self.assertNotIn("cambio", publicar.canales_para_main(archivos)[0].get("redirige", [{}])[0])

    def test_si_otro_canal_toma_el_arroba_deja_de_redirigir(self):
        import publicar
        archivos = main_base([{"id": "rance_a", "hasta": "2026-11-01"}, {"id": "rance_b", "hasta": "2026-11-24"}])
        archivos["canales/rance_b/canal.json"] = particion.texto_json(canal_json("rance_b", nombre="Otro canal"))
        entrada = next(c for c in publicar.canales_para_main(archivos) if c["id"] == OTRO)
        self.assertEqual(["rance_a"], [r["id"] for r in entrada["redirige"]])
        self.assertIn("rance_b", entrada["idAnteriores"])  # la historia sigue entera


# ───────────────────────────── Revisión: identidad, SHA, topes, horas, tipos, atribución ─────────────────────────────

def canal_bytes(cid, anteriores=None, **campos):
    canal = canal_json(cid, nombre=f"Canal {cid}", paquetes=(f"{cid.replace('_', '-')}/parches",))
    if anteriores is not None:
        canal["idAnteriores"] = anteriores
    canal.update(campos)
    return particion.texto_json(canal)


def base_canales(**carpetas):
    """`main` con el canal oficial y los canales de `carpetas` ({@: canal.json en bytes})."""
    archivos = main_migrado()
    for cid, datos in carpetas.items():
        archivos[f"canales/{cid}/canal.json"] = datos
    return archivos


def publicar_canales(archivos, previo=None, ahora=None):
    """(bytes de `catalogo/canales.json`, {id: entrada}) tras publicar con el `canales.json` anterior `previo`."""
    previo = previo if previo is None or isinstance(previo, bytes) else particion.texto_json(previo)
    hechos = publicar.regenerados(archivos, particion.texto_json(CATALOGO), previo, [], ahora=ahora)
    datos = hechos[publicar.RUTA_CANALES_MAIN] if hechos else previo
    return datos, {e["id"]: e for e in json.loads(datos)["canales"]}


class ArrobaDesde(unittest.TestCase):
    """S1: cada entrada de `catalogo/canales.json` dice desde cuándo el canal tiene su @ actual."""

    def test_un_canal_nuevo_recibe_ahora_y_se_conserva(self):
        archivos = base_canales(rance_v=canal_bytes("rance_v"))
        datos, primera = publicar_canales(archivos, None, utc("2026-11-24T10:00:00"))
        self.assertEqual("2026-11-24T10:00:00Z", primera["rance_v"]["arrobaDesde"])
        self.assertEqual(20, len(primera["rance_v"]["arrobaDesde"]))
        # La siguiente publicación (un segundo después, un día, un año): se conserva tal cual.
        for despues in ("2026-11-24T10:00:01", "2026-11-25T00:00:00", "2027-11-24T10:00:00"):
            with self.subTest(despues=despues):
                _, otra = publicar_canales(archivos, datos, utc(despues))
                self.assertEqual("2026-11-24T10:00:00Z", otra["rance_v"]["arrobaDesde"])

    def test_v_pasa_a_w_y_t_toma_v_pasadas_24_horas(self):
        archivos = base_canales(rance_v=canal_bytes("rance_v"))
        datos, _ = publicar_canales(archivos, None, utc("2026-11-01T08:00:00"))
        # V → W el 2026-11-24: W recibe la hora de esa publicación (la misma que la del cambio en `redirige`).
        del archivos["canales/rance_v/canal.json"]
        archivos["canales/rance_w/canal.json"] = canal_bytes("rance_v", [{"id": "rance_v", "hasta": "2026-11-24"}],
                                                              id="rance_w")
        datos, tras_v = publicar_canales(archivos, datos, utc("2026-11-24T10:00:00"))
        self.assertEqual("2026-11-24T10:00:00Z", tras_v["rance_w"]["arrobaDesde"])
        self.assertEqual("2026-11-24T10:00:00Z", tras_v["rance_w"]["redirige"][0]["cambio"])
        self.assertNotIn("rance_v", tras_v)
        # T se crea como @v pasadas 24 h (y un segundo): recibe su hora, posterior a la del cambio de V; W conserva la suya.
        archivos["canales/rance_v/canal.json"] = canal_bytes("rance_v", creado="2026-11-25", paquetes=["t-canal/p"])
        datos, tras_t = publicar_canales(archivos, datos, utc("2026-11-25T10:00:01"))
        self.assertEqual("2026-11-25T10:00:01Z", tras_t["rance_v"]["arrobaDesde"])
        self.assertGreater(tras_t["rance_v"]["arrobaDesde"], tras_t["rance_w"]["arrobaDesde"])
        self.assertEqual("2026-11-24T10:00:00Z", tras_t["rance_w"]["arrobaDesde"])
        self.assertNotIn("redirige", tras_t["rance_w"])  # @v ya es de T: gana el canal

    def test_t_no_hereda_el_de_v_si_no_se_llego_a_publicar_el_cambio(self):
        # El `canales.json` anterior aún dice que @v es de V (desde el 1 de noviembre): T, creado después, no lo hereda.
        previo = {"esquema": 1, "canales": [{"id": "rance_v", "arrobaDesde": "2026-11-01T08:00:00Z"}]}
        archivos = base_canales(rance_v=canal_bytes("rance_v", creado="2026-11-26", paquetes=["t-canal/p"]),
                                rance_w=canal_bytes("rance_v", [{"id": "rance_v", "hasta": "2026-11-24"}], id="rance_w"))
        _, ahora = publicar_canales(archivos, previo, utc("2026-11-26T12:00:00"))
        self.assertEqual("2026-11-26T12:00:00Z", ahora["rance_v"]["arrobaDesde"])
        self.assertEqual("2026-11-26T12:00:00Z", ahora["rance_w"]["arrobaDesde"])
        # Creado el mismo día que su `arrobaDesde`: sí se conserva (el día cuenta entero).
        archivos["canales/rance_v/canal.json"] = canal_bytes("rance_v", creado="2026-11-01", paquetes=["t-canal/p"])
        _, igual = publicar_canales(archivos, previo, utc("2026-11-26T12:00:00"))
        self.assertEqual("2026-11-01T08:00:00Z", igual["rance_v"]["arrobaDesde"])

    def test_a_b_a(self):
        archivos = base_canales(rance_a=canal_bytes("rance_a"))
        datos, primera = publicar_canales(archivos, None, utc("2026-10-01T00:00:00"))
        del archivos["canales/rance_a/canal.json"]
        archivos["canales/rance_b/canal.json"] = canal_bytes("rance_a", [{"id": "rance_a", "hasta": "2026-10-20"}],
                                                              id="rance_b")
        datos, en_b = publicar_canales(archivos, datos, utc("2026-10-20T09:30:00"))
        self.assertEqual("2026-10-20T09:30:00Z", en_b["rance_b"]["arrobaDesde"])
        del archivos["canales/rance_b/canal.json"]
        archivos["canales/rance_a/canal.json"] = canal_bytes(
            "rance_a", [{"id": "rance_a", "hasta": "2026-10-20"}, {"id": "rance_b", "hasta": "2026-11-24"}])
        datos, de_vuelta = publicar_canales(archivos, datos, utc("2026-11-24T23:59:59"))
        # Vuelve a @a: desde esta vuelta, no desde la primera vez que lo tuvo.
        self.assertEqual("2026-11-24T23:59:59Z", de_vuelta["rance_a"]["arrobaDesde"])
        self.assertNotEqual(primera["rance_a"]["arrobaDesde"], de_vuelta["rance_a"]["arrobaDesde"])
        _, luego = publicar_canales(archivos, datos, utc("2026-11-25T00:00:00"))
        self.assertEqual("2026-11-24T23:59:59Z", luego["rance_a"]["arrobaDesde"])

    def test_primer_despliegue_sin_el_campo(self):
        archivos = base_canales(
            rance_x=canal_bytes("rance_x"),
            rance_y=canal_bytes("rance_y", [{"id": "rance_y0", "hasta": "2026-03-01"}, {"id": "rance_y1", "hasta": "2026-06-15"}]),
            rance_z=canal_bytes("rance_z", [{"id": "rance_z0", "hasta": "2026-09-09"}]),
            rance_r=canal_bytes("rance_r", creado="ayer"))
        # El `canales.json` de antes no tiene `arrobaDesde` (de antes de este cambio); de @z sí está la hora del cambio.
        previo = {"esquema": 1, "canales": [
            {"id": "ornizen"}, {"id": "rance_x"}, {"id": "rance_y"}, {"id": "rance_r"},
            {"id": "rance_z", "redirige": [{"id": "rance_z0", "hasta": "2026-09-09", "cambio": "2026-09-09T17:45:00Z"}]}]}
        _, primera = publicar_canales(archivos, previo, utc("2026-11-29T12:00:00"))
        self.assertEqual("2026-11-21T00:00:00Z", primera["rance_x"]["arrobaDesde"])  # su `creado`
        self.assertEqual("2026-06-15T00:00:00Z", primera["rance_y"]["arrobaDesde"])  # el `hasta` de la última fila
        self.assertEqual("2026-09-09T17:45:00Z", primera["rance_z"]["arrobaDesde"])  # la hora apuntada, si la hay
        self.assertNotIn("arrobaDesde", primera["rance_r"])  # sin nada que valga, sin el campo

    def test_una_fecha_rota_en_el_anterior(self):
        archivos = base_canales(rance_x=canal_bytes("rance_x"),
                                rance_y=canal_bytes("rance_y", [{"id": "rance_y0", "hasta": "2026-06-15"}]))
        rotas = ["2026-11-24T10:00:00+00:00", "2026-11-24 10:00:00Z", "2026-11-24T10:00:00z", "2026-11-24t10:00:00Z", "2026-11-2 T10:00:00Z", "2026-13-01T00:00:00Z",
                 "2026-02-30T00:00:00Z", "2026-11-24T24:00:00Z", "2026-11-24", "", " " * 20, "x" * 100_000,
                 20261124, 1.5, True, None, ["2026-11-24T10:00:00Z"], {"hora": "2026-11-24T10:00:00Z"}]
        for rota in rotas:
            with self.subTest(rota=str(rota)[:30]):
                previo = {"esquema": 1, "canales": [{"id": "rance_x", "arrobaDesde": rota},
                                                    {"id": "rance_y", "arrobaDesde": rota}]}
                _, entradas = publicar_canales(archivos, previo, utc("2026-11-29T12:00:00"))
                self.assertEqual("2026-11-21T00:00:00Z", entradas["rance_x"]["arrobaDesde"])
                self.assertEqual("2026-06-15T00:00:00Z", entradas["rance_y"]["arrobaDesde"])
        # Entradas raras en el anterior: no tumban nada (y el canal cuenta como nuevo).
        for previo in ({"esquema": 1, "canales": [5, "x", None, {"id": 7, "arrobaDesde": "2026-01-01T00:00:00Z"},
                                                  {"id": ["rance_x"]}, {}]},
                       {"esquema": 1, "canales": "no es una lista"}, {"esquema": 1}, [], b"no es json", b""):
            with self.subTest(previo=str(previo)[:40]):
                _, entradas = publicar_canales(archivos, previo, utc("2026-11-29T12:00:00"))
                self.assertEqual("2026-11-29T12:00:00Z", entradas["rance_x"]["arrobaDesde"])

    def test_borde_del_dia_con_un_cambio_posterior(self):
        # Se conserva si la última fila es del mismo día que `arrobaDesde` o anterior; del día siguiente, ya no.
        previo = {"esquema": 1, "canales": [{"id": "rance_y", "arrobaDesde": "2026-06-15T23:59:59Z"}]}
        for hasta, esperado in (("2026-06-14", "2026-06-15T23:59:59Z"), ("2026-06-15", "2026-06-15T23:59:59Z"),
                                ("2026-06-16", "2026-11-29T12:00:00Z")):
            with self.subTest(hasta=hasta):
                archivos = base_canales(rance_y=canal_bytes("rance_y", [{"id": "rance_y0", "hasta": hasta}],
                                                            creado="2026-01-01"))
                _, entradas = publicar_canales(archivos, previo, utc("2026-11-29T12:00:00"))
                self.assertEqual(esperado, entradas["rance_y"]["arrobaDesde"])

    def test_sin_ahora_solo_se_conserva(self):
        archivos = base_canales(rance_x=canal_bytes("rance_x"), rance_y=canal_bytes("rance_y"))
        self.assertNotIn("arrobaDesde", next(e for e in publicar.canales_para_main(archivos) if e["id"] == "rance_x"))
        antes = [{"id": "rance_x", "arrobaDesde": "2026-11-22T01:02:03Z"}, {"id": "rance_y"}]
        entradas = {e["id"]: e for e in publicar.canales_para_main(archivos, antes=antes)}
        self.assertEqual("2026-11-22T01:02:03Z", entradas["rance_x"]["arrobaDesde"])
        self.assertNotIn("arrobaDesde", entradas["rance_y"])  # estaba sin él: sin `ahora` no se deduce

    def test_tambien_sin_id_anteriores_y_cabe_en_el_tope(self):
        archivos = base_canales(rance_y=canal_bytes("rance_y", [{"id": "rance_y0", "hasta": "2026-06-15"}]))
        sin = {e["id"]: e for e in publicar.canales_para_main(archivos, con_anteriores=False,
                                                                ahora=utc("2026-11-29T12:00:00"))}
        self.assertEqual("2026-11-29T12:00:00Z", sin["rance_y"]["arrobaDesde"])
        self.assertNotIn("idAnteriores", sin["rance_y"])
        # El peor caso del comentario de `TOPE_CANALES_MAIN`: unos 570 bytes por canal y 7 300 canales caben.
        peor = {"id": "a" * 20, "estado": "bloqueado", "verificado": False,
                "paquetes": [f"{'o' * 38}{i}/{'r' * 100}" for i in range(3)], "adultos": False,
                "arrobaDesde": "2026-11-29T12:00:00Z"}
        por_canal = len(publicar._json(peor)) + 1
        self.assertLessEqual(por_canal, 575)
        lista = [dict(peor, id=f"{i:020}") for i in range(7300)]
        self.assertLessEqual(len(publicar._json({"esquema": 1, "versionCatalogo": 2 ** 53, "canales": lista})),
                             publicar.TOPE_CANALES_MAIN)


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


class TopesYFechas(unittest.TestCase):
    """R2: `catalogo/canales.json` se lee con su tope de 4 MB, `hasta` es hoy y la reserva es de 3 días."""

    def test_el_tope_de_lectura(self):
        self.assertEqual(4 * 1024 * 1024, permisos_mod.tope_de_lectura("catalogo/canales.json"))
        self.assertEqual(publicar.TOPE_CANALES_MAIN, permisos_mod.TOPE_CANALES_MAIN)
        self.assertEqual(16 * 1024, permisos_mod.tope_de_lectura(f"canales/{OTRO}/canal.json"))
        self.assertEqual(512 * 1024, permisos_mod.tope_de_lectura(f"canales/{OTRO}/{LOGO}"))
        self.assertEqual(512 * 1024, permisos_mod.tope_de_lectura("otra/canales.json"))

    def test_la_hora_se_encuentra_en_un_canales_json_de_3_mb(self):
        main = main_base()
        main["canales/ornizen/canal.json"] = particion.texto_json(
            {**json.loads(main["canales/ornizen/canal.json"]), "idAnteriores": [{"id": "orn_viejo", "hasta": HOY.isoformat()}]})
        hora = con_hora("ornizen", "orn_viejo", HOY.isoformat(), "2026-11-24T10:00:00Z")
        relleno = [{"id": f"c{i:07}", "estado": "activo", "paquetes": ["x" * 100]} for i in range(20_000)]
        grande = {**hora, "canales": hora["canales"] + relleno}
        self.assertGreater(len(particion.texto_json(grande)), 2 * 1024 * 1024)
        self.assertLess(len(particion.texto_json(grande)), 4 * 1024 * 1024)
        # Con la hora: libre a las 24 h en punto (sin ella sería el 27 a las 00:00).
        self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T09:59:59"), canales_main=grande),
                            "2026-11-25 a las 10:00:00"))
        self.assertEqual([], juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T10:00:00"), canales_main=grande))
        # Más de 4 MB: no se lee, y vale la reserva (`hasta` + 3 días).
        enorme = {**hora, "canales": hora["canales"] + relleno * 2}
        self.assertGreater(len(particion.texto_json(enorme)), 4 * 1024 * 1024)
        self.assertTrue(hay(juzgar(mover(main, nuevo="orn_viejo"), ahora=utc("2026-11-25T10:00:00"), canales_main=enorme),
                            "2026-11-27 a las 00:00:00"))

    def test_reserva_de_tres_dias_al_segundo(self):
        canal = {"id": "ornizen", "idAnteriores": [{"id": "orn_viejo", "hasta": "2026-11-24"}]}
        archivos = {"canales/ornizen/canal.json": json.dumps(canal).encode()}
        self.assertEqual({"orn_viejo": utc("2026-11-27T00:00:00")},
                         cambio_arroba.bloqueados_por_cambio(archivos, None, utc("2026-11-26T23:59:59")))
        self.assertEqual({}, cambio_arroba.bloqueados_por_cambio(archivos, None, utc("2026-11-27T00:00:00")))
        # Fin de mes y de año.
        canal["idAnteriores"][0]["hasta"] = "2026-12-30"
        archivos["canales/ornizen/canal.json"] = json.dumps(canal).encode()
        self.assertEqual({"orn_viejo": utc("2027-01-02T00:00:00")},
                         cambio_arroba.bloqueados_por_cambio(archivos, b"", utc("2027-01-01T23:59:59")))


class HoraConOtroArroba(unittest.TestCase):
    """R3: la hora de un cambio de antes se encuentra aunque el canal ya tenga otro @."""

    def test_a_b_y_luego_b_c_pasados_30_dias(self):
        archivos = base_canales(rance_b=canal_bytes("rance_b", [{"id": "rance_a", "hasta": "2026-10-25"}]))
        datos, en_b = publicar_canales(archivos, None, utc("2026-10-25T10:00:00"))
        self.assertEqual("2026-10-25T10:00:00Z", en_b["rance_b"]["redirige"][0]["cambio"])
        del archivos["canales/rance_b/canal.json"]
        archivos["canales/rance_c/canal.json"] = canal_bytes(
            "rance_b", [{"id": "rance_a", "hasta": "2026-10-25"}, {"id": "rance_b", "hasta": "2026-11-24"}], id="rance_c")
        # Recién fusionado (el `canales.json` aún es el de @b): @a no se bloquea; @b sí, con la reserva.
        self.assertEqual({"rance_b": utc("2026-11-27T00:00:00")},
                         cambio_arroba.bloqueados_por_cambio(archivos, datos, utc("2026-11-24T09:00:00")))
        datos, en_c = publicar_canales(archivos, datos, utc("2026-11-24T08:00:00"))
        self.assertEqual([("rance_b", "2026-11-24T08:00:00Z"), ("rance_a", "2026-10-25T10:00:00Z")],
                         [(r["id"], r["cambio"]) for r in en_c["rance_c"]["redirige"]])
        # Publicado: @a conserva su hora (no se vuelve a bloquear); @b, con la hora nueva, 24 h justas.
        self.assertEqual({"rance_b": utc("2026-11-25T08:00:00")},
                         cambio_arroba.bloqueados_por_cambio(archivos, datos, utc("2026-11-24T09:00:00")))
        self.assertEqual({"rance_b": utc("2026-11-25T08:00:00")},
                         cambio_arroba.bloqueados_por_cambio(archivos, datos, utc("2026-11-25T07:59:59")))
        self.assertEqual({}, cambio_arroba.bloqueados_por_cambio(archivos, datos, utc("2026-11-25T08:00:00")))
        # Y la siguiente publicación sigue igual.
        _, luego = publicar_canales(archivos, datos, utc("2026-12-01T00:00:00"))
        self.assertEqual(en_c["rance_c"]["redirige"], luego["rance_c"]["redirige"])
        self.assertEqual("2026-11-24T08:00:00Z", luego["rance_c"]["arrobaDesde"])


class TiposRaros(unittest.TestCase):
    """R4: un `hasta`, `cambio` o `id` de otro tipo no tumba el robot."""

    RAROS = [5, 1.5, True, None, [], ["2026-11-24"], {}, {"a": 1}, "", "x" * 100_000]

    def test_bloqueados_por_cambio(self):
        filas = [{"id": "orn_ok", "hasta": HOY.isoformat()}, "texto", 5, None, [], {}]
        filas += [{"id": "orn_raro", "hasta": raro} for raro in self.RAROS]
        filas += [{"id": raro, "hasta": HOY.isoformat()} for raro in self.RAROS]
        archivos = {"canales/ornizen/canal.json": json.dumps({"id": "ornizen", "idAnteriores": filas}).encode()}
        horas = {"esquema": 1, "canales": [{"id": "ornizen", "redirige": [
            {"id": raro, "hasta": raro, "cambio": raro} for raro in self.RAROS] + [5, None, "x"]},
            {"id": "ornizen", "redirige": "no es una lista"}, {"id": 5}, None]}
        for canales_main in (None, horas, json.dumps(horas).encode(), b"\xff", b"[" * 100_000):
            with self.subTest(canales_main=str(canales_main)[:30]):
                self.assertEqual({"orn_ok"}, set(cambio_arroba.bloqueados_por_cambio(archivos, canales_main,
                                                                                     utc("2026-11-25T00:00:00"))))
        for anteriores in (5, "x", {}, None, True, [[]]):
            with self.subTest(anteriores=anteriores):
                archivos = {"canales/ornizen/canal.json": json.dumps({"idAnteriores": anteriores}).encode()}
                self.assertEqual({}, cambio_arroba.bloqueados_por_cambio(archivos, None, utc("2026-11-25T00:00:00")))

    def test_publicar_y_el_cambio_de_arroba(self):
        filas = [{"id": "rance_ok", "hasta": "2026-11-01"}] + [{"id": "rance_raro", "hasta": raro} for raro in self.RAROS]
        filas += [{"id": raro, "hasta": "2026-11-02"} for raro in self.RAROS]
        archivos = base_canales(rance_x=canal_bytes("rance_x", filas))
        previo = {"esquema": 1, "canales": [{"id": "rance_x", "arrobaDesde": raro, "redirige": [
            {"id": raro, "hasta": raro, "cambio": raro} for raro in self.RAROS]} for raro in self.RAROS]}
        _, entradas = publicar_canales(archivos, previo, utc("2026-11-29T12:00:00"))
        self.assertEqual(["rance_ok"], [r["id"] for r in entradas["rance_x"]["redirige"]])
        self.assertEqual("2026-11-01T00:00:00Z", entradas["rance_x"]["arrobaDesde"])
        # En el cambio de @: un `idAnteriores` de `main` que no es una lista, o una fila nueva rara, se rechaza sin caerse.
        for anteriores in (5, "x", {"id": "a"}, True, None):
            with self.subTest(anteriores=anteriores):
                p = mover()
                ruta = f"canales/{OTRO}/canal.json"
                p.antes[ruta] = particion.texto_json({**json.loads(p.antes[ruta]), "idAnteriores": anteriores})
                self.assertTrue(hay(juzgar(p), "idAnteriores"))
        for fila in [r for r in self.RAROS if r is not None]:
            with self.subTest(fila=str(fila)[:20]):
                self.assertTrue(juzgar(mover(fila=fila)))


class Atribucion(unittest.TestCase):
    """R5: lo registrado con un @ antes de que lo tuviera el canal de hoy no es suyo (`relacionados`)."""

    def indice(self, archivos, alta, desde=None, ed_alta=None):
        archivos = dict(archivos)
        juego = json.loads(archivos[JUEGO])
        juego["alta"] = alta
        archivos[JUEGO] = particion.texto_json(juego)
        if ed_alta is not None:
            edicion = json.loads(archivos[EDICION])
            edicion["alta"] = ed_alta
            archivos[EDICION] = particion.texto_json(edicion)
        entrada = publicar.indice_por_juego(archivos, desde)["rance"]
        return {r["canal"]: r["como"] for r in entrada["relacionados"]}

    def test_v_pasa_a_w(self):
        archivos = base_canales(rance_w=canal_bytes("rance_v", [{"id": "rance_v", "hasta": "2026-11-24"}], id="rance_w"))
        desde = {"rance_w": utc("2026-11-24T10:00:00")}
        for fecha in ("2026-11-01", "2026-11-24", None, "ayer", 5, ["2026-11-01"], "2026-11-31"):
            with self.subTest(fecha=fecha):
                self.assertIn("alta", self.indice(archivos, {"canal": "rance_v", "cuenta": None, "fecha": fecha},
                                                  desde).get("rance_w", []))
        # Registrado con @v después de que V lo dejara (y sin nadie que lo tenga): se queda como estaba.
        self.assertIn("alta", self.indice(archivos, {"canal": "rance_v", "cuenta": None, "fecha": "2026-11-25"},
                                          desde).get("rance_v", []))
        # La edición, igual.
        como = self.indice(archivos, {"canal": "ornizen", "cuenta": None, "fecha": None}, desde,
                           {"canal": "rance_v", "cuenta": None, "fecha": "2026-11-23"})
        self.assertIn("edicion", como["rance_w"])
        self.assertNotIn("rance_v", como)

    def test_t_toma_v(self):
        archivos = base_canales(rance_w=canal_bytes("rance_v", [{"id": "rance_v", "hasta": "2026-11-24"}], id="rance_w"),
                                rance_v=canal_bytes("rance_v", creado="2026-11-26", paquetes=["t-canal/p"]))
        desde = {"rance_w": utc("2026-11-24T10:00:00"), "rance_v": utc("2026-11-26T12:00:00")}

        def de(fecha, d=desde):
            como = self.indice(archivos, {"canal": "rance_v", "cuenta": None, "fecha": fecha}, d)
            return sorted(c for c, lista in como.items() if "alta" in lista)
        self.assertEqual(["rance_w"], de("2026-11-01"))
        self.assertEqual(["rance_w"], de("2026-11-24"))   # el día del cambio, de V
        self.assertEqual([], de("2026-11-25"))            # entre los dos: de nadie
        self.assertEqual(["rance_v"], de("2026-11-26"))   # el día de su `arrobaDesde`: de T
        self.assertEqual(["rance_v"], de("2027-01-01"))
        self.assertEqual(["rance_w"], de(None))           # sin fecha: no es del que lo tiene hoy
        # Sin `arrobaDesde` (aún sin publicar): lo anterior a que V lo dejara es de W; lo de después, de T.
        self.assertEqual(["rance_w"], de("2026-11-24", {}))
        self.assertEqual(["rance_v"], de("2026-11-25", {}))
        # Y `archivos_publicados` lo lee del `catalogo/canales.json` de `main`.
        canales_main = particion.texto_json({"esquema": 1, "canales": [
            {"id": "rance_v", "arrobaDesde": "2026-11-26T12:00:00Z"}, {"id": "rance_w", "arrobaDesde": "roto"}, 5]})
        self.assertEqual(desde["rance_v"], publicar.arrobas_desde(canales_main)["rance_v"])
        self.assertNotIn("rance_w", publicar.arrobas_desde(canales_main))
        for raro in (None, b"", b"no es json", b"[]", b'{"canales": 5}'):
            self.assertEqual({}, publicar.arrobas_desde(raro))

    def test_a_b_a_es_suyo(self):
        archivos = base_canales(rance_a=canal_bytes(
            "rance_a", [{"id": "rance_a", "hasta": "2026-10-20"}, {"id": "rance_b", "hasta": "2026-11-24"}]))
        desde = {"rance_a": utc("2026-11-24T10:00:00")}
        self.assertIn("alta", self.indice(archivos, {"canal": "rance_a", "cuenta": None, "fecha": "2026-10-01"},
                                          desde)["rance_a"])
        self.assertIn("alta", self.indice(archivos, {"canal": "rance_b", "cuenta": None, "fecha": "2026-11-01"},
                                          desde)["rance_a"])
        self.assertIn("alta", self.indice(archivos, {"canal": "rance_a", "cuenta": None, "fecha": None}, desde)["rance_a"])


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
                    con_sha(p, p.cambios()), texto, texto.encode(),
                    Permisos(Rol.NINGUNO, por_canal={OTRO: Rol.PROPIETARIO}, cuenta_id=YO),
                    leer_archivo=lambda ruta, lado: lados[lado].get(ruta), leer_sueltos=lambda lado: lados[lado],
                    hoy=HOY, listar_despues=lambda carpeta, lista=lista: lista))


if __name__ == "__main__":
    unittest.main()
