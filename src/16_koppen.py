"""
Paso 16 - Clasificación climática de Köppen-Geiger.

Combina los 12 rasters de temperatura media (paso 15) y los 12 de precipitación
corregida (paso 13) y aplica, celda a celda, el árbol de decisión de
Köppen-Geiger según data/raw/Koppen.txt.

Convención estacional:
  - Si config.KOPPEN_ESTACIONAL_REGIONAL = True (por defecto), el verano (época
    seca) y el invierno (época de lluvia) se definen POR CELDA según su zona
    geográfica (raster del paso 22 + tabla regimen_estacional_zonas.csv). Las
    celdas sin zona usan la convención global de abajo.
  - Si es False, se usa la convención global (hemisferio norte) para todo el país:
      verano   = abril..septiembre (AMJJAS)
      invierno = octubre..marzo    (ONDEFM)

Salidas:
  - koppen_colombia.tif : raster categórico (código entero por clase).
  - koppen_colombia.png : mapa con leyenda.

    python src/16_koppen.py
"""

import config  # primero: fija PROJ/GDAL

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import numpy as np
import pandas as pd
import rioxarray
import xarray as xr

# Código entero por clase Köppen (para el GeoTIFF) + color y etiqueta.
CLASES = {
    "Af": (1, "#0000fe", "Af - Selva tropical"),
    "Am": (2, "#0077ff", "Am - Monzón tropical"),
    "Aw": (3, "#46a9fa", "Aw - Sabana tropical"),
    "BWh": (4, "#fe0000", "BWh - Desierto cálido"),
    "BWk": (5, "#ff9695", "BWk - Desierto frío"),
    "BSh": (6, "#f5a300", "BSh - Estepa cálida"),
    "BSk": (7, "#ffdb63", "BSk - Estepa fría"),
    "Cfa": (8, "#c6ff4e", "Cfa - Templado sin estación seca, verano caluroso"),
    "Cfb": (9, "#66ff33", "Cfb - Templado sin estación seca, verano cálido"),
    "Cfc": (10, "#33c700", "Cfc - Templado sin estación seca, verano frío"),
    "Cwa": (11, "#96ff96", "Cwa - Templado invierno seco, verano caluroso"),
    "Cwb": (12, "#63c764", "Cwb - Templado invierno seco, verano cálido"),
    "Cwc": (13, "#329633", "Cwc - Templado invierno seco, verano frío"),
    "Csa": (14, "#ffff00", "Csa - Templado verano seco, caluroso"),
    "Csb": (15, "#c6c700", "Csb - Templado verano seco, cálido"),
    "Csc": (16, "#969600", "Csc - Templado verano seco, frío"),
    "ET": (17, "#b2b2b2", "ET - Tundra"),
    "EF": (18, "#666666", "EF - Hielo perpetuo"),
}


def cargar_serie(carpeta, patron):
    """Apila los 12 GeoTIFF mensuales -> array (12, ny, nx) + plantilla."""
    capas = []
    plantilla = None
    for mes in range(1, 13):
        etiqueta = config.MESES[mes - 1]
        da = rioxarray.open_rasterio(carpeta / patron.format(etiqueta),
                                     masked=True).squeeze()
        if plantilla is None:
            plantilla = da
        capas.append(da.values)
    return np.stack(capas, axis=0), plantilla


def _parse_meses(txt):
    """'4,5,6' -> [4,5,6] (enteros 1..12)."""
    return [int(x) for x in str(txt).split(",") if str(x).strip()]


