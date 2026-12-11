"""
Paso 08 - Lista maestra de estaciones aptas para el quantile mapping.

Combina dos filtros de calidad ya calculados:
  - Cobertura OMM (paso 06): la estación cumple la regla 3-y-5 en los 12 meses.
  - Reproduce la normal oficial (paso 07): error medio < ERROR_MAX_PCT.

Guarda un CSV con las estaciones que pasan AMBOS filtros (código, ubicación,
altitud, error), que será la base de calibración del quantile mapping.

    python src/08_estaciones_aptas.py
"""

import config  # primero: fija PROJ/GDAL

import pandas as pd

import datos_ideam


def main():
    cat = datos_ideam.cargar_catalogo()
    cob = pd.read_csv(config.IDEAM_COBERTURA_OMM_CSV, dtype={"codigo": str})
    err = pd.read_csv(config.IDEAM_ERROR_NORMAL_CSV, dtype={"codigo": str})

    # Filtro OMM: estaciones que cumplen en los 12 meses.
    aptas_omm = (cob.groupby("codigo")["cumple_omm"].sum() == 12)
    cods_omm = set(aptas_omm[aptas_omm].index)

    # Filtro error: por debajo del umbral configurado.
    cods_error = set(err.loc[err["error_mad_pct"] < config.ERROR_MAX_PCT, "codigo"])

    # Intersección: deben cumplir AMBOS.
    aptas = cods_omm & cods_error

    salida = cat[cat["codigo"].isin(aptas)].copy()
    salida = salida.merge(err, on="codigo", how="left")
    salida.to_csv(config.IDEAM_ESTACIONES_APTAS_CSV, index=False, encoding="utf-8")

    print(f"Estaciones en catálogo:              {len(cat)}")
    print(f"Cumplen OMM (12 meses):              {len(cods_omm)}")
    print(f"Error < {config.ERROR_MAX_PCT:.0f}%:                      {len(cods_error)}")
    print(f"APTAS (ambos criterios):             {len(salida)}")
    print(f"Lista guardada en: {config.IDEAM_ESTACIONES_APTAS_CSV}")


if __name__ == "__main__":
    main()
