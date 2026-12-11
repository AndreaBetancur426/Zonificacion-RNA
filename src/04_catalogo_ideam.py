"""
Paso 04 - Catálogos de estaciones IDEAM.

Lee los Excel de normales y genera:
  - Catálogo de PRECIPITACIÓN: metadatos (código, ubicación, altitud, OMM).
    Es el catálogo maestro de estaciones para el pipeline de precipitación.
  - Catálogos MENSUALES de TEMPERATURA y HUMEDAD RELATIVA: metadatos + los 12
    valores mensuales de la normal (ENE..DIC), que se interpolan directamente
    por regression kriging (no hay corrección de sesgo).

    python src/04_catalogo_ideam.py
"""

import config  # primero: fija PROJ/GDAL

import unicodedata

import pandas as pd

MESES_ABBR = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN",
              "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]


def _norm(s):
    """Normaliza un nombre de columna: sin tildes, mayúsculas, sin espacios."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.strip().upper()


def _buscar(df, *candidatos):
    """Devuelve el nombre real de la 1a columna que coincida (sin tildes)."""
    objetivo = {_norm(c) for c in candidatos}
    for col in df.columns:
        if _norm(col) in objetivo:
            return col
    raise KeyError(f"No se encontró ninguna de {candidatos}. "
                   f"Columnas: {list(df.columns)}")


def catalogo_precipitacion():
    df = pd.read_excel(config.IDEAM_NORMALES_XLSX, sheet_name="Hoja1", header=0)
    cat = pd.DataFrame({
        "codigo": df[_buscar(df, "CODIGO")].astype(str).str.strip(),
        "estacion": df[_buscar(df, "ESTACION", "NOMBRE")],
        "municipio": df[_buscar(df, "MUNICIPIO")],
        "departamento": df[_buscar(df, "DEPARTAMENTO")],
        "altitud": pd.to_numeric(df[_buscar(df, "ALTITUD (M)", "ELEVACION (M)")],
                                 errors="coerce"),
        "lon": pd.to_numeric(df[_buscar(df, "LONGITUD")], errors="coerce"),
        "lat": pd.to_numeric(df[_buscar(df, "LATITUD")], errors="coerce"),
        "cumplimiento_omm": pd.to_numeric(df[_buscar(df, "% DE CUMPLIMIENTO")],
                                          errors="coerce"),
    })
    cat = cat.dropna(subset=["lon", "lat"]).reset_index(drop=True)
    cat.to_csv(config.IDEAM_CATALOGO_CSV, index=False, encoding="utf-8")
    print(f"[precipitación] estaciones: {len(cat)} -> "
          f"{config.IDEAM_CATALOGO_CSV.name}")


def catalogo_mensual(xlsx, salida, prefijo, etiqueta, unidad):
    """Catálogo de una variable mensual (temperatura o HR): metadatos + 12
    valores ENE..DIC como columnas <prefijo>01.. <prefijo>12."""
    df = pd.read_excel(xlsx, sheet_name=0, header=0)
    cat = pd.DataFrame({
        "codigo": df[_buscar(df, "CODIGO")].astype(str).str.strip(),
        "estacion": df[_buscar(df, "ESTACION", "NOMBRE")],
        "departamento": df[_buscar(df, "DEPARTAMENTO")],
        "altitud": pd.to_numeric(df[_buscar(df, "ALTITUD (M)", "ELEVACION (M)")],
                                 errors="coerce"),
        "lon": pd.to_numeric(df[_buscar(df, "LONGITUD")], errors="coerce"),
        "lat": pd.to_numeric(df[_buscar(df, "LATITUD")], errors="coerce"),
    })
    for i, mes in enumerate(MESES_ABBR, start=1):
        cat[f"{prefijo}{i:02d}"] = pd.to_numeric(df[_buscar(df, mes)],
                                                 errors="coerce")

    cat = cat.dropna(subset=["lon", "lat"]).reset_index(drop=True)
    cat.to_csv(salida, index=False, encoding="utf-8")

    cols = [f"{prefijo}{i:02d}" for i in range(1, 13)]
    media = cat[cols].mean(axis=1)
    print(f"[{etiqueta}] estaciones: {len(cat)} -> {salida.name}")
    print(f"  rango anual aprox: {media.min():.1f} a {media.max():.1f} {unidad}")


def main():
    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    catalogo_precipitacion()
    catalogo_mensual(config.TEMP_NORMALES_XLSX, config.TEMP_CATALOGO_CSV,
                     "t", "temperatura", "°C")
    catalogo_mensual(config.HR_NORMALES_XLSX, config.HR_CATALOGO_CSV,
                     "hr", "humedad rel", "%")


if __name__ == "__main__":
    main()
