"""
Configuración central del proyecto de zonificación bioclimática de Colombia.

Todas las rutas se resuelven de forma relativa a la raíz del proyecto, de modo
que los scripts funcionan sin importar desde dónde se ejecuten.
"""

import os
import sys
from pathlib import Path

# --- Corrección de PROJ (IMPORTANTE, debe ir antes de importar pyproj) -------
# En este equipo hay una instalación de PostgreSQL/PostGIS con un proj.db
# antiguo que se cuela en las variables de entorno globales y rompe pyproj.
# Forzamos que se use el proj.db del entorno conda activo.
_PROJ_DIR = Path(sys.prefix) / "Library" / "share" / "proj"
if (_PROJ_DIR / "proj.db").exists():
    os.environ["PROJ_LIB"] = str(_PROJ_DIR)
    os.environ["PROJ_DATA"] = str(_PROJ_DIR)

# GDAL también puede verse afectado por rutas externas.
_GDAL_DIR = Path(sys.prefix) / "Library" / "share" / "gdal"
if _GDAL_DIR.exists():
    os.environ["GDAL_DATA"] = str(_GDAL_DIR)

# --- Corrección del PATH (DLLs nativas) -------------------------------------
# En este equipo hay DLLs externas en el PATH (PostgreSQL, etc.) que chocan
# con las del entorno conda y provocan CRASHES nativos (p. ej. LAPACK/OpenBLAS
# de numpy muere sin traza). Dejamos en PATH SOLO las rutas del entorno activo.
_PREFIX = Path(sys.prefix)
_RUTAS_ENTORNO = [
    str(_PREFIX),
    str(_PREFIX / "Library" / "mingw-w64" / "bin"),
    str(_PREFIX / "Library" / "usr" / "bin"),
    str(_PREFIX / "Library" / "bin"),
    str(_PREFIX / "Scripts"),
    str(_PREFIX / "bin"),
]
# Conservamos también System32 (DLLs básicas de Windows).
_SYS32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
_RUTAS_ENTORNO.append(_SYS32)
os.environ["PATH"] = os.pathsep.join(_RUTAS_ENTORNO)

# --- Rutas base -------------------------------------------------------------
# config.py vive en src/, así que la raíz del proyecto es su carpeta padre.
ROOT = Path(__file__).resolve().parent.parent

DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"

# Aseguramos que las carpetas de salida existan.
for _d in (DATA_PROCESSED, OUTPUTS):
    _d.mkdir(parents=True, exist_ok=True)

# --- Límite de Colombia (DANE, shapefile de país ya disuelto, EPSG:4326) ----
# Un único polígono nacional que incluye San Andrés y Providencia.
LIMITE_COLOMBIA = DATA_RAW / "COLOMBIA" / "COLOMBIA.shp"

# --- IDEAM (normales y series de precipitación) -----------------------------
# Excel de normales 1991-2020 por estación (sirve como catálogo).
IDEAM_NORMALES_XLSX = DATA_RAW / "precip_1991_2020.xlsx"
# Catálogo de estaciones limpio que genera el paso 04.
IDEAM_CATALOGO_CSV = DATA_PROCESSED / "ideam_catalogo_estaciones.csv"
# Descargas de DHIME: archivos diarios .data (uno por estación), en la raíz.
IDEAM_DHIME_DIR = ROOT / "ideam_dhime"
# Series mensuales resultantes (formato largo), que genera el paso 05.
IDEAM_SERIES_MENSUAL_CSV = DATA_PROCESSED / "ideam_series_mensual.csv"
# Serie mensual CHIRPS extraída en cada estación apta (paso 09).
CHIRPS_EN_ESTACIONES_CSV = DATA_PROCESSED / "chirps_en_estaciones.csv"
# Salidas del EQM (paso 10): serie corregida y normal corregida por estación.
CHIRPS_C_SERIE_CSV = DATA_PROCESSED / "chirps_c_serie.csv"
CHIRPS_C_NORMAL_CSV = DATA_PROCESSED / "chirps_c_normal.csv"

