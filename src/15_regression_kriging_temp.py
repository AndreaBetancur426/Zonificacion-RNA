"""
Paso 15 - Regression kriging de la temperatura media mensual.

Para cada mes interpola la normal de temperatura de las estaciones a una
superficie continua usando la elevación como covariable (la temperatura
depende fuertemente de la altitud: pisos térmicos).

  1. Regresión OLS:  temp ~ b0 + b1*lon + b2*lat + b3*elev   (en estaciones)
  2. Residuos = temp - regresión.
  3. Kriging ordinario de los residuos (vecindario local).
  4. Predicción en celda = regresión(celda, con DEM) + kriging(residuos).
  5. Recorte a Colombia y guardado del GeoTIFF.

Salidas: data/processed/temp_kriging/ (12 meses + media anual).

    python src/15_regression_kriging_temp.py
"""

import config  # primero: fija PROJ/GDAL

import geopandas as gpd
import numpy as np
import pandas as pd
import rioxarray
import xarray as xr
from pykrige.ok import OrdinaryKriging

config.TEMP_FINAL_DIR.mkdir(parents=True, exist_ok=True)


def cargar_grilla_dem():
    da = rioxarray.open_rasterio(config.DEM_TIF, masked=True).squeeze()
    return da.x.values, da.y.values, da.values, da


def superficie(df, col, gx, gy, gz):
    """Regression kriging de 'col' (temperatura) sobre la grilla."""
    X = np.column_stack([np.ones(len(df)), df["lon"], df["lat"], df["elev_dem"]])
    y = df[col].to_numpy()
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta

    lon2d, lat2d = np.meshgrid(gx, gy)
    tendencia = beta[0] + beta[1] * lon2d + beta[2] * lat2d + beta[3] * gz

    ok = OrdinaryKriging(
        df["lon"].to_numpy(), df["lat"].to_numpy(), resid,
        variogram_model=config.VARIOGRAMA, enable_plotting=False, verbose=False,
    )
    krig_resid, _ = ok.execute("grid", gx, gy,
                               backend="loop", n_closest_points=20)

    # Temperatura: NO se trunca a 0 (puede ser baja en páramos).
    return tendencia + np.asarray(krig_resid)


def guardar_raster(arr2d, plantilla, nombre):
    da = xr.DataArray(arr2d, coords={"y": plantilla.y, "x": plantilla.x},
                      dims=("y", "x")).rio.write_crs(config.CRS_SALIDA)
    gdf = gpd.read_file(config.LIMITE_COLOMBIA)
    da = da.rio.clip(gdf.geometry.values, gdf.crs, drop=True, all_touched=True)
    da.rio.to_raster(config.TEMP_FINAL_DIR / f"{nombre}.tif")
    vals = da.values[np.isfinite(da.values)]
    return f"min={vals.min():.1f} max={vals.max():.1f} media={vals.mean():.1f}"


def main():
    gx, gy, gz, plantilla = cargar_grilla_dem()
    est = pd.read_csv(config.TEMP_ESTACIONES_ELEV_CSV, dtype={"codigo": str})

    acum = None
    for mes in range(1, 13):
        col = f"t{mes:02d}"
        sub = est[["lon", "lat", "elev_dem", col]].dropna()
        # Promediar estaciones en el mismo punto (evita duplicados en kriging).
        sub = sub.groupby(["lon", "lat"], as_index=False).agg(
            elev_dem=("elev_dem", "mean"), **{col: (col, "mean")})
        etiqueta = config.MESES[mes - 1]
        print(f"  mes {mes:2d} ({etiqueta}): {len(sub)} estaciones ...", flush=True)

        pred = superficie(sub, col, gx, gy, gz)
        stats = guardar_raster(pred, plantilla, f"temp_{etiqueta}")
        print(f"      {stats} °C")
        acum = pred if acum is None else acum + pred

    # Temperatura media anual = promedio de los 12 meses.
    stats = guardar_raster(acum / 12.0, plantilla, "temp_00_anual")
    print(f"  anual (media): {stats} °C")
    print(f"Listo. Rasters en {config.TEMP_FINAL_DIR}")


if __name__ == "__main__":
    main()
