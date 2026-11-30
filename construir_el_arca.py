import os
import re
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RUTA_BD = os.path.join(BASE_DIR, "El_Arca.db")
RUTA_MUSICA = os.path.join(BASE_DIR, "musica.txt")
RUTA_PELICULAS = os.path.join(BASE_DIR, "peliculas.txt")


def crear_tablas(cursor):
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS artistas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS albumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            artista_id INTEGER,
            titulo_album TEXT NOT NULL,
            anio_lanzamiento INTEGER,
            bitrate TEXT,
            formato TEXT,
            FOREIGN KEY (artista_id) REFERENCES artistas (id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS peliculas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            saga TEXT,
            titulo TEXT NOT NULL,
            anio_estreno INTEGER,
            decada TEXT,
            resolucion TEXT,
            es_x265 INTEGER DEFAULT 0,
            es_animada INTEGER DEFAULT 0
        )
    """)


def limpiar_texto(texto):
    texto = re.sub(r"\s+", " ", texto).strip()
    texto = re.sub(r"\*+$", "", texto).strip()
    return texto


def parsear_etiqueta_audio(etiqueta):
    etiqueta_limpia = limpiar_texto(etiqueta)
    formato = None
    bitrate = None

    # Ejemplos: "Opus 256k", "Mp3 128kbps", "Mp3 64kbps", "256k"
    m = re.match(r"^(Opus|Mp3|MP3|FLAC|Flac)?\s*(\d+\s*(?:k|kbps))?$", etiqueta_limpia, re.IGNORECASE)
    if m:
        if m.group(1):
            fmt = m.group(1).lower()
            formato = "MP3" if fmt == "mp3" else fmt.capitalize()
        if m.group(2):
            bitrate = m.group(2).replace(" ", "")
            if not formato and "k" in bitrate.lower():
                formato = "Opus"

    if not formato and etiqueta_limpia:
        formato = etiqueta_limpia

    return formato, bitrate


def cargar_musica(cursor, ruta_txt):
    if not os.path.exists(ruta_txt):
        print(f"Aviso: no se encontró {ruta_txt}")
        return

    with open(ruta_txt, "r", encoding="utf-8") as f:
        lineas = [linea.rstrip("\r\n") for linea in f]

    artista_actual = None
    artista_id_actual = None
    en_bloque_albumes = False

    for linea_cruda in lineas:
        linea = linea_cruda.strip()

        if not linea:
            # Línea en blanco separa bloques de artistas
            en_bloque_albumes = False
            continue

        if not en_bloque_albumes:
            artista_actual = limpiar_texto(linea)
            cursor.execute("INSERT OR IGNORE INTO artistas (nombre) VALUES (?)", (artista_actual,))
            cursor.execute("SELECT id FROM artistas WHERE nombre = ?", (artista_actual,))
            fila = cursor.fetchone()
            artista_id_actual = fila[0] if fila else None
            en_bloque_albumes = True
        else:
            texto = limpiar_texto(linea)
            corchetes = re.findall(r"\[([^\]]+)\]", texto)
            sin_corchetes = re.sub(r"\[[^\]]+\]", "", texto).strip()

            anio = None
            m_anio = re.search(r"\((\d{4})\)\s*$", sin_corchetes)
            if m_anio:
                anio = int(m_anio.group(1))
                titulo_album = limpiar_texto(sin_corchetes[: m_anio.start()])
            else:
                titulo_album = limpiar_texto(sin_corchetes)

            formato = None
            bitrate = None
            if corchetes:
                formato, bitrate = parsear_etiqueta_audio(corchetes[-1])

            if artista_id_actual and titulo_album:
                cursor.execute(
                    """
                    INSERT INTO albumes (artista_id, titulo_album, anio_lanzamiento, bitrate, formato)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (artista_id_actual, titulo_album, anio, bitrate, formato),
                )


def calcular_decada(anio):
    if not anio:
        return None
    base = (anio // 10) * 10
    return f"{base}s"


def cargar_peliculas(cursor, ruta_txt):
    if not os.path.exists(ruta_txt):
        print(f"Aviso: no se encontró {ruta_txt}")
        return

    with open(ruta_txt, "r", encoding="utf-8") as f:
        lineas = [linea.rstrip("\r\n") for linea in f]

    saga_actual = None

    for linea_cruda in lineas:
        linea = limpiar_texto(linea_cruda)
        if not linea:
            continue

        if linea.startswith("Saga:"):
            saga_actual = limpiar_texto(linea.split(":", 1)[1])
            continue

        if linea.lower() == "películas individuales" or linea.lower() == "peliculas individuales":
            saga_actual = None
            continue

        corchetes = re.findall(r"\[([^\]]+)\]", linea)
        sin_corchetes = re.sub(r"\[[^\]]+\]", "", linea).strip()

        anio = None
        m_anio = re.search(r"\((\d{4})\)\s*$", sin_corchetes)
        if m_anio:
            anio = int(m_anio.group(1))
            titulo = limpiar_texto(sin_corchetes[: m_anio.start()])
        else:
            titulo = limpiar_texto(sin_corchetes)

        resolucion = None
        es_x265 = 0
        es_animada = 0

        for tag in corchetes:
            t = tag.strip().lower()
            if re.match(r"^\d{3,4}p$", t):
                resolucion = t
            elif "x265" in t or "hevc" in t:
                es_x265 = 1
            elif "animad" in t:
                es_animada = 1

        decada = calcular_decada(anio)

        if titulo:
            cursor.execute(
                """
                INSERT INTO peliculas (saga, titulo, anio_estreno, decada, resolucion, es_x265, es_animada)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (saga_actual, titulo, anio, decada, resolucion, es_x265, es_animada),
            )


def construir_base_datos():
    conn = sqlite3.connect(RUTA_BD)
    cursor = conn.cursor()

    crear_tablas(cursor)

    # Limpia y reconstruye desde los archivos fuente para evitar duplicados
    cursor.execute("DELETE FROM albumes")
    cursor.execute("DELETE FROM artistas")
    cursor.execute("DELETE FROM peliculas")
    cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('albumes', 'artistas', 'peliculas')")

    cargar_musica(cursor, RUTA_MUSICA)
    cargar_peliculas(cursor, RUTA_PELICULAS)

    conn.commit()
    conn.close()
    print("Base de datos El_Arca.db reconstruida correctamente.")


if __name__ == "__main__":
    construir_base_datos()
