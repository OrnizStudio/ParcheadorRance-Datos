"""Cambiar el @ de un canal (docs/canales.md §7.1, decisión §9.3).

Lo hace el Propietario del canal (o el Dueño del programa), como mucho una vez cada 30 días. La propuesta mueve la
carpeta entera: borra todo `canales/<viejo>/` y añade lo mismo en `canales/<nuevo>/`, byte a byte, salvo
`canal.json`, donde solo cambian `id` (el nuevo), `idAnteriores` (con una fila más al final, la del @ viejo:
`{ "id": viejo }`) y `uid`, que tiene que ir escrito y ser el de siempre. El Dueño del programa no tiene el límite de
30 días; todo lo demás (la versión mínima, las 24 h, el `uid`, la carpeta nueva libre, el canal activo…) vale también
para él, y también si mueve el canal de otra forma (`movida_a_medias`, y `permisos._uids_mal` si lo hace en dos pasos). Lo que se mueve se compara por el SHA de su blob (igual byte a byte, sin tope de tamaño), y no puede quedar
nada en `canales/<viejo>/`, ni siquiera un archivo suelto.

**La identidad de un canal es su `uid`, no su @** (`canales.uid_de`): fijo desde que se crea y único en todo el
catálogo. Un canal de antes de los uid no lo lleva escrito y su uid es su @; al cambiar de @ lo escribe (`uid` = el @
viejo) y ya no cambia. Así, el canal que toma un @ dejado es otro canal (otro uid) y no hereda nada del anterior, pase
el @ por las manos que pase.

**Cuándo fue cada cambio lo dice git, no la propuesta**: es el momento en que `canales/<nuevo>/canal.json` se añadió
a `main` (`Altas`, del historial de `main`). La propuesta no escribe fechas: si la fila nueva trae `hasta` (o `desde`),
no se mira, y por eso ninguna propuesta falla por cruzar la medianoche. Tampoco depende de `catalogo/canales.json`:
si el anterior no se puede leer, no se pierde ni se reinicia nada.

El @ viejo queda **bloqueado 24 horas** para todos, contadas desde la fusión del cambio: ni otro canal se muda a él,
ni nadie lo pide como canal nuevo, ni el Dueño del programa crea a mano nada en su carpeta. Pasadas las 24 h queda libre
para cualquiera, también para el propio canal (que, si no es el Dueño, tiene además su límite de 30 días), y se juzga
como un @ nuevo cualquiera. Mientras tanto, y hasta 90 días si nadie lo toma, `catalogo/canales.json` lo publica en
`redirige` (`{ id, hasta, cambio }`, con el día y el instante de la fusión) para que la app muestre o busque el canal
por su @ viejo; si otro canal lo toma, gana el canal y la redirección se quita.

El @ nuevo pasa lo mismo que el de un canal nuevo: que valga como @, que no sea del programa, que no exista ni esté
bloqueado, y que no se confunda con otro canal o un nombre reservado (sin contarse a sí mismo: su nombre no cambia).

Mientras `launcher.versionMinima` de `programa/parcheador.json` de `main` sea anterior a `VERSION_CON_UID` (o falte, o
no se pueda leer), el robot no acepta ningún cambio de @, tampoco del Dueño: una app anterior identifica los canales
por su @ y confundiría al canal que tomara un @ dejado con el que lo dejó.
"""

from __future__ import annotations

import bisect
import datetime
import json

import canales
import version_equipo

DIAS_ENTRE_CAMBIOS = 30
DIAS_REDIRECCION = 90
HORAS_BLOQUEO = 24
# Las filas de `idAnteriores` que se aceptan (a un cambio cada 30 días, son más de 80 años).
TOPE_ANTERIORES = 1000
# A un cambio cada 30 días, en 90 días caben como mucho 4 @ que aún redirigen.
MAX_REDIRIGE = 4
PROPIETARIO = 4
# La primera versión del parcheador que identifica los canales por su `uid`. Hasta que sea la mínima para todos
# (`launcher.versionMinima`), no hay cambios de @.
VERSION_CON_UID = "0.4.4"

# Lo que puede haber en la carpeta de un canal fuera de `parches/` (y el logo, que dice su `canal.json`).
FIJOS = ("canal.json", "miembros.json", "ficha.json", "lista-negra.json")


