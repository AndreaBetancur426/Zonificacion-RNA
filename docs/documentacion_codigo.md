# Documentación del pipeline — Zonificación bioclimática de Colombia

Documento de referencia del proyecto completo: desde la corrección de la
precipitación satelital hasta la zonificación bioclimática final (unión de las
clasificaciones de Köppen-Geiger y Givoni). Explica, script por script, qué hace
cada parte, por qué se diseñó así y qué produce. El número del archivo es el
orden de ejecución.

---

## Visión general del flujo

```
CHIRPS (satélite)  + IDEAM (estaciones) ─► EQM ─► regression kriging ─► PRECIPITACIÓN CORREGIDA ┐
                                                                                                │
Temperatura (IDEAM) ─────────────────────► regression kriging ─► TEMPERATURA ──────────────────┤
                                                                                                ├─► KÖPPEN ──┐
Humedad relativa (IDEAM) ────────────────► regression kriging ─► HUMEDAD ───────────────────────┘           │
                                                                     │                                      ├─► ZONIFICACIÓN
                                              TEMPERATURA + HUMEDAD ──┴─► GIVONI ───────────────────────────┘    BIOCLIMÁTICA
```

Tres grandes bloques:
1. **Precipitación corregida** (pasos 01-13): CHIRPS corregido con IDEAM por
   quantile mapping empírico (EQM) e interpolado por regression kriging con DEM.
2. **Temperatura y humedad** (pasos 04, 14-18): normales IDEAM interpoladas por
   regression kriging con DEM (sin corrección de sesgo; son dato directo).
3. **Clasificaciones y unión** (pasos 16, 19-21): Köppen-Geiger, Givoni
   modificado y su cruce en la zonificación bioclimática.

### Mapa de scripts

| # | Script | Entrada | Salida |
|---|--------|---------|--------|
| — | `config.py` | — | parámetros y rutas compartidas |
| — | `datos_ideam.py` | — | funciones para leer catálogo y series |
| 01 | `01_normal_chirps.py` | CHIRPS (GEE) | 13 normales mensuales (GeoTIFF, bbox) |
| 02 | `02_recortar_local.py` | normales bbox + límite | normales recortadas a Colombia |
| 03 | `03_mapa_verificacion.py` | normal anual recortada | mapa PNG |
| 04 | `04_catalogo_ideam.py` | Excel de normales | catálogo de estaciones (CSV) |
| 05 | `05_series_mensuales_ideam.py` | `.data` diarios DHIME | series mensuales IDEAM (CSV) |
| 06 | `06_cobertura_omm.py` | series mensuales | diagnóstico OMM por estación-mes |
| 07 | `07_validar_normal.py` | series + Excel | error vs normal oficial |
| 08 | `08_estaciones_aptas.py` | cobertura + error | lista maestra de estaciones aptas |
| 09 | `09_chirps_en_estaciones.py` | CHIRPS (GEE) + aptas | serie CHIRPS en cada estación (CSV) |
| 10 | `10_eqm_estaciones.py` | series IDEAM + CHIRPS | CHIRPS-C corregido por EQM (CSV) |
| 11 | `11_validar_eqm.py` | crudo vs corregido vs IDEAM | diagnóstico del sesgo |
| 12 | `12_dem_gee.py` | SRTM (GEE) | DEM a la grilla + elevación en estaciones |
| 13 | `13_regression_kriging.py` | normal CHIRPS-C + DEM | precipitación corregida (12 + anual) |
| 14 | `14_temp_elevacion.py` | catálogo temp + DEM | elevación en estaciones de temperatura |
| 15 | `15_regression_kriging_temp.py` | normales temp + DEM | temperatura (12 + anual) |
| 16 | `16_koppen.py` | precip + temp + zonas estacionales (22) | clasificación Köppen (raster + mapa) |
| 17 | `17_hr_elevacion.py` | catálogo HR + DEM | elevación en estaciones de HR |
| 18 | `18_regression_kriging_hr.py` | normales HR + DEM | humedad relativa (12 + anual) |
| 19 | `19_givoni_mod.py` | temp + HR + hoja Givoni Mod | Givoni modificado 16 zonas (12 + anual promedio y moda) |
| 20 | `20_estilos_qgis.py` | leyendas | estilos `.qml` para QGIS |
| 21 | `21_union_koppen_givoni.py` | Köppen + Givoni | zonificación bioclimática (cruce) |
| 22 | `22_zonas_estacionales.py` | regiones + municipios DANE + tabla régimen | raster de zonas estacionales (insumo del paso 16) |
| 23 | `23_reducir_zonas.py` | zonificación (21) + precip/temp/HR | zonas reducidas por clustering Ward (dendrograma + raster + leyenda + tabla por celda) |
| 24 | `24_red_neuronal.py` | tabla por celda (23) | clasificador MLP de las superzonas (modelo + métricas + mapa predicho) |

