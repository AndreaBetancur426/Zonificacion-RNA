"""
Paso 22 - Zonas estacionales (régimen seco/lluvia regionalizado).

Construye un raster categórico donde cada celda recibe el código de su ZONA
geográfica (región natural + subzona), según:

  - Las 5 regiones naturales del GeoJSON (ANDINA, CARIBE, PACÍFICA, ORINOQUÍA,
    AMAZONÍA).
  - La región Insular (islas), marcada por el bbox de San Andrés/Providencia.
  - Las franjas de latitud de la ANDINA (norte >7°, centro norte 5-7°,
    centro sur 3-5°, sur <3°).
  - Las subzonas por cuenca/litoral recortadas por municipios DANE:
      pacífica sur (litoral de Nariño), caribe sur (cuencas Sinú y San Jorge),
      amazonía sur (sector de Leticia). El resto de cada región es "norte y
      centro".

El régimen de meses (lluvia/seca) por zona vive en REGIMEN_ESTACIONAL_CSV y NO
se mezcla aquí: este raster solo dice "qué zona es cada celda". El paso 16 cruza
el raster de zonas con esa tabla para fijar verano/invierno por celda.

Este raster es un INSUMO interno del paso 16, no un producto final.

Salida:
  - zonas_estacionales.tif  : código entero de zona por celda (0 = sin zona).
  - zonas_estacionales_leyenda.csv : código -> (region, zona).

    python src/22_zonas_estacionales.py
"""

import config  # primero: fija PROJ/GDAL/PATH

import numpy as np
import pandas as pd
import geopandas as gpd
import rioxarray
import xarray as xr
from rasterio.features import rasterize

# Orden/código de zonas. El código entero es estable (se guarda la leyenda).
# (region, zona) tal como aparecen en regimen_estacional_zonas.csv
ZONAS = [
    ("andina", "norte"),
    ("andina", "centro norte"),
    ("andina", "centro sur"),
    ("andina", "sur"),
    ("orinoquia", "toda"),
    ("caribe", "norte y centro"),
    ("caribe", "sur"),
    ("pacifica", "norte y centro"),
    ("pacifica", "sur"),
    ("amazonia", "norte y centro"),
    ("amazonia", "sur"),
    ("islas", "toda"),
]
COD = {z: i + 1 for i, z in enumerate(ZONAS)}  # 1..12 ; 0 = sin zona

# Nombre de región en el GeoJSON (sin tildes/upper) -> clave de la tabla.
REGION_GEOJSON = {
    "ANDINA": "andina",
    "CARIBE": "caribe",
    "PACIFICA": "pacifica",
    "ORINOQUIA": "orinoquia",
    "AMAZONIA": "amazonia",
}


def _sin_tildes(s):
    import unicodedata
    s = str(s).upper().strip()
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def cargar_plantilla():
    """Usa un raster de precipitación como grilla de referencia (coords+transform)."""
    ruta = config.PRECIP_FINAL_DIR / f"precip_c_{config.MESES[0]}.tif"
    da = rioxarray.open_rasterio(ruta, masked=True).squeeze()
    return da


def rasterizar_region(gdf_region, plantilla):
    """Devuelve array int con el código de REGIÓN (sin subdividir) por celda."""
    transform = plantilla.rio.transform()
    shape = (plantilla.rio.height, plantilla.rio.width)
    # pares (geometría, valor) ; valor = índice de región 1..5
    regiones = list(REGION_GEOJSON.values())
    idx_region = {r: i + 1 for i, r in enumerate(regiones)}
    pares = []
    for _, fila in gdf_region.iterrows():
        clave = REGION_GEOJSON.get(_sin_tildes(fila["REGION"]))
        if clave is None:
            continue
        pares.append((fila.geometry, idx_region[clave]))
    arr = rasterize(pares, out_shape=shape, transform=transform,
                    fill=0, dtype="int32", all_touched=False)
    return arr, idx_region


def mascara_municipios(codigos, gpkg, plantilla):
    """Máscara booleana de las celdas que caen en los municipios dados."""
    muni = gpd.read_file(gpkg, columns=[config.MUNICIPIOS_COL_CODIGO, "geometry"])
    muni = muni.to_crs(config.CRS_SALIDA)
    sel = muni[muni[config.MUNICIPIOS_COL_CODIGO].astype(str).isin(codigos)]
    faltan = set(codigos) - set(sel[config.MUNICIPIOS_COL_CODIGO].astype(str))
    if faltan:
        print(f"  AVISO: municipios no encontrados: {sorted(faltan)}")
    transform = plantilla.rio.transform()
    shape = (plantilla.rio.height, plantilla.rio.width)
    if len(sel) == 0:
        return np.zeros(shape, dtype=bool)
    arr = rasterize(((g, 1) for g in sel.geometry), out_shape=shape,
                    transform=transform, fill=0, dtype="uint8",
                    all_touched=True)
    return arr.astype(bool)


