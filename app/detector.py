import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CSV = BASE / "mi_radar_musical.csv"
DATOS = BASE / "lanzamientos.json"
ULTIMA_CONSULTA = 0
BIBLIOTECA = Path(__file__).resolve().parent / "mi_musica.json"
_titulos_cache = None

# Si MusicBrainz deja de responder, cada artista falla tras ~30 s y la
# actualización entera puede superar el límite de 6 horas de GitHub.
FALLOS_SEGUIDOS_PARA_PAUSAR = 8
PAUSA_TRAS_FALLOS = 10 * 60
PAUSAS_MAXIMAS = 3


def _norm(texto):
    t = unicodedata.normalize("NFKD", str(texto or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join("".join(c.lower() if c.isalnum() else " " for c in t).split())


def _variantes_titulo(titulo):
    """Título normalizado y, además, sin lo que va entre paréntesis/corchetes ni tras « - »."""
    base = str(titulo or "")
    sin = base
    for abre, cierra in (("(", ")"), ("[", "]")):
        while abre in sin and cierra in sin[sin.index(abre):]:
            i = sin.index(abre)
            j = sin.index(cierra, i)
            sin = sin[:i] + " " + sin[j + 1:]
    sin = sin.split(" - ")[0]
    return {v for v in (_norm(base), _norm(sin)) if v}


def titulos_de_biblioteca(nombre):
    """Títulos que tienes de este artista en Mi música (vacío si no está)."""
    global _titulos_cache
    if _titulos_cache is None:
        _titulos_cache = {}
        try:
            for pista in json.loads(BIBLIOTECA.read_text(encoding="utf-8")):
                artista = _norm(pista.get("artista"))
                if artista:
                    _titulos_cache.setdefault(artista, set()).update(_variantes_titulo(pista.get("titulo")))
        except (OSError, ValueError, AttributeError):
            pass
    return _titulos_cache.get(_norm(nombre), set())


def consultar(url):
    global ULTIMA_CONSULTA

    for intento in range(5):
        espera = 1.1 - (time.time() - ULTIMA_CONSULTA)
        if espera > 0:
            time.sleep(espera)

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "MiRadarMusical/0.1 (app local)"}
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as respuesta:
                resultado = json.load(respuesta)
            ULTIMA_CONSULTA = time.time()
            return resultado

        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or intento == 4:
                raise
            pausa = 5 * (2 ** intento)
            print(f"  Error HTTP {e.code}; reintento en {pausa} segundos...", flush=True)
            time.sleep(pausa)

        except urllib.error.URLError:
            if intento == 4:
                raise
            pausa = 5 * (2 ** intento)
            print(f"  Error de conexion; reintento en {pausa} segundos...", flush=True)
            time.sleep(pausa)

    raise RuntimeError("No se pudo completar la consulta tras varios intentos")


def buscar_artista(nombre):
    url = "https://musicbrainz.org/ws/2/artist/?" + urllib.parse.urlencode({
        "query": "artist:" + nombre, "fmt": "json", "limit": 10
    })
    resultados = consultar(url).get("artists", [])
    coincidencias = [
        a for a in resultados
        if a["name"].casefold() == nombre.casefold()
    ]
    if not coincidencias:
        print("No hay coincidencia exacta en MusicBrainz:", nombre)
        return None
    if len(coincidencias) > 1:
        titulos = titulos_de_biblioteca(nombre)
        if titulos:
            elegido = elegir_artista_musicbrainz(coincidencias[:4], titulos)
            if elegido:
                return elegido
    return coincidencias[0]


def elegir_artista_musicbrainz(candidatos, titulos):
    """Entre artistas con el mismo nombre, el que tiene canciones que tú ya tienes."""
    mejor, puntos = None, 0
    for candidato in candidatos:
        try:
            url = "https://musicbrainz.org/ws/2/recording/?" + urllib.parse.urlencode({
                "artist": candidato["id"], "fmt": "json", "limit": 100
            })
            grabaciones = consultar(url).get("recordings", [])
        except Exception as error:
            print("  Aviso: no se pudo comprobar un artista homónimo:", error, flush=True)
            continue
        propios = set()
        for grabacion in grabaciones:
            propios |= _variantes_titulo(grabacion.get("title"))
        coincidencias = len(propios & titulos)
        if coincidencias > puntos:
            mejor, puntos = candidato, coincidencias
    if mejor:
        print(f"  Varios artistas llamados igual: se elige el que coincide con tu música ({puntos} canciones).", flush=True)
    return mejor


def publicaciones(artista):
    todas = []
    offset = 0

    while True:
        url = "https://musicbrainz.org/ws/2/release-group/?" + urllib.parse.urlencode({
            "artist": artista["id"],
            "fmt": "json",
            "limit": 100,
            "offset": offset
        })
        respuesta = consultar(url)
        grupos = respuesta.get("release-groups", [])

        if not grupos:
            break

        todas.extend(grupos)
        print(f"  Publicaciones recopiladas: {len(todas)}", flush=True)

        if len(grupos) < 100:
            break

        offset += len(grupos)

    return {
        g["id"]: {
            "titulo": g["title"],
            "fecha": g.get("first-release-date", ""),
            "tipo": g.get("primary-type", ""),
            "artista": artista["name"]
        }
        for g in todas
    }


def elegir_artista_apple(ids, titulos):
    """Entre varios artistas de Apple con el mismo nombre, el que tiene canciones que tú ya tienes."""
    mejor, puntos = None, 0
    for identificador in sorted(ids):
        url = "https://itunes.apple.com/lookup?" + urllib.parse.urlencode({
            "id": identificador, "entity": "song", "limit": 200, "country": "ES"
        })
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "MiRadarMusical/1.0"})
            with urllib.request.urlopen(peticion, timeout=12) as respuesta:
                resultados = json.loads(respuesta.read().decode("utf-8")).get("results", [])
        except Exception as error:
            print("  Aviso: no se pudo comprobar un artista homónimo de Apple:", error, flush=True)
            continue
        propios = set()
        for resultado in resultados:
            if resultado.get("wrapperType") == "track":
                propios |= _variantes_titulo(resultado.get("trackName"))
        coincidencias = len(propios & titulos)
        if coincidencias > puntos:
            mejor, puntos = identificador, coincidencias
        time.sleep(0.4)
    return mejor