def motivo_de_version(texto_parcheador):
    """Por qué aún no se aceptan cambios de @ (la versión mínima del parcheador de `main` no llega a
    `VERSION_CON_UID`, o no se sabe cuál es), o None si ya se aceptan. `texto_parcheador` es `programa/parcheador.json`
    de `main` (texto o bytes; None si no existe)."""
    minima = version_equipo.minima_del_programa(texto_parcheador)
    if minima is not None and version_equipo.comparar(version_equipo.leer_version(minima),
                                                      version_equipo.leer_version(VERSION_CON_UID)) >= 0:
        return None
    cual = f"ahora es la v{minima.lstrip('vV')}" if minima is not None else "ahora no hay ninguna, o no se puede leer"
    return (f"El cambio de @ todavía no está abierto: se abrirá cuando la versión mínima del parcheador "
            f"(`launcher.versionMinima` de `{version_equipo.RUTA_PARCHEADOR}`) sea la v{VERSION_CON_UID} o posterior "
            f"({cual}). Las versiones anteriores confundirían un canal con otro que tomara su @.")


def detectar(cambios):
    """(viejo, nuevo) si la propuesta tiene la forma de un cambio de @: solo `canales/`, una carpeta con todo borrado y
    otra con todo añadido que trae su `canal.json`. Si no, None (y se juzga como cualquier otra)."""
    carpetas = {}
    for c in cambios:
        partes = canales.canal_de_la_ruta(c.ruta)
        if partes is None or not partes[1]:
            return None
        carpetas.setdefault(partes[0], []).append((partes[1], c.estado))
    if len(carpetas) != 2:
        return None
    viejos = [a for a, filas in carpetas.items() if all(e == "D" for _, e in filas)]
    nuevos = [a for a, filas in carpetas.items() if all(e == "A" for _, e in filas)
              and any(r == "canal.json" for r, _ in filas)]
    if len(viejos) == 1 and len(nuevos) == 1 and viejos[0] != nuevos[0]:
        return viejos[0], nuevos[0]
    return None


class Altas:
    """Cuándo se ha añadido a `main` cada `canales/<@>/canal.json`: al crear un canal o al llegar uno a ese @.

    Sale del historial de `main` (`permisos.altas_de_canales`). Se construye con los sucesos `(@, instante)` en el
    orden de `main`, del más antiguo al más nuevo. Lo que manda es ese orden, no la hora (dos fusiones pueden caer en
    el mismo segundo, y la hora de un commit subido a mano puede ir hacia atrás)."""

    def __init__(self, sucesos=()):
        self._por_arroba = {}
        for orden, (arroba, instante) in enumerate(sucesos):
            ordenes, instantes = self._por_arroba.setdefault(arroba, ([], []))
            ordenes.append(orden)
            instantes.append(instante)

    def ultima(self, arroba: str, antes_de: int | None = None):
        """(orden, instante) de la última vez que se añadió `canales/<arroba>/canal.json` (con `antes_de`, la última
        anterior a ese orden), o None."""
        ordenes, instantes = self._por_arroba.get(arroba, ((), ()))
        i = len(ordenes) if antes_de is None else bisect.bisect_left(ordenes, antes_de)
        return (ordenes[i - 1], instantes[i - 1]) if i > 0 else None

    def cuantas(self, arroba: str) -> int:
        """Cuántas veces se ha añadido `canales/<arroba>/canal.json` a `main`. Una: ese @ solo lo ha tenido el canal
        que lo tiene. Más de una: se borró (o se dejó) y se volvió a crear, así que antes fue de otro canal (o del
        mismo, que ha vuelto: no se distingue). Ninguna: el historial no lo dice."""
        try:
            return len(self._por_arroba.get(arroba, ((), ()))[0])
        except TypeError:
            return 0


def movida_a_medias(cambios):
    """(@ que desaparece, @ que aparece) si la propuesta borra el `canal.json` de un canal y añade el de otro (los
    primeros por orden), o None. Con `detectar` en None, es un canal que se mueve sin la forma de un cambio de @:
    mezclado con otros cambios, con archivos que se quedan, con varias carpetas…"""
    quitados, puestos = [], []
    for c in cambios:
        partes = c.ruta.split("/")
        if len(partes) == 3 and partes[0] == "canales" and partes[2] == "canal.json":
            if c.estado == "D":
                quitados.append(partes[1])
            elif c.estado == "A":
                puestos.append(partes[1])
    return (min(quitados), min(puestos)) if quitados and puestos else None


