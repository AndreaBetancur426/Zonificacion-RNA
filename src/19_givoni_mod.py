"""
Paso 19 - Clasificación de Givoni MODIFICADO (hoja 'Givoni Mod').

Reinterpreta las zonas del diagrama psicrométrico como polígonos en el plano
T-HR (vértices leídos de la hoja 'Givoni Mod' del Excel), con las 16 zonas
reorganizadas. Las zonas se identifican por un código de texto (CC, CCH, ...);
se les asigna un entero según su orden de aparición en la hoja (ese orden es
también la prioridad ante fronteras compartidas).

Se clasifica cada mes (temp_MM + hr_MM) y se generan DOS rásters anuales:
  - promedio: clasificación del promedio anual de T y HR
    (givoni_mod_00_anual_promedio.tif).
  - moda: para cada píxel, la zona que más veces aparece en los 12 meses, con
    desempate por el promedio anual y, en último caso, por menor código
    (givoni_mod_00_anual.tif). Este es el que usa la unión del paso 21.

Salidas: data/processed/givoni_mod/ (12 meses + 2 anuales) + mapas PNG.
El raster guarda el código entero; la correspondencia entero<->texto se
imprime y se guarda en givoni_mod_leyenda.csv.

    python src/19_givoni_mod.py
"""

import config  # primero: fija PROJ/GDAL

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rioxarray
import xarray as xr
from matplotlib.path import Path as MplPath

# 16 colores (orden de la hoja).
PALETA = [
    "#081d58", "#253494", "#225ea8", "#1d91c0", "#41b6c4", "#7fcdbb",
    "#c7e9b4", "#edf8b1", "#ffffcc", "#2ca25f", "#fee391", "#99d8c9",
    "#fe9929", "#d95f0e", "#e31a1c", "#6a51a3",
]


def cargar_zonas():
    """Lee 'Givoni Mod' -> [(entero, codigo_txt, estrategia, MplPath), ...]
    en el orden de aparición de la hoja (= prioridad)."""
    df = pd.read_excel(config.GIVONI_XLSX, sheet_name=config.GIVONI_MOD_HOJA,
                       header=0)
    df = df.rename(columns={
        "Zona": "zona", "Estrategia": "estrategia",
        "Temp. seca (°C)": "t", "Humedad relativa (%)": "hr"})
    df["zona"] = df["zona"].ffill()
    df["estrategia"] = df["estrategia"].ffill()
    df = df.dropna(subset=["t", "hr"])

    zonas = []
    for i, (cod_txt, g) in enumerate(df.groupby("zona", sort=False), start=1):
        verts = list(zip(g["t"].astype(float), g["hr"].astype(float)))
        if len(verts) >= 3:
            zonas.append((i, str(cod_txt), str(g["estrategia"].iloc[0]),
                         MplPath(verts + [verts[0]])))
    return zonas


def clasificar(T, HR, zonas):
    ny, nx = T.shape
    codigo = np.zeros((ny, nx), dtype=np.int16)
    valido = np.isfinite(T) & np.isfinite(HR)
    pts = np.column_stack([T[valido].ravel(), HR[valido].ravel()])
    asignado = np.zeros(len(pts), dtype=np.int16)
    for num, _, _, poly in zonas:
        libres = asignado == 0
        if not libres.any():
            break
        dentro = poly.contains_points(pts[libres])
        asignado[np.where(libres)[0][dentro]] = num
    codigo[valido] = asignado
    return codigo


def moda_mensual(stack, codigos_posibles, cod_promedio):
    """stack: (12, ny, nx) de códigos mensuales (0 = sin zona).
    cod_promedio: (ny, nx) zona del PROMEDIO anual (para el desempate).

    Por píxel, zona más frecuente en los 12 meses (ignora ceros). Desempate:
      1) zona del promedio anual si está entre las empatadas;
      2) si no, menor código entre las empatadas.
    Devuelve (moda, stats).
    """
    n_meses, ny, nx = stack.shape
    cods = np.array(codigos_posibles, dtype=np.int16)  # orden ascendente
    conteo = np.zeros((len(cods), ny, nx), dtype=np.int16)
    for i, c in enumerate(cods):
        conteo[i] = (stack == c).sum(axis=0)

    maxc = conteo.max(axis=0)
    es_max = conteo == maxc
    n_empatadas = es_max.sum(axis=0)

    idx_menor = np.argmax(es_max, axis=0)       # menor código entre empatadas
    moda = cods[idx_menor]

    con_zona = maxc > 0
    hay_empate = con_zona & (n_empatadas > 1)

    promedio_entre = np.zeros((ny, nx), dtype=bool)
    idx_promedio = np.full((ny, nx), -1, dtype=np.int32)
    for i, c in enumerate(cods):
        coincide = (cod_promedio == c) & es_max[i]
        promedio_entre |= coincide
        idx_promedio = np.where(coincide, i, idx_promedio)

    usar_promedio = hay_empate & promedio_entre
    moda = np.where(usar_promedio, cods[np.clip(idx_promedio, 0, len(cods) - 1)], moda)
    moda[~con_zona] = 0

    stats = {
        "n_empates": int(hay_empate.sum()),
        "n_por_promedio": int(usar_promedio.sum()),
        "n_por_menor_codigo": int((hay_empate & ~promedio_entre).sum()),
    }
    return moda.astype(np.int16), stats