# --- DEM (paso 12) ----------------------------------------------------------
# SRTM 30 m remuestreado en GEE a la grilla de CHIRPS (~0.05°), EPSG:4326.
DEM_GEE = "USGS/SRTMGL1_003"
DEM_TIF = DATA_PROCESSED / "dem_srtm_colombia.tif"
# Elevación extraída en cada estación apta (para el regression kriging).
ESTACIONES_ELEV_CSV = DATA_PROCESSED / "estaciones_con_elevacion.csv"

# --- Regression kriging (paso 13) -------------------------------------------
# Carpeta de salida de los rasters de precipitación corregida e interpolada.
PRECIP_FINAL_DIR = DATA_PROCESSED / "precip_corregida_kriging"
# Modelo de variograma de pykrige ('exponential', 'spherical', 'gaussian').
VARIOGRAMA = "exponential"

# --- Temperatura (normales IDEAM + regression kriging) ----------------------
# Excel de normales de temperatura media mensual 1991-2020 por estación.
TEMP_NORMALES_XLSX = DATA_RAW / "Tmed_1991_2020.xlsx"
# Catálogo de temperatura con los 12 valores mensuales (lo genera el paso 04).
TEMP_CATALOGO_CSV = DATA_PROCESSED / "temp_catalogo_estaciones.csv"
# Elevación del DEM en las estaciones de temperatura (paso 14).
TEMP_ESTACIONES_ELEV_CSV = DATA_PROCESSED / "temp_estaciones_con_elevacion.csv"
# Rasters de temperatura interpolada (paso 15).
TEMP_FINAL_DIR = DATA_PROCESSED / "temp_kriging"

# --- Humedad relativa (normales IDEAM + regression kriging) -----------------
# Excel de normales de HR media mensual 1991-2020 por estación (en %).
HR_NORMALES_XLSX = DATA_RAW / "HR_1991_2020.xlsx"
HR_CATALOGO_CSV = DATA_PROCESSED / "hr_catalogo_estaciones.csv"
HR_ESTACIONES_ELEV_CSV = DATA_PROCESSED / "hr_estaciones_con_elevacion.csv"
HR_FINAL_DIR = DATA_PROCESSED / "hr_kriging"

# --- Köppen-Geiger (paso 16) ------------------------------------------------
# Raster categórico con la clase Köppen y el mapa/leyenda.
KOPPEN_TIF = DATA_PROCESSED / "koppen_colombia.tif"
KOPPEN_MAPA_PNG = OUTPUTS / "koppen_colombia.png"
# Convención estacional GLOBAL (fallback, hemisferio norte):
# verano = abril..septiembre. Se usa solo para celdas sin zona asignada o si
# KOPPEN_ESTACIONAL_REGIONAL = False.
MESES_VERANO = [4, 5, 6, 7, 8, 9]        # AMJJAS
MESES_INVIERNO = [10, 11, 12, 1, 2, 3]   # ONDEFM

# Régimen estacional REGIONAL por zona geográfica (región natural + subzona).
# En Köppen: verano = época seca ; invierno = época de lluvia.
# Fuente de verdad editable (una fila por zona, meses como índices 1..12).
REGIMEN_ESTACIONAL_CSV = DATA_RAW / "regimen_estacional_zonas.csv"
# Raster de zonas (código entero por zona) que produce el paso 22.
ZONAS_ESTACIONALES_TIF = DATA_PROCESSED / "zonas_estacionales.tif"
ZONAS_ESTACIONALES_CSV = DATA_PROCESSED / "zonas_estacionales_leyenda.csv"
# Si True, el paso 16 usa la partición seca/lluvia por celda (raster de zonas);
# si False, usa la convención global de arriba para todo el país.
KOPPEN_ESTACIONAL_REGIONAL = True

