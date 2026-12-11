"""
Paso 12 - DEM (SRTM) desde Google Earth Engine para el regression kriging.

El SRTM nativo es de 30 m (demasiado pesado). Aquí GEE lo remuestrea en la nube
a la grilla de CHIRPS (~0.05°, misma escala y bbox que el paso 01) y se descarga
un GeoTIFF pequeño en EPSG:4326, alineado con las normales de precipitación.

Además extrae la elevación en cada estación apta (misma fuente que la grilla),
que es la covariable del regression kriging.

    python src/12_dem_gee.py
"""

import config  # primero: fija PROJ/GDAL

import ee
import geemap
import pandas as pd

ESCALA_M = 5566  # ~0.05°, igual que CHIRPS


def inicializar_ee():
    try:
        ee.Initialize(project=config.GEE_PROJECT)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=config.GEE_PROJECT)


def descargar_dem(region):
    """SRTM remuestreado (media) a la grilla de CHIRPS, descargado a disco."""
    # SRTM es una sola imagen; 'elevation' en metros. reduceResolution para
    # promediar los píxeles de 30 m dentro de cada celda de ~5 km.
    dem = ee.Image(config.DEM_GEE).select("elevation")
    geemap.ee_export_image(
        dem,
        filename=str(config.DEM_TIF),
        scale=ESCALA_M,
        region=region,
        crs=config.CRS_SALIDA,
        file_per_band=False,
    )


def elevacion_en_estaciones(dem_img):
    """Elevación SRTM en cada estación apta -> DataFrame (codigo, elev_dem)."""
    aptas = pd.read_csv(config.IDEAM_ESTACIONES_APTAS_CSV, dtype={"codigo": str})
    filas = []
    for r in aptas.itertuples():
        punto = ee.Geometry.Point([r.lon, r.lat])
        val = dem_img.reduceRegion(
            reducer=ee.Reducer.first(),
            geometry=punto,
            scale=30,  # muestreo a resolución nativa en el punto exacto
        ).get("elevation").getInfo()
        filas.append({"codigo": r.codigo, "elev_dem": val})
    return aptas.merge(pd.DataFrame(filas), on="codigo", how="left")


def main():
    inicializar_ee()
    minx, miny, maxx, maxy = config.BBOX_COLOMBIA
    region = ee.Geometry.Rectangle([minx, miny, maxx, maxy])

    print("Descargando DEM SRTM remuestreado a ~0.05° ...")
    descargar_dem(region)
    print(f"  DEM guardado: {config.DEM_TIF}")

    print("Extrayendo elevación en las estaciones ...")
    dem_img = ee.Image(config.DEM_GEE).select("elevation")
    est = elevacion_en_estaciones(dem_img)
    est.to_csv(config.ESTACIONES_ELEV_CSV, index=False, encoding="utf-8")

    sin_elev = est["elev_dem"].isna().sum()
    print(f"  estaciones: {len(est)} | sin elevación: {sin_elev}")
    print(f"  altitud DEM: {est['elev_dem'].min():.0f} a {est['elev_dem'].max():.0f} m")
    print(f"  guardado: {config.ESTACIONES_ELEV_CSV}")


if __name__ == "__main__":
    main()