> **Límite de Colombia:** se usa directamente el shapefile de país del DANE
> (`data/raw/COLOMBIA/COLOMBIA.shp`), que ya es un único polígono nacional en
> EPSG:4326 (incluye San Andrés y Providencia). Antes había un paso 01 que
> disolvía los municipios del MGN; se eliminó al disponer del límite ya
> disuelto.

---

## `config.py` — configuración central

No se ejecuta; es la "hoja de ajustes" que todos los scripts importan. Contiene:

- **Corrección de PROJ/GDAL:** este equipo tiene una instalación de
  PostgreSQL/PostGIS con un `proj.db` antiguo que se cuela en el PATH global y
  rompe `pyproj`. Al inicio del archivo se fuerza el uso del `proj.db` del
  entorno conda activo (`PROJ_LIB`, `PROJ_DATA`, `GDAL_DATA`). **Por esto
  `import config` va siempre primero**, antes de cualquier librería geoespacial.
- **Rutas base** (`ROOT`, `DATA_RAW`, `DATA_PROCESSED`, `OUTPUTS`), resueltas de
  forma relativa para que el proyecto sea portable.
- **Parámetros del periodo** (`ANIO_INICIO=1991`, `ANIO_FIN=2020`), CRS de salida
  (`EPSG:4326`), bounding box de Colombia, umbrales de calidad
  (`DIAS_MIN_MES=26`, `ERROR_MAX_PCT=10`) y rutas de todas las salidas.

Idea clave: cualquier valor que se pueda querer cambiar (periodo, umbrales,
rutas) vive aquí y en un solo lugar.

---

## `datos_ideam.py` — utilidades compartidas

Módulo pequeño que centraliza la lectura de datos del IDEAM para no repetir
código. Dos funciones:

- `cargar_catalogo()` — lee el catálogo de estaciones (paso 05) con el código ya
  normalizado como texto.
- `cargar_series_mensuales()` — lee las series mensuales (paso 06) igual.

La función interna `_limpiar_codigo()` resuelve un problema recurrente: al
guardar/leer CSV, los códigos numéricos arrastran un `.0` (p. ej. `26180160.0`)
que rompe los cruces. Aquí se eliminan de una vez.

---

## 01 — `01_normal_chirps.py`

**Qué hace:** calcula en Google Earth Engine la **normal climatológica mensual**
de precipitación CHIRPS 1991-2020 y descarga 13 GeoTIFF (12 meses + anual).

**Cómo:**
1. Inicializa Earth Engine.
2. Define la región de descarga como el **bounding box** de Colombia (un
   rectángulo de 5 vértices). *Decisión clave:* no se usa un contorno detallado
   porque su enorme número de vértices hace que la petición a GEE supere el
   límite de 10 MB de payload. El recorte fino se hace después, localmente.
3. Para cada mes del año calcula la normal con una identidad eficiente:
   `normal_mes = (suma de toda la lluvia de ese mes en los 30 años) / n_años`.
   Esto mantiene el grafo de cómputo pequeño.
4. La normal anual es la suma de las 12 mensuales.
5. Descarga cada capa directamente a disco con `geemap` (sin pasar por Drive).

**Salida:** `data/processed/normales_chirps/` (13 GeoTIFF sobre el bbox).

