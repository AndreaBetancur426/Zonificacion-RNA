"""
Paso 01 - Normal climatológica de precipitación CHIRPS 1991-2020 para Colombia.

El cómputo ocurre en Google Earth Engine; solo se descargan los resultados.
Para cada mes (ene..dic):
    normal_mes = (suma de toda la lluvia de ese mes en 1991..2020) / n_años
La normal anual es la suma de las 12. Se descargan 13 GeoTIFF sobre el bounding
box de Colombia (el recorte al contorno real se hace en el paso 02).

    python src/01_normal_chirps.py
"""

import config  # primero: fija PROJ/GDAL antes de cargar librerías geo

import ee
import geemap

CARPETA_SALIDA = config.DATA_PROCESSED / "normales_chirps"
CARPETA_SALIDA.mkdir(parents=True, exist_ok=True)

CHIRPS_ID = "UCSB-CHG/CHIRPS/DAILY"  # 0.05°, diaria
ESCALA_M = 5566  # ~0.05° en metros


def inicializar_ee():
    """Inicializa Earth Engine; autentica la primera vez si hace falta."""
    try:
        ee.Initialize(project=config.GEE_PROJECT)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=config.GEE_PROJECT)


def region_bbox():
    """Región de descarga = bounding box de Colombia (geometría ligera).

    Se usa el rectángulo en vez del contorno municipal porque ese contorno
    tiene tantos vértices que la petición a GEE supera el límite de 10 MB.
    """
    return ee.Geometry.Rectangle(config.BBOX_COLOMBIA)


def normal_mensual(chirps, mes):
    """Normal de precipitación del mes dado (ene..dic), en mm.

    media de totales mensuales = suma de toda la lluvia del mes / n_años.
    Mantiene el grafo pequeño (evita el límite de payload de GEE).
    """
    n_anios = config.ANIO_FIN - config.ANIO_INICIO + 1
    inicio = ee.Date.fromYMD(config.ANIO_INICIO, 1, 1)
    fin = ee.Date.fromYMD(config.ANIO_FIN, 12, 31).advance(1, "day")

    suma_mes = (
        chirps.select("precipitation")
        .filterDate(inicio, fin)
        .filter(ee.Filter.calendarRange(mes, mes, "month"))
        .sum()
    )
    return suma_mes.divide(n_anios).rename("precip_mm")


def descargar(imagen, nombre, region):
    """Descarga la imagen a disco como GeoTIFF."""
    geemap.ee_export_image(
        imagen,
        filename=str(CARPETA_SALIDA / f"{nombre}.tif"),
        scale=ESCALA_M,
        region=region,
        crs=config.CRS_SALIDA,
        file_per_band=False,
    )


def main():
    inicializar_ee()
    region = region_bbox()
    chirps = ee.ImageCollection(CHIRPS_ID)

    normales = []
    for i, etiqueta in enumerate(config.MESES, start=1):
        img = normal_mensual(chirps, i)
        normales.append(img)
        print(f"descargando ({i}/13): {etiqueta}")
        descargar(img, f"normal_chirps_1991_2020_{etiqueta}", region)

    anual = ee.ImageCollection(normales).sum().rename("precip_mm")
    print("descargando (13/13): anual")
    descargar(anual, "normal_chirps_1991_2020_00_anual", region)

    print(f"Listo. 13 GeoTIFF en {CARPETA_SALIDA}")


if __name__ == "__main__":
    main()