def anteriores(canal_json) -> list:
    """Los @ de `idAnteriores` que valen como @, en su orden (del más antiguo al más reciente). Lo demás (otro tipo,
    un `id` raro) no cuenta y no tumba nada."""
    filas = canal_json.get("idAnteriores") if isinstance(canal_json, dict) else None
    resultado = []
    for fila in filas[:TOPE_ANTERIORES * 2] if isinstance(filas, list) else []:
        arroba = fila.get("id") if isinstance(fila, dict) else None
        if isinstance(arroba, str) and canales.ID_CANAL.match(arroba):
            resultado.append(arroba)
    return resultado


def cambios_del_canal(cid: str, canal_json, altas: Altas | None, ahora: datetime.datetime):
    """Los cambios de @ del canal, del más reciente al más antiguo: (@ que dejó, orden, instante, ¿se sabe?).

    El canal pasó por `idAnteriores[0]` → … → `idAnteriores[-1]` → `cid`. Dejó cada @ cuando llegó al siguiente, y eso
    es la última vez que la carpeta del siguiente se añadió a `main` antes del cambio posterior (mientras el canal
    tuvo ese @ nadie más pudo añadirla). Si el historial no lo dice (no debería pasar: sin `altas`, o una fila
    escrita a mano), se cuenta como muy tarde: el instante del cambio posterior o, si es el último, `ahora`. Así un @
    dejado se bloquea de más, nunca de menos."""
    siguiente, tope, instante = cid, None, ahora
    for arroba in reversed(anteriores(canal_json)):
        alta = altas.ultima(siguiente, tope) if altas is not None else None
        if alta is not None:
            tope, instante = alta
        yield arroba, tope, instante, alta is not None
        siguiente = arroba


def ultimo_cambio_sabido(cid: str, canal_json, altas: Altas | None):
    """El instante del último cambio de @ del canal si lo dice el historial; None si nunca ha cambiado o no se sabe."""
    for _, _, instante, se_sabe in cambios_del_canal(cid, canal_json, altas, instante_minimo()):
        return instante if se_sabe else None
    return None


def ultimo_cambio(cid: str, canal_json, altas: Altas | None, ahora: datetime.datetime):
    """El instante del último cambio de @ del canal (el de la fusión, según git), o None si nunca ha cambiado."""
    for _, _, instante, _ in cambios_del_canal(cid, canal_json, altas, ahora):
        return instante
    return None


def texto_hora(valor: datetime.datetime) -> str:
    return valor.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _canales_json(archivos_main: dict):
    """(@, `canal.json` leído) de cada canal de `archivos_main`; los ilegibles no salen."""
    for ruta, datos in archivos_main.items():
        partes = ruta.split("/")
        if len(partes) != 3 or partes[0] != "canales" or partes[2] != "canal.json":
            continue
        try:
            canal = json.loads(datos)
        except (ValueError, RecursionError, TypeError):
            continue
        if isinstance(canal, dict):
            yield partes[1], canal


def _vivos(archivos_main: dict) -> set:
    return {ruta.split("/")[1] for ruta in archivos_main
            if ruta.startswith(canales.CARPETA_CANALES) and ruta.count("/") == 2 and ruta.endswith("/canal.json")}


def bloqueados_por_cambio(archivos_main: dict, altas: Altas | None, ahora: datetime.datetime) -> dict:
    """{@: instante en que queda libre} de los @ que algún canal de `main` ha dejado hace menos de 24 horas (según
    git, `cambios_del_canal`). Un @ que ahora es de un canal no sale (ya existe)."""
    vivos = _vivos(archivos_main)
    margen = datetime.timedelta(hours=HORAS_BLOQUEO)
    resultado = {}
    for cid, canal in _canales_json(archivos_main):
        for arroba, _, instante, _ in cambios_del_canal(cid, canal, altas, ahora):
            libre = instante + margen
            if ahora >= libre:
                break  # los de antes son más antiguos todavía
            if arroba not in vivos:
                resultado[arroba] = max(libre, resultado.get(arroba, libre))
    return resultado