# GeoJSON con las 5 regiones naturales (ANDINA, CARIBE, PACÍFICA, ORINOQUÍA,
# AMAZONÍA), EPSG:4326. La región Insular (islas) no viene aparte: se marca
# con el bbox de San Andrés y Providencia (ver ISLAS_BBOX).
REGIONES_GEOJSON = (DATA_RAW / "MGN_ADM_MPIO_GRAFICO2024geopackage"
                    / "colombia_regions.geojson")
# Geopackage de municipios DANE (para recortar subzonas por municipio).
MUNICIPIOS_GPKG = (DATA_RAW / "MGN_ADM_MPIO_GRAFICO2024geopackage"
                   / "MGN_ADM_MPIO_GRAFICO2024geopackage.gpkg")
MUNICIPIOS_COL_CODIGO = "mpio_cdpmp"   # código DANE único (depto+municipio)
# Departamentos disueltos desde el geopackage de municipios (para mapas).
DEPARTAMENTOS_GPKG = DATA_PROCESSED / "departamentos.gpkg"

# Bbox de la región Insular (San Andrés, Providencia y Santa Catalina).
# [min_lon, min_lat, max_lon, max_lat]
ISLAS_BBOX = [-81.80, 12.40, -81.30, 13.42]

# Cortes de latitud (°N) para las franjas de la región ANDINA (de la tabla):
#   norte > 7 ; centro norte 5..7 ; centro sur 3..5 ; sur < 3
ANDINA_CORTES_LAT = {"norte": 7.0, "centro_norte": 5.0, "centro_sur": 3.0}

# Municipios (código DANE mpio_cdpmp) que definen las subzonas por cuenca/litoral.
MUNICIPIOS_PACIFICA_SUR = [   # litoral de Nariño (7)
    "52835",  # San Andrés de Tumaco
    "52520",  # Francisco Pizarro
    "52473",  # Mosquera (Nariño)
    "52390",  # La Tola
    "52250",  # El Charco
    "52696",  # Santa Bárbara (de Iscuandé)
    "52490",  # Olaya Herrera
]
MUNICIPIOS_CARIBE_SUR = [     # cuencas de los ríos Sinú (15) y San Jorge (9)
    # --- Sinú (Córdoba) ---
    "23090",  # Canalete
    "23162",  # Cereté
    "23168",  # Chimá
    "23189",  # Ciénaga de Oro
    "23300",  # Cotorra
    "23464",  # Momil
    "23001",  # Montería
    "23586",  # Purísima (de la Concepción)
    "23672",  # San Antero
    "23675",  # San Bernardo del Viento
    "23678",  # San Carlos
    "23686",  # San Pelayo
    "23417",  # Santa Cruz de Lorica
    "23807",  # Tierralta
    "23855",  # Valencia
    # --- San Jorge (Córdoba y Sucre) ---
    "23068",  # Ayapel
    "23079",  # Buenavista (Córdoba)
    "70124",  # Caimito (Sucre)
    "23350",  # La Apartada
    "23466",  # Montelíbano
    "23570",  # Pueblo Nuevo
    "23580",  # Puerto Libertador
    "70678",  # San Benito Abad (Sucre)
    "70708",  # San Marcos (Sucre)
]
MUNICIPIOS_AMAZONIA_SUR = [   # sector de Leticia (2)
    "91001",  # Leticia
    "91540",  # Puerto Nariño
]

# --- Givoni modificado (paso 19) --------------------------------------------
# Excel con las zonas del diagrama (vértices Temp/HR por zona), hoja 'Givoni Mod'.
GIVONI_XLSX = DATA_RAW / "Givonni.xlsx"
GIVONI_MOD_HOJA = "Givoni Mod"
GIVONI_MOD_DIR = DATA_PROCESSED / "givoni_mod"
GIVONI_MOD_MAPA_PNG = OUTPUTS / "givoni_mod_anual.png"

# --- Unión Köppen x Givoni (paso 21) ----------------------------------------
# Carpeta de salida del cruce (raster + tabla de combinaciones + estilo + mapa).
UNION_DIR = DATA_PROCESSED / "zonificacion_bioclimatica"
# Mapa PNG de la zonificación (el sufijo orig/mod se añade en el paso 21).
UNION_MAPA_PNG = OUTPUTS / "zonificacion_bioclimatica.png"