def guardar_raster(cod, plantilla, nombre):
    da = xr.DataArray(cod, coords={"y": plantilla.y, "x": plantilla.x},
                      dims=("y", "x")).rio.write_crs(config.CRS_SALIDA)
    da = da.rio.write_nodata(0)
    da.rio.to_raster(config.GIVONI_MOD_DIR / f"{nombre}.tif")


def guardar_mapa(cod, zonas, ruta_png, subtitulo, plantilla):
    import mapa_base
    etq = {num: f"{txt} - {estr}" for num, txt, estr, _ in zonas}
    presentes = sorted(set(cod[cod > 0].flatten().tolist()))
    colores = [PALETA[(n - 1) % len(PALETA)] for n in presentes]
    cmap = mcolors.ListedColormap(colores)
    fronteras = [n - 0.5 for n in presentes] + [presentes[-1] + 0.5]
    norm = mcolors.BoundaryNorm(fronteras, cmap.N)
    leyenda = [(col, etq[n][:36]) for n, col in zip(presentes, colores)]
    mapa_base.dibujar_mapa(cod, plantilla, cmap, norm,
                           f"Givoni modificado - Colombia ({subtitulo})",
                           leyenda, ruta_png)


def abrir(path):
    return rioxarray.open_rasterio(path, masked=True).squeeze()


def main():
    config.GIVONI_MOD_DIR.mkdir(parents=True, exist_ok=True)
    zonas = cargar_zonas()
    print(f"Zonas 'Givoni Mod' cargadas: {len(zonas)}")

    # leyenda entero <-> texto
    leyenda = pd.DataFrame([(n, txt, estr) for n, txt, estr, _ in zonas],
                           columns=["codigo", "zona", "estrategia"])
    leyenda.to_csv(config.GIVONI_MOD_DIR / "givoni_mod_leyenda.csv",
                   index=False, encoding="utf-8")

    plantilla = None
    mensuales = []
    for mes in range(1, 13):
        etiqueta = config.MESES[mes - 1]
        t = abrir(config.TEMP_FINAL_DIR / f"temp_{etiqueta}.tif")
        hr = abrir(config.HR_FINAL_DIR / f"hr_{etiqueta}.tif")
        if plantilla is None:
            plantilla = t
        cod = clasificar(t.values, hr.values, zonas)
        guardar_raster(cod, plantilla, f"givoni_mod_{etiqueta}")
        mensuales.append(cod)
        print(f"  mes {mes:2d} ({etiqueta}): "
              f"{len(set(cod[cod>0].flatten().tolist()))} zonas")

    # Anual por PROMEDIO: clasificar el promedio anual de T y HR.
    t_an = abrir(config.TEMP_FINAL_DIR / "temp_00_anual.tif")
    hr_an = abrir(config.HR_FINAL_DIR / "hr_00_anual.tif")
    cod_prom = clasificar(t_an.values, hr_an.values, zonas)
    guardar_raster(cod_prom, plantilla, "givoni_mod_00_anual_promedio")
    guardar_mapa(cod_prom, zonas,
                 config.GIVONI_MOD_MAPA_PNG.with_name("givoni_mod_anual_promedio.png"),
                 "promedio anual", plantilla)

    # Anual por MODA con desempate por el promedio anual. Lo usa la unión (21).
    stack = np.stack(mensuales, axis=0)
    codigos_posibles = [n for n, _, _, _ in zonas]  # orden de hoja (ascendente)
    cod, stats = moda_mensual(stack, codigos_posibles, cod_prom)
    guardar_raster(cod, plantilla, "givoni_mod_00_anual")
    guardar_mapa(cod, zonas, config.GIVONI_MOD_MAPA_PNG, "moda mensual",
                 plantilla)

    print("-" * 50)
    print(f"Píxeles con empate de moda: {stats['n_empates']}")
    print(f"  resueltos por promedio anual: {stats['n_por_promedio']}")
    print(f"  resueltos por menor código:   {stats['n_por_menor_codigo']}")

    etq = {num: txt for num, txt, _, _ in zonas}
    total = int((cod > 0).sum())
    print("-" * 50)
    print("Zonas Givoni Mod (media anual):")
    for n in sorted(set(cod[cod > 0].flatten().tolist())):
        pct = 100 * int((cod == n).sum()) / total
        print(f"  {n:2d} {etq[n]:8s} {pct:5.1f}%")
    # "sin zona": píxeles con dato en algún mes pero sin zona dominante (0).
    con_dato = (stack > 0).any(axis=0)
    sin = int((con_dato & (cod == 0)).sum())
    print(f"Celdas con dato pero sin zona: {sin}")
    print(f"Mapa: {config.GIVONI_MOD_MAPA_PNG.name}")


if __name__ == "__main__":
    main()
