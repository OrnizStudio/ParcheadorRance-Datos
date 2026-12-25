"""Revisión del 25-12-2026: descargas de paquetes (A1), comentario propio del robot (A7), tamaños de una vez (A8) y
aviso de fusión para el trabajo `publicar` (A9). Un caso por fallo, con los extremos (propuestas enormes, redirecciones,
servidores lentos)."""

import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import particion  # noqa: E402
import permisos  # noqa: E402
from permisos import PaqueteIlegible, Rol, comprobar, rutas_del_paquete  # noqa: E402
from test_fase_d_canales import OTRO, PARCHE_ES, URL_ES, de, main_con_dos_canales, version_nueva  # noqa: E402
from test_prohibidos import Sha256EnLugarDeBlake3, paquete_de, zip_con  # noqa: E402
from test_sueltos import CATALOGO, HOY, Propuesta  # noqa: E402

URL_V2 = URL_ES.replace("rance-es.zip", "v2.zip")
HASH_A = "blake3:" + "a" * 64


def juzgar(p, quien, leer_paquete):
    texto_main = particion.texto_json(CATALOGO).decode("utf-8")
    lados = {"antes": p.antes, "despues": p.despues}
    return comprobar(p.cambios(), texto_main, texto_main.encode(), quien, leer_paquete=leer_paquete,
                     leer_archivo=lambda ruta, lado: lados[lado].get(ruta),
                     leer_sueltos=lambda lado: lados[lado], hoy=HOY)


class Contador:
    """Un `leer_paquete` que apunta cada paquete que se le pide bajar."""

    def __init__(self, rutas=()):
        self.pedidos, self.rutas = [], list(rutas)

    def __call__(self, paquete):
        self.pedidos.append(paquete.get("url"))
        return list(self.rutas)


class NoSeBajaSiYaSeRechaza(unittest.TestCase):
    """A1: una propuesta que ya se rechaza por otra cosa no hace bajar nada."""

    def test_sin_rol_en_el_canal_no_se_baja(self):
        contador = Contador()
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, version_nueva(URL_V2, HASH_A))
        motivos = juzgar(p, de({}), contador)
        self.assertTrue(motivos)
        self.assertEqual([], contador.pedidos)

    def test_un_colaborador_no_hace_bajar_nada(self):
        contador = Contador()
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, version_nueva(URL_V2, HASH_A))
        self.assertTrue(juzgar(p, de({OTRO: Rol.COLABORADOR}), contador))
        self.assertEqual([], contador.pedidos)

    def test_fuera_de_las_releases_del_canal_no_se_baja(self):
        for url in ("https://example.org/enorme.zip", "https://github.com/malo/repo/releases/download/v1/x.zip",
                    "https://github.com/rance-es/canal-parches/archive/refs/heads/main.zip"):
            with self.subTest(url=url):
                contador = Contador()
                p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, version_nueva(url, HASH_A))
                motivos = juzgar(p, de({OTRO: Rol.PROPIETARIO}), contador)
                self.assertTrue(any("Releases de los repositorios" in m for m in motivos), motivos)
                self.assertEqual([], contador.pedidos)

    def test_si_todo_lo_demas_pasa_si_se_baja(self):
        contador = Contador(["Rance.exe"])
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, version_nueva(URL_V2, HASH_A))
        self.assertEqual([], juzgar(p, de({OTRO: Rol.EDITOR}), contador))
        self.assertEqual([URL_V2], contador.pedidos)

    def test_lo_que_dice_el_paquete_sigue_rechazando(self):
        # Bajado al final, lo que encuentra dentro sigue contando (aquí, un archivo prohibido).
        contador = Contador(["steam_api64.dll"])
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, version_nueva(URL_V2, HASH_A))
        texto_main = particion.texto_json(CATALOGO).decode("utf-8")
        lados = {"antes": p.antes, "despues": p.despues}
        lista = permisos.leer_prohibidos(json.dumps({"esquema": 1, "patrones": [{"patron": "steam_api64.dll"}]}))
        motivos = comprobar(p.cambios(), texto_main, texto_main.encode(), de({OTRO: Rol.EDITOR}), prohibidos=lista,
                            leer_paquete=contador, leer_archivo=lambda ruta, lado: lados[lado].get(ruta),
                            leer_sueltos=lambda lado: lados[lado], hoy=HOY)
        self.assertEqual([URL_V2], contador.pedidos)
        self.assertTrue(any("steam_api64.dll" in m for m in motivos), motivos)


