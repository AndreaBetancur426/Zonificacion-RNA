"""
Paso 21 - Zonificación bioclimática: unión (intersección) Köppen x Givoni.

Cada celda recibe la COMBINACIÓN de su clase Köppen y su zona Givoni. Produce:
  - un raster con un código entero único por combinación presente,
  - una tabla CSV de combinaciones (código, clase Köppen, zona Givoni, área %),
  - un estilo .qml para ver las combinaciones con nombre en QGIS.

Se cruza el Köppen anual (paso 16) con el Givoni modificado anual (paso 19),
usando el raster anual por MODA mensual.

    python src/21_union_koppen_givoni.py
"""

import config  # primero: fija PROJ/GDAL

import numpy as np
import pandas as pd
import rioxarray
import xarray as xr

# Etiquetas de Köppen (código -> sigla), del paso 16.
KOPPEN_ETQ = {
    1: "Af", 2: "Am", 3: "Aw", 4: "BWh", 5: "BWk", 6: "BSh", 7: "BSk",
    8: "Cfa", 9: "Cfb", 10: "Cfc", 11: "Cwa", 12: "Cwb", 13: "Cwc",
    14: "Csa", 15: "Csb", 16: "Csc", 17: "ET", 18: "EF",
}


def givoni_config():
    """Devuelve (raster_anual, etiquetas{codigo:nombre}) del Givoni modificado."""
    tif = config.GIVONI_MOD_DIR / "givoni_mod_00_anual.tif"
    ley = pd.read_csv(config.GIVONI_MOD_DIR / "givoni_mod_leyenda.csv")
    etq = {int(r.codigo): r.zona for r in ley.itertuples()}
    return tif, etq


def abrir(path):
    return rioxarray.open_rasterio(path, masked=True).squeeze()