---

## 02 — `02_recortar_local.py`

**Qué hace:** recorta los 13 GeoTIFF (que cubren el rectángulo) al **contorno
real de Colombia**.

**Cómo:** con `rioxarray`, aplica `clip()` usando el shapefile de país del DANE
(`COLOMBIA.shp`). Los píxeles fuera de Colombia quedan como NoData. De paso
imprime estadísticas (min/max/media) de cada capa para verificación rápida.

**Por qué en dos pasos (bbox en GEE, recorte local):** mover la geometría densa a
GEE rompía la petición; recortar en local es rápido, gratis y da el mismo
resultado.

**Salida:** `data/processed/normales_chirps_recortadas/` (13 GeoTIFF).

---

## 03 — `03_mapa_verificacion.py`

**Qué hace:** dibuja un mapa PNG de la normal anual recortada, para inspección
visual.

**Cómo:** abre el GeoTIFF anual con `rioxarray`, lo pinta con `matplotlib`
(`imshow` + barra de color) usando las coordenadas geográficas reales como
extensión. Usa el backend `Agg` (sin ventana) para guardar directo a archivo.

**Salida:** `outputs/normal_anual_chirps_1991_2020.png`

*Nota:* este mapa sirvió para confirmar que el patrón espacial es correcto
(máximos en el Pacífico/Chocó, zonas secas en el Caribe/Guajira).

---

## 04 — `04_catalogo_ideam.py`

**Qué hace:** a partir del Excel de normales oficiales del IDEAM, construye un
**catálogo limpio de estaciones**.

**Cómo:**
1. Lee el Excel (`header=0`: los nombres de columna están en la primera fila).
2. Selecciona y renombra las columnas útiles: `codigo, estacion, municipio,
   departamento, altitud, lon, lat, cumplimiento_omm`.
3. Convierte el código a texto y los campos numéricos a número.
4. Descarta estaciones sin coordenadas.

**Salida:** `data/processed/ideam_catalogo_estaciones.csv` (1599 estaciones con
ubicación).

---

## 05 — `05_series_mensuales_ideam.py`

**Qué hace:** convierte los archivos **diarios** de DHIME en **series mensuales**
de precipitación.

**Cómo:**
1. Recorre los archivos `PTPM_CON_INTER@<codigo>.data` (texto, separado por `|`,
   precipitación diaria). Procesa solo los que están en el catálogo.
2. Limpia: descarta valores negativos y mayores a 500 mm/día (centinelas/errores).
3. Recorta a 1991-2020.
4. Agrega a **total mensual** sumando los días, y cuenta cuántos días tuvo cada
   mes. *Regla de calidad:* un mes solo es válido si tiene **≥ 26 días** con dato
   (criterio cercano al 80% de la OMM); si no, se descarta ese mes.

**Salida:** `data/processed/ideam_series_mensual.csv`
(columnas: `codigo, anio, mes, precip_mm, n_dias`). Resultó en ~535.000 filas
estación-mes (≈93% de cobertura).

---

## 06 — `06_cobertura_omm.py`

**Qué hace:** evalúa, con el criterio de la OMM (**regla 3-y-5**), qué estaciones
tienen suficientes años para que su normal mensual sea válida.

**La regla 3-y-5 (WMO-No. 1203):** para que el promedio de 30 años de un mes sea
válido, no puede faltar más de **3 años consecutivos** ni más de **5 años en
total** (es decir, se necesitan ≥25 de 30 años).

**Cómo:** para cada estación y mes, cuenta años presentes y la racha máxima de
años faltantes, y marca si cumple.

**Salida:** `data/processed/ideam_cobertura_omm.csv`
(`codigo, mes, n_anios, faltantes, max_racha, cumple_omm`).
Resultado: **1288 estaciones** cumplen en los 12 meses.

---

## 07 — `07_validar_normal.py`

**Qué hace:** comprueba que las series que construimos (paso 05) **reproducen la
normal oficial** del IDEAM.