def con_versiones(n, tamano):
    def cambio(parche):
        for i in range(n):
            parche["ediciones"][0]["versiones"].append({
                "version": f"2.{i}.0", "estado": "pruebas", "fecha": "2026-11-24", "autor": "eva", "notas": "x",
                "paquete": {"url": URL_ES.replace("rance-es.zip", f"v{i}.zip"), "tamano": tamano,
                            "hash": f"blake3:{i:064x}"}})
    return cambio


class Topes(unittest.TestCase):
    def test_mas_de_veinte_no_baja_ninguno(self):
        contador = Contador()
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, con_versiones(21, 6))
        motivos = juzgar(p, de({OTRO: Rol.EDITOR}), contador)
        self.assertTrue(any("más de 20 paquetes nuevos" in m for m in motivos), motivos)
        self.assertEqual([], contador.pedidos)

    def test_veinte_de_cuatro_gb_no_se_bajan(self):
        # 20 × 4 GB = 80 GB: pasa el tope de paquetes, pero no el de bytes. No se baja ninguno.
        contador = Contador()
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, con_versiones(20, permisos.TAMANO_MAXIMO_PAQUETE))
        motivos = juzgar(p, de({OTRO: Rol.EDITOR}), contador)
        self.assertTrue(any("GB entre todos" in m for m in motivos), motivos)
        self.assertEqual([], contador.pedidos)

    def test_justo_en_el_tope_de_bytes_si_se_bajan(self):
        contador = Contador()
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, con_versiones(2, permisos.TOPE_BYTES_DESCARGAS // 2))
        self.assertEqual([], juzgar(p, de({OTRO: Rol.EDITOR}), contador))
        self.assertEqual(2, len(contador.pedidos))

    def test_tamanos_raros_no_rompen_la_suma(self):
        for tamano in (-5, 0, "9" * 30, None, True, 1.5):
            with self.subTest(tamano=tamano):
                cat = {"juegos": [{"id": "j", "parche": {"paquetes": [
                    {"url": URL_V2, "tamano": tamano, "hash": HASH_A}]}}]}
                motivos = permisos.comprobar_archivos_protegidos({"juegos": []}, cat, [], Contador())
                self.assertFalse(any("GB entre todos" in m for m in motivos), motivos)

    def test_todas_juntas_tardan_demasiado(self):
        contador = Contador()
        p = Propuesta(main_con_dos_canales()).cambiar(PARCHE_ES, con_versiones(3, 6))
        with mock.patch.object(permisos, "SEGUNDOS_DESCARGAS", -1):
            motivos = juzgar(p, de({OTRO: Rol.EDITOR}), contador)
        self.assertTrue(any("ha tardado más de" in m for m in motivos), motivos)
        self.assertEqual([], contador.pedidos)


class Cuentagotas:
    """Un servidor que manda un byte cada vez (`read1`), y que con `read(n)` esperaría a juntar n."""

    def __init__(self, datos):
        self.datos, self.leidos_con_read = io.BytesIO(datos), 0

    def read1(self, n):
        return self.datos.read(1)

    def read(self, n=-1):
        self.leidos_con_read += 1
        return self.datos.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class Descarga(unittest.TestCase):
    def test_un_paquete_lento_se_corta(self):
        datos = zip_con(["a.dat"])
        with mock.patch.object(permisos, "SEGUNDOS_POR_PAQUETE", -1), \
                self.assertRaisesRegex(PaqueteIlegible, "tarda más de"):
            rutas_del_paquete(paquete_de(datos), calcular_hash=Sha256EnLugarDeBlake3, abrir=lambda u: Cuentagotas(datos))

    def test_se_lee_con_read1(self):
        datos = zip_con(["a.dat"])
        flujo = Cuentagotas(datos)
        self.assertEqual(["a.dat"], rutas_del_paquete(paquete_de(datos), calcular_hash=Sha256EnLugarDeBlake3,
                                                      abrir=lambda u: flujo))
        self.assertEqual(0, flujo.leidos_con_read)

    def test_solo_releases_de_github(self):
        buenas = ["https://github.com/a/b/releases/download/v1/x.zip",
                  "https://github.com:443/a/b/releases/download/v1.0/parche-1.zip"]
        malas = ["http://github.com/a/b/releases/download/v1/x.zip", "https://example.org/x.zip",
                 "https://github.com.example.org/a/b/releases/download/v1/x.zip",
                 "https://user:clave@github.com/a/b/releases/download/v1/x.zip",
                 "https://github.com:8443/a/b/releases/download/v1/x.zip",
                 "https://github.com/a/b/archive/refs/heads/main.zip",
                 "https://github.com/a/b/releases/download/v1/../../../c/d.zip",
                 "https://github.com/a/b/releases/download/v1/x.zip?redirect=https://example.org",
                 "https://github.com/a/b/releases/download/v1/%2e%2e/x.zip",
                 "https://github.com/a/b/releases/download/v1/x.zip#f", "https://github.com\\@example.org/x",
                 "https://github.com/a/b/releases/download/v1/x .zip", "https://[::1/x", None, 7, ""]
        for url in buenas:
            self.assertTrue(permisos.url_de_paquete_permitida(url), url)
        for url in malas:
            self.assertFalse(permisos.url_de_paquete_permitida(url), url)

    def test_abrir_rechaza_sin_conectarse(self):
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=AssertionError("se conectó")):
            for url in ("https://example.org/x.zip", "file:///etc/passwd", "ftp://github.com/a"):
                with self.subTest(url=url), self.assertRaises(urllib.error.URLError):
                    permisos._abrir_https(url)

    def test_las_redirecciones_solo_a_github_por_https(self):
        manejador = permisos._RedireccionSegura()
        peticion = urllib.request.Request("https://github.com/a/b/releases/download/v1/x.zip")
        buena = "https://release-assets.githubusercontent.com/github-production-release-asset/1?sp=r&sig=x"
        self.assertIsNotNone(manejador.redirect_request(peticion, None, 302, "Found", {}, buena))
        for mala in ("http://objects.githubusercontent.com/x", "https://example.org/4gb.bin",
                     "https://169.254.169.254/latest/meta-data/", "file:///etc/passwd",
                     "https://objects.githubusercontent.com.evil.org/x", "https://github.com:22/x"):
            with self.subTest(mala=mala), self.assertRaises(urllib.error.URLError):
                manejador.redirect_request(peticion, None, 302, "Found", {}, mala)
        self.assertLessEqual(manejador.max_redirections, 5)

    def test_un_fallo_de_redireccion_es_paquete_ilegible(self):
        datos = zip_con(["a.dat"])

        def abrir(url):
            raise urllib.error.URLError("la descarga redirige a una dirección que no es de GitHub")
        with self.assertRaisesRegex(PaqueteIlegible, "no se ha podido descargar"):
            rutas_del_paquete(paquete_de(datos), calcular_hash=Sha256EnLugarDeBlake3, abrir=abrir)