def mascaras_estacionales(plantilla):
    """Construye (es_verano, es_invierno) de forma (12, ny, nx) booleanas.

    verano = época seca ; invierno = época de lluvia. Por celda según su zona
    (raster paso 22 + tabla de régimen). Celdas sin zona -> convención global.
    """
    ny = plantilla.rio.height
    nx = plantilla.rio.width

    # Fallback global (celdas sin zona o si no es regional).
    verano_glob = np.zeros((12, ny, nx), dtype=bool)
    inv_glob = np.zeros((12, ny, nx), dtype=bool)
    for m in config.MESES_VERANO:
        verano_glob[m - 1] = True
    for m in config.MESES_INVIERNO:
        inv_glob[m - 1] = True

    if not config.KOPPEN_ESTACIONAL_REGIONAL:
        return verano_glob, inv_glob

    # Raster de zonas (paso 22), alineado a la misma grilla.
    zona = rioxarray.open_rasterio(config.ZONAS_ESTACIONALES_TIF).squeeze().values
    zona = zona.astype(np.int32)

    # Régimen por zona: codigo -> (meses_seca, meses_lluvia).
    ley = pd.read_csv(config.ZONAS_ESTACIONALES_CSV)      # codigo, region, zona
    reg = pd.read_csv(config.REGIMEN_ESTACIONAL_CSV)      # region, zona, meses_*
    reg["region"] = reg["region"].str.strip()
    reg["zona"] = reg["zona"].str.strip()
    ley["region"] = ley["region"].str.strip()
    ley["zona"] = ley["zona"].str.strip()
    tabla = ley.merge(reg, on=["region", "zona"], how="left")

    es_verano = verano_glob.copy()
    es_invierno = inv_glob.copy()
    for _, fila in tabla.iterrows():
        cod = int(fila["codigo"])
        celdas = (zona == cod)
        if not celdas.any():
            continue
        secos = _parse_meses(fila["meses_seca"])
        lluvia = _parse_meses(fila["meses_lluvia"])
        # Resetear los 12 meses de esas celdas y fijar según la zona.
        for m in range(1, 13):
            es_verano[m - 1][celdas] = (m in secos)
            es_invierno[m - 1][celdas] = (m in lluvia)
    return es_verano, es_invierno


