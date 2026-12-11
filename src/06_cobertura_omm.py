"""
Paso 06 - Diagnóstico de cobertura con criterio OMM (regla "3 y 5").

A partir de las series mensuales (paso 05), evalúa para cada estación y cada
mes del año (ene..dic) si cumple el criterio de la OMM (WMO-No. 1203) para que
el promedio de 30 años sea válido:

  - no más de 3 años CONSECUTIVOS faltantes, y
  - no más de 5 años faltantes en total (es decir, >= 25 de 30 años).

Reporta cuántas estaciones son aptas por mes y en los 12 meses, y guarda un
CSV con el detalle (codigo, mes, n_anios, max_racha, cumple_omm).

    python src/06_cobertura_omm.py
"""

import config  # primero: fija PROJ/GDAL

import pandas as pd

import datos_ideam

MAX_FALTANTES_TOTAL = 5       # <= 5 años faltantes de 30
MAX_FALTANTES_CONSEC = 3      # <= 3 años consecutivos faltantes
ANIOS = list(range(config.ANIO_INICIO, config.ANIO_FIN + 1))  # 1991..2020

SALIDA = config.IDEAM_COBERTURA_OMM_CSV


def max_racha_faltantes(anios_presentes):
    """Mayor número de años consecutivos faltantes en 1991-2020."""
    presentes = set(anios_presentes)
    racha = max_racha = 0
    for a in ANIOS:
        if a in presentes:
            racha = 0
        else:
            racha += 1
            max_racha = max(max_racha, racha)
    return max_racha


def main():
    df = datos_ideam.cargar_series_mensuales()

    registros = []
    for (cod, mes), g in df.groupby(["codigo", "mes"]):
        anios = g["anio"].unique()
        n = len(anios)
        faltantes = 30 - n
        racha = max_racha_faltantes(anios)
        cumple = (faltantes <= MAX_FALTANTES_TOTAL) and (racha <= MAX_FALTANTES_CONSEC)
        registros.append({"codigo": cod, "mes": mes, "n_anios": n,
                          "faltantes": faltantes, "max_racha": racha,
                          "cumple_omm": cumple})

    cob = pd.DataFrame(registros)
    cob.to_csv(SALIDA, index=False, encoding="utf-8")

    print(f"Estaciones distintas: {cob['codigo'].nunique()}")
    print("-" * 60)
    print("Estaciones aptas (cumplen OMM) por mes:")
    por_mes = cob[cob["cumple_omm"]].groupby("mes")["codigo"].nunique()
    for m in range(1, 13):
        print(f"  mes {m:2d}: {por_mes.get(m, 0)} estaciones")

    # Estaciones que cumplen en los 12 meses.
    aptas_por_est = cob.groupby("codigo")["cumple_omm"].sum()
    full = (aptas_por_est == 12).sum()
    print("-" * 60)
    print(f"Estaciones que cumplen OMM en los 12 meses: {full}")
    print(f"Estaciones que cumplen en >= 1 mes:        {(aptas_por_est >= 1).sum()}")
    print(f"Detalle guardado en: {SALIDA}")


if __name__ == "__main__":
    main()
