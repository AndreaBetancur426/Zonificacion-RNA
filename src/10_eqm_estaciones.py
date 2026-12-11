"""
Paso 10 - Corrección de sesgo por Mapeo de Cuantiles Empírico (EQM).

Replica el procedimiento de qmap::doQmapQUANT aplicado MES A MES sobre las
series mensuales, en cada estación (esquema Point-to-Pixel: ya tenemos la serie
CHIRPS del píxel que contiene cada estación, del paso 09).

Para cada estación y cada mes calendario (ene..dic):
  1. Se toman los valores OBSERVADOS (IDEAM) y SATÉLITE (CHIRPS) de ese mes.
  2. Se construyen sus distribuciones acumuladas empíricas (eCDF) muestreadas
     en una rejilla común de cuantiles (p = 0..1).
  3. La función de transferencia corrige cada valor CHIRPS:
         P_cor = ecdf_obs^{-1}( ecdf_sat( P_raw ) )
     implementada por doble interpolación lineal:
         p     = interp(P_raw ; sat_q, p_grid)   # cuantil del valor en el sat.
         P_cor = interp(p     ; p_grid, obs_q)   # valor de ese cuantil en obs.
  4. Fuera del rango calibrado se aplica una corrección aditiva constante
     igual a la del extremo (comportamiento por defecto de qmap, type="tricub"
     -> aquí lineal con extrapolación de borde).

Salidas:
  - chirps_c_serie.csv  : serie mensual corregida (CHIRPS-C) por estación.
  - chirps_c_normal.csv : normal mensual calculada sobre CHIRPS-C.

    python src/10_eqm_estaciones.py
"""

import config  # primero: fija PROJ/GDAL

import numpy as np
import pandas as pd

import datos_ideam


def ajustar_eqm(obs, sat, n_cuant):
    """Devuelve (p_grid, sat_q, obs_q): las eCDF muestreadas en cuantiles.

    obs, sat: arrays 1D de valores observados y satélite para un mes dado.
    """
    p_grid = np.linspace(0.0, 1.0, n_cuant)
    sat_q = np.quantile(sat, p_grid)
    obs_q = np.quantile(obs, p_grid)
    return p_grid, sat_q, obs_q


def aplicar_eqm(valores, p_grid, sat_q, obs_q):
    """Aplica la función de transferencia a 'valores' (serie satélite).

    Doble interpolación: valor -> cuantil (en sat) -> valor corregido (en obs).
    La corrección fuera del rango calibrado usa un desplazamiento aditivo
    constante igual al del cuantil extremo (evita extrapolar sin control).
    """
    # 1) cuantil de cada valor dentro de la distribución satélite.
    p = np.interp(valores, sat_q, p_grid)
    # 2) valor correspondiente a ese cuantil en la distribución observada.
    corr = np.interp(p, p_grid, obs_q)

    # Corrección aditiva constante fuera del rango calibrado (bordes).
    delta_bajo = obs_q[0] - sat_q[0]
    delta_alto = obs_q[-1] - sat_q[-1]
    corr = np.where(valores < sat_q[0], valores + delta_bajo, corr)
    corr = np.where(valores > sat_q[-1], valores + delta_alto, corr)

    # La precipitación no puede ser negativa.
    return np.clip(corr, 0.0, None)


def corregir_estacion(ideam_est, chirps_est, n_cuant):
    """EQM mes a mes para una estación. Devuelve la serie CHIRPS-C."""
    salida = []
    for mes in range(1, 13):
        obs = ideam_est.loc[ideam_est["mes"] == mes, "precip_mm"].to_numpy()
        sat_mes = chirps_est[chirps_est["mes"] == mes]
        if len(obs) < 2 or len(sat_mes) < 2:
            continue  # sin datos suficientes para ese mes

        p_grid, sat_q, obs_q = ajustar_eqm(obs, sat_mes["chirps_mm"].to_numpy(),
                                           n_cuant)
        corr = aplicar_eqm(sat_mes["chirps_mm"].to_numpy(),
                           p_grid, sat_q, obs_q)
        sub = sat_mes[["codigo", "anio", "mes"]].copy()
        sub["chirps_c_mm"] = corr
        salida.append(sub)
    return pd.concat(salida, ignore_index=True) if salida else None


def main():
    ideam = datos_ideam.cargar_series_mensuales()
    chirps = pd.read_csv(config.CHIRPS_EN_ESTACIONES_CSV, dtype={"codigo": str})
    aptas = pd.read_csv(config.IDEAM_ESTACIONES_APTAS_CSV, dtype={"codigo": str})

    codigos = aptas["codigo"].unique()
    print(f"Aplicando EQM a {len(codigos)} estaciones...")

    partes = []
    for i, cod in enumerate(codigos, start=1):
        ideam_est = ideam[ideam["codigo"] == cod]
        chirps_est = chirps[chirps["codigo"] == cod]
        if ideam_est.empty or chirps_est.empty:
            continue
        res = corregir_estacion(ideam_est, chirps_est, config.EQM_N_CUANTILES)
        if res is not None:
            partes.append(res)
        if i % 200 == 0:
            print(f"  {i}/{len(codigos)} estaciones...")

    serie_c = pd.concat(partes, ignore_index=True)
    serie_c.to_csv(config.CHIRPS_C_SERIE_CSV, index=False, encoding="utf-8")

    # Normal corregida: promedio de la serie CHIRPS-C por estación y mes.
    normal_c = (serie_c.groupby(["codigo", "mes"])["chirps_c_mm"].mean()
                .reset_index().rename(columns={"chirps_c_mm": "normal_mm"}))
    normal_c.to_csv(config.CHIRPS_C_NORMAL_CSV, index=False, encoding="utf-8")

    print("-" * 55)
    print(f"Estaciones corregidas: {serie_c['codigo'].nunique()}")
    print(f"Serie CHIRPS-C:  {len(serie_c)} filas -> {config.CHIRPS_C_SERIE_CSV.name}")
    print(f"Normal CHIRPS-C: {len(normal_c)} filas -> {config.CHIRPS_C_NORMAL_CSV.name}")


if __name__ == "__main__":
    main()