def clasificar(temp, prec, es_verano, es_invierno):
    """temp, prec, es_verano, es_invierno: (12, ny, nx).

    es_verano/es_invierno: máscaras booleanas por celda (verano=seca,
    invierno=lluvia).
    """
    ny, nx = temp.shape[1:]
    codigo = np.zeros((ny, nx), dtype=np.int16)  # 0 = sin dato / fuera

    # --- variables derivadas ---
    TMA = temp.mean(axis=0)
    Tfrio = temp.min(axis=0)
    Tcalido = temp.max(axis=0)
    Tmes10 = (temp > 10).sum(axis=0)          # nº meses con T > 10 °C
    PMA = prec.sum(axis=0)
    Pseco = prec.min(axis=0)                  # mes más seco del año
    Pluv = prec.max(axis=0)                   # mes más lluvioso del año

    # Partición estacional POR CELDA (verano=seca, invierno=lluvia).
    # Las máscaras son (12, ny, nx); para agregar por semestre enmascaramos.
    p_ver = np.where(es_verano, prec, np.nan)     # precip de meses de verano
    p_inv = np.where(es_invierno, prec, np.nan)   # precip de meses de invierno
    with np.errstate(invalid="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=RuntimeWarning)
            P_verano = np.nansum(p_ver, axis=0)
            P_invierno = np.nansum(p_inv, axis=0)
            # mes más seco/lluvioso dentro de cada semestre (ignora NaN del semestre)
            Pseco_S = np.nanmin(p_ver, axis=0)    # mes más seco del verano
            Pseco_LL = np.nanmin(p_inv, axis=0)   # mes más seco del invierno
            Pluv_LL = np.nanmax(p_inv, axis=0)    # mes más lluvioso del invierno

    valido = np.isfinite(TMA) & np.isfinite(PMA)

    # --- umbral de aridez (grupo B) ---
    # 70% de la lluvia en verano -> Pumbral = 2*TMA ; en invierno -> +28 ; si no +14
    frac_ver = np.divide(P_verano, PMA, out=np.full_like(PMA, np.nan),
                         where=PMA > 0)
    Pumbral = np.where(frac_ver >= 0.70, 2 * TMA,
                       np.where((1 - frac_ver) >= 0.70, 2 * TMA + 28,
                                2 * TMA + 14))

    es_B = valido & (PMA < 10 * Pumbral)

    def poner(clase, mask):
        codigo[mask & (codigo == 0)] = CLASES[clase][0]

    # ===== GRUPO B (prioridad) =====
    es_W = es_B & (PMA < 5 * Pumbral)
    es_S = es_B & ~es_W
    calido = TMA >= 18
    poner("BWh", es_W & calido)
    poner("BWk", es_W & ~calido)
    poner("BSh", es_S & calido)
    poner("BSk", es_S & ~calido)

    resto = valido & ~es_B  # celdas no áridas

    # ===== GRUPO A (tropical): Tfrio >= 18 =====
    es_A = resto & (Tfrio >= 18)
    es_Af = es_A & (Pseco >= 60)
    umbral_A = 100 - PMA / 25.0
    es_Am = es_A & ~es_Af & (Pseco >= umbral_A)
    es_Aw = es_A & ~es_Af & (Pseco < umbral_A)
    poner("Af", es_Af)
    poner("Am", es_Am)
    poner("Aw", es_Aw)

    # ===== GRUPO C (templado): Tcalido>10 & 0<Tfrio<18 =====
    es_C = resto & (Tcalido > 10) & (Tfrio > 0) & (Tfrio < 18)
    # subtipo de precipitación
    Cs = es_C & (Pseco_S < 40) & (Pseco_S < Pluv_LL / 3.0)
    Cw = es_C & ~Cs & (Pseco_LL < Pluv_LL / 10.0)
    Cf = es_C & ~Cs & ~Cw
    # subtipo de temperatura
    a = Tcalido >= 22
    b = ~a & (Tmes10 >= 4)
    c = ~a & ~b & (Tmes10 >= 1)
    poner("Cfa", Cf & a); poner("Cfb", Cf & b); poner("Cfc", Cf & c)
    poner("Cwa", Cw & a); poner("Cwb", Cw & b); poner("Cwc", Cw & c)
    poner("Csa", Cs & a); poner("Csb", Cs & b); poner("Csc", Cs & c)

    # ===== GRUPO E (polar): Tcalido <= 10 =====
    es_E = resto & (Tcalido <= 10)
    poner("ET", es_E & (Tcalido > 0))
    poner("EF", es_E & (Tcalido <= 0))

    return codigo


def guardar_raster(codigo, plantilla):
    da = xr.DataArray(codigo, coords={"y": plantilla.y, "x": plantilla.x},
                      dims=("y", "x")).rio.write_crs(config.CRS_SALIDA)
    da = da.rio.write_nodata(0)
    da.rio.to_raster(config.KOPPEN_TIF)


def guardar_mapa(codigo, plantilla):
    import mapa_base
    # Clases presentes (ordenadas por código), con su color exacto de CLASES.
    presentes = sorted(
        [(v[0], v[1], v[2]) for _, v in CLASES.items() if (codigo == v[0]).any()],
        key=lambda t: t[0])
    cods = [p[0] for p in presentes]
    colores = [p[1] for p in presentes]

    # Colormap/norm que respeta el color real de cada código (sin reindexar).
    # Construimos límites por código presente y un color por intervalo.
    cmap = mcolors.ListedColormap(colores)
    fronteras = [c - 0.5 for c in cods] + [cods[-1] + 0.5]
    norm = mcolors.BoundaryNorm(fronteras, cmap.N)

    leyenda = [(p[1], p[2]) for p in presentes]
    mapa_base.dibujar_mapa(
        codigo, plantilla, cmap, norm,
        "Clasificación climática de Köppen-Geiger\nColombia 1991-2020",
        leyenda, config.KOPPEN_MAPA_PNG)


def main():
    temp, plantilla = cargar_serie(config.TEMP_FINAL_DIR, "temp_{}.tif")
    prec, _ = cargar_serie(config.PRECIP_FINAL_DIR, "precip_c_{}.tif")
    print(f"temp {temp.shape}, prec {prec.shape}")

    modo = "regional por zona" if config.KOPPEN_ESTACIONAL_REGIONAL else "global (AMJJAS)"
    print(f"Convención estacional: {modo}")
    es_verano, es_invierno = mascaras_estacionales(plantilla)

    codigo = clasificar(temp, prec, es_verano, es_invierno)
    guardar_raster(codigo, plantilla)
    guardar_mapa(codigo, plantilla)

    # Resumen de áreas (nº de celdas por clase).
    inv = {v[0]: c for c, v in CLASES.items()}
    print("-" * 45)
    print("Clases Köppen encontradas (celdas):")
    total = (codigo > 0).sum()
    for cod in sorted(set(codigo[codigo > 0].flatten())):
        n = (codigo == cod).sum()
        print(f"  {inv[cod]:4s}: {n:6d}  ({100*n/total:5.1f}%)")
    print(f"Raster: {config.KOPPEN_TIF.name} | Mapa: {config.KOPPEN_MAPA_PNG.name}")


if __name__ == "__main__":
    main()
