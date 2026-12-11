"""
Paso 07 - Validar las series mensuales IDEAM contra la normal oficial.

Calcula la normal mensual desde las series del paso 05 (promedio de cada mes
sobre 1991-2020) y la compara con la normal oficial del Excel (columnas
ENE..DIC). Si ambas coinciden, confirma que las series reproducen la normal
oficial del IDEAM y son fiables para el quantile mapping.

Reporta el error medio absoluto por estación y un resumen global.

    python src/07_validar_normal.py
"""

import config  # primero: fija PROJ/GDAL

import pandas as pd

import datos_ideam

MESES_ABBR = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN",
              "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]


def normales_desde_series(df):
    """Normal mensual por estación: índice=codigo, columnas=1..12 (mm)."""
    return (df.groupby(["codigo", "mes"])["precip_mm"].mean()
              .unstack("mes"))


def _col_codigo(df):
    """Encuentra la columna 'CODIGO' sin depender de tildes/mayúsculas."""
    import unicodedata

    def normaliza(s):
        s = unicodedata.normalize("NFKD", str(s))
        s = "".join(c for c in s if not unicodedata.combining(c))
        return s.strip().upper()

    for c in df.columns:
        if normaliza(c) == "CODIGO":
            return c
    raise KeyError(f"No se encontró columna de código. Columnas: {list(df.columns)}")


def cargar_normales_oficiales():
    """Normal oficial del Excel indexada por código (columnas ENE..DIC)."""
    df = pd.read_excel(config.IDEAM_NORMALES_XLSX, sheet_name="Hoja1", header=0)
    col = _col_codigo(df)
    df[col] = (df[col].astype(str).str.strip()
               .str.replace(r"\.0$", "", regex=True))
    return df.set_index(col)


def main():
    calc = normales_desde_series(datos_ideam.cargar_series_mensuales())
    oficial = cargar_normales_oficiales()

    registros = []
    sin_oficial = 0
    for cod, fila_calc in calc.iterrows():
        if cod not in oficial.index:
            sin_oficial += 1
            continue
        fila_ofi = oficial.loc[cod]
        difs = []
        for i, mes in enumerate(MESES_ABBR, start=1):
            v_calc = fila_calc.get(i)
            v_ofi = pd.to_numeric(fila_ofi.get(mes), errors="coerce")
            if pd.notna(v_calc) and pd.notna(v_ofi) and v_ofi:
                difs.append(abs((v_calc - v_ofi) / v_ofi) * 100)
        if difs:
            registros.append({"codigo": cod,
                              "error_mad_pct": sum(difs) / len(difs)})

    res = pd.DataFrame(registros)
    res.to_csv(config.IDEAM_ERROR_NORMAL_CSV, index=False, encoding="utf-8")

    err = res["error_mad_pct"]
    print(f"Estaciones comparadas:        {len(err)}")
    print(f"Estaciones sin normal oficial: {sin_oficial}")
    print("-" * 55)
    print(f"Error medio absoluto (%): media  = {err.mean():.2f}")
    print(f"                         mediana = {err.median():.2f}")
    print(f"                         p90     = {err.quantile(0.90):.2f}")
    print(f"                         máximo  = {err.max():.2f}")
    print("-" * 55)
    print(f"Estaciones con error < 5%:  {(err < 5).sum()} "
          f"({(err < 5).mean() * 100:.1f}%)")
    print(f"Estaciones con error < 10%: {(err < 10).sum()} "
          f"({(err < 10).mean() * 100:.1f}%)")
    print(f"Errores por estación guardados en: {config.IDEAM_ERROR_NORMAL_CSV}")


if __name__ == "__main__":
    main()