class ApiFalsa:
    """Comentarios de una propuesta, de 100 en 100, como los da GitHub."""

    def __init__(self, comentarios):
        self.comentarios, self.llamadas = comentarios, []

    def __call__(self, metodo, ruta, datos=None, tolerar=()):
        self.llamadas.append((metodo, ruta, datos))
        if metodo == "GET":
            pagina = int(ruta.rsplit("page=", 1)[1])
            return self.comentarios[(pagina - 1) * 100:pagina * 100]
        return {}


def comentario(i, cuerpo, autor="alguien", tipo="User"):
    return {"id": i, "body": cuerpo, "user": {"login": autor, "type": tipo}}


class ComentarioPropio(unittest.TestCase):
    """A7: el comentario del robot es el suyo (marca y autor), aunque esté más allá de los 100 primeros."""

    def test_una_marca_copiada_por_otra_cuenta_no_cuenta(self):
        api = ApiFalsa([comentario(1, permisos.MARCA + "\nfalso")])
        permisos.comentar(api, 7, "hola")
        self.assertIn(("POST", "/issues/7/comments", {"body": permisos.MARCA + "\nhola"}), api.llamadas)
        self.assertFalse(any(m == "PATCH" for m, _, _ in api.llamadas))

    def test_encuentra_el_suyo_en_la_tercera_pagina(self):
        otros = [comentario(i, f"spam {i} {permisos.MARCA}") for i in range(250)]
        api = ApiFalsa(otros + [comentario(999, permisos.MARCA + "\nviejo", permisos.AUTOR_ROBOT, "Bot")])
        permisos.comentar(api, 7, "nuevo")
        self.assertIn(("PATCH", "/issues/comments/999", {"body": permisos.MARCA + "\nnuevo"}), api.llamadas)
        self.assertFalse(any(m == "POST" for m, _, _ in api.llamadas))

    def test_solo_si_existe_no_crea(self):
        api = ApiFalsa([comentario(1, "nada")])
        permisos.comentar(api, 7, "hola", solo_si_existe=True)
        self.assertEqual(["GET"], [m for m, _, _ in api.llamadas])

    def test_no_pagina_sin_fin(self):
        api = ApiFalsa([comentario(i, "spam") for i in range(100 * (permisos.PAGINAS_DE_COMENTARIOS + 5))])
        permisos.comentar(api, 7, "hola")
        self.assertEqual(permisos.PAGINAS_DE_COMENTARIOS, sum(1 for m, _, _ in api.llamadas if m == "GET"))

    def test_respuestas_raras(self):
        for pagina in (None, {}, [None, 3, "x", {"user": None, "body": None}]):
            with self.subTest(pagina=pagina):
                llamadas = []

                def falsa(metodo, ruta, datos=None, tolerar=(), _p=pagina):
                    llamadas.append(metodo)
                    return _p if metodo == "GET" else {}
                permisos.comentar(falsa, 7, "hola")
                self.assertEqual("POST", llamadas[-1])


