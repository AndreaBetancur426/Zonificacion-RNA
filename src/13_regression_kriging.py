"""
Paso 13 - Regression kriging de la precipitación corregida (CHIRPS-C).

Para cada mes del año interpola la normal corregida de las estaciones a una
superficie continua usando la elevación como covariable:

  1. Regresión OLS en las estaciones:  precip_C ~ b0 + b1*lon + b2*lat + b3*elev
  2. Residuos = precip_C - regresión (parte no explicada por la tendencia).
  3. Kriging ordinario de los residuos (variograma config.VARIOGRAMA).
  4. Predicción en cada celda = regresión(celda, con DEM) + kriging(residuos).
  5. Se recorta al contorno de Colombia y se guarda el GeoTIFF.

Salidas: data/processed/precip_corregida_kriging/ (12 meses + anual).

    python src/13_regression_kriging.py
"""

import config  # primero: fija PROJ/GDAL

import geopandas as gpd
import numpy as np
import pandas as pd
import rioxarray
import xarray as xr
from pykrige.ok import OrdinaryKriging

config.PRECIP_FINAL_DIR.mkdir(parents=True, exist_ok=True)


def cargar_grilla_dem():
    """DEM (grilla de salida): devuelve (x, y, Z elevación 2D)."""
    da = rioxarray.open_rasterio(config.DEM_TIF, masked=True).squeeze()
    return da.x.values, da.y.values, da.values, da


def ajustar_regresion(df, col):
    """OLS: col ~ 1 + lon + lat + elev. Devuelve coeficientes y residuos."""
    X = np.column_stack([np.ones(len(df)), df["lon"], df["lat"], df["elev_dem"]])
    y = df[col].to_numpy()
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    pred = X @ beta
    return beta, y - pred


def superficie(df, col, gx, gy, gz):
    """Regression kriging de 'col' sobre la grilla (gx, gy) con elevación gz."""
    beta, resid = ajustar_regresion(df, col)

    # 1) tendencia en la grilla: b0 + b1*lon + b2*lat + b3*elev
    lon2d, lat2d = np.meshgrid(gx, gy)
    tendencia = (beta[0] + beta[1] * lon2d + beta[2] * lat2d + beta[3] * gz)

    # 2) kriging ordinario de los residuos. Usamos vecindario local
    #    (backend='loop' + n_closest_points) para no construir la matriz
    #    gigante de todos contra todos, que agota la memoria con ~1280 puntos.
    ok = OrdinaryKriging(
        df["lon"].to_numpy(), df["lat"].to_numpy(), resid,
        variogram_model=config.VARIOGRAMA,
        enable_plotting=False, verbose=False,
    )
    krig_resid, _ = ok.execute("grid", gx, gy,
                               backend="loop", n_closest_points=20)

    # 3) predicción final = tendencia + residuos krigeados; no negativa.
    pred = tendencia + np.asarray(krig_resid)
    return np.clip(pred, 0.0, None)


def guardar_raster(arr2d, plantilla, nombre):
    """Guarda arr2d como GeoTIFF usando la geometría del DEM (plantilla)."""
    da = xr.DataArray(arr2d, coords={"y": plantilla.y, "x": plantilla.x},
                      dims=("y", "x"))
    da = da.rio.write_crs(config.CRS_SALIDA)
    gdf = gpd.read_file(config.LIMITE_COLOMBIA)
    da = da.rio.clip(gdf.geometry.values, gdf.crs, drop=True, all_touched=True)
    da.rio.to_raster(config.PRECIP_FINAL_DIR / f"{nombre}.tif")
    vals = da.values[np.isfinite(da.values)]
    return f"min={vals.min():.0f} max={vals.max():.0f} media={vals.mean():.0f}"


def main():
    gx, gy, gz, plantilla = cargar_grilla_dem()

    # Normal corregida (paso 10) + ubicación/elevación de estaciones (paso 12).
    normal = pd.read_csv(config.CHIRPS_C_NORMAL_CSV, dtype={"codigo": str})
    est = pd.read_csv(config.ESTACIONES_ELEV_CSV, dtype={"codigo": str})
    est = est[["codigo", "lon", "lat", "elev_dem"]].dropna()

    acum_anual = None
    for mes in range(1, 13):
        sub = normal[normal["mes"] == mes].merge(est, on="codigo")
        sub = sub.rename(columns={"normal_mm": "precip"}).dropna(
            subset=["precip", "lon", "lat", "elev_dem"])
        # Estaciones en el mismo punto (mismo píxel): promediar para evitar
        # coordenadas duplicadas, que hacen singular el sistema de kriging.
        sub = sub.groupby(["lon", "lat"], as_index=False).agg(
            precip=("precip", "mean"), elev_dem=("elev_dem", "mean"))
        etiqueta = config.MESES[mes - 1]
        print(f"  mes {mes:2d} ({etiqueta}): {len(sub)} estaciones ...", flush=True)

        pred = superficie(sub, "precip", gx, gy, gz)
        stats = guardar_raster(pred, plantilla, f"precip_c_{etiqueta}")
        print(f"      {stats}")

        acum_anual = pred if acum_anual is None else acum_anual + pred

    stats = guardar_raster(acum_anual, plantilla, "precip_c_00_anual")
    print(f"  anual: {stats}")
    print(f"Listo. Rasters en {config.PRECIP_FINAL_DIR}")


if __name__ == "__main__":
    main()
