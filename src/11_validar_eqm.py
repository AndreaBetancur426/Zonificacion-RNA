"""
Paso 11 - Validar la corrección EQM (CHIRPS crudo vs CHIRPS-C vs IDEAM).

Compara, en las estaciones, la normal mensual de:
  - CHIRPS crudo  (satélite sin corregir)
  - CHIRPS-C      (satélite corregido por EQM, paso 10)
frente a la normal observada IDEAM (la "verdad" en tierra).

Si el EQM funcionó, el error de CHIRPS-C debe ser mucho menor que el del crudo.
Reporta sesgo medio (mm) y error absoluto medio (%) antes y después.

    python src/11_validar_eqm.py
"""

import config  # primero: fija PROJ/GDAL

import numpy as np
import pandas as pd

import datos_ideam


def normal_por_estacion_mes(df, col):
    """Promedio de 'col' por estación y mes -> DataFrame (codigo, mes, col)."""
    return df.groupby(["codigo", "mes"])[col].mean().reset_index()


def main():
    ideam = datos_ideam.cargar_series_mensuales()
    crudo = pd.read_csv(config.CHIRPS_EN_ESTACIONES_CSV, dtype={"codigo": str})
    corr = pd.read_csv(config.CHIRPS_C_NORMAL_CSV, dtype={"codigo": str})

    # Normales (promedio por estación-mes) de cada fuente.
    n_ideam = normal_por_estacion_mes(ideam, "precip_mm").rename(
        columns={"precip_mm": "ideam"})
    n_crudo = normal_por_estacion_mes(crudo, "chirps_mm").rename(
        columns={"chirps_mm": "crudo"})
    n_corr = corr.rename(columns={"normal_mm": "corr"})

    # Unir las tres por estación-mes.
    m = n_ideam.merge(n_crudo, on=["codigo", "mes"]).merge(
        n_corr, on=["codigo", "mes"])

    # Métricas frente a IDEAM.
    m["sesgo_crudo"] = m["crudo"] - m["ideam"]
    m["sesgo_corr"] = m["corr"] - m["ideam"]
    valido = m["ideam"] > 0
    m["ape_crudo"] = np.where(valido, np.abs(m["sesgo_crudo"]) / m["ideam"] * 100, np.nan)
    m["ape_corr"] = np.where(valido, np.abs(m["sesgo_corr"]) / m["ideam"] * 100, np.nan)

    print(f"Pares estación-mes comparados: {len(m)}")
    print("-" * 55)
    print(f"{'':20}{'CRUDO':>12}{'CORREGIDO':>14}")
    print(f"{'Sesgo medio (mm)':20}{m['sesgo_crudo'].mean():12.2f}"
          f"{m['sesgo_corr'].mean():14.2f}")
    print(f"{'Sesgo abs medio (mm)':20}{m['sesgo_crudo'].abs().mean():12.2f}"
          f"{m['sesgo_corr'].abs().mean():14.2f}")
    print(f"{'Error abs medio (%)':20}{m['ape_crudo'].mean():12.2f}"
          f"{m['ape_corr'].mean():14.2f}")
    print(f"{'Error mediano (%)':20}{m['ape_crudo'].median():12.2f}"
          f"{m['ape_corr'].median():14.2f}")
    print("-" * 55)
    mejora = m["ape_crudo"].mean() - m["ape_corr"].mean()
    print(f"Reducción del error medio: {mejora:.2f} puntos porcentuales")


if __name__ == "__main__":
    main()