def repositorio_de_prueba():
    carpeta = tempfile.mkdtemp()
    entorno = dict(os.environ, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@a", GIT_COMMITTER_NAME="a",
                   GIT_COMMITTER_EMAIL="a@a")

    def g(*args, entrada=None):
        return subprocess.run(["git", "-C", carpeta, *args], input=entrada, capture_output=True, check=True,
                              env=entorno).stdout.decode().strip()
    g("init", "-q")
    return carpeta, g


class TamanosDeUnaVez(unittest.TestCase):
    """A8: los tamaños de los archivos cambiados salen de un solo `git cat-file --batch-check`."""

    def test_tamanos_y_rutas_raras(self):
        carpeta, g = repositorio_de_prueba()
        (pathlib.Path(carpeta) / "a.txt").write_bytes(b"uno")
        g("add", "-A")
        g("commit", "-q", "-m", "base")
        base = g("rev-parse", "HEAD")
        raras = {"b c.txt": b"12345", "ñandú/ü.json": b"{}", "muy  largo con espacios .txt": b"esp", "borrar": b""}
        for ruta, datos in raras.items():
            destino = pathlib.Path(carpeta) / ruta
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(datos)
        (pathlib.Path(carpeta) / "a.txt").unlink()
        g("add", "-A")
        g("commit", "-q", "-m", "propuesta")
        cabeza = g("rev-parse", "HEAD")
        anterior = os.getcwd()
        os.chdir(carpeta)
        try:
            cambios = permisos.leer_propuesta(base, cabeza)[0]
        finally:
            os.chdir(anterior)
        tamanos = {c.ruta: (c.estado, c.tamano) for c in cambios}
        self.assertEqual(("D", 0), tamanos["a.txt"])
        for ruta, datos in raras.items():
            self.assertEqual(("A", len(datos)), tamanos[ruta], ruta)

    def test_tamanos_de_varios_shas(self):
        carpeta, g = repositorio_de_prueba()
        anterior = os.getcwd()
        os.chdir(carpeta)
        try:
            shas = [g("hash-object", "-w", "--stdin", entrada=b"x" * n) for n in (0, 1, 300)]
            self.assertEqual({shas[0]: 0, shas[1]: 1, shas[2]: 300, "f" * 40: None},
                             permisos.tamanos_de_blobs(shas + ["f" * 40]))
            self.assertEqual({}, permisos.tamanos_de_blobs([]))
        finally:
            os.chdir(anterior)

    def test_demasiados_archivos_se_rechaza_antes(self):
        carpeta, g = repositorio_de_prueba()
        (pathlib.Path(carpeta) / "a").write_bytes(b"a")
        g("add", "-A")
        g("commit", "-q", "-m", "base")
        base = g("rev-parse", "HEAD")
        for i in range(12):
            (pathlib.Path(carpeta) / f"f{i}").write_bytes(b"x")
        g("add", "-A")
        g("commit", "-q", "-m", "muchos")
        cabeza = g("rev-parse", "HEAD")
        anterior = os.getcwd()
        os.chdir(carpeta)
        try:
            with mock.patch.object(permisos, "TOPE_DURO_ARCHIVOS", 10), \
                    mock.patch.object(permisos, "tamanos_de_blobs", side_effect=AssertionError("los midió")):
                with self.assertRaisesRegex(permisos.PropuestaEnorme, "12"):
                    permisos.leer_propuesta(base, cabeza)
        finally:
            os.chdir(anterior)


