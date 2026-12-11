"""
Paso 05 - Series mensuales de precipitación IDEAM desde los .data diarios.

De la carpeta ideam_dhime/ (archivos 'PTPM_CON_INTER@<codigo>.data', diarios,
separados por '|') toma solo las estaciones presentes en el catálogo, limpia
valores anómalos, agrega a TOTAL MENSUAL (suma de días) exigiendo un mínimo de
días por mes, recorta a 1991-2020 y guarda todo en un CSV largo:

    codigo, anio, mes, precip_mm, n_dias

Ese CSV es la entrada para el quantile mapping.

    python src/05_series_mensuales_ideam.py
"""

import config  # primero: fija PROJ/GDAL

import re

import pandas as pd

import datos_ideam

# Umbral físico para descartar valores imposibles / centinelas (mm/día).
MAX_MM_DIA = 500.0


def codigo_de_archivo(path):
    m = re.search(r"@(\d+)\.data$", path.name)
    return m.group(1) if m else None


def serie_mensual_de_archivo(path):
    """Lee un .data diario y devuelve su total mensual válido (DataFrame)."""
    df = pd.read_csv(path, sep="|")
    df.columns = [c.strip() for c in df.columns]
    df["Fecha"] = pd.to_datetime(df["Fecha"], errors="coerce")
    df["Valor"] = pd.to_numeric(df["Valor"], errors="coerce")

    # Limpieza: fuera fechas/valores inválidos, negativos y anómalos.
    df = df.dropna(subset=["Fecha", "Valor"])
    df = df[(df["Valor"] >= 0) & (df["Valor"] <= MAX_MM_DIA)]

    # Recorte al periodo de interés.
    df = df[(df["Fecha"] >= "1991-01-01") & (df["Fecha"] <= "2020-12-31")]
    if df.empty:
        return None

    # Total mensual = suma de días; además contamos días con dato.
    g = df.set_index("Fecha").groupby(pd.Grouper(freq="MS"))["Valor"]
    mensual = g.agg(precip_mm="sum", n_dias="count").reset_index()

    # Un mes vale solo si tiene suficientes días observados.
    mensual = mensual[mensual["n_dias"] >= config.DIAS_MIN_MES]
    if mensual.empty:
        return None

    mensual["anio"] = mensual["Fecha"].dt.year
    mensual["mes"] = mensual["Fecha"].dt.month
    return mensual[["anio", "mes", "precip_mm", "n_dias"]]


def main():
    cods_cat = set(datos_ideam.cargar_catalogo()["codigo"])

    archivos = sorted(config.IDEAM_DHIME_DIR.glob("*.data"))
    print(f"Archivos .data encontrados: {len(archivos)}")

    filas = []
    procesadas = 0
    sin_datos = 0
    for a in archivos:
        cod = codigo_de_archivo(a)
        if cod is None or cod not in cods_cat:
            continue  # ignoramos estaciones que no están en el catálogo
        mensual = serie_mensual_de_archivo(a)
        if mensual is None:
            sin_datos += 1
            continue
        mensual.insert(0, "codigo", cod)
        filas.append(mensual)
        procesadas += 1
        if procesadas % 200 == 0:
            print(f"  procesadas {procesadas} estaciones...")

    if not filas:
        raise RuntimeError("No se generaron series mensuales.")

    salida = pd.concat(filas, ignore_index=True)
    salida.to_csv(config.IDEAM_SERIES_MENSUAL_CSV, index=False, encoding="utf-8")

    print("-" * 60)
    print(f"Estaciones del catálogo procesadas: {procesadas}")
    print(f"Estaciones sin datos válidos:       {sin_datos}")
    print(f"Filas (estación-mes) totales:       {len(salida)}")
    print(f"Guardado en: {config.IDEAM_SERIES_MENSUAL_CSV}")


if __name__ == "__main__":
    main()