def construir_zonas(plantilla):
    # --- región por celda ---
    gdf = gpd.read_file(config.REGIONES_GEOJSON).to_crs(config.CRS_SALIDA)
    reg_arr, idx_region = rasterizar_region(gdf, plantilla)
    inv_region = {v: k for k, v in idx_region.items()}

    ny, nx = reg_arr.shape
    zona = np.zeros((ny, nx), dtype=np.int16)

    # grilla de latitudes por fila (para la Andina)
    lat = np.asarray(plantilla.y.values).reshape(-1, 1)  # (ny,1)
    lat2d = np.repeat(lat, nx, axis=1)

    def es_region(nombre):
        return reg_arr == idx_region[nombre]

    # --- ANDINA: franjas por latitud ---
    a = es_region("andina")
    c = config.ANDINA_CORTES_LAT
    zona[a & (lat2d > c["norte"])] = COD[("andina", "norte")]
    zona[a & (lat2d <= c["norte"]) & (lat2d > c["centro_norte"])] = COD[("andina", "centro norte")]
    zona[a & (lat2d <= c["centro_norte"]) & (lat2d > c["centro_sur"])] = COD[("andina", "centro sur")]
    zona[a & (lat2d <= c["centro_sur"])] = COD[("andina", "sur")]

    # --- ORINOQUÍA: toda ---
    zona[es_region("orinoquia")] = COD[("orinoquia", "toda")]

    # --- CARIBE / PACÍFICA / AMAZONÍA: norte-centro por defecto, sur por municipios ---
    zona[es_region("caribe")] = COD[("caribe", "norte y centro")]
    zona[es_region("pacifica")] = COD[("pacifica", "norte y centro")]
    zona[es_region("amazonia")] = COD[("amazonia", "norte y centro")]

    m_caribe_sur = mascara_municipios(config.MUNICIPIOS_CARIBE_SUR,
                                      config.MUNICIPIOS_GPKG, plantilla)
    m_pacifica_sur = mascara_municipios(config.MUNICIPIOS_PACIFICA_SUR,
                                        config.MUNICIPIOS_GPKG, plantilla)
    m_amazonia_sur = mascara_municipios(config.MUNICIPIOS_AMAZONIA_SUR,
                                        config.MUNICIPIOS_GPKG, plantilla)
    # Solo donde la celda ya es de esa región (no invadir regiones vecinas).
    zona[es_region("caribe") & m_caribe_sur] = COD[("caribe", "sur")]
    zona[es_region("pacifica") & m_pacifica_sur] = COD[("pacifica", "sur")]
    zona[es_region("amazonia") & m_amazonia_sur] = COD[("amazonia", "sur")]

    # --- ISLAS: bbox de San Andrés/Providencia (sobrescribe lo que haya) ---
    bx = config.ISLAS_BBOX
    lon = np.asarray(plantilla.x.values).reshape(1, -1)
    lon2d = np.repeat(lon, ny, axis=0)
    en_islas = ((lon2d >= bx[0]) & (lon2d <= bx[2]) &
                (lat2d >= bx[1]) & (lat2d <= bx[3]))
    zona[en_islas] = COD[("islas", "toda")]

    return zona, inv_region


def guardar(zona, plantilla):
    da = xr.DataArray(zona, coords={"y": plantilla.y, "x": plantilla.x},
                      dims=("y", "x")).rio.write_crs(config.CRS_SALIDA)
    da = da.rio.write_nodata(0)
    da.rio.to_raster(config.ZONAS_ESTACIONALES_TIF)

    filas = [{"codigo": COD[z], "region": z[0], "zona": z[1]} for z in ZONAS]
    pd.DataFrame(filas).sort_values("codigo").to_csv(
        config.ZONAS_ESTACIONALES_CSV, index=False, encoding="utf-8")


def main():
    plantilla = cargar_plantilla()
    zona, _ = construir_zonas(plantilla)
    guardar(zona, plantilla)

    print("-" * 50)
    print("Celdas por zona:")
    inv = {v: k for k, v in COD.items()}
    total = int((zona > 0).sum())
    for cod in sorted(set(zona[zona > 0].flatten().tolist())):
        reg, zn = inv[cod]
        n = int((zona == cod).sum())
        print(f"  {cod:2d} {reg:9s} {zn:14s}: {n:6d}  ({100*n/total:5.1f}%)")
    sin = int((zona == 0).sum())
    print(f"  sin zona (fuera de regiones): {sin}")
    print(f"Raster: {config.ZONAS_ESTACIONALES_TIF.name}")
    print(f"Leyenda: {config.ZONAS_ESTACIONALES_CSV.name}")


if __name__ == "__main__":
    main()
