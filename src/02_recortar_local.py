"""
Paso 02 - Recorte de las normales CHIRPS al contorno de Colombia.

Las normales del paso 01 cubren el bounding box (un rectángulo). Aquí se
recortan al contorno real del país con el shapefile del DANE; los píxeles
fuera de Colombia quedan como NoData. Salidas en normales_chirps_recortadas/.

    python src/02_recortar_local.py
"""

import config  # primero: fija PROJ/GDAL

import geopandas as gpd
import numpy as np
import rioxarray  # noqa: F401 (activa el accesor .rio en xarray)

ENTRADA = config.DATA_PROCESSED / "normales_chirps"
SALIDA = config.DATA_PROCESSED / "normales_chirps_recortadas"
SALIDA.mkdir(parents=True, exist_ok=True)


def recortar(ruta_tif, geoms, crs):
    da = rioxarray.open_rasterio(ruta_tif, masked=True)
    if da.rio.crs is None:
        da = da.rio.write_crs(config.CRS_SALIDA)
    recortado = da.rio.clip(geoms, crs, drop=True, all_touched=True)
    recortado.rio.to_raster(SALIDA / ruta_tif.name)

    # Estadísticas (ignorando NoData) para verificación.
    vals = recortado.values.astype("float64")
    vals = vals[np.isfinite(vals)]
    return f"min={vals.min():.1f} max={vals.max():.1f} media={vals.mean():.1f}"


def main():
    gdf = gpd.read_file(config.LIMITE_COLOMBIA)
    tifs = sorted(ENTRADA.glob("*.tif"))
    print(f"Recortando {len(tifs)} GeoTIFF al contorno de Colombia...")
    for t in tifs:
        stats = recortar(t, gdf.geometry.values, gdf.crs)
        print(f"  {t.name}  [{stats}]")
    print(f"Listo. Recortes en {SALIDA}")


if __name__ == "__main__":
    main()
