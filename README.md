# ParcheadorRance-Datos

Los datos públicos del **Parcheador Central Rance**: el programa que instala las traducciones al español
de los juegos de Rance. El programa no trae nada escrito dentro: todo lo que enseña (juegos, versiones,
textos, imágenes) sale de aquí.

Aquí **no hay nada de los juegos originales**. Los parches solo contienen las diferencias entre el juego
original y el traducido, y el catálogo solo tiene nombres de archivo, tamaños y «hashes» (una especie de
huella dactilar de cada archivo, con la que no se puede reconstruir el juego).

## Qué hay en este repositorio

| Sitio | Qué es |
|---|---|
| [`juegos/`](juegos/) | **Lo central de cada juego** (desde la fase B de los canales): `juegos/<juego>/juego.json` (títulos, sinopsis, imágenes, detección, quién lo dio de alta) y `juegos/<juego>/ediciones/<edición>.json` (nombre, huella, tiendas, lanzamiento). |
| `canales/<canal>/` | Cada canal: `canal.json`, `miembros.json`, `lista-negra.json`, `ficha.json` (su ficha pública, opcional) y **`parches/<juego>.json`**, su parche de ese juego (visible, estado de la traducción, opciones, versiones, huellas parcheadas…). |
| [`catalogo/catalogo.json`](catalogo/catalogo.json) | **El catálogo** que descarga el parcheador al abrirse (esquema 1). Desde la fase B **no se edita a mano**: lo escribe el robot juntando `juegos/` y `canales/ornizen/parches/`, `normas/etiquetas.json` y `programa/parcheador.json`. |
| `catalogo/canales.json` | **Los canales para la app** (fase D): de cada canal, `id` (su @), `uid` (su identidad fija, ver «Identidad de un canal y cambio de @»), `estado`, `verificado`, `paquetes` (sus repositorios de paquetes: la lista blanca de descargas) y `adultos`; `arrobaReusada: true` si su @ ya fue de otro canal; si ha cambiado de @, también `ultimoCambio` (el instante UTC de su último cambio de @), `idAnteriores` (sus @ de antes) y `redirige` (`[{ id, hasta, cambio }]`: los que dejó en los últimos 90 días). En la raíz, `anterioresIncompletos: true` si ahí no se ven con seguridad todos los @ dejados (ver «Identidad de un canal y cambio de @»). Lo escribe el robot con el catálogo y con su misma `versionCatalogo`; la app solo lo usa si la versión coincide. **No se edita a mano**: una propuesta que lo cambie se rechaza, salvo si la hace el Dueño. Tope: 4 MB (unos 6 800 canales en el peor caso); si se pasara, no se actualiza y el catálogo se publica igual (la app se queda con el oficial). Cada repositorio de `paquetes` es de un solo canal (sin distinguir mayúsculas) y los de `OrnizStudio` solo los declara el oficial: el robot lo comprueba y, por si acaso, al publicar se quitan los repetidos. |
| `historial/central/<AAAA-MM>.json` | **El Historial global** (fase D9): una fila por cada juego nuevo, edición nueva o cambio en la ficha central que publica un canal (directo si está verificado, o aprobado por el Dueño): `fecha`, `canal`, `cuenta`, `cuentaId`, `tipo` (`juego`, `edicion` o `central`), `juego`, `directa`, `propuesta`, `commit` y `cambios` (cada archivo de `juegos/<juego>/` con sus campos de primer nivel que cambian, o `nuevo`, `borrado`, `cambiado`). Lo escribe el robot; **no se edita a mano** (solo el Dueño puede). Tope: 2 MB por mes; si se pasara, se quedan las filas más nuevas y `recortadas` dice cuántas faltan. |
| Rama [`publicado`](../../tree/publicado) | Lo que genera el robot para el parcheador y el Modo equipo: `indice.json`, el índice por juego de Programa › Juegos originales y, desde la 0.3.0, los juegos, canales, logos y etiquetas en trozos. No se toca a mano. |
| `catalogo/juegos/<juego>/` | Las imágenes de cada juego (icono, banner, fondo, logo, portada). El catálogo las nombra con rutas relativas a `catalogo/`. Solo valen `<tipo>.<ext>` o `<tipo>-<aaaammdd>-<hhmmss>.<ext>` (`.png`, `.jpg`, `.jpeg`, `.webp`), en minúsculas y sin subcarpetas. |
| [Releases](../../releases) | Las versiones del propio parcheador y los **paquetes de parche** publicados hasta la fase B (`<juego>-<edición>-<versión>.zip`). Desde la fase B, los paquetes nuevos van a las Releases de [`OrnizStudio/Ornizen-Parches`](https://github.com/OrnizStudio/Ornizen-Parches) (`canal.json` → `paquetes`); los ya publicados se quedan aquí. |
| [`robot/`](robot/) y [`.github/workflows/`](.github/workflows/) | El **robot de permisos**: revisa cada cambio propuesto y lo publica solo si quien lo hace tiene permiso. Solo lo cambia el Propietario. |
| [`normas/`](normas/) | Las normas generales, que solo cambia el Propietario: los archivos que **ningún parche puede tocar** (protección anticopia y cracks) y la cuenta del Propietario. |
| [`pruebas/`](pruebas/) | El «Juego de prueba»: un juego inventado para probar el parcheador de principio a fin. |

## La dirección del catálogo

El parcheador descarga siempre esta dirección:

```
https://raw.githubusercontent.com/OrnizStudio/ParcheadorRance-Datos/main/catalogo/catalogo.json
```

Es la dirección «raw» del archivo en la rama `main`. Se eligió en lugar de GitHub Pages porque:

- **No hay paso intermedio que pueda fallar**: lo que hay en `main` es lo que se sirve. Con Pages, cada
  cambio pasa antes por una publicación que tarda y a veces falla, y el catálogo se quedaría viejo sin avisar.
- **Tarda unos 5 minutos** en verse un cambio (GitHub guarda una copia ese tiempo); Pages, unos 10.
- Pages queda libre para el panel web del equipo.

Esa dirección está escrita dentro del parcheador, así que **no se puede renombrar** el repositorio, la
rama `main`, la carpeta `catalogo/` ni el archivo sin sacar antes una versión nueva del parcheador.

## Cómo se publica un cambio

Desde la fase B de los canales, el catálogo está en **archivos sueltos** y los cambios los hace el Modo equipo:

1. Se cambian los archivos de `juegos/<juego>/` y `canales/ornizen/parches/<juego>.json` (y las imágenes de
   `catalogo/juegos/<juego>/`, si toca), siempre con una propuesta (pull request) desde la copia de cada cuenta.
2. El robot de permisos junta los archivos de `main` y los de la propuesta en dos catálogos y los juzga con las
   reglas de siempre, más las de los archivos sueltos (ver «Archivos sueltos» abajo). Si pasa, la publica sola.
3. Tras publicarla, el trabajo `publicar` regenera `catalogo/catalogo.json` con `versionCatalogo` + 1 (con una
   propuesta propia que se fusiona sola) y escribe la rama `publicado`. Nadie sube `versionCatalogo` a mano.

Una propuesta que cambie `catalogo/catalogo.json` a mano se rechaza («Actualiza el parcheador»), salvo si la hace el
Dueño del programa (para arreglar un catálogo roto o una versión absurda).

Para publicar un parche nuevo:

1. Crear el paquete con `parcheador-publicador paquete …` (da el `.zip` y el texto para el catálogo).
2. Subir el `.zip` a una Release con la etiqueta `<juego>-<versión>` (por ejemplo `prueba-0.1.0`). Una
   Release por versión del parche; dentro va un `.zip` por edición.
3. Pegar en el catálogo el `paquete` (con la dirección del `.zip` en la Release, `tamano` y `hash`) y las
   huellas, y subir `versionCatalogo`.

Un `.zip` ya publicado **no se sustituye nunca**: el catálogo guarda su tamaño y su hash, y el parcheador
rechaza un archivo que no coincida. Si hay que corregir algo, se publica una versión nueva.

## Roles y robot de permisos

> **Canales (fase A).** Los roles ya no salen solo de los equipos de GitHub: el robot los lee de
> [`canales/ornizen/miembros.json`](canales/ornizen/miembros.json) (el canal oficial), por el **número** de la cuenta
> de GitHub, siempre de `main`. Mientras dure la transición cuenta el mayor entre ese archivo y el equipo, salvo que
> la cuenta esté en [`canales/ornizen/lista-negra.json`](canales/ornizen/lista-negra.json): entonces no tiene nada.
> El antiguo «Propietario» (owner) pasa a llamarse **Dueño del programa** y se reconoce por su número en
> [`normas/propietario.json`](normas/propietario.json) (`duenos`); «Propietario» es ahora el rol más alto **de un
> canal**. Quién puede invitar, aceptar, cambiar o quitar miembros, y qué puede tocar cada rol en `canales/`, está en
> [`robot/canales.py`](robot/canales.py). En resumen:
>
> - Cada uno gestiona (invita, cambia, quita, veta y quita vetos) solo a quien está **por debajo de su rol**. Un
>   Propietario del canal no toca a otro Propietario: solo puede irse él. Siempre queda al menos un Propietario.
> - Cada veto de `lista-negra.json → usuarios` lleva `por` (el número de quien lo puso). Nadie deshace el veto de
>   alguien de su mismo rol o superior, salvo el suyo propio.
> - El **Dueño del programa está por encima de todo veto**: no se le puede vetar, y lo puede todo salvo romper el formato.
> - Lo que cuenta es el número de la cuenta; el nombre (`cuenta`) solo se enseña, pero tiene que ser el de esa cuenta
>   en GitHub (el robot lo comprueba). Cada miembro puede corregir el suyo tras renombrarse.
> - En `canales/` solo valen archivos normales (nada de enlaces simbólicos ni submódulos), y el logo tiene que ser
>   de verdad PNG, WebP o JPEG.
> - Fuera de `canales/` (el catálogo y lo demás) hace falta rol en el canal oficial.
> - Fuera del Dueño, nadie publica un archivo de canal que dice lo mismo que en `main` (solo cambia el formato o el
>   orden). Quien solo puede tocar su propia fila (sin rol, Colaborador o Editor) deja el resto del archivo igual
>   byte a byte, o el archivo entero tal como lo escribe el parcheador. Su propia fila, tal como la escribe el
>   parcheador o como estaba, cambiando solo el valor (sin espacios ni escapes de más).
> - Si la propuesta la tocan varias cuentas (quien la abre no es quien sube el último cambio), no se acepta nada en
>   `canales/`. Cuenta el rol más bajo entre quien la abrió, quien subió el último cambio, quien relanza el robot,
>   el autor y el *committer* de cada commit y quien hizo cada subida a la propuesta. Las subidas las sigue el robot
>   hacia atrás, de la cabeza a cuando se abrió la propuesta, con el nombre de sus propias ejecuciones (propuesta,
>   acción y commit de antes). Si falta una (se subió con la propuesta cerrada, se borró su comprobación…), no se
>   acepta, y subir otro commit encima no lo arregla: hay que abrir una propuesta nueva desde una rama con solo tus
>   commits, o que el Dueño **relance** la comprobación (así responde de lo que hay; reabrirla o editarla no vale).
>   Un commit que no es de ninguna cuenta de GitHub no se acepta, salvo que todo lo haya subido el Dueño. Solo se
>   menciona (`@`) a quien abrió la propuesta. Se comprueba el commit del evento: si la propuesta ya tiene otro, el
>   robot para.
> - Una propuesta no puede obligar al robot a preguntar a GitHub sin fin: como mucho 20 filas de miembros o vetos con
>   cuenta nueva y 90 consultas por ejecución (300 el Dueño): las 20 filas siempre caben. Sin rol solo se mira la fila propia.
> - El comentario del robot no se puede manipular desde la propuesta: lo que viene de ella va en código, en una sola
>   línea, recortado y sin enlaces, HTML ni menciones.
> - El nombre de un canal no usa letras «de estilo» (anchas, matemáticas, en círculo, versalitas). Lo que se parezca
>   a «Orniz» es solo del Dueño y del canal oficial.
>
> Lo que sigue describe los equipos de GitHub, que se quitan en la fase B.

| Rol | Equipo de GitHub | Nivel en este repositorio | Qué puede cambiar |
|---|---|---|---|
| Propietario | `administradores` (y *owner* de la organización) | Admin | Todo, también las normas generales (`normas/`), el robot (`robot/`), la configuración de GitHub (`.github/`) y las **etiquetas del catálogo** (crearlas, editarlas y borrarlas: son globales). |
| Administrador | `administradores` | Admin | Solo lo de `catalogo/` (fuera de ahí todo es del Propietario), y menos crear, editar o borrar etiquetas del catálogo (poner y quitar en un juego las que ya existen, sí). |
| Editor | `editores` | Escritura (*write*) | El contenido de los juegos **que ya existen**: ediciones, versiones (crearlas, publicarlas, retirarlas), textos, imágenes, etiquetas puestas, créditos. No puede dar de alta, quitar, publicar ni ocultar un juego entero, ni tocar el parcheador (`launcher`), el grupo, las etiquetas del catálogo o cualquier archivo fuera de `catalogo/`. |
| Colaborador | `colaboradores` | Clasificación (*triage*) | Solo, en juegos y versiones que ya existen: **textos y notas** (`sinopsis`, `notaEdicion`, `parche.notas`), **etiquetas** (poner y quitar las que existen) y **estado de la traducción** (`estado`, `progreso`, `contenido`). |

Cómo funciona:

- La rama `main` está protegida: nadie que no sea Administrador puede escribir en ella directamente. Los
  cambios llegan como propuesta y la comprobación **`permisos`** es obligatoria.
- El robot ([`robot/permisos.py`](robot/permisos.py)) mira qué archivos y qué campos del catálogo cambia la
  propuesta, y el rol de quien la hace. Si todo está permitido, **la publica sola en menos de un minuto**.
  Si no, deja un comentario en la propuesta explicando, en lenguaje claro, qué no puede aceptar y por qué.
- A todos, también a los Administradores que usen propuestas, les comprueba que el catálogo se pueda leer,
  que `versionCatalogo` suba, que las etiquetas usadas existan y que los paquetes lleven dirección `https`,
  tamaño y hash.
- «Que se pueda leer» es que lo lea **el parcheador**, no solo que sea JSON (`robot/lector_app.py` copia su
  modelo): UTF-8 estricto, sin caracteres partidos (un `\ud800` suelto), sin claves repetidas, cada campo con el
  tipo que espera la app y `esquema` 1. `versionCatalogo` sube como mucho 1000 de una vez y nunca pasa de
  1 073 741 823: un catálogo ilegible o un número que no cabe en el parcheador dejaría a todos sin catálogos nuevos.
  Si `main` ya tuviera un número fuera de ese rango, o un `catalogo.json` que no se puede leer, solo el Dueño
  toca el catálogo hasta arreglarlo, y la versión como mucho a 536 870 912 (el número de rescate).
- Un borrador (*draft*) se comprueba pero no se publica hasta marcarlo como listo.
- Los Colaboradores no pueden crear ramas aquí: proponen desde una copia propia del repositorio (*fork*).
  Los Editores sí pueden crear ramas (necesitan escritura para subir paquetes a las Releases).
- Cuenta el rol más bajo entre quien abrió la propuesta y quien subió el último cambio.
- Fuera de `catalogo/` **todo es del Propietario** (la raíz, `README.md`, `pruebas/`…): el robot y sus pruebas
  se ejecutan con este repositorio como carpeta de trabajo, y un `venv.py` o un `unittest.py` en la raíz podría
  ejecutarse con su permiso de escritura. Por eso, además, todo `python -m` del robot va con `-I`.
- `normas/`, `robot/` y `.github/` **solo los cambia el Propietario**, ni siquiera los Administradores: son
  las normas generales y lo que las hace cumplir. Si un Administrador pudiera cambiar el robot o sus flujos
  de trabajo, podría quitar cualquier regla. Quién es el Propietario lo dice
  [`normas/propietario.json`](normas/propietario.json) (ver «Archivos prohibidos»).

### Archivos prohibidos (protección anticopia)

Esta herramienta es para traducciones de juegos que la gente ya tiene, **no para distribuir cracks**. Por
eso ningún parche puede modificar ni añadir archivos de protección anticopia (DRM), las bibliotecas de las
tiendas que comprueban que el juego es tuyo (Steam, GOG Galaxy, Epic, Ubisoft Connect) ni los archivos
típicos de los cracks y emuladores de Steam.

Hay **dos listas** y cuentan las dos a la vez:

| Lista | Dónde está | Para qué parches | Quién la cambia |
|---|---|---|---|
| **General** | [`normas/archivos-prohibidos.json`](normas/archivos-prohibidos.json) | Todos. | Solo el **Propietario**. El robot la lee siempre de `main`. |
| **Del grupo** | `grupo.archivosProhibidos` en el catálogo (la ficha del grupo) | Los de este catálogo, que son los del grupo. | Quien puede cambiar la ficha del grupo: Administradores y Propietario. |

- Las dos tienen el mismo formato: una lista de `{ "patron": "…", "motivo": "…" }`. Por ejemplo:
  ```json
  "grupo": { "nombre": "Ornizen", "archivosProhibidos": [ { "patron": "*.sig", "motivo": "Firma de los datos del juego." } ] }
  ```
- La del grupo **solo añade**. No hay forma de escribir una excepción, así que nunca quita ni se salta nada
  de la general. Si un grupo quita una entrada suya, el cambio vale a partir de la propuesta siguiente:
  en la misma propuesta todavía cuenta la lista que había en `main`.
- El aviso dice de qué lista viene el bloqueo: «general» o «del grupo X». Si un archivo está en las
  dos, dice «general».
- El Propietario es el *owner* de la organización. El robot no puede distinguirlo de un Administrador (los
  dos tienen nivel *admin*), así que su cuenta está escrita en [`normas/propietario.json`](normas/propietario.json).
  Todo lo que hay en `normas/` lo cambia solo el Propietario, también ese archivo. Si cambia la cuenta del
  Propietario, hay que cambiarla allí.
- Desde la fase A de canales, la lista propia del canal oficial es `archivos` de
  [`canales/ornizen/lista-negra.json`](canales/ornizen/lista-negra.json), con la misma regla: solo añade, y cuentan la
  de `main` y la de la propuesta a la vez.
- Cómo se escriben los patrones (sin distinguir mayúsculas; `*` vale por cualquier cosa):
  - `steam_api64.dll` o `uplay_r1_loader*.dll`: el **nombre del archivo**, en cualquier carpeta del juego;
  - `steam_settings/` (con barra al final): **cualquier archivo dentro de una carpeta** con ese nombre;
  - `bin/*.sig` (con una barra en medio): la **ruta entera** desde la carpeta del juego.
- **No hay excepciones por rol**: la regla vale también para Administradores y Propietario. Si el robot
  la aplica, la propuesta no se publica. El mensaje es: «Este parche toca un archivo protegido (X). Los
  parches no pueden modificar archivos de protección anticopia.»
- Qué mira el robot:
  1. las rutas de `huellasParcheadas` del catálogo (lo que dice cada versión que deja en el juego);
  2. **cada paquete nuevo** que aparece en el catálogo (en `parche.paquetes` o en el historial de
     versiones): lo descarga, comprueba que su tamaño y su hash BLAKE3 son los del catálogo (los mismos que
     exige el parcheador antes de instalarlo) y lee las rutas de su `manifiesto.json`, que es lo que
     escribe de verdad el parcheador. Nunca ejecuta nada del paquete. Si no puede descargarlo o no
     coincide, rechaza la propuesta: sin revisarlo no se puede saber qué toca. Por eso **el `.zip` tiene
     que estar ya subido a la Release** antes de proponer el cambio del catálogo.
  3. Los paquetes que ya estaban publicados no se vuelven a descargar.
- La huella del juego **original** (`huella` de cada edición) sí puede llevar estos archivos: describe el
  juego tal como se compra, no lo que cambia el parche.
- Para BLAKE3 el robot instala el paquete `blake3` de PyPI con la versión y el hash fijados en
  [`robot/requisitos.txt`](robot/requisitos.txt). Es lo único que instala de fuera.

Límites que conviene conocer:

- El robot sabe el rol por el **nivel de acceso** de cada cuenta en este repositorio, que es lo único que
  puede consultar sin una clave propia. Por eso cada equipo tiene un nivel distinto: no hay que cambiarlos.
- Un Editor tiene escritura, y con escritura una persona con conocimientos técnicos y mala intención
  podría saltarse la comprobación (por ejemplo, subiendo a una rama una automatización que la dé por
  buena). El robot evita errores y excesos, pero **el rol de Editor es para gente de confianza**. Todo
  queda en el historial con su autor y se puede deshacer. Un Colaborador no tiene esa posibilidad.
- Las reglas se prueban con `python -m unittest discover -s robot/pruebas`.
- La protección de `main` no se aplica a los Administradores (*enforce admins* desactivado): un
  Administrador puede subir directamente a `main` o publicar una propuesta sin esperar al robot, y así se
  saltaría también la lista de archivos prohibidos. La regla es la misma para todos; el robot solo la hace
  cumplir en las propuestas.

Preparado para más adelante (sin hacer): que cada juego tenga su líder y su equipo. Las reglas ya preguntan
el rol «en este juego»; bastará con que el robot lea los permisos de un archivo `equipo.json` (está
indicado dónde, en `leer_equipo` de `robot/permisos.py`).

### Topes de largo

Lo que escribe el equipo tiene tope, el mismo que pone el parcheador en cada campo. El robot lo comprueba para
cualquier rol, también Administradores y Propietario:

| Texto | Máximo |
|---|---|
| Sinopsis de un juego (`sinopsis`) | 4000 caracteres |
| Novedades de una versión (`notas` de `parche` y de `versiones`) | 4000 caracteres |
| Nota de una edición (`notaEdicion`) | 1000 caracteres |
| Versión de un parche (`version`) | 40 caracteres |

Solo se mira lo que la propuesta escribe o cambia: un texto largo que ya estaba publicado no bloquea las
propuestas que no lo tocan. Se cuenta sin los espacios de los lados.

### Archivos ignorados de una edición

Cada edición puede llevar `ignorar`: una lista de patrones, al estilo de un `.gitignore`, con los archivos de
la carpeta del juego que **no cuentan para reconocer la edición** (configuración, caché: lo que el juego o el
usuario cambian). No entran en la `huella` y el parcheador no los mira al detectar.

```json
{ "id": "steam", "ignorar": ["config.ini", "UserData/**"], "ignorados": { "archivos": 3, "bytes": 90 } }
```

La lista se escribe en el parcheador (Equipo → Registrar edición), que tiene la carpeta delante y enseña
cuánto deja fuera. Tiene límites, para que nadie deje la huella en «todo ignorado menos el `.exe`», y el
robot los vuelve a comprobar para cualquier rol, también Administradores y Propietario:

- **Patrones prohibidos**: los que valen para cualquier archivo (`*`, `**`, `**/*`, `*.*`, `*/*`), los vacíos,
  los que salen de la carpeta (`..`, rutas absolutas) y los de ejecutables (`.exe`, `.dll`).
- Como mucho **50 patrones** de 200 caracteres.
- **Nunca pueden ignorar un archivo que el parche modifica**: ni los de `huellasParcheadas` ni, en un paquete
  nuevo, los de su manifiesto.
- Lo ignorado **no puede seguir en la `huella`**.
- En la huella tiene que quedar **al menos el 80 % del tamaño y el 70 % de los archivos**. Como el robot no
  ve la carpeta del juego, lo comprueba con `ignorados` (cuántos archivos y bytes deja fuera la lista), que
  escribe el parcheador. Sin `ignorados` la lista no se acepta.

Lo que el robot no puede comprobar y sí hace el parcheador, con la carpeta delante: que un patrón solo no pase
del 10 % del tamaño ni del 20 % de los archivos, y que no se ignoren los 10 archivos más grandes.

## Archivos sueltos (fase B de los canales)

Cada campo del catálogo de antes va a un solo archivo (`robot/particion.py`; partir y volver a juntar da el mismo
catálogo):

| Archivo | Qué lleva |
|---|---|
| `juegos/<j>/juego.json` | `id`, `titulo`, `tituloCorto`, `tituloOriginal`, `relacionado`, `sinopsis`, `imagenes`, `deteccion`; además `estado` central (`activo`, `retirado`, `bloqueado`), `alta` y `ediciones` (los ids, en orden). |
| `juegos/<j>/ediciones/<e>.json` | `id`, `nombre`, `grupo`, `huella`, `ignorar`, `ignorados`, `lanzar`, `tiendas`, `restricciones`, `avisoRestricciones`, `imagenes`; además `alta`. |
| `canales/<c>/parches/<j>.json` | `juego`, `habilitado`, `disponibilidad`, `pruebas`, `orden`, `etiquetas`, `estado`, `progreso`, `creditos`, `opciones`, `parche` y, por edición (`ediciones: [{id, …}]`), `notaEdicion`, `disponibilidad`, `pruebas`, `huellasParcheadas`, `estado`, `progreso`, `parche`, `versiones`, `etiquetas`, `contenido`. Puede llevar `titulo` y `sinopsis` propios, que van por encima de los del juego. |
| `normas/etiquetas.json` | Las etiquetas globales (solo el Dueño). |
| `programa/parcheador.json` | El bloque `launcher` y el `grupo` del catálogo de antes. Solo el Dueño, salvo el `grupo`, que hasta la fase D sigue cambiándolo un Administrador del canal. |

Lo que comprueba el robot además de las reglas de siempre (`robot/sueltos.py`):

- **Forma.** Solo esas rutas, con ids de letras, números, `.`, `_` y `-`. Solo claves conocidas, `esquema: 1` y JSON
  estricto. Un juego hasta 256 KB, una edición o un parche hasta 4 MB.
- **`alta`.** La pone quien propone: `{"canal", "cuenta", "fecha"}`, con su id, la fecha de hoy (UTC, con un día de
  margen) y un canal donde es Editor o más. En la fase B, un juego nuevo solo lo da de alta el Dueño del programa
  (PROGRAMA › Juegos); los canales verificados se suman con la fase D. Después no cambia, salvo el Dueño. La migración se reconoce por `programa/parcheador.json` en `main`. Los juegos migrados llevan
  `{"canal": "ornizen", "cuenta": null, "fecha": null}`.
- **El `estado` central de un juego** y **la `huella` de una edición publicada** solo los cambia el Dueño. Un juego
  actualizado es otra edición.
- **`versiones` solo crece.** Una versión no se borra ni se le cambia la versión, la fecha, el autor o el paquete.
  Retirarla (`estado`, `motivo`, `motivoPublico`, `fechaRetirada`) y editar sus `notas` sí se puede. Por lo
  mismo, un parche con versiones publicadas no se borra (salvo el Dueño).
- **Juegos fuera del catálogo.** Los juegos sin parche del canal y los retirados o bloqueados no entran en el
  `catalogo.json` de las ≤0.2.x, pero el robot juzga los roles con un catálogo que los lleva todos. Los archivos de
  un juego retirado o bloqueado solo los cambia el Dueño. Quitar un juego de `juegos/` es del Dueño; añadir o quitar
  el parche de un juego en el canal, de un Administrador o más.
- **Coherencia.**
  - Cada edición de la lista de un juego tiene su archivo, y al revés.
  - Cada parche apunta a un juego que existe.
  - Los paquetes nuevos están en las Releases de los repositorios del canal (`canal.json` → `paquetes`).
  - Por ahora solo publica parches el canal oficial.

El trabajo `publicar` (`robot/publicar.py`) corre tras cada fusión del robot y en `publicar.yml`: en cada subida
directa a `main`, a mano y una vez al día. Hace dos cosas:

- **Regenera el catálogo** si lo que dicen los archivos ha cambiado, y con él `catalogo/canales.json` (los dos con
  la misma `versionCatalogo`; si solo cambian los canales, el catálogo sube de versión igual). Un canal de la lista
  negra general de canales sale `bloqueado`. Lo deja en la rama `robot/catalogo` y abre su propuesta. Como las propuestas que abre GitHub Actions no lanzan el robot, el propio trabajo marca `permisos` en
  verde en ese commit: su contenido sale entero de `main`. Después la fusiona.
- **Apunta el Historial global** en la misma propuesta: al fusionar una solicitud de juego, edición o ficha central,
  el robot pone como mensaje del commit una línea `Historial-central: {…}` (canal, cuenta, tipo, juego, propuesta).
  El título y el mensaje de **todas** sus fusiones los pone el robot, nunca los de la propuesta ni los de sus commits.
  `publicar` busca esas líneas en `main` y, antes de aceptar una, pregunta a GitHub por la propuesta: tiene que estar
  fusionada justo en ese commit y ser de esa cuenta (id y nombre); si no, no sale y se avisa. Mira qué cambió cada
  commit en `juegos/<juego>/` (un juego o una ficha sin cambios no sale) y añade la fila a
  `historial/central/<AAAA-MM>.json`. Solo mira los commits posteriores a la fila más nueva que ya está en `main`
  (lo recortado no vuelve a entrar), pregunta como mucho 50 propuestas por pasada y, si GitHub no contesta, sigue en
  la siguiente. Un mes solo se escribe si cambian sus bytes. Si solo hay filas nuevas, la propuesta se llama
  «Historial global del programa» y el catálogo no sube de versión.
- **Escribe la rama `publicado`**, un único commit sin historia. En los trozos, `xx` son los dos primeros caracteres
  hexadecimales del SHA-256 del id (del juego o del canal): 256 trozos como mucho.
  - `indice.json` (esquema 1): `generado`, `main`, `versionCatalogo`, `launcher`, `grupo` (el de
    `programa/parcheador.json`, o `null`) y `trozos`, con el `sha256:` de cada trozo. Las 0.2.x ignoran los
    trozos que no conocen.
  - `programa/juegos/<xx>.json`: el índice por juego de Programa › Juegos originales (Modo equipo).
  - `juegos/<xx>.json` (para la app 0.3.0): cada juego con al menos un parche de un canal que no está bloqueado,
    con su `estado` central (también los retirados y bloqueados) y un parche por canal: `canal`, `detalle` (el
    `sha256:` de su archivo de detalle) y `juego`, el juego de esquema 1 de ese canal sin `huella`,
    `huellasParcheadas` ni `versiones`.
  - `detalle/<juego>/<canal>.json`: `{"esquema":1,"canal":…,"juego":…}`, el juego de ese canal entero.
  - `canales/<xx>.json`: todos los canales (también los retirados y bloqueados) con `id`, `nombre`, `descripcion`,
    `verificado`, `adultos`, `estado`, `oculto`, `contacto`, `logo` (`{ruta, tamano, hash}` o `null`) y
    `paquetes` (los repositorios de paquetes del canal, la lista blanca de descargas de la app). Un canal de
    `normas/lista-negra/canales.json` sale `bloqueado`.
  - `miembros/<xx>.json` (fase D; `xx` sale del SHA-256 del id de la cuenta en decimal): por cada cuenta, sus
    canales `activo` y `retirado` con `rol`, `estado` e `invitadoPor` (los invitados). No salen los canales
    bloqueados ni las cuentas vetadas (en la lista negra general o en la del canal). Es para enseñar en Modo equipo:
    el robot sigue mirando el rol en `main` en cada propuesta.
  - `buscar-canales.json` (fase D): el directorio, todos los canales menos los ocultos, con `id`, `nombre`,
    `verificado`, `estado`, `adultos` y `parches` (cuántos juegos tienen parche publicado de ese canal).
  - `retirados.json` (fase D): `{"esquema":1,"juegos":[{id, estado}],"canales":[{id, estado}]}`, los juegos (por su
    estado central) y los canales `retirado` o `bloqueado`, para quien los tiene instalados. Las ediciones no tienen
    estado propio. Si la lista negra de canales de `main` no se puede leer, no se publica nada.
  - `logos/<canal>.<png|webp|jpg>`: el logo de cada canal, si pesa 512 KB o menos y es PNG, WebP o JPEG de verdad
    (se mira el contenido); si no, el canal sale con `logo: null`.
  - `etiquetas.json`: `{"esquema":1,"etiquetas":[…]}`, las de `normas/etiquetas.json`.
  - Para la ficha de cada canal (app 0.4.3), cada entrada de `canales/<xx>.json` lleva además `creado` (de
    `canal.json`), `ficha` (lo de `ficha.json` sin `esquema`, o null si no hay o no vale entera; un `destacado` que
    no es un juego con parche publicado de ese canal sale null), `equipo` (los miembros activos, sin invitados ni
    vetados, del rol más alto al más bajo y luego por cuenta, como mucho 100) y `miembrosActivos` (cuántos son).
    Nada de esto va a `catalogo/canales.json`.

  Todo sale de `main`, en JSON compacto y con las listas ordenadas: publicar dos veces lo mismo da los mismos bytes.
  Lo dañado de un juego o de un canal (un archivo que no se lee, un parche que no se junta, un `canal.json` con
  otro `id` o un estado desconocido) no entra, y no tumba el resto. Los parches de un canal sin `canal.json`
  válido tampoco entran.

Si algo no se puede publicar (archivos que no se juntan, un catálogo que la app no leería, un archivo de más de
8 MB), para y lo dice en el resumen del trabajo. `main` se queda como estaba.

## Identidad de un canal y cambio de @

**La identidad de un canal es su `uid`, no su @.** El @ (`id`, el nombre de su carpeta) se puede cambiar y, pasado
un tiempo, lo puede tomar otro canal; el `uid` no cambia nunca y no se repite.

- **`uid` en `canal.json`**: `c-` y 12 hexadecimales en minúscula (`c-0123456789ab`). Lo genera el parcheador al
  pedir el canal y el robot lo comprueba: la forma, que no sea el de otro canal y que no haya sido nunca el `uid` de
  un `canal.json` de `main` (tampoco el de un canal que ya no existe: lo busca en el historial de git, en el campo
  `uid`; citarlo en una descripción no lo gasta). Un @ no puede llevar `-`, así que ningún @ tiene forma de `uid`.
  **Un canal nuevo sin `uid` se rechaza**, lo pida quien lo pida y también si lo crea el Dueño a mano.
- **Escrito tal cual, sin escapes JSON**: en todo `canal.json` que se añade o se cambia, el `uid` va como
  `"uid": "c-0123456789ab"`, sin escapes `\u…` ni en la clave ni en el valor (dirían lo mismo al leerlo, pero el
  robot busca los `uid` ya usados por su texto, con `git log -G<uid>`, y no los encontraría). Si no, la propuesta se
  rechaza, sea de quien sea (también del Dueño). Los escapes en otros campos no importan.
- **Canales de antes de los `uid`**: no lo llevan escrito y su `uid` es su @. Si cambian de @, la propuesta lo
  escribe (`"uid": "<@ viejo>"`) y desde entonces va escrito.
- **Nadie lo cambia, tampoco el Dueño**: el `uid` de un canal que existe no cambia en ninguna propuesta (lo único
  que puede hacer el Dueño a mano es escribir el que ya tenía), y no puede haber dos canales con el mismo. En un
  cambio de @ tiene que ir escrito y ser el de siempre.
- `catalogo/canales.json` publica siempre `uid` en cada fila. Si en `main` hubiera dos canales con el mismo (solo
  con un arreglo a mano), no entra ninguno de los dos y el trabajo `publicar` avisa.
- **Lo que el Dueño no puede arreglar sin cambiar la identidad de un canal** (a propósito: no hay vía para ello):
  - **Deshacer el borrado de un canal.** Volver a crear `canales/<@>/canal.json` es crear un canal nuevo: su `uid`
    de antes ya está usado y no se acepta, así que lleva uno sin estrenar y para la app es otro canal (sale con
    `arrobaReusada`). Lo que había instalado del canal borrado no pasa al nuevo. Antes de borrar un canal, mejor
    dejarlo `retirado` o `bloqueado`.
  - **Arreglar un `canal.json` ilegible de un canal con `uid` `c-…`.** De un archivo que no se puede leer no se
    sabe el `uid`, y entonces cuenta su @: el arreglo solo se acepta sin `uid` o con `uid` igual a su @, no con el
    `c-…` que tenía. El canal sigue, pero con otra identidad (su @) para la app y para lo que le apuntaba por `uid`
    (solicitudes, altas de juegos). Mientras está ilegible, no sale en `catalogo/canales.json`, que lleva
    `anterioresIncompletos`. Un `canal.json` ilegible solo puede llegar a `main` por fuera del robot.

**Lo instalado de antes de los `uid`** (dos marcas de `catalogo/canales.json`, booleanos `true`; si no tocan, no
van, y ausente es `false`). La app, al pasar a su `uid` lo que se instaló cuando los canales se identificaban por su
@, no puede dárselo al canal que hoy tiene ese @ si antes fue de otro:

- **`arrobaReusada: true`** en la fila de un canal cuyo @ ya existió en `main` antes de él: su
  `canales/<@>/canal.json` se ha añadido a `main` más de una vez según el historial de git (alguien tomó un @
  dejado, o el Dueño borró un canal y otro pidió ese @). No distingue al canal que vuelve a su propio @
  (A → B → A): la app busca antes por `uid`. Sin historial seguro (un clon superficial, git falla, o el historial no
  dice cuándo se añadió ese `canal.json`), la llevan todas las filas: ante la duda, la app no migra a ese canal.
  Son 21 bytes por fila; va también cuando se quitan los `idAnteriores` por tamaño.
- **`anterioresIncompletos: true`** en la raíz cuando la app no puede fiarse de ver ahí todos los @ dejados: se
  escribió sin `idAnteriores` ni `redirige` porque no cabían en 4 MB; o algún `canales/<c>/canal.json` de `main` no
  sale como fila (no se puede leer, no vale, su `estado` no se conoce, repite el `uid` de otro, su carpeta no vale
  como @, pasa de su tope, no es un archivo normal…); o no se ha podido leer el historial de `main`. Con ella la app
  no migra nada: espera. El trabajo `publicar` avisa con el motivo (y con los primeros canales que faltan). Son 29
  bytes, una vez. Si solo cambia esta marca, `canales.json` se reescribe igual (con el catálogo, que sube de
  versión).

**Cambio de @** (`robot/cambio_arroba.py`). Lo hace el Propietario del canal (o el Dueño), como mucho una vez cada
30 días. La propuesta mueve la carpeta entera (`canales/<viejo>/` → `canales/<nuevo>/`, byte a byte) y en
`canal.json` solo cambian `id`, `uid` (si no iba escrito) e `idAnteriores`, con una fila más al final:
`{ "id": "<viejo>" }`.

- **No hay otro camino, tampoco para el Dueño.** Una propuesta que quita un canal y crea otro (mezclada con otros
  cambios, con más carpetas, a medias…) se rechaza: o es un cambio de @ con su forma exacta y cumple todas sus reglas
  (versión mínima, 24 h, `uid` de siempre, `idAnteriores`, canal activo, carpeta nueva libre…), o no pasa. Hacerlo
  en dos pasos (borrar el canal y crearlo después en otro @) tampoco sirve: un canal nuevo necesita un `uid` sin
  estrenar. El Dueño solo está exento del límite de 30 días.
- **La carpeta nueva tiene que estar libre del todo**: `canales/<nuevo>/` no puede existir en `main` con nada
  dentro, aunque no tenga `canal.json`.
- **Las fechas las pone el robot.** El día y la hora de un cambio son los de su fusión en `main`: salen del
  historial de git (cuándo se añadió `canales/<nuevo>/canal.json`), no de la propuesta. La fila nueva no lleva
  `hasta`; si lo trae (o `desde`), basta con que sea una fecha: no se mira. Ninguna propuesta falla por cruzar la
  medianoche. El límite de 30 días se cuenta al segundo desde la fusión del cambio anterior, tenga el canal el @ que
  tenga.
- **El @ viejo queda bloqueado 24 horas** desde la fusión, para todos (también para el Dueño); después queda libre
  para cualquiera. Mientras está bloqueado, tampoco vale un @ que se confunda con él. Vale para las tres formas de
  llegar a un @: un cambio de @, una solicitud de canal nuevo y un canal que el Dueño crea a mano (hasta las 24 h
  en punto no se añade ni se cambia nada en `canales/<@ dejado>/`). Sin el historial de `main` no se sabe cuándo se
  dejó: bloqueado.
- **`ultimoCambio`** en `catalogo/canales.json`: el instante UTC (`aaaa-mm-ddThh:mm:ssZ`) de la fusión del último
  cambio de @ del canal, el mismo con que el robot mide los 30 días. Sale aunque otro canal haya tomado ya el @ que
  dejó (y aunque `redirige` ya no lo lleve). Un canal que nunca ha cambiado no lo lleva.
- **`redirige`** en `catalogo/canales.json`: los @ que el canal dejó en los últimos 90 días (como mucho 4), con
  `cambio` (el instante UTC de la fusión) y `hasta` (su día). Sirve para mostrar o buscar el canal por su @ viejo. Si
  otro canal toma ese @, gana el canal y deja de redirigir; si dos canales lo han dejado, redirige al último que lo
  tuvo. `idAnteriores` (solo los @) se publica siempre.
- **Nada depende del `canales.json` anterior**: ni los `uid` ni las horas se leen de él. Si no se puede leer, no se
  reinicia nada.
- **Cerrado hasta la 0.4.4**: mientras `launcher.versionMinima` de `programa/parcheador.json` de `main` sea anterior
  a la `0.4.4` (o falte, esté vacía o no se pueda leer), el robot rechaza todo cambio de @, también del Dueño. Las
  versiones anteriores identifican los canales por su @ y confundirían al canal que tomara un @ dejado con el que lo
  dejó.
- **Lo que se refiere a un canal lo hace por su `uid`**: las solicitudes de verificación y de etiqueta
  (`solicitudes/…`) y el `alta` de un juego o una edición llevan `uid` junto a `canal`, y el robot comprueba que sea
  el del canal (solo se puede omitir si es igual que su @, como en los canales que nunca han cambiado). Las de antes
  de los `uid` no lo llevan y son del canal cuyo `uid` es ese @. Así el canal que toma un @ dejado no hereda las
  solicitudes pendientes, las resueltas ni los juegos «dados de alta por» del anterior, y el que cambia de @ no los
  pierde. La línea `Historial-central` del commit lleva también el `uid`. Un canal con una solicitud sin resolver no
  cambia de @.

## Solicitudes (fase D de los canales)

Lo que alguien no puede hacer directamente lo pide con una propuesta normal que lleva el cambio pedido, y va sola
(si toca algo más, se rechaza). Reglas en `robot/solicitudes.py`.

- **Canal nuevo**: solo `canales/<c>/canal.json` y `canales/<c>/miembros.json` de un @ que no existe ni existió, con
  quien propone como único miembro, Propietario activo, con el nombre actual de su cuenta. La cuenta tiene al menos
  30 días y como mucho 3 solicitudes de canal abiertas; el @ y el nombre no se parecen a otro canal, a uno bloqueado
  ni a un nombre reservado; el canal empieza `activo`, sin ocultar, sin verificar, creado hoy y con las normas
  vigentes aceptadas. Si todo está bien, el robot le pone la etiqueta `solicitud:canal`, deja la comprobación en
  verde y **no** la publica: la publica cuando el Dueño del programa pone la etiqueta `aprobada`, solo en esa
  ejecución y con el commit de ese momento. Si `aprobada` la pone otra cuenta, el robot la quita; si después se sube
  otro cambio, la `aprobada` de antes se quita y hay que volver a ponerla.
- **Verificación**: `solicitudes/verificacion/<c>.json` (`esquema`, `canal`, `motivo`, `pedidaPor`, `fecha`), que
  sube el Propietario del canal. Hacen falta una versión pública, 2 miembros activos, un enlace de contacto y ninguna
  versión retirada en los últimos 90 días con un paquete en la lista negra. Si cumple, se publica sola; el Dueño la
  resuelve luego con su propia propuesta (`verificacion` en `canal.json`; `estado`, `respuesta` y `resuelta` en la
  solicitud).
- **Juego nuevo, edición nueva y cambio en la ficha central** (`solicitud:juego`, `solicitud:edicion`,
  `solicitud:central`): una propuesta que solo toca `juegos/<j>/` y sus imágenes en `catalogo/juegos/<j>/`, sin
  borrar nada (el parche del canal, aparte, cuando el juego esté). La envía un Administrador o un Propietario del
  canal, que sale de `alta.canal` de los archivos nuevos o, en la ficha central, de la marca `<!-- canal: <c> -->` del
  cuerpo de la propuesta (si están las dos, tienen que coincidir; en la ficha central el canal tiene que tener parche
  del juego en `main`). El canal tiene que existir en `main`, activo y sin bloquear. Si está **verificado** en `main`,
  se publica sola; si no, etiqueta y `aprobada`, como el canal nuevo, con un tope de 10 abiertas entre las tres por
  cuenta. Una edición nueva solo añade la edición: sus archivos y, en `juego.json`, su id al final de `ediciones`; si
  además cambia la ficha, una edición que ya estaba o una imagen, se juzga como cambio en la ficha central (pide
  parche del juego). Un juego nuevo no puede llevar el mismo id de Steam o de GOG que otro, ni una ficha central o
  edición nueva añadirlo (`123`, `"0123"`, `"+123"` y `123.0` son el mismo id). Las ediciones y la ficha del canal
  oficial siguen con las reglas por campo de siempre (un Editor del oficial registra ediciones).
- **Etiqueta global**: `solicitudes/etiquetas/<n>.json` (`esquema`, `canal`, `nombre` ≤ 24, `paraQue` ≤ 300,
  `pedidaPor`, `fecha`), con `<n>` el nombre en minúsculas, sin acentos y con `-` (`solicitudes.nombre_de_archivo`).
  La sube un Administrador o un Propietario del canal, solo si no existe ya ese archivo ni una etiqueta (ni otra pedida)
  con ese nombre (sin contar espacios ni guiones: «Hen tai» es «Hentai»), si el nombre no se parece a uno reservado
  (como los canales: «Orniz…» es del Dueño) y con como mucho 10 pendientes (sin `estado`) por canal. Se publica sola; el Dueño la resuelve con su propia
  propuesta (crea la etiqueta en `normas/etiquetas.json` y pone `estado`, `respuesta` y `resuelta`).
- **Rechazar** una solicitud que espera: la app comenta con `<!-- rechazo -->` y la cierra. El robot no lo lee.

## Contenido de pruebas

Los juegos, ediciones y versiones marcados con `"pruebas": true` **no los ve el público**: el parcheador
los quita al cargar el catálogo. Solo los ve el equipo. Mientras el parcheador no tenga inicio de sesión,
el equipo lo abre con el argumento `--equipo`:

```
ParcheadorCentralRance.exe --equipo
```

Ojo: `pruebas` solo **oculta**, no protege. Este repositorio es público y cualquiera puede leer el catálogo
y descargar los paquetes de las Releases. No pongas en pruebas nada que no pueda verse.

### El «Juego de prueba»

Es un juego inventado (id `prueba`) para comprobar el parcheador de verdad sin tocar ningún juego real.
Para usarlo:

1. Descarga `juego-de-prueba-original.zip` de la Release [`prueba-0.1.0`](../../releases/tag/prueba-0.1.0)
   y descomprímelo donde quieras.
2. Abre el parcheador con `--equipo`, entra en «Juego de prueba» y añade esa carpeta.
3. Instala el parche, comprueba que `Datos/textos.dat` pasa a estar en español y que aparece
   `Fuentes/fuente-de-prueba.ttf`, y quítalo para ver que todo vuelve a como estaba.

«Jugar» no funciona con él: `JuegoDePrueba.exe` es un archivo de texto, no un programa.

Las carpetas se generan con [`pruebas/crear-juego-prueba.py`](pruebas/crear-juego-prueba.py) y salen
siempre idénticas, así que el paquete se puede volver a crear en cualquier equipo.
