"""
Paso 09 - Serie mensual CHIRPS 1991-2020 en cada estación apta.

Para el quantile mapping necesitamos, en la ubicación de cada estación, la
serie mensual CHIRPS (satélite) emparejada con la serie IDEAM (observada).

Proceso (cómputo en Google Earth Engine):
  1. Construye server-side una ImageCollection de 360 totales mensuales CHIRPS
     (suma de días por mes), igual que en el paso 01.
  2. Extrae la serie en cada estación con getRegion(), UNA ESTACIÓN A LA VEZ
     (evita toda ambigüedad: todas las filas son de ese punto).
  3. Guarda un CSV largo: codigo, anio, mes, chirps_mm.

La extracción es reanudable: si el CSV ya tiene estaciones, se omiten.

    python src/09_chirps_en_estaciones.py
"""

import config  # primero: fija PROJ/GDAL

import time

import ee
import pandas as pd

CHIRPS_ID = "UCSB-CHG/CHIRPS/DAILY"
ESCALA_M = 5566          # ~0.05° en metros (resolución nativa CHIRPS)


def inicializar_ee():
    try:
        ee.Initialize(project=config.GEE_PROJECT)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=config.GEE_PROJECT)


def coleccion_mensual(chirps):
    """ImageCollection server-side: 360 totales mensuales (suma de días)."""
    n_meses = (config.ANIO_FIN - config.ANIO_INICIO + 1) * 12
    base = ee.Date.fromYMD(config.ANIO_INICIO, 1, 1)
    chirps = chirps.select("precipitation")

    def _total(offset):
        offset = ee.Number(offset)
        inicio = base.advance(offset, "month")
        fin = inicio.advance(1, "month")
        total = chirps.filterDate(inicio, fin).sum()
        return total.set("system:time_start", inicio.millis())

    indices = ee.List.sequence(0, n_meses - 1)
    return ee.ImageCollection(indices.map(_total))


def extraer_estacion(col, lon, lat, codigo, reintentos=3):
    """Serie mensual CHIRPS en un punto -> DataFrame (codigo, anio, mes, mm)."""
    punto = ee.Geometry.Point([lon, lat])
    for intento in range(reintentos):
        try:
            datos = col.getRegion(punto, scale=ESCALA_M).getInfo()
            break
        except Exception as e:
            if intento == reintentos - 1:
                raise
            time.sleep(2 * (intento + 1))  # espera creciente y reintenta
    cols = datos[0]
    df = pd.DataFrame(datos[1:], columns=cols)
    banda = [c for c in cols if c not in
             ("id", "longitude", "latitude", "time")][0]
    df = df.rename(columns={banda: "chirps_mm"})
    df["fecha"] = pd.to_datetime(df["time"], unit="ms")
    df["anio"] = df["fecha"].dt.year
    df["mes"] = df["fecha"].dt.month
    df["codigo"] = codigo
    return df[["codigo", "anio", "mes", "chirps_mm"]]


def ya_procesadas():
    """Códigos ya presentes en el CSV de salida (para reanudar)."""
    if config.CHIRPS_EN_ESTACIONES_CSV.exists():
        prev = pd.read_csv(config.CHIRPS_EN_ESTACIONES_CSV, dtype={"codigo": str})
        return set(prev["codigo"]), prev
    return set(), None


def main():
    inicializar_ee()
    aptas = pd.read_csv(config.IDEAM_ESTACIONES_APTAS_CSV, dtype={"codigo": str})
    hechas, prev = ya_procesadas()
    pendientes = aptas[~aptas["codigo"].isin(hechas)]
    print(f"Estaciones aptas: {len(aptas)} | ya hechas: {len(hechas)} | "
          f"pendientes: {len(pendientes)}")

    chirps = ee.ImageCollection(CHIRPS_ID)
    col = coleccion_mensual(chirps)

    partes = [prev] if prev is not None else []
    for i, r in enumerate(pendientes.itertuples(), start=1):
        partes.append(extraer_estacion(col, r.lon, r.lat, r.codigo))
        if i % 50 == 0:
            # Guardado incremental (por si se corta, no se pierde lo hecho).
            pd.concat(partes, ignore_index=True).to_csv(
                config.CHIRPS_EN_ESTACIONES_CSV, index=False, encoding="utf-8")
            print(f"  {i}/{len(pendientes)} estaciones procesadas...")

    salida = pd.concat(partes, ignore_index=True).sort_values(
        ["codigo", "anio", "mes"])
    salida.to_csv(config.CHIRPS_EN_ESTACIONES_CSV, index=False, encoding="utf-8")

    print("-" * 55)
    print(f"Estaciones con serie CHIRPS: {salida['codigo'].nunique()}")
    print(f"Filas (estación-mes):        {len(salida)}")
    print(f"Guardado en: {config.CHIRPS_EN_ESTACIONES_CSV}")


if __name__ == "__main__":
    main()