def publicaciones_apple(artista):
    """Completa con singles/álbumes recientes de Apple cuando MusicBrainz va retrasado."""
    nombre = artista.get("name", "").strip()
    if not nombre:
        return {}

    url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({
        "term": nombre,
        "country": "ES",
        "entity": "album",
        "limit": 200,
    })
    try:
        peticion = urllib.request.Request(
            url, headers={"User-Agent": "MiRadarMusical/1.0"}
        )
        with urllib.request.urlopen(peticion, timeout=12) as respuesta:
            resultados = json.loads(respuesta.read().decode("utf-8")).get("results", [])
    except Exception as error:
        print("  Aviso: no se pudo consultar el catálogo complementario:", error, flush=True)
        return {}

    def normalizar(texto):
        return " ".join(str(texto or "").casefold().split())

    ids_apple = {
        resultado.get("artistId") for resultado in resultados
        if normalizar(resultado.get("artistName")) == normalizar(nombre) and resultado.get("artistId")
    }
    id_elegido = None
    if len(ids_apple) > 1:
        titulos = titulos_de_biblioteca(nombre)
        if titulos:
            id_elegido = elegir_artista_apple(ids_apple, titulos)
            if id_elegido is None:
                print("  Varios artistas con ese nombre en Apple y ninguno coincide con tu música: no se añade nada.", flush=True)
                return {}
            print("  Varios artistas con ese nombre en Apple: se usa el que coincide con tu música.", flush=True)

    encontrados = {}
    for resultado in resultados:
        artista_resultado = normalizar(resultado.get("artistName"))
        if artista_resultado != normalizar(nombre):
            continue
        if id_elegido is not None and resultado.get("artistId") != id_elegido:
            continue

        titulo = str(resultado.get("collectionName") or "").strip()
        fecha = str(resultado.get("releaseDate") or "")[:10]
        identificador = resultado.get("collectionId")
        if not titulo or not identificador:
            continue

        # Solo añadimos resultados de este año: la fuente principal sigue siendo MusicBrainz.
        if not fecha.startswith(time.strftime("%Y")):
            continue

        tipo = "Single" if "single" in titulo.casefold() or resultado.get("trackCount") == 1 else "Album"
        clave = "apple-" + str(identificador)
        encontrados[clave] = {
            "titulo": titulo,
            "fecha": fecha,
            "tipo": tipo,
            "artista": nombre,
            "imagen": resultado.get("artworkUrl100", ""),
            "fuente": "Apple Music",
        }
    return encontrados