class AvisoDeFusion(unittest.TestCase):
    """A9: el robot deja `fusionado=true` en `GITHUB_OUTPUT` solo cuando fusiona."""

    def test_escribe_la_salida(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "salida")
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": ruta}):
                permisos.avisar_fusionada()
            self.assertEqual("fusionado=true\n", pathlib.Path(ruta).read_text(encoding="utf-8"))

    def test_sin_github_output_no_falla(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GITHUB_OUTPUT", None)
            permisos.avisar_fusionada()


class BlobsDeUnaVez(unittest.TestCase):
    """A8 en publicar.py: los blobs se escriben con un solo `hash-object --stdin-paths` y el árbol sale igual."""

    def setUp(self):
        import publicar
        self.publicar = publicar
        self.carpeta, self.g = repositorio_de_prueba()
        self.g("config", "core.autocrlf", "true")  # que no convierta fines de línea: el blob es lo escrito
        self.anterior = os.getcwd()
        os.chdir(self.carpeta)

    def tearDown(self):
        os.chdir(self.anterior)

    def test_mismo_sha_que_uno_a_uno(self):
        contenidos = [b"", b"a\r\nb\n", "ñ".encode(), b"\x00\xff" * 1000]
        esperados = [self.g("hash-object", "--stdin", entrada=c) for c in contenidos]
        self.assertEqual(esperados, self.publicar._blobs(contenidos))
        self.assertEqual([], self.publicar._blobs([]))

    def test_arbol_y_arbol_con(self):
        archivos = {"indice.json": b"{}", "juegos/a.json": b"1", "juegos/sub/b.json": b"2\r\n", "z": b""}
        arbol = self.publicar._arbol(archivos)
        for ruta, datos in archivos.items():
            self.assertEqual(datos, subprocess.run(["git", "cat-file", "blob", f"{arbol}:{ruta}"], capture_output=True,
                                                   check=True).stdout, ruta)
        commit = self.g("commit-tree", arbol, "-m", "base")
        cambiado = self.publicar._arbol_con(commit, {"juegos/a.json": b"nuevo", "otra carpeta/ñ.json": b"x"})
        self.assertEqual(b"nuevo", subprocess.run(["git", "cat-file", "blob", f"{cambiado}:juegos/a.json"],
                                                  capture_output=True, check=True).stdout)
        self.assertEqual(b"x", subprocess.run(["git", "cat-file", "blob", f"{cambiado}:otra carpeta/ñ.json"],
                                              capture_output=True, check=True).stdout)
        self.assertEqual(b"2\r\n", subprocess.run(["git", "cat-file", "blob", f"{cambiado}:juegos/sub/b.json"],
                                                  capture_output=True, check=True).stdout)
        self.assertEqual(arbol, self.publicar._arbol_con(commit, {}))

    def test_mil_archivos(self):
        archivos = {f"juegos/j{i:04d}.json": str(i).encode() for i in range(1000)}
        arbol = self.publicar._arbol(archivos)
        salida = subprocess.run(["git", "ls-tree", "-r", "--name-only", arbol], capture_output=True, check=True).stdout
        self.assertEqual(1000, len(salida.splitlines()))


FLUJOS = pathlib.Path(__file__).resolve().parents[2] / ".github" / "workflows"


class Flujos(unittest.TestCase):
    """A2, A3, A6 y A9 en los flujos de trabajo (se leen como texto: en el runner no hay PyYAML seguro)."""

    def test_acciones_fijadas_por_sha(self):
        import re
        for flujo in sorted(FLUJOS.glob("*.yml")):
            for linea in flujo.read_text(encoding="utf-8").splitlines():
                if re.match(r"\s*-?\s*uses:", linea):
                    with self.subTest(flujo=flujo.name, linea=linea.strip()):
                        self.assertRegex(linea, r"uses: [\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$")

    def test_la_cancelacion_es_solo_del_trabajo_permisos(self):
        texto = (FLUJOS / "permisos.yml").read_text(encoding="utf-8")
        self.assertNotRegex(texto, r"(?m)^concurrency:")
        trabajo = texto.split("\n  permisos:\n", 1)[1].split("\n  fusionar:\n", 1)[0]
        self.assertIn("cancel-in-progress: true", trabajo)
        self.assertEqual(1, texto.count("cancel-in-progress: true"))

    def test_publicar_solo_tras_fusionar(self):
        texto = (FLUJOS / "permisos.yml").read_text(encoding="utf-8")
        self.assertIn("fusionado: ${{ steps.fusionar.outputs.fusionado }}", texto)
        publicar = texto.split("\n  publicar:\n", 1)[1]
        self.assertIn("if: needs.fusionar.outputs.fusionado == 'true'", publicar)

    def test_seguridad_de_pull_request_target(self):
        texto = (FLUJOS / "permisos.yml").read_text(encoding="utf-8")
        self.assertEqual(texto.count("actions/checkout@"), texto.count("ref: main"))
        self.assertEqual(texto.count("actions/checkout@"), texto.count("persist-credentials: false"))
        self.assertIn("permissions: {}", texto)
        for linea in texto.splitlines():
            if linea.strip().startswith("run:"):
                self.assertNotIn("${{", linea)

    def test_las_pruebas_corren_en_las_propuestas_sin_target(self):
        texto = (FLUJOS / "pruebas-robot.yml").read_text(encoding="utf-8")
        self.assertRegex(texto, r"(?m)^  pull_request:\n    paths: \[.*'robot/\*\*'.*'normas/\*\*'.*\]")
        self.assertNotIn("pull_request_target", texto)
        self.assertRegex(texto, r"(?m)^permissions:\n  contents: read$")


if __name__ == "__main__":
    unittest.main()
