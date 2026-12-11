"""
Paso 17 - Elevación del DEM en las estaciones de humedad relativa.

Extrae la elevación SRTM en cada estación del catálogo de HR, como covariable
del regression kriging (paso 18). Análogo al paso 14 (temperatura).

    python src/17_hr_elevacion.py
"""

import config  # primero: fija PROJ/GDAL

import ee
import pandas as pd


def inicializar_ee():
    try:
        ee.Initialize(project=config.GEE_PROJECT)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=config.GEE_PROJECT)


def main():
    inicializar_ee()
    cat = pd.read_csv(config.HR_CATALOGO_CSV, dtype={"codigo": str})
    dem = ee.Image(config.DEM_GEE).select("elevation")

    print(f"Extrayendo elevación en {len(cat)} estaciones de HR ...")
    filas = []
    for r in cat.itertuples():
        punto = ee.Geometry.Point([r.lon, r.lat])
        val = dem.reduceRegion(reducer=ee.Reducer.first(),
                               geometry=punto, scale=30).get("elevation").getInfo()
        filas.append({"codigo": r.codigo, "elev_dem": val})

    out = cat.merge(pd.DataFrame(filas), on="codigo", how="left")
    out.to_csv(config.HR_ESTACIONES_ELEV_CSV, index=False, encoding="utf-8")

    sin = out["elev_dem"].isna().sum()
    print(f"  estaciones: {len(out)} | sin elevación: {sin}")
    print(f"  altitud DEM: {out['elev_dem'].min():.0f} a "
          f"{out['elev_dem'].max():.0f} m")
    print(f"  guardado: {config.HR_ESTACIONES_ELEV_CSV}")


if __name__ == "__main__":
    main()