def redirecciones(archivos_main: dict, altas: Altas | None, ahora: datetime.datetime | None = None) -> dict:
    """{@ del canal: [{id, hasta, cambio}]} de los @ que cada canal ha dejado y aún llevan a él, del más reciente al
    más antiguo (como mucho `MAX_REDIRIGE` por canal): `cambio` es el instante de la fusión y `hasta` su día (UTC).

    No salen los @ que hoy son de un canal (gana el canal), ni los de un cambio cuya hora no dice el historial, ni,
    con `ahora`, los de hace más de 90 días. Si dos canales han dejado el mismo @, solo redirige al último que lo
    tuvo."""
    vivos = _vivos(archivos_main)
    plazo = datetime.timedelta(days=DIAS_REDIRECCION)
    candidatos = {}  # @ dejado → (orden, canal, instante) del último que lo dejó
    for cid, canal in _canales_json(archivos_main):
        vistos = set()
        for arroba, orden, instante, se_sabe in cambios_del_canal(cid, canal, altas, ahora or instante_minimo()):
            if not se_sabe:
                break
            if ahora is not None and ahora - instante >= plazo:
                break
            if arroba in vistos or arroba in vivos or arroba == cid:
                continue
            vistos.add(arroba)
            if len(vistos) > MAX_REDIRIGE:
                break
            if arroba not in candidatos or candidatos[arroba][0] < orden:
                candidatos[arroba] = (orden, cid, instante)
    resultado = {}
    for arroba, (orden, cid, instante) in candidatos.items():
        resultado.setdefault(cid, []).append((orden, {"id": arroba, "hasta": texto_hora(instante)[:10],
                                                      "cambio": texto_hora(instante)}))
    return {cid: [fila for _, fila in sorted(filas, key=lambda f: -f[0])] for cid, filas in resultado.items()}


def instante_minimo() -> datetime.datetime:
    return datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)


def _sin(objeto: dict, *claves) -> str:
    return json.dumps({k: v for k, v in objeto.items() if k not in claves}, sort_keys=True, ensure_ascii=False)