**Cómo:**
1. Calcula la normal mensual desde nuestras series (promedio de cada mes).
2. La compara con las 12 normales oficiales del Excel (`ENE`..`DIC`).
3. Para cada estación calcula el **error absoluto medio (%)** entre ambas.

Detalle técnico: la columna del código en el Excel tiene tilde (`CÓDIGO`) que
puede venir codificada de dos formas Unicode; el script la detecta de forma
robusta normalizando acentos, sin depender de la escritura exacta.

**Salida:** `data/processed/ideam_error_normal.csv` (`codigo, error_mad_pct`).
Resultado: error mediano **1.0%**, y 99.1% de estaciones con error < 10%. Esto
confirma que las series son fiables.

---

## 08 — `08_estaciones_aptas.py`

**Qué hace:** cruza los dos filtros de calidad y produce la **lista maestra de
estaciones** que se usarán para calibrar el quantile mapping.

**Criterios (ambos deben cumplirse):**
- Cumple OMM en los 12 meses (paso 06).
- Error vs normal oficial < `ERROR_MAX_PCT` (= 10%, paso 07).

**Salida:** `data/processed/ideam_estaciones_aptas.csv` (código, ubicación,
altitud, error). Resultado: **1286 estaciones aptas**.

---

## 09 — `09_chirps_en_estaciones.py`

**Qué hace:** extrae de GEE la **serie mensual CHIRPS 1991-2020 en la ubicación
de cada estación apta** — el otro lado que el quantile mapping necesita.

**Cómo:**
1. Construye en GEE la colección de 360 totales mensuales CHIRPS (igual que el
   paso 01).
2. Extrae la serie **una estación a la vez** con `getRegion()`. *Decisión clave:*
   procesar de a un punto evita toda ambigüedad (las coordenadas que devuelve GEE
   son las del centro del píxel, no las de la estación; con un punto por llamada,
   todas las filas pertenecen a esa estación sin confusión).
3. Es **reanudable**: guarda cada 50 estaciones y, si se corta, al reejecutar
   omite las ya hechas. Incluye reintentos ante fallos de red.

**Salida:** `data/processed/chirps_en_estaciones.csv`
(`codigo, anio, mes, chirps_mm`). Resultado: 1286 estaciones × 360 meses =
462.960 filas.

---

## 10 — `10_eqm_estaciones.py`

**Qué hace:** corrige el sesgo de CHIRPS por **mapeo de cuantiles empírico
(EQM)**, mes a mes, en cada estación (esquema point-to-pixel).

**Cómo:** para cada estación y cada mes calendario construye las eCDF de IDEAM
(observado) y CHIRPS (satélite) y aplica la transferencia
`P_cor = ecdf_obs⁻¹(ecdf_sat(P_raw))`. Produce la serie corregida (CHIRPS-C) y,
promediándola, la normal corregida por estación y mes.

**Salidas:** `chirps_c_serie.csv` y `chirps_c_normal.csv`.

---

## 11 — `11_validar_eqm.py`

**Qué hace:** compara, en las estaciones, la normal de CHIRPS crudo y de
CHIRPS-C frente a IDEAM. **Resultado:** el sesgo medio pasa de −7.2 mm a ~0.0 mm
y el error medio de 25.9% a 0.5% — la corrección reproduce las observaciones.
(Es validación en muestra: confirma que el EQM está bien implementado.)

---

## 12 — `12_dem_gee.py`

**Qué hace:** descarga de GEE el **DEM SRTM** remuestreado en la nube a la grilla
de CHIRPS (~0.05°, EPSG:4326), y extrae la **elevación en cada estación**. El DEM
es la covariable del regression kriging. Salidas: `dem_srtm_colombia.tif` y
`estaciones_con_elevacion.csv`.

---

## 13 — `13_regression_kriging.py`

**Qué hace:** interpola la normal corregida (CHIRPS-C) de las estaciones a toda
Colombia por **regression kriging**: regresión `precip ~ lon+lat+elev` +
kriging ordinario de los residuos (vecindario local). Es el **producto final de
precipitación**. Salidas: `precip_corregida_kriging/` (12 meses + anual).

