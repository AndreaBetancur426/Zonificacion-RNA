"""
Paso 25 - Estadísticas por superzona para la tabla T5 del artículo.

Resume la tabla por celda del paso 23 en una tabla por SUPERZONA con las
columnas de la Tabla T5 de Resultados: combinación dominante, número de
combinaciones Köppen x Givoni, celdas, área %, elevación (mediana y rango)
y medias de precipitación, temperatura y humedad anuales.

Entrada:  data/processed/zonificacion_reducida/zonificacion_reducida_celdas.csv
Salidas:  data/processed/zonificacion_reducida/superzonas_estadisticas.csv
          (+ versión _excel.csv, separador ';' y coma decimal)

    python src/25_estadisticas_superzonas.py
"""

import config  # primero: fija PROJ/GDAL/PATH

import pandas as pd


def main():
    celda_csv = config.REDUCCION_DIR / "zonificacion_reducida_celdas.csv"
    df = pd.read_csv(celda_csv)

    total = len(df)
    filas = []
    for sup, g in df.groupby("superzona"):
        nombre = (g["superzona_nombre"].iloc[0]
                  if "superzona_nombre" in g.columns else f"Z{int(sup)}")
        filas.append({
            "superzona": int(sup),
            "nombre": nombre,
            "dominante": g["dominante"].iloc[0],
            "n_combinaciones": int(g["combinacion"].nunique()),
            "celdas": len(g),
            "area_pct": round(100 * len(g) / total, 2),
            "elev_mediana": round(g["elev"].median(), 0),
            "elev_min": round(g["elev"].min(), 0),
            "elev_max": round(g["elev"].max(), 0),
            "precip_anual_mm": round(g["precip_anual"].mean(), 0),
            "temp_anual_c": round(g["temp_anual"].mean(), 1),
            "hr_anual_pct": round(g["hr_anual"].mean(), 1),
        })
    t5 = pd.DataFrame(filas).sort_values("area_pct", ascending=False)

    out = config.REDUCCION_DIR / "superzonas_estadisticas.csv"
    t5.to_csv(out, index=False, encoding="utf-8")
    # Versión para Excel en español: separador ';' y coma decimal.
    t5.to_csv(out.with_name(out.stem + "_excel.csv"), index=False,
              sep=";", decimal=",", encoding="utf-8-sig")

    print("-" * 55)
    print(f"Superzonas: {len(t5)} | celdas: {total}")
    print(t5.to_string(index=False))
    print("-" * 55)
    print(f"Tabla: {out.name} (+ _excel.csv)")


if __name__ == "__main__":
    main()
