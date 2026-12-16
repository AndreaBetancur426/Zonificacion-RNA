"""
Paso 23 - Reducción de zonas por clustering jerárquico (Ward).

Agrupa las combinaciones Köppen x Givoni de la zonificación (paso 21) en un
número menor de "superzonas", por SIMILITUD CLIMÁTICA, sin alterar la
zonificación base.

Método:
  1. Perfil de cada combinación = MEDIA de 36 variables mensuales (12 precip +
     12 temp + 12 HR) sobre las celdas de esa combinación.
  2. Estandarización z-score por variable (media 0, desv 1), para que precip
     (mm) no domine sobre temp (°C) y HR (%).
  3. Clustering jerárquico aglomerativo de WARD sobre los perfiles.
  4. El dendrograma guía la elección del número de superzonas k.

Flujo en dos pasadas (parámetro config.REDUCCION_K):
  - REDUCCION_K = None  -> guarda el DENDROGRAMA y la curva de SILUETA media
                           (Rousseeuw, 1987) para k=2..K_MAX; para.
                           Míralos y define k.
  - REDUCCION_K = <int> -> corta el árbol en k superzonas, repinta el raster y
                           guarda la leyenda (composición + combinación dominante).
                           También guarda la curva de silueta marcando el k
                           elegido frente al óptimo de silueta.

Entradas: zonificacion_mod.tif, combinaciones_mod.csv, precip/temp/HR mensuales,
DEM SRTM.
Salidas: dendrograma PNG y, con k fijado, raster reducido + leyenda + mapa +
tabla por celda (lon, lat, elev, precip/temp/HR anuales y mensuales, superzona).

    python src/23_reducir_zonas.py
"""

import config  # primero: fija PROJ/GDAL/PATH

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rioxarray
import xarray as xr
from scipy.cluster.hierarchy import linkage, dendrogram, fcluster
from sklearn.metrics import silhouette_score


def cargar_serie(carpeta, patron):
    """Apila los 12 GeoTIFF mensuales -> (12, ny, nx)."""
    capas = []
    for mes in range(1, 13):
        etiqueta = config.MESES[mes - 1]
        da = rioxarray.open_rasterio(carpeta / patron.format(etiqueta),
                                     masked=True).squeeze()
        capas.append(da.values)
    return np.stack(capas, axis=0)


def perfiles_por_zona(zonif, tabla):
    """Media de las 36 variables mensuales por combinación (código de zona).

    Devuelve (codigos, X, stack): X es (n_zonas, 36) en el orden de 'codigos';
    stack es el cubo (36, ny, nx) con las 36 variables mensuales por celda
    (12 precip + 12 temp + 12 HR), reutilizado para la tabla por celda.
    """
    prec = cargar_serie(config.PRECIP_FINAL_DIR, "precip_c_{}.tif")
    temp = cargar_serie(config.TEMP_FINAL_DIR, "temp_{}.tif")
    hr = cargar_serie(config.HR_FINAL_DIR, "hr_{}.tif")
    stack = np.concatenate([prec, temp, hr], axis=0)   # (36, ny, nx)

    codigos = tabla["codigo"].tolist()
    X = np.full((len(codigos), 36), np.nan)
    for i, cod in enumerate(codigos):
        mask = zonif == cod
        if not mask.any():
            continue
        # media por variable sobre las celdas de la zona (ignora NaN)
        vals = stack[:, mask]                 # (36, n_celdas)
        X[i] = np.nanmean(vals, axis=1)
    return codigos, X, stack


def nombres_variables():
    pref = [f"P{m:02d}" for m in range(1, 13)]
    pret = [f"T{m:02d}" for m in range(1, 13)]
    preh = [f"H{m:02d}" for m in range(1, 13)]
    return pref + pret + preh


def zscore(X):
    """Estandariza por columna; columnas constantes quedan en 0."""
    mu = np.nanmean(X, axis=0)
    sd = np.nanstd(X, axis=0)
    sd_safe = np.where(sd == 0, 1.0, sd)
    return (X - mu) / sd_safe