*Notas técnicas:* se promedian estaciones en el mismo píxel (evita matriz
singular) y se usa `backend='loop'` con `n_closest_points` para no agotar
memoria. El PATH se limpia en `config.py` porque una DLL externa hacía crashear
LAPACK (ver esa sección).

---

## 14-15 — Temperatura (`14_temp_elevacion.py`, `15_regression_kriging_temp.py`)

Mismo esquema que precipitación pero **sin corrección de sesgo** (las normales
IDEAM son dato directo). El 14 extrae elevación en las estaciones de temperatura;
el 15 hace el regression kriging. Como la temperatura depende fuertemente de la
altitud (pisos térmicos), la regresión explica casi todo. Salida: `temp_kriging/`
(12 meses + media anual). Rango obtenido ~2.6 a 28.9 °C.

---

## 16 — `16_koppen.py`

**Qué hace:** clasificación **Köppen-Geiger** combinando los 12 rasters de
precipitación corregida y los 12 de temperatura, según los criterios de
`data/raw/Koppen.txt`. Aplica el árbol de decisión celda a celda (prioridad: B
árido → A → C → D → E). Salidas: `koppen_colombia.tif` + mapa.

**Convención estacional (verano = época seca, invierno = época de lluvia).**
El árbol de Köppen necesita saber qué semestre es "verano" para fijar el umbral
de aridez del grupo B y para distinguir los subtipos Cs/Cw. En el trópico la
amplitud térmica es mínima, así que no se usa el semestre más cálido sino el
**régimen de lluvia regionalizado** por zona geográfica:

- Con `config.KOPPEN_ESTACIONAL_REGIONAL = True` (por defecto), cada celda toma
  sus meses secos/lluviosos de la zona a la que pertenece. La zona sale del
  raster del **paso 22** (`zonas_estacionales.tif`) y los meses de la tabla
  `data/raw/regimen_estacional_zonas.csv` (12 zonas: región natural + subzona).
- Con `False`, se usa la convención global de hemisferio norte (verano =
  abr-sep) para todo el país. Útil para comparar escenarios.

Celdas sin zona asignada (mar, fuera de las regiones) usan el fallback global;
no se clasifican dentro de Colombia, así que no afecta el resultado.

---

## 22 — `22_zonas_estacionales.py`

> **Orden de ejecución:** aunque lleva el número 22, este paso **debe correrse
> antes que el paso 16** cuando `KOPPEN_ESTACIONAL_REGIONAL = True`, porque el 16
> lee `zonas_estacionales.tif`. Solo hay que volver a correrlo si cambian las
> regiones, los municipios de las subzonas o los cortes de latitud.

**Qué hace:** construye el raster de **zonas estacionales** que el paso 16 usa
para regionalizar el verano/invierno. Cada celda recibe el código de su zona
(región natural + subzona). Es un **insumo interno** del paso 16, no un producto
final. Reglas de asignación:

- **Regiones naturales** (ANDINA, CARIBE, PACÍFICA, ORINOQUÍA, AMAZONÍA): del
  GeoJSON `colombia_regions.geojson`.
- **Islas** (región Insular): bbox de San Andrés y Providencia (`ISLAS_BBOX`),
  que el GeoJSON no separa.
- **Andina**, cuatro franjas por **latitud**: norte >7°, centro norte 5-7°,
  centro sur 3-5°, sur <3° (`ANDINA_CORTES_LAT`).
- **Subzonas por cuenca/litoral**, recortadas por **municipios DANE**
  (código `mpio_cdpmp` del geopackage de municipios): pacífica sur (litoral de
  Nariño, 7 municipios), caribe sur (cuencas de los ríos Sinú y San Jorge, 24
  municipios), amazonía sur (sector de Leticia: Leticia y Puerto Nariño). El
  resto de cada región queda como "norte y centro".

Salidas: `zonas_estacionales.tif` + `zonas_estacionales_leyenda.csv`
(código → región, zona). La tabla de meses por zona vive aparte en
`data/raw/regimen_estacional_zonas.csv` (editable).

---

## 17-18 — Humedad relativa (`17_hr_elevacion.py`, `18_regression_kriging_hr.py`)

