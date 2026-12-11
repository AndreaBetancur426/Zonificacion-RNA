"""
Utilidades compartidas para los datos del IDEAM.

Centraliza la lectura del catálogo de estaciones y de las series mensuales,
evitando repetir la misma lógica (y la limpieza del código) en cada script.
"""

import config  # primero: fija PROJ/GDAL

import pandas as pd


def _limpiar_codigo(serie):
    """Código de estación como texto, sin el '.0' que arrastran los CSV."""
    return serie.astype(str).str.strip().str.replace(r"\.0$", "", regex=True)


def cargar_catalogo():
    """Catálogo de estaciones (paso 04) con el código ya normalizado."""
    cat = pd.read_csv(config.IDEAM_CATALOGO_CSV, dtype={"codigo": str})
    cat["codigo"] = _limpiar_codigo(cat["codigo"])
    return cat


def cargar_series_mensuales():
    """Series mensuales IDEAM (paso 05) con el código ya normalizado."""
    df = pd.read_csv(config.IDEAM_SERIES_MENSUAL_CSV, dtype={"codigo": str})
    df["codigo"] = _limpiar_codigo(df["codigo"])
    return df