def guardar_dendrograma(Z, etiquetas):
    fig, ax = plt.subplots(figsize=(10, 9))
    dendrogram(Z, labels=etiquetas, orientation="right", ax=ax,
               leaf_font_size=7, color_threshold=0)
    ax.set_title("Dendrograma de combinaciones Köppen × Givoni (Ward)\n"
                 "corta a la altura deseada para fijar k")
    ax.set_xlabel("Distancia de fusión (Ward)")
    fig.tight_layout()
    fig.savefig(config.REDUCCION_DENDRO_PNG, dpi=140, bbox_inches="tight")
    plt.close(fig)


def guardar_silueta(Z, Xz, k_elegido=None):
    """Curva de silueta media (Rousseeuw, 1987) para cortes k=2..K_MAX del
    árbol de Ward; marca el k óptimo (máxima silueta) y, si se da, el elegido.

    Para cada combinación i: s(i) = (b - a) / max(a, b), con a = distancia
    media a su propio grupo y b = mínima distancia media a los demás grupos.
    La silueta media de un corte resume compacidad y separación: cuanto mayor,
    mejor definido queda el corte. Como Ward opera en espacio euclidiano, la
    silueta se calcula con distancia euclidiana sobre los perfiles z-score.
    OJO: la silueta tiende a favorecer pocos grupos; es una guía a combinar
    con el dendrograma y el umbral de área, no un criterio único.

    Devuelve (k_optimo, ks, siluetas).
    """
    k_max = min(config.REDUCCION_K_MAX_SILUETA, len(Xz) - 1)
    ks = list(range(2, k_max + 1))
    sil = [silhouette_score(Xz, fcluster(Z, t=k, criterion="maxclust"))
           for k in ks]
    k_opt = ks[int(np.argmax(sil))]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(ks, sil, marker="o", ms=4, lw=1.2, color="navy")
    ax.axvline(k_opt, color="green", ls="--", lw=1,
               label=f"óptimo silueta: k={k_opt} ({max(sil):.3f})")
    if k_elegido is not None:
        s_el = (f"{sil[ks.index(k_elegido)]:.3f}" if k_elegido in ks
                else "fuera de rango")
        ax.axvline(k_elegido, color="red", ls="--", lw=1,
                   label=f"elegido: k={k_elegido} ({s_el})")
    ax.set_xlabel("número de superzonas k (corte maxclust del árbol de Ward)")
    ax.set_ylabel("silueta media")
    ax.set_title("Silueta media por corte k (Rousseeuw, 1987)\n"
                 "mayor = grupos más compactos y mejor separados")
    ax.set_xticks(ks)
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(config.REDUCCION_SILUETA_PNG, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return k_opt, ks, sil


def destino_al_subir(Z, etiquetas_super, n_hojas, pequenas):
    """Para cada superzona pequeña, la 1a superzona GRANDE que aparece al subir
    el árbol de Ward desde sus celdas.

    Recorre las fusiones en orden de distancia acumulando, bajo cada nodo, el
    conjunto de superzonas que contiene. Cuando el nodo de una superzona pequeña
    se fusiona con algo que ya trae una superzona grande, esa grande es el destino.
    Devuelve {superzona_pequena: superzona_grande}.
    """
    grandes = lambda conj: {s for s in conj if s not in pequenas}
    contenido = {i: {int(etiquetas_super[i])} for i in range(n_hojas)}
    destino = {}
    next_id = n_hojas
    for a, b, _dist, _n in Z:
        a, b = int(a), int(b)
        union = contenido[a] | contenido[b]
        g = grandes(union)
        if g:
            # toda superzona pequeña presente en esta unión que aún no tenga
            # destino, lo recibe ahora (la grande más cercana en el tiempo).
            for s in union:
                if s in pequenas and s not in destino:
                    destino[s] = min(g)  # determinista
        contenido[next_id] = union
        next_id += 1
    return destino


def absorber_pequenas(zonif, codigos, etiquetas_super, tabla, Z):
    """Reasigna las superzonas con área < REDUCCION_AREA_MIN a la superzona
    grande más cercana en el árbol."""
    umbral = config.REDUCCION_AREA_MIN
    if not umbral or umbral <= 0:
        return etiquetas_super

    cod2super = {c: int(s) for c, s in zip(codigos, etiquetas_super)}
    area = tabla.assign(sup=tabla["codigo"].map(cod2super)) \
                .groupby("sup")["area_pct"].sum()
    pequenas = {int(s) for s, a in area.items() if a < umbral}
    if not pequenas:
        return etiquetas_super

    remap = destino_al_subir(Z, etiquetas_super, len(codigos), pequenas)
    nuevo = np.array([remap.get(int(s), int(s)) for s in etiquetas_super])
    print(f"Absorbidas {len(pequenas)} superzonas <{umbral}%: {remap}")
    return nuevo


def renumerar_por_area(etiquetas_super, codigos, tabla):
    """Renumera las superzonas a enteros consecutivos 1..n por área descendente.

    Tras el corte de Ward (+ absorción) los IDs son arbitrarios (huecos del
    árbol). Se reordenan por extensión: la superzona más extensa queda como 1.
    En las salidas se muestran como Z1..Zn (leyenda, mapa, QML).
    """
    cod2super = {c: int(s) for c, s in zip(codigos, etiquetas_super)}
    area = (tabla.assign(sup=tabla["codigo"].map(cod2super))
                 .groupby("sup")["area_pct"].sum()
                 .sort_values(ascending=False))
    remap = {int(viejo): i + 1 for i, viejo in enumerate(area.index)}
    print("Renumeración por área: "
          + ", ".join(f"{v}->Z{n}" for v, n in remap.items()))
    return np.array([remap[int(s)] for s in etiquetas_super])


def exportar_celdas_csv(salida, plantilla, stack, ley, celda_csv,
                        zonif, tabla):
    """Tabla por CELDA con las variables climáticas y la zonificación asignada.

    Columnas: lon, lat, elev (DEM), precip_anual (mm), temp_anual (°C),
    hr_anual (%), los 12 valores mensuales de cada variable (P01..P12,
    T01..T12, H01..H12), la combinación ORIGINAL Köppen x Givoni de la celda
    (código y etiqueta), la superzona reducida y su dominante.
    Solo celdas válidas de Colombia.
    """
    xs, ys = np.meshgrid(plantilla.x.values, plantilla.y.values)
    validas = salida > 0

    # Elevación del DEM, alineado a la grilla de salida.
    dem = rioxarray.open_rasterio(config.DEM_TIF, masked=True).squeeze()
    if dem.shape != salida.shape:
        dem = dem.rio.reproject_match(plantilla)
    elev = dem.values[validas]

    # El stack es (36, ny, nx): 0:12 precip, 12:24 temp, 24:36 HR.
    P = stack[0:12, :, :][:, validas]     # (12, n_celdas) precip mensual (mm)
    T = stack[12:24, :, :][:, validas]    # (12, n_celdas) temp mensual (°C)
    H = stack[24:36, :, :][:, validas]    # (12, n_celdas) HR mensual (%)

    dom_map = {r.superzona: r.dominante for r in ley.itertuples()}
    sup = salida[validas].astype(int)

    # Clasificación original Köppen x Givoni de la celda (código 1..38).
    comb_map = dict(zip(tabla["codigo"].astype(int), tabla["combinacion"]))
    comb_cod = zonif[validas].astype(int)

    datos = {
        "lon": np.round(xs[validas], 4),
        "lat": np.round(ys[validas], 4),
        "elev": np.round(elev, 1),
        "precip_anual": np.round(np.nansum(P, axis=0), 1),
        "temp_anual": np.round(np.nanmean(T, axis=0), 2),
        "hr_anual": np.round(np.nanmean(H, axis=0), 1),
        "combinacion_cod": comb_cod,
        "combinacion": [comb_map.get(c, "") for c in comb_cod],
        "superzona": sup,
        "superzona_nombre": [f"Z{s}" for s in sup],
        "dominante": [dom_map.get(s, "") for s in sup],
    }
    for m in range(12):
        datos[f"P{m + 1:02d}"] = np.round(P[m], 1)
    for m in range(12):
        datos[f"T{m + 1:02d}"] = np.round(T[m], 2)
    for m in range(12):
        datos[f"H{m + 1:02d}"] = np.round(H[m], 1)

    df = pd.DataFrame(datos)
    df.to_csv(celda_csv, index=False, encoding="utf-8")
    # Versión para Excel en español: separador ';' y coma decimal.
    celda_xlsx_csv = celda_csv.with_name(celda_csv.stem + "_excel.csv")
    df.to_csv(celda_xlsx_csv, index=False, sep=";", decimal=",",
              encoding="utf-8-sig")
    return int(validas.sum())


def escribir_qml(ruta_qml, entradas):
    """Escribe un .qml de simbología 'paletted' (mismo formato del paso 20).

    entradas: lista de (valor:int, color_hex:str, etiqueta:str). Se guarda con
    el mismo nombre base que el raster, así QGIS lo aplica por defecto.
    """
    def esc(s):
        return (str(s).replace("&", "&amp;").replace('"', "&quot;")
                .replace("<", "&lt;").replace(">", "&gt;"))
    filas = "\n".join(
        f'          <paletteEntry value="{v}" color="{c}" '
        f'label="{esc(lab)}" alpha="255"/>'
        for v, c, lab in entradas)
    qml = f'''<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.0" styleCategories="Symbology">
  <pipe>
    <rasterrenderer type="paletted" band="1" opacity="1">
      <colorPalette>
{filas}
      </colorPalette>
    </rasterrenderer>
  </pipe>
</qgis>
'''
    ruta_qml.write_text(qml, encoding="utf-8")


def guardar_resultado(zonif, codigos, etiquetas_super, tabla, plantilla, stack):
    """Repinta el raster con la superzona de cada celda y guarda leyenda+mapa."""
    config.REDUCCION_DIR.mkdir(parents=True, exist_ok=True)

    # mapa código original -> superzona
    cod2super = {cod: int(s) for cod, s in zip(codigos, etiquetas_super)}
    salida = np.zeros_like(zonif, dtype=np.int16)
    for cod, sup in cod2super.items():
        salida[zonif == cod] = sup

    # raster
    da = xr.DataArray(salida, coords={"y": plantilla.y, "x": plantilla.x},
                      dims=("y", "x")).rio.write_crs(config.CRS_SALIDA)
    da = da.rio.write_nodata(0)
    out_tif = config.REDUCCION_DIR / "zonificacion_reducida.tif"
    da.rio.to_raster(out_tif)

    # leyenda: por superzona, composición y combinación dominante (por área)
    tabla = tabla.copy()
    tabla["superzona"] = tabla["codigo"].map(cod2super)
    filas = []
    for sup, g in tabla.groupby("superzona"):
        g = g.sort_values("celdas", ascending=False)
        comp = ", ".join(g["combinacion"].tolist())
        filas.append({
            "superzona": int(sup),
            "nombre": f"Z{int(sup)}",
            "n_combinaciones": len(g),
            "celdas": int(g["celdas"].sum()),
            "area_pct": round(float(g["area_pct"].sum()), 2),
            "dominante": g["combinacion"].iloc[0],
            "composicion": comp,
        })
    ley = pd.DataFrame(filas).sort_values("area_pct", ascending=False)
    ley_csv = config.REDUCCION_DIR / "zonificacion_reducida_leyenda.csv"
    ley.to_csv(ley_csv, index=False, encoding="utf-8")

    # Tabla por CELDA con variables climáticas + clasificación original + superzona.
    celda_csv = config.REDUCCION_DIR / "zonificacion_reducida_celdas.csv"
    n_celdas = exportar_celdas_csv(salida, plantilla, stack, ley, celda_csv,
                                   zonif, tabla)

    # mapa cartográfico con mapa_base (colores cualitativos por superzona)
    import matplotlib.colors as mcolors
    import mapa_base
    supers = sorted(set(cod2super.values()))
    base = (plt.get_cmap("tab20").colors + plt.get_cmap("tab20b").colors)
    colores = {s: base[i % len(base)] for i, s in enumerate(supers)}
    hexcol = {s: "#%02x%02x%02x" % tuple(int(255 * c) for c in colores[s])
              for s in supers}
    cmap = mcolors.ListedColormap([colores[s] for s in supers])
    fronteras = [s - 0.5 for s in supers] + [supers[-1] + 0.5]
    norm = mcolors.BoundaryNorm(fronteras, cmap.N)
    dom = {r.superzona: r.dominante for r in ley.itertuples()}
    leyenda = [(hexcol[s], f"Z{s} - {dom.get(s, '')}") for s in supers]
    mapa_base.dibujar_mapa(
        salida, plantilla, cmap, norm,
        f"Zonificación bioclimática reducida ({len(supers)} superzonas)",
        leyenda, config.REDUCCION_MAPA_PNG)

    # .qml con los MISMOS colores del mapa PNG, junto al raster: QGIS lo aplica
    # por defecto al cargar la capa (igual que los rásters de los pasos 19/21).
    entradas = [(s, hexcol[s], f"Z{s} - {dom.get(s, '')}") for s in supers]
    escribir_qml(out_tif.with_suffix(".qml"), entradas)

    return out_tif, ley_csv, ley, celda_csv, n_celdas


def main():
    plantilla = rioxarray.open_rasterio(
        config.UNION_DIR / "zonificacion_mod.tif", masked=True).squeeze()
    zonif = np.nan_to_num(plantilla.values, nan=0).astype(int)
    tabla = pd.read_csv(config.UNION_DIR / "combinaciones_mod.csv")

    codigos, X, stack = perfiles_por_zona(zonif, tabla)
    etiquetas = [f"{c} {lab}" for c, lab in zip(codigos, tabla["combinacion"])]

    # zonas sin perfil (sin celdas) no deberían existir, pero por si acaso:
    sin_perfil = np.isnan(X).all(axis=1)
    if sin_perfil.any():
        print(f"AVISO: {int(sin_perfil.sum())} zonas sin celdas, excluidas.")
    Xz = zscore(X)
    Xz = np.nan_to_num(Xz, nan=0.0)

    Z = linkage(Xz, method="ward")

    if config.REDUCCION_K is None:
        guardar_dendrograma(Z, etiquetas)
        k_opt, ks, sil = guardar_silueta(Z, Xz)
        print("-" * 55)
        print(f"Combinaciones analizadas: {len(codigos)}  (36 variables z-score)")
        print(f"Dendrograma: {config.REDUCCION_DENDRO_PNG.name}")
        print(f"Silueta:     {config.REDUCCION_SILUETA_PNG.name}  "
              f"(óptimo k={k_opt}, silueta={max(sil):.3f})")
        print("k:silueta -> " + ", ".join(f"{k}:{s:.2f}"
                                          for k, s in zip(ks, sil)))
        print("Define config.REDUCCION_K (nº de superzonas) y vuelve a correr.")
        return

    k = int(config.REDUCCION_K)
    etiquetas_super = fcluster(Z, t=k, criterion="maxclust")
    s_k = silhouette_score(Xz, etiquetas_super)
    guardar_silueta(Z, Xz, k_elegido=k)
    etiquetas_super = absorber_pequenas(zonif, codigos, etiquetas_super, tabla, Z)
    etiquetas_super = renumerar_por_area(etiquetas_super, codigos, tabla)
    n_final = len(set(int(s) for s in etiquetas_super))
    print(f"Superzonas tras absorción y renumeración: {n_final} (de k={k})")
    out_tif, ley_csv, ley, celda_csv, n_celdas = guardar_resultado(
        zonif, codigos, etiquetas_super, tabla, plantilla, stack)

    print("-" * 55)
    print(f"Superzonas finales: {n_final} (corte k={k}, tras absorción <"
          f"{config.REDUCCION_AREA_MIN}%)")
    print(f"Silueta media del corte k={k}: {s_k:.3f}  "
          f"(curva: {config.REDUCCION_SILUETA_PNG.name})")
    for r in ley.itertuples():
        print(f"  Z{r.superzona:<2d} {r.area_pct:5.1f}%  dom={r.dominante:14s}"
              f"  ({r.n_combinaciones} comb.)")
    print(f"Raster:  {out_tif.name}")
    print(f"Estilo:  {out_tif.with_suffix('.qml').name} (mismos colores del mapa)")
    print(f"Leyenda: {ley_csv.name}")
    print(f"Celdas:  {celda_csv.name} ({n_celdas} filas)")
    print(f"Mapa:    {config.REDUCCION_MAPA_PNG.name}")


if __name__ == "__main__":
    main()