Idéntico al flujo de temperatura, para la HR media mensual. El resultado se
trunca a [0, 100] por ser porcentaje. La HR depende menos de la altitud, así que
el mapa es menos suave que el de temperatura. Salida: `hr_kriging/` (12 + anual),
~62 a 92%.

---

## 19 — Givoni modificado (`19_givoni_mod.py`)

**Qué hace:** clasificación bioclimática de **Givoni modificado**,
reinterpretando las zonas del diagrama psicrométrico (hoja `Givoni Mod` del
Excel `Givonni.xlsx`, 16 zonas con código de texto) como categorías espaciales.
Cada zona es un **polígono** en el plano (temperatura, humedad), con vértices
leídos del Excel. Cada celda se asigna a la zona cuyo polígono contiene su par
(T, HR); ante fronteras compartidas gana la de menor código (orden de la hoja).
El enfoque de polígonos se eligió sobre las ecuaciones originales de QGIS porque
éstas tenían erratas (fronteras `*HR` que debían ser `*T`).

> El Givoni original (20 zonas) se retiró del flujo; el proyecto usa solo el
> Givoni modificado.

**Dos rásters anuales.** Se generan ambos para comparar:

- **Promedio** (`givoni_mod_00_anual_promedio.tif` + `givoni_mod_anual_promedio.png`):
  clasifica el promedio anual de T y HR.
- **Moda** (`givoni_mod_00_anual.tif` + `givoni_mod_anual.png`): para cada píxel,
  la estrategia que más veces se repite en los 12 meses. Representa mejor al
  píxel que el promedio (que puede caer en una zona que no domina ningún mes).
  **Es el raster que consume la unión del paso 21.**

**Desempate de la moda.** Cuando varias estrategias empatan en nº de meses:
(1) gana la zona del **promedio anual** si está entre las empatadas; (2) si no,
la de menor código. El script reporta cuántos píxeles usó cada rama; el
desempate por menor código es marginal (≈3 píxeles), casi todo se resuelve por
el promedio anual.

Salidas: `givoni_mod/` (12 meses + 2 anuales), mapas PNG y una leyenda CSV
código↔zona↔estrategia.

---

## 20 — `20_estilos_qgis.py`

**Qué hace:** genera archivos **`.qml`** (simbología *paletted* con etiqueta y
color) para que QGIS muestre los rásters categóricos con **nombres de clase** en
vez de números. Cubre Köppen y Givoni Mod. Cada `.qml` lleva el mismo nombre
base que su raster, así QGIS lo aplica automáticamente al abrirlo.

---

## 21 — `21_union_koppen_givoni.py`

**Qué hace:** la **zonificación bioclimática final**: cruza (intersección)
Köppen × Givoni modificado anual. Cada celda recibe un código único por
combinación (p. ej. "Af | VN"). Genera el raster (`zonificacion_mod.tif`), una
tabla CSV de combinaciones con áreas (`combinaciones_mod.csv`), el `.qml` para
QGIS y un **mapa PNG** (`zonificacion_bioclimatica_mod.png`) con los mismos
colores que el `.qml` y leyenda ordenada por área.

El Givoni anual que se cruza es el de **moda mensual** (ver paso 19), no el del
promedio anual.

---

## 23 — `23_reducir_zonas.py`

**Qué hace:** reduce el número de zonas de la zonificación (paso 21) agrupando
las combinaciones Köppen × Givoni por **similitud climática**, sin alterar la
zonificación base. No reclasifica celdas desde cero: agrupa las combinaciones
existentes.

**Método:**

1. Perfil de cada combinación = **media** de 36 variables mensuales (12 precip +
   12 temp + 12 HR) sobre sus celdas.
2. Estandarización **z-score** por variable (para que la precipitación en mm no
   domine sobre temperatura y HR).
3. Clustering jerárquico aglomerativo de **Ward** sobre los perfiles.
4. El **dendrograma** guía la elección del número de superzonas *k*.

**Flujo en dos pasadas** (parámetro `config.REDUCCION_K`):