# --- Reducción de zonas por clustering jerárquico (paso 23) -----------------
# Agrupa las combinaciones Köppen x Givoni (paso 21) por similitud climática
# (Ward sobre 36 variables mensuales z-score) sin alterar la zonificación base.
# Nº de superzonas: None -> solo genera el dendrograma y para; un entero ->
# genera el raster reducido y la leyenda.
REDUCCION_K = 12
# Tras cortar en k superzonas, las que tengan menos de este % de área se
# absorben en su superzona más cercana del árbol (0 = no absorber).
REDUCCION_AREA_MIN = 0.5
REDUCCION_DIR = DATA_PROCESSED / "zonificacion_reducida"
REDUCCION_DENDRO_PNG = OUTPUTS / "zonificacion_dendrograma.png"
REDUCCION_MAPA_PNG = OUTPUTS / "zonificacion_reducida.png"
# Silueta media de Rousseeuw (1987) como diagnóstico para elegir k: se evalúan
# los cortes k=2..este máximo del árbol de Ward y se guarda la curva silueta-k.
REDUCCION_K_MAX_SILUETA = 20
REDUCCION_SILUETA_PNG = OUTPUTS / "zonificacion_silueta.png"

# --- Red neuronal MLP (paso 24) ---------------------------------------------
# Clasificador supervisado de las superzonas bioclimáticas (paso 23) a partir
# de las 36 variables mensuales + elevación (sin coordenadas).
RED_DIR = DATA_PROCESSED / "red_neuronal"
RED_MAPA_REAL_PNG = OUTPUTS / "red_mapa_real.png"
RED_MAPA_PRED_PNG = OUTPUTS / "red_mapa_predicho.png"

# Nº de cuantiles para construir las eCDF del EQM (como el 'nquant' de qmap).
EQM_N_CUANTILES = 100

# Mínimo de días con dato para aceptar un total mensual.
DIAS_MIN_MES = 26

# Error máximo (%) de la normal calculada vs la oficial para aceptar una
# estación en el quantile mapping. Las que superan este error se descartan.
ERROR_MAX_PCT = 10.0

# Rutas de salida del diagnóstico de validación y de la lista maestra.
IDEAM_ERROR_NORMAL_CSV = DATA_PROCESSED / "ideam_error_normal.csv"
IDEAM_ESTACIONES_APTAS_CSV = DATA_PROCESSED / "ideam_estaciones_aptas.csv"
IDEAM_COBERTURA_OMM_CSV = DATA_PROCESSED / "ideam_cobertura_omm.csv"

# --- Google Earth Engine ----------------------------------------------------
GEE_PROJECT = "zonificacion-bioclimatica-col"

# --- Parámetros CHIRPS / normal climatológica -------------------------------
ANIO_INICIO = 1991
ANIO_FIN = 2020  # inclusivo

# Sistema de referencia de salida.
CRS_SALIDA = "EPSG:4326"

# Bounding box de Colombia (lon/lat).
# Se usa como región de descarga en GEE: una geometría de 5 vértices mantiene
# la petición pequeña (un contorno detallado supera el límite de payload de
# 10 MB de GEE). El recorte fino al contorno real se hace localmente en el
# paso 02. Añadimos un pequeño margen para no cortar píxeles de borde.
_MARGEN = 0.1
BBOX_COLOMBIA = [
    -81.7356 - _MARGEN,  # min lon (incluye San Andrés y Providencia)
    -4.2294 - _MARGEN,   # min lat
    -66.8472 + _MARGEN,  # max lon
    13.3947 + _MARGEN,   # max lat
]

# Nombres de meses para etiquetar las salidas.
MESES = [
    "01_enero", "02_febrero", "03_marzo", "04_abril",
    "05_mayo", "06_junio", "07_julio", "08_agosto",
    "09_septiembre", "10_octubre", "11_noviembre", "12_diciembre",
]