def comprobar(viejo: str, nuevo: str, cambios, leer, despues_sueltos: dict, *, autor_id, rol, es_dueno: bool,
              ahora: datetime.datetime, altas: Altas | None, existe, parecido, bloqueados: dict, solicitud_abierta,
              listar_despues=None) -> list:
    """Motivos de rechazo de un cambio de @ de `viejo` a `nuevo`.

    `leer(ruta, lado)` da los bytes de `main` («antes») o de tras la propuesta («despues»); `despues_sueltos` las rutas
    de los archivos sueltos tras la propuesta (para ver que no queda ningún parche en la carpeta vieja); `rol` es el
    del autor en `viejo` (de los miembros activos de `main`); `ahora` el instante en que se juzga y `altas` las de
    `main` (`Altas`: con ellas se sabe cuándo fue el cambio anterior, para el límite de 30 días; la propuesta no
    escribe ni se le pide ninguna fecha); `existe(arroba)` None si el @ está libre, o por qué no
    (es de un canal de `main`, o lo ha dejado uno hace menos de 24 h); `parecido(texto)` por qué se confunde con otro canal
    o con un nombre reservado, o None; `bloqueados` los @ vetados por el Dueño; `solicitud_abierta(arroba, uid)` el
    texto de una solicitud suya sin resolver en `main`, o None. `listar_despues(carpeta)` da todas las rutas que quedan bajo
    `carpeta` tras la propuesta (sin él, solo se miran los archivos fijos, el logo y los sueltos).

    Lo que se mueve se compara por el SHA de su blob (`Cambio.sha_antes` del borrado y `sha_despues` del añadido, de
    `git diff --raw`): igual byte a byte es el mismo SHA, sin el tope de `leer`. Si no lo traen, se compara con `leer`.
    """
    arroba, ruta_vieja, ruta_nueva = f"@{viejo}", f"canales/{viejo}/canal.json", f"canales/{nuevo}/canal.json"
    if autor_id is None and not es_dueno:
        return ["Un cambio de @ lo abre y lo sube una sola cuenta: abre una propuesta nueva desde la tuya."]
    if viejo == canales.CANAL_OFICIAL:
        return [f"{arroba} es el canal oficial: su @ no cambia."]
    if not es_dueno and rol != PROPIETARIO:
        return [f"El @ de {arroba} solo lo cambia su Propietario (o el Dueño del programa)."]
    if viejo in bloqueados:
        return [f"{arroba} está bloqueado por el Dueño del programa ({bloqueados[viejo]}): su @ no cambia."]
    if not canales.ID_CANAL.match(nuevo):
        return [f"`{nuevo}` no puede ser el @ de un canal (de 3 a 20 minúsculas, números y `_`)."]
    if nuevo in canales.ARROBAS_DEL_PROGRAMA:
        return [f"@{nuevo} está reservado por el programa y no puede ser el @ de un canal."]
    if (ocupado := existe(nuevo)):
        return [f"@{nuevo} {ocupado}."]
    if nuevo in bloqueados:
        return [f"@{nuevo} está bloqueado por el Dueño del programa."]

    # La carpeta nueva no existe en `main`, con nada dentro (un canal sin `canal.json`, un parche suelto, un resto):
    # tras la propuesta solo tiene lo que la propuesta añade.
    anadidos = {c.ruta for c in cambios if c.estado == "A"}
    carpeta_nueva = f"canales/{nuevo}/"
    ya_estaban = [r for r in despues_sueltos if r.startswith(carpeta_nueva) and r not in anadidos]
    if listar_despues is not None:
        ya_estaban += [r for r in listar_despues(carpeta_nueva) if r.startswith(carpeta_nueva) and r not in anadidos]
    ya_estaban += [carpeta_nueva + n for n in FIJOS if leer(carpeta_nueva + n, "antes") is not None]
    if ya_estaban:
        return [f"`{min(ya_estaban)}` ya está en `main`: la carpeta `{carpeta_nueva}` tiene que estar libre del todo "
                f"para que un canal tome el @{nuevo}."]

    datos_antes, datos_despues = leer(ruta_vieja, "antes"), leer(ruta_nueva, "despues")
    if datos_antes is None or datos_despues is None:
        return [f"`{ruta_vieja if datos_antes is None else ruta_nueva}` no existe: en un cambio de @ la carpeta se mueve "
                "entera, con su `canal.json`."]
    try:
        antes = canales.leer_json_estricto(datos_antes, ruta_vieja, canales.TOPES["canal.json"])
        despues = canales.leer_json_estricto(datos_despues, ruta_nueva, canales.TOPES["canal.json"])
    except canales.JsonMalo as error:
        return [str(error)]
    if not isinstance(antes, dict):
        return [f"`{ruta_vieja}` de `main` no se puede leer: hasta que el Dueño del programa lo arregle, su @ no cambia."]
    if not canales.uid_escrito_tal_cual(datos_despues, despues):
        return [canales.motivo_uid_con_escapes(ruta_nueva)]

    motivos = []
    if antes.get("estado") != "activo":
        motivos.append(f"{arroba} no está activo: un canal retirado o en pausa no cambia de @.")
    if (problema := parecido(nuevo)):
        motivos.append(f"El @{nuevo} {problema}.")
    uid = canales.uid_de(viejo, antes)
    if (abierta := solicitud_abierta(viejo, uid)):
        motivos.append(f"{arroba} tiene una solicitud sin resolver ({abierta}): espera a que se resuelva y cambia el @ "
                       "después.")
    ultimo = ultimo_cambio(viejo, antes, altas, ahora)
    plazo = datetime.timedelta(days=DIAS_ENTRE_CAMBIOS)
    if ultimo is not None and ahora - ultimo < plazo and not es_dueno:
        def legible(instante):
            return texto_hora(instante).replace("T", " a las ").replace("Z", " (UTC)")
        motivos.append(f"{arroba} cambió de @ el {legible(ultimo)}: como mucho, una vez cada {DIAS_ENTRE_CAMBIOS} "
                       f"días (el próximo, desde el {legible(ultimo + plazo)}).")

    # canal.json: el nuevo vale como canal.json de su carpeta y solo cambian `id`, `idAnteriores` y, si antes no iba
    # escrito, `uid` (que se escribe con el de siempre).
    errores = canales.validar_canal(despues, nuevo, ruta_nueva)
    if errores:
        return motivos + errores
    if _sin(antes, "id", "idAnteriores", "uid") != _sin(despues, "id", "idAnteriores", "uid"):
        motivos.append(f"`{ruta_nueva}`: en un cambio de @ solo cambian `id` e `idAnteriores`; lo demás se cambia "
                       "aparte, desde Ajustes del canal.")
    if despues.get("uid") != uid:
        motivos.append(f"`{ruta_nueva}` › `uid`: tiene que ser `{uid}`, el de siempre. El `uid` de un canal no cambia "
                       "nunca, tampoco al cambiar de @.")
    previas = antes.get("idAnteriores", [])
    if not isinstance(previas, list):
        return motivos + [f"`{ruta_vieja}` › `idAnteriores` de `main` no es una lista: hasta que el Dueño del programa "
                          "lo arregle, su @ no cambia."]
    filas = despues.get("idAnteriores")
    if not isinstance(filas, list) or len(filas) != len(previas) + 1 or filas[:-1] != previas \
            or not isinstance(filas[-1], dict):
        motivos.append(f"`{ruta_nueva}` › `idAnteriores`: tiene que ser el de antes con una fila más al final, la del "
                       f"@ viejo (`{{ \"id\": \"{viejo}\" }}`).")
    elif filas[-1].get("id") != viejo:
        # `hasta` y `desde` de la fila nueva no se miran: el día y la hora del cambio son los de la fusión (git).
        motivos.append(f"`{ruta_nueva}` › `idAnteriores`: la fila nueva es la de @{viejo}.")
    if len(filas if isinstance(filas, list) else []) > TOPE_ANTERIORES:
        motivos.append(f"`{ruta_nueva}` › `idAnteriores`: como mucho {TOPE_ANTERIORES} @ anteriores.")

    # Lo demás: lo mismo, byte a byte, y que no quede nada en la carpeta vieja.
    viejos = {canales.canal_de_la_ruta(c.ruta)[1]: c for c in cambios if c.estado == "D"}
    nuevos = {canales.canal_de_la_ruta(c.ruta)[1]: c for c in cambios if c.estado == "A"}
    for resto in sorted(set(viejos) | set(nuevos)):
        if resto not in nuevos:
            motivos.append(f"`canales/{viejo}/{resto}` se borra pero no está en `canales/{nuevo}/`: la carpeta se "
                           "mueve entera.")
        elif resto not in viejos:
            motivos.append(f"`canales/{nuevo}/{resto}` no estaba en `canales/{viejo}/`: en un cambio de @ no se añade "
                           "nada.")
        elif resto != "canal.json":
            if nuevos[resto].modo != "100644":
                motivos.append(f"`canales/{nuevo}/{resto}`: solo archivos normales.")
            elif not _iguales(viejos[resto], nuevos[resto], leer, f"canales/{viejo}/{resto}",
                              f"canales/{nuevo}/{resto}"):
                motivos.append(f"`canales/{nuevo}/{resto}` no es igual que `canales/{viejo}/{resto}`: en un cambio de @ "
                               "se mueve sin cambiar; lo demás va en otra propuesta.")
    logo = antes.get("logo")
    quedan = [f"canales/{viejo}/{n}" for n in (*FIJOS, *((logo,) if isinstance(logo, str) else ()))
              if leer(f"canales/{viejo}/{n}", "despues") is not None]
    quedan += sorted(r for r in despues_sueltos if r.startswith(f"canales/{viejo}/"))
    if listar_despues is not None:
        quedan += sorted(r for r in listar_despues(f"canales/{viejo}/") if r.startswith(f"canales/{viejo}/"))
    if quedan:
        motivos.append(f"`{quedan[0]}` sigue en la carpeta vieja: la carpeta se mueve entera.")
    return motivos


def _sha(valor) -> str | None:
    """Un SHA de blob de verdad (40 o 64 hexadecimales y no todo ceros), o None."""
    if isinstance(valor, str) and len(valor) in (40, 64) and all(c in "0123456789abcdef" for c in valor) \
            and valor.strip("0"):
        return valor
    return None


def _iguales(borrado, anadido, leer, ruta_vieja, ruta_nueva) -> bool:
    """Si el archivo movido es el mismo byte a byte: por el SHA de su blob si los dos lo traen (no hay tope de tamaño);
    si no, comparando lo que da `leer`."""
    antes, despues = _sha(getattr(borrado, "sha_antes", None)), _sha(getattr(anadido, "sha_despues", None))
    if antes is not None and despues is not None:
        return antes == despues
    return leer(ruta_vieja, "antes") == leer(ruta_nueva, "despues")