def main():
    if len(sys.argv) < 2:
        print('Uso: detector.py --artist "ABBA"')
        print("     detector.py --all")
        print("     detector.py --batch INICIO CANTIDAD")
        return

    modo = sys.argv[1]

    if modo == "--artist":
        if len(sys.argv) < 3:
            print('Indica el nombre: --artist "ABBA"')
            return
        nombres = [sys.argv[2]]

    elif modo in ("--all", "--batch"):
        with CSV.open(encoding="utf-8-sig", newline="") as f:
            filas = list(csv.DictReader(f))

        nombres = [
            r["NombreOriginal"] for r in filas
            if r["Estado"].strip() == "Vigilancia activa"
        ]

        if modo == "--batch":
            if len(sys.argv) < 4:
                print("Uso: detector.py --batch INICIO CANTIDAD")
                return
            try:
                inicio_lote = int(sys.argv[2])
                cantidad = int(sys.argv[3])
            except ValueError:
                print("El inicio y la cantidad deben ser numeros enteros.")
                return
            if inicio_lote < 0 or cantidad < 1:
                print("El inicio debe ser 0 o mayor y la cantidad al menos 1.")
                return
            nombres = nombres[inicio_lote:inicio_lote + cantidad]
            if not nombres:
                print("No hay artistas en esa tanda.")
                return
    else:
        print("Modo desconocido:", modo)
        return

    if DATOS.exists():
        datos = json.loads(DATOS.read_text(encoding="utf-8"))
    else:
        datos = {}

    if modo == "--all":
        # Primero los artistas que llevan más tiempo sin consultarse: si una
        # actualización se corta antes de terminar, la siguiente sigue por ahí.
        ultima_por_nombre = {}
        for entrada in datos.values():
            consultado = entrada.get("nombre_consultado")
            if consultado:
                ultima_por_nombre[consultado] = max(
                    ultima_por_nombre.get(consultado, ""), entrada.get("ultima_consulta", "")
                )
        nombres.sort(key=lambda n: ultima_por_nombre.get(n, ""))

    # Tiempo máximo opcional (en minutos) para no superar el límite de GitHub.
    try:
        limite_minutos = float(os.environ.get("RADAR_LIMITE_MINUTOS", "0") or 0)
    except ValueError:
        limite_minutos = 0
    fin_previsto = time.time() + limite_minutos * 60 if limite_minutos > 0 else None

    total = len(nombres)
    fallos_seguidos = 0
    pausas = 0

    for i, nombre in enumerate(nombres, 1):
        if fin_previsto and time.time() > fin_previsto:
            print(
                f"\nAVISO: se alcanzó el tiempo máximo ({limite_minutos:g} min). "
                f"Quedan {total - i + 1} artistas para la próxima actualización.",
                flush=True,
            )
            break
        if fallos_seguidos >= FALLOS_SEGUIDOS_PARA_PAUSAR:
            if pausas >= PAUSAS_MAXIMAS:
                print(
                    "\nAVISO: MusicBrainz sigue sin responder. Se guarda lo consultado "
                    f"y quedan {total - i + 1} artistas para la próxima actualización.",
                    flush=True,
                )
                break
            pausas += 1
            print(
                f"\nAVISO: {fallos_seguidos} artistas seguidos con error. "
                f"Pausa de {PAUSA_TRAS_FALLOS // 60} minutos ({pausas}/{PAUSAS_MAXIMAS})...",
                flush=True,
            )
            time.sleep(PAUSA_TRAS_FALLOS)
            fallos_seguidos = 0

        print(f"\n[{i}/{total}] Consultando: {nombre}", flush=True)
        try:
            artista = buscar_artista(nombre)
            fallos_seguidos = 0
            if not artista:
                continue

            actuales = publicaciones(artista)
            # Completar siempre con los lanzamientos del año en Apple Music,
            # porque MusicBrainz puede tardar en registrar algunos singles.
            complementarias = publicaciones_apple(artista)
            anadidas = 0
            for ident, pub in complementarias.items():
                clave_titulo = " ".join(pub["titulo"].casefold().split())
                duplicada = any(
                    " ".join(str(existente.get("titulo", "")).casefold().split()) == clave_titulo
                    and str(existente.get("fecha", ""))[:4] == str(pub.get("fecha", ""))[:4]
                    for existente in actuales.values()
                )
                if not duplicada:
                    actuales[ident] = pub
                    anadidas += 1
            if anadidas:
                print(f"  Apple Music añadió {anadidas} publicaciones recientes.", flush=True)
            clave = artista["id"]
            anteriores = datos.get(clave)

            if anteriores is None:
                print("Primera consulta: guardando linea de base.")
            else:
                previas = anteriores.get("publicaciones", {})
                nuevas = set(actuales) - set(previas)
                if nuevas:
                    print("NUEVAS PUBLICACIONES:")
                    for ident in sorted(nuevas):
                        pub = actuales[ident]
                        print(f"  {pub['fecha']} - {pub['titulo']} ({pub['tipo']})")
                else:
                    print("No se detectan publicaciones nuevas.")

            datos[clave] = {
                "nombre_consultado": nombre,
                "nombre_musicbrainz": artista["name"],
                "ultima_consulta": time.strftime("%Y-%m-%d %H:%M:%S"),
                "publicaciones": actuales
            }

            DATOS.write_text(
                json.dumps(datos, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            print("Publicaciones registradas:", len(actuales))
        except Exception as e:
            fallos_seguidos += 1
            print("Error con", nombre, ":", e, flush=True)

    print("\nProceso terminado. Datos guardados en:", DATOS)


if __name__ == "__main__":
    main()