def _xml(s):
    return (str(s).replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;"))


def escribir_qml(ruta_qml, tabla):
    """Genera un .qml paletted: una clase por combinación, ordenadas por código.
    Colores de una rampa cualitativa (se repite si hay muchas combinaciones)."""
    import matplotlib.pyplot as plt

    filas_ord = tabla.sort_values("codigo")
    base = plt.get_cmap("tab20").colors + plt.get_cmap("tab20b").colors
    entradas = []
    for i, r in enumerate(filas_ord.itertuples()):
        rgb = base[i % len(base)]
        hexcol = "#%02x%02x%02x" % tuple(int(255 * c) for c in rgb)
        entradas.append((int(r.codigo), hexcol, r.combinacion))

    cuerpo = "\n".join(
        f'          <paletteEntry value="{v}" color="{c}" '
        f'label="{_xml(lab)}" alpha="255"/>'
        for v, c, lab in entradas
    )
    qml = f'''<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.0" styleCategories="Symbology">
  <pipe>
    <rasterrenderer type="paletted" band="1" opacity="1">
      <colorPalette>
{cuerpo}
      </colorPalette>
    </rasterrenderer>
  </pipe>
</qgis>
'''
    ruta_qml.write_text(qml, encoding="utf-8")


def _colores_combinaciones(tabla):
    """Devuelve {codigo: hexcolor}, misma asignación que escribir_qml
    (rampa cualitativa por orden de código)."""
    import matplotlib.pyplot as plt
    base = plt.get_cmap("tab20").colors + plt.get_cmap("tab20b").colors
    filas_ord = tabla.sort_values("codigo")
    colores = {}
    for i, r in enumerate(filas_ord.itertuples()):
        rgb = base[i % len(base)]
        colores[int(r.codigo)] = "#%02x%02x%02x" % tuple(int(255 * c) for c in rgb)
    return colores


def guardar_mapa(salida, plantilla, tabla, ruta_png):
    """Mapa PNG de la zonificación con leyenda 'Köppen | Givoni'."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.colors as mcolors
    import mapa_base

    colores = _colores_combinaciones(tabla)
    por_codigo = tabla.sort_values("codigo")
    cods = [int(c) for c in por_codigo["codigo"].tolist()]
    lista_colores = [colores[c] for c in cods]

    cmap = mcolors.ListedColormap(lista_colores)
    fronteras = [c - 0.5 for c in cods] + [cods[-1] + 0.5]
    norm = mcolors.BoundaryNorm(fronteras, cmap.N)

    # Leyenda ordenada por área descendente (más legible).
    orden_area = tabla.sort_values("area_pct", ascending=False)
    leyenda = [(colores[int(r.codigo)], f"{r.combinacion}  ({r.area_pct:.1f}%)")
               for r in orden_area.itertuples()]

    mapa_base.dibujar_mapa(
        salida, plantilla, cmap, norm,
        "Zonificación bioclimática — Köppen × Givoni\nColombia 1991-2020",
        leyenda, ruta_png)


def main():
    config.UNION_DIR.mkdir(parents=True, exist_ok=True)
    giv_tif, giv_etq = givoni_config()
    sufijo = "mod"

    kop = abrir(config.KOPPEN_TIF)
    giv = abrir(giv_tif)

    k = np.nan_to_num(kop.values, nan=0).astype(int)
    g = np.nan_to_num(giv.values, nan=0).astype(int)
    valido = (k > 0) & (g > 0)

    # Código combinado provisional = k*100 + g (único por par k,g).
    combo = np.where(valido, k * 100 + g, 0)

    # Reindexar las combinaciones presentes a enteros consecutivos 1..N.
    presentes = sorted(int(c) for c in np.unique(combo) if c > 0)
    remap = {c: i + 1 for i, c in enumerate(presentes)}
    salida = np.zeros_like(combo, dtype=np.int16)
    for c, i in remap.items():
        salida[combo == c] = i

    # Tabla de combinaciones.
    total = int(valido.sum())
    filas = []
    for c in presentes:
        kc, gc = divmod(c, 100)
        n = int((combo == c).sum())
        filas.append({
            "codigo": remap[c],
            "koppen": KOPPEN_ETQ.get(kc, str(kc)),
            "givoni": giv_etq.get(gc, str(gc)),
            "combinacion": f"{KOPPEN_ETQ.get(kc, kc)} | {giv_etq.get(gc, gc)}",
            "celdas": n,
            "area_pct": round(100 * n / total, 2),
        })
    tabla = pd.DataFrame(filas).sort_values("area_pct", ascending=False)
    tabla_csv = config.UNION_DIR / f"combinaciones_{sufijo}.csv"
    tabla.to_csv(tabla_csv, index=False, encoding="utf-8")

    # Raster de salida.
    out_tif = config.UNION_DIR / f"zonificacion_{sufijo}.tif"
    da = xr.DataArray(salida, coords={"y": kop.y, "x": kop.x},
                      dims=("y", "x")).rio.write_crs(config.CRS_SALIDA)
    da = da.rio.write_nodata(0)
    da.rio.to_raster(out_tif)

    # Estilo .qml para QGIS: una entrada por combinación presente, con su
    # nombre "Köppen | Givoni". Colores de una rampa cualitativa.
    escribir_qml(out_tif.with_suffix(".qml"), tabla)

    # Mapa PNG (mismos colores que el .qml).
    ruta_png = config.UNION_MAPA_PNG.with_name(
        f"{config.UNION_MAPA_PNG.stem}_{sufijo}.png")
    guardar_mapa(salida, kop, tabla, ruta_png)

    print("Givoni usado: MODIFICADO (anual por moda mensual)")
    print(f"Combinaciones Köppen x Givoni encontradas: {len(presentes)}")
    print("-" * 55)
    for r in tabla.itertuples():
        print(f"  {r.codigo:3d}  {r.combinacion:45s} {r.area_pct:5.1f}%")
    print("-" * 55)
    print(f"Raster: {out_tif.name}")
    print(f"Tabla:  {tabla_csv.name}")
    print(f"Estilo: {out_tif.with_suffix('.qml').name} (cárgalo en QGIS)")
    print(f"Mapa:   {ruta_png.name}")


if __name__ == "__main__":
    main()