- `REDUCCION_K = None` → solo genera el dendrograma (`zonificacion_dendrograma.png`)
  y para. Se mira y se decide *k*.
- `REDUCCION_K = <int>` → corta el árbol en *k* superzonas, repinta el raster y
  guarda la leyenda (composición + combinación dominante por área) + mapa.

**Absorción de residuales** (`config.REDUCCION_AREA_MIN`): tras el corte, las
superzonas con área menor que ese umbral (%) se absorben en la superzona grande
más cercana del árbol. Evita que el corte "gaste" zonas en manchas climáticas
extremas pero minúsculas, conservando la separación de las zonas extensas.

**Resultado (k=12, absorción <0.5%):** 10 superzonas; dominan Af|VN (45%),
Am|VN (21%) y Aw|VN (7%), más montaña templada/fría, secos cálidos y zonas de
confort. Salidas en `data/processed/zonificacion_reducida/`:
`zonificacion_reducida.tif`, `zonificacion_reducida_leyenda.csv` y el mapa
`outputs/zonificacion_reducida.png`.

**Tabla por celda** (`zonificacion_reducida_celdas.csv`, ~38 000 filas, una por
celda de Colombia): `lon`, `lat`, `elev` (DEM), precipitación/temperatura/HR
anuales, los 12 valores mensuales de cada variable (`P01..P12`, `T01..T12`,
`H01..H12`), la clasificación original de la celda (`combinacion_cod` 1–38 y
`combinacion`, p. ej. "Af | VN"), la `superzona` reducida y su `dominante`.
Sirve para análisis estadísticos o cruces externos (Excel, R, SIG) sin tocar
el raster. Hay una versión `_excel.csv` (separador `;`, coma decimal) para
abrir directo en Excel en español.

---

## 24 — `24_red_neuronal.py`

**Qué hace:** clasificador supervisado (MLP en PyTorch) que aprende las 10
superzonas bioclimáticas a partir del clima de cada celda. Es un modelo
reproducible y aplicable a otros datos (p. ej. escenarios futuros) sin repetir
todo el pipeline.

**Formulación:** entrada = 37 features (36 variables mensuales + elevación,
**sin coordenadas** para no memorizar el mapa); salida = superzona (10 clases).
Dataset = la tabla por celda del paso 23 (~38 100 muestras).

**Diseño:** split **espacial** por bloques de ~1° (70/10/20), para que el test
sea terreno no visto; z-score ajustado solo con train; MLP 37→128→64→10 con
dropout y pesos por clase (desbalance); Adam con early stopping.

**Resultado (test espacial):** accuracy 0.895, F1 macro 0.808. Salidas en
`data/processed/red_neuronal/`: `modelo_mlp.pt` + `scaler.pkl` + `clases.csv`
(permiten aplicar el modelo a otros datos sin reentrenar), `metricas.csv`,
`confusion.csv/.png`, `prediccion.tif`, y los mapas comparativos
`outputs/red_mapa_real.png` y `red_mapa_predicho.png`.

---

## Estado del proyecto

**Completo.** El flujo va de los datos crudos a la zonificación bioclimática:
precipitación corregida (EQM + kriging), temperatura y humedad (kriging),
Köppen, Givoni modificado, y su unión. Productos finales en `data/processed/`:
`precip_corregida_kriging/`, `temp_kriging/`, `hr_kriging/`, `koppen_colombia.tif`,
`givoni_mod/`, `zonificacion_bioclimatica/`.

---

## Notas de entorno (para reproducir)

- Entorno conda **`biozona`** (Python 3.12). Ejecutar siempre con el entorno
  activado: `conda activate biozona`.
- Los scripts que usan GEE (01, 09, 12, 14, 17) requieren autenticación de Earth
  Engine (una sola vez) y el proyecto `zonificacion-bioclimatica-col`.
- Ejecutar desde la raíz del proyecto: `python src\NN_script.py`.
- `config.py` corrige en tiempo de ejecución el conflicto de DLLs del equipo
  (PROJ/GDAL y el PATH que hacía crashear LAPACK); por eso se importa primero.
