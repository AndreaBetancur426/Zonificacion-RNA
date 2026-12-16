# Documentación del pipeline — Zonificación bioclimática de Colombia

Documento de referencia del proyecto completo: desde la corrección de la
precipitación satelital hasta la zonificación bioclimática final (unión de las
clasificaciones de Köppen-Geiger y Givoni) y su reducción por clustering.
Explica, script por script, qué hace cada parte, **qué decisiones se tomaron y
por qué**, y qué produce. El número del archivo es el orden de ejecución.

---

## Visión general del flujo

```
CHIRPS (satélite)  + IDEAM (estaciones) ─► EQM ─► regression kriging ─► PRECIPITACIÓN CORREGIDA ┐
                                                                                                │
Temperatura (IDEAM) ─────────────────────► regression kriging ─► TEMPERATURA ──────────────────┤
                                                                                                ├─► KÖPPEN (regionalizado) ──┐
Humedad relativa (IDEAM) ────────────────► regression kriging ─► HUMEDAD ───────────────────────┘                            │
                                                                     │                                                       ├─► ZONIFICACIÓN
                                              TEMPERATURA + HUMEDAD ──┴─► GIVONI MODIFICADO (16 zonas) ──────────────────────┘    BIOCLIMÁTICA
                                                                                                                                    (38 combinaciones)
                                                                                                                                          │
                                                                                                              clustering de Ward ──► 10 SUPERZONAS
```

Tres grandes bloques:
1. **Precipitación corregida** (pasos 01-13): CHIRPS corregido con IDEAM por
   quantile mapping empírico (EQM) e interpolado por regression kriging con DEM.
2. **Temperatura y humedad** (pasos 04, 14-18): normales IDEAM interpoladas por
   regression kriging con DEM (sin corrección de sesgo; son dato directo).
3. **Clasificaciones, unión y reducción** (pasos 16, 19-23): Köppen-Geiger
   regionalizado, Givoni modificado, su cruce en la zonificación bioclimática
   (38 combinaciones) y la reducción a 10 superzonas por clustering de Ward.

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
| 19 | `19_givoni_mod.py` | temp + HR + hoja Givoni Mod | Givoni modificado 16 zonas (12 mensuales + anual por promedio y por moda) |
| 20 | `20_estilos_qgis.py` | leyendas | estilos `.qml` para QGIS |
| 21 | `21_union_koppen_givoni.py` | Köppen + Givoni mod (moda) | zonificación bioclimática (38 combinaciones) |
| 22 | `22_zonas_estacionales.py` | regiones + municipios DANE + tabla régimen | raster de zonas estacionales (insumo del paso 16) |
| 23 | `23_reducir_zonas.py` | zonificación (21) + precip/temp/HR mensuales | 10 superzonas por clustering Ward (dendrograma + raster + leyenda + tabla por celda) |
| 24 | `24_red_neuronal.py` | tabla por celda (23) | clasificador MLP de las superzonas (modelo + métricas + mapa predicho) |
| 25 | `25_estadisticas_superzonas.py` | tabla por celda (23) | estadísticas por superzona para la Tabla T5 del artículo (CSV) |
| 26 | `26_busqueda_hiperparametros.py` | tabla por celda (23) | búsqueda de hiperparámetros del MLP (malla × semillas, resumen CSV) |

> **Límite de Colombia:** se usa directamente el shapefile de país del DANE
> (`data/raw/COLOMBIA/COLOMBIA.shp`), que ya es un único polígono nacional en
> EPSG:4326 (incluye San Andrés y Providencia). Antes había un paso 01 que
> disolvía los municipios del MGN; se eliminó al disponer del límite ya
> disuelto.

---

## Registro de decisiones metodológicas

Tabla resumen de todas las decisiones tomadas hasta el paso 23, con su
justificación. Cada decisión se desarrolla en la sección de su paso.

| # | Decisión | Alternativa descartada | Justificación |
|---|----------|------------------------|---------------|
| D1 | Periodo **1991-2020** (normal OMM) | Otros subperiodos | Estándar WMO-No. 1203; coincide con las normales oficiales del IDEAM, lo que permite validar contra ellas |
| D2 | **CHIRPS** como columna espacial de precipitación | WorldClim, ERA5, interpolación directa de estaciones | Resolución ~0.05°, serie larga 1981-hoy, buen desempeño validado en el trópico andino |
| D3 | Corrección de sesgo por **EQM mensual punto-a-píxel** en cada estación | Corrección por factor multiplicativo / offset | El EQM corrige toda la distribución (no solo la media); mensual porque el sesgo de CHIRPS varía con la estación del año |
| D4 | Filtros de calidad de estaciones: **≥26 días/mes, regla 3-y-5 OMM, error <10%** vs normal oficial | Usar todas las estaciones | Garantiza que el EQM se calibra solo con series fiables: 1286 de 1599 estaciones pasan el filtro |
| D5 | Interpolación por **regression kriging con DEM** (regresión + kriging de residuos) | Kriging ordinario, IDW, splines | La elevación explica gran parte del clima en territorio andino; el kriging de residuos captura la variabilidad local no explicada |
| D6 | Temperatura y HR **sin corrección de sesgo** (normales IDEAM directas) | Corregir como la precipitación | Son dato directo de estación, no estimación satelital; no hay "segunda fuente" contra la que corregir |
| D7 | Köppen con **régimen estacional regionalizado** (12 zonas: región natural + subzona) | Convención global de hemisferio norte (verano = abr-sep) | En el trópico la amplitud térmica anual es mínima; "verano/invierno" solo tienen sentido como época seca/lluviosa, y esas varían por región (boreal en el Caribe, austral en el sur amazónico y pacífico) |
| D8 | **Givoni modificado (16 zonas)** como esquema bioclimático | Givoni original (20 zonas) | El esquema original está calibrado para climas templados; las 16 zonas reorganizadas representan mejor los rangos tropicales de T y HR. El Givoni original se retiró del flujo |
| D9 | Zonas Givoni como **polígonos (T, HR)** leídos del Excel | Ecuaciones de frontera originales de QGIS | Las ecuaciones tenían erratas (multiplicaban por `HR` donde debía ser `T`); los polígonos son la fuente visual de verdad del diagrama |
| D10 | Givoni anual por **moda mensual con desempate por promedio anual** | Clasificar solo el promedio anual | El promedio anual puede caer en una zona que no domina ningún mes (promedios de estados opuestos); la moda representa la estrategia que efectivamente domina el año del píxel |
| D11 | Unión = **intersección espacial Köppen × Givoni-moda** (38 combinaciones) | Usar solo Köppen o solo Givoni | Köppen describe el clima (P y T); Givoni describe el confort/estrategia bioclimática (T y HR). El cruce da una caracterización más rica que cada sistema por separado |
| D12 | Reducción por **clustering de Ward sobre perfiles medios de las 38 combinaciones** (36 variables mensuales, z-score) | Clustering sobre las ~38 000 celdas; k-medias | Agrupar combinaciones (no celdas) preserva la trazabilidad Köppen-Givoni; Ward minimiza la varianza intra-grupo y da dendrogramas interpretables; z-score evita que la precipitación (mm) domine sobre T (°C) y HR (%) |
| D13 | **k=12** del dendrograma + **absorción de superzonas <0.5% de área** → 10 finales | k directo = 10 | k=10 directo se probó y se **descartó porque fusionaba dos áreas importantes que debían permanecer separadas**. El corte en 12 conserva la estructura fina; la absorción reasigna solo los residuos minúsculos a su vecina más cercana en el árbol. k=12 queda dentro de la meseta óptima de la silueta de Rousseeuw, 1987 (0.347 vs máx. 0.355 en k=10), que se usa como diagnóstico de apoyo, no como criterio único |
| D14 | Nomenclatura de salidas con sufijo **`_mod`** | Mantener nombres genéricos | Deja explícito en cada archivo que el flujo usa el Givoni **modificado**, no el original |
| D15 | Descarga GEE por **bounding box** y recorte fino en local | Recorte en la nube con el contorno DANE | El contorno detallado supera el límite de 10 MB de payload de GEE; el recorte local es gratis y da el mismo resultado |
| D16 | Grilla de trabajo = **grilla nativa CHIRPS (~0.05°)** para todos los productos | Rejillar todo a otra resolución | Evita dobles remuestreos: el DEM se remuestrea en la nube a esa grilla y todo lo demás se alinea a ella |

---

## `config.py` — configuración central

No se ejecuta; es la "hoja de ajustes" que todos los scripts importan. Contiene:

- **Corrección de PROJ/GDAL:** este equipo tiene una instalación de
  PostgreSQL/PostGIS con un `proj.db` antiguo que se cuela en el PATH global y
  rompe `pyproj`. Al inicio del archivo se fuerza el uso del `proj.db` del
  entorno conda activo (`PROJ_LIB`, `PROJ_DATA`, `GDAL_DATA`). **Por esto
  `import config` va siempre primero**, antes de cualquier librería geoespacial.
- **Limpieza del PATH:** DLLs externas (PostgreSQL, etc.) chocaban con las del
  entorno y hacían crashear LAPACK/OpenBLAS de numpy sin traza. El PATH se
  restringe a las rutas del entorno conda + System32.
- **Rutas base** (`ROOT`, `DATA_RAW`, `DATA_PROCESSED`, `OUTPUTS`), resueltas de
  forma relativa para que el proyecto sea portable.
- **Parámetros del periodo** (`ANIO_INICIO=1991`, `ANIO_FIN=2020`), CRS de salida
  (`EPSG:4326`), bounding box de Colombia, umbrales de calidad
  (`DIAS_MIN_MES=26`, `ERROR_MAX_PCT=10`, `EQM_N_CUANTILES=100`), modelo de
  variograma (`VARIOGRAMA='exponential'`), parámetros de la reducción
  (`REDUCCION_K=12`, `REDUCCION_AREA_MIN=0.5`) y rutas de todas las salidas.

Idea clave: cualquier valor que se pueda querer cambiar (periodo, umbrales,
rutas) vive aquí y en un solo lugar.

---

## `datos_ideam.py` — utilidades compartidas

Módulo pequeño que centraliza la lectura de datos del IDEAM para no repetir
código. Dos funciones:

- `cargar_catalogo()` — lee el catálogo de estaciones (paso 04) con el código ya
  normalizado como texto.
- `cargar_series_mensuales()` — lee las series mensuales (paso 05) igual.

La función interna `_limpiar_codigo()` resuelve un problema recurrente: al
guardar/leer CSV, los códigos numéricos arrastran un `.0` (p. ej. `26180160.0`)
que rompe los cruces. Aquí se eliminan de una vez.

---

## 01 — `01_normal_chirps.py`

**Qué hace:** calcula en Google Earth Engine la **normal climatológica mensual**
de precipitación CHIRPS 1991-2020 y descarga 13 GeoTIFF (12 meses + anual).

**Cómo:**
1. Inicializa Earth Engine (proyecto `zonificacion-bioclimatica-col`).
2. Define la región de descarga como el **bounding box** de Colombia (un
   rectángulo de 5 vértices, con margen de 0.1° para no cortar píxeles de
   borde). **(D15)** *Decisión:* no se usa el contorno detallado del DANE
   porque su enorme número de vértices hace que la petición a GEE supere el
   límite de 10 MB de payload. El recorte fino se hace después, localmente.
3. Para cada mes del año calcula la normal con una identidad eficiente:
   `normal_mes = (suma de toda la lluvia de ese mes en los 30 años) / n_años`.
   Esto mantiene el grafo de cómputo de GEE pequeño (evita errores de memoria
   en la nube).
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

**Por qué en dos pasos (bbox en GEE, recorte local) (D15):** mover la geometría
densa a GEE rompía la petición; recortar en local es rápido, gratis y da el
mismo resultado.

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
3. Recorta a 1991-2020. **(D1)**
4. Agrega a **total mensual** sumando los días, y cuenta cuántos días tuvo cada
   mes. **(D4)** *Regla de calidad:* un mes solo es válido si tiene **≥ 26
   días** con dato (criterio cercano al 80% del mes, en línea con la práctica
   OMM); si no, se descarta ese mes completo en vez de aceptar un total
   sesgado a la baja.

**Salida:** `data/processed/ideam_series_mensual.csv`
(columnas: `codigo, anio, mes, precip_mm, n_dias`). Resultó en ~535.000 filas
estación-mes (≈93% de cobertura).

---

## 06 — `06_cobertura_omm.py`

**Qué hace:** evalúa, con el criterio de la OMM (**regla 3-y-5**), qué estaciones
tienen suficientes años para que su normal mensual sea válida. **(D4)**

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
confirma que las series reconstruidas son fiables.

---

## 08 — `08_estaciones_aptas.py`

**Qué hace:** cruza los dos filtros de calidad y produce la **lista maestra de
estaciones** que se usarán para calibrar el quantile mapping. **(D4)**

**Criterios (ambos deben cumplirse):**
- Cumple OMM en los 12 meses (paso 06).
- Error vs normal oficial < `ERROR_MAX_PCT` (= 10%, paso 07).

*Decisión:* el doble filtro es redundante a propósito — la regla OMM mide
completitud temporal y el error mide consistencia con el dato oficial; una
estación puede cumplir uno y no el otro.

**Salida:** `data/processed/ideam_estaciones_aptas.csv` (código, ubicación,
altitud, error). Resultado: **1286 estaciones aptas** (de 1599 con ubicación).

---

## 09 — `09_chirps_en_estaciones.py`

**Qué hace:** extrae de GEE la **serie mensual CHIRPS 1991-2020 en la ubicación
de cada estación apta** — el otro lado que el quantile mapping necesita.

**Cómo:**
1. Construye en GEE la colección de 360 totales mensuales CHIRPS (igual que el
   paso 01).
2. Extrae la serie **una estación a la vez** con `getRegion()`. *Decisión:*
   procesar de a un punto evita toda ambigüedad (las coordenadas que devuelve
   GEE son las del centro del píxel, no las de la estación; con un punto por
   llamada, todas las filas pertenecen a esa estación sin confusión).
3. Es **reanudable**: guarda cada 50 estaciones y, si se corta, al reejecutar
   omite las ya hechas. Incluye reintentos ante fallos de red (la extracción
   completa toma horas y no puede depender de una sesión perfecta).

**Salida:** `data/processed/chirps_en_estaciones.csv`
(`codigo, anio, mes, chirps_mm`). Resultado: 1286 estaciones × 360 meses =
462.960 filas.

---

## 10 — `10_eqm_estaciones.py`

**Qué hace:** corrige el sesgo de CHIRPS por **mapeo de cuantiles empírico
(EQM)**, mes a mes, en cada estación (esquema point-to-pixel). **(D3)**

**Cómo:** para cada estación y cada mes calendario construye las eCDF de IDEAM
(observado) y CHIRPS (satélite) con 100 cuantiles (`EQM_N_CUANTILES`) y aplica
la transferencia `P_cor = ecdf_obs⁻¹(ecdf_sat(P_raw))`.

*Decisiones:*
- **Empírico, no paramétrico:** no impone una distribución (gamma u otra);
  corrige toda la forma de la distribución, no solo media o varianza.
- **Mes a mes:** el sesgo de CHIRPS es estacional (sobrestima lloviznas en
  época seca, subestima picos convectivos en época lluviosa); una corrección
  anual única lo promediaría mal.
- **Punto-a-píxel por estación:** cada estación tiene su propia función de
  transferencia, porque el sesgo depende del régimen local de lluvia.

**Salidas:** `chirps_c_serie.csv` (serie corregida completa) y
`chirps_c_normal.csv` (normal corregida por estación y mes).

---

## 11 — `11_validar_eqm.py`

**Qué hace:** compara, en las estaciones, la normal de CHIRPS crudo y de
CHIRPS-C frente a IDEAM. **Resultado:** el sesgo medio pasa de −7.2 mm a ~0.0 mm
y el error medio de 25.9% a 0.5% — la corrección reproduce las observaciones.
(Es validación en muestra: confirma que el EQM está bien implementado, no que
generalice; la generalización la da la densidad de 1286 estaciones.)

---

## 12 — `12_dem_gee.py`

**Qué hace:** descarga de GEE el **DEM SRTM 30 m** remuestreado **en la nube** a
la grilla de CHIRPS (~0.05°, EPSG:4326), y extrae la **elevación en cada
estación**. El DEM es la covariable del regression kriging. **(D5, D16)**

*Decisión:* remuestrear el SRTM a la grilla de trabajo dentro de GEE (con el
proyector de la propia colección) en vez de descargar los 30 m y remuestrear en
local — evita mover gigabytes y garantiza que el DEM queda exactamente alineado
a la grilla de todos los productos.

Salidas: `dem_srtm_colombia.tif` y `estaciones_con_elevacion.csv`.

---

## 13 — `13_regression_kriging.py`

**Qué hace:** interpola la normal corregida (CHIRPS-C) de las estaciones a toda
Colombia por **regression kriging** (D5): regresión `precip ~ lon+lat+elev` +
kriging ordinario de los residuos (vecindario local). Es el **producto final de
precipitación**.

*Decisiones:*
- **Covariables lon+lat+elev:** la elevación captura el gradiente orográfico
  principal; lon/lat absorben gradientes regionales suaves (Caribe→interior).
- **Variograma `exponential`** (`config.VARIOGRAMA`): ajustó mejor los
  residuos de precipitación que spherical/gaussian (más peso a corta
  distancia, coherente con la alta variabilidad local de la lluvia tropical).
- **Vecindario local** (`n_closest_points`) en vez de kriging global: con 1286
  estaciones la matriz completa sería innecesariamente grande; el vecindario
  local es más estable y más rápido.
- **Promediar estaciones que caen en el mismo píxel** antes de kriging: evita
  matrices singulares por puntos duplicados en la grilla CHIRPS.
- `backend='loop'` de pykrige para no agotar memoria al interpolar la grilla
  nacional completa.

Salidas: `precip_corregida_kriging/` (12 meses + anual).

---

## 14-15 — Temperatura (`14_temp_elevacion.py`, `15_regression_kriging_temp.py`)

Mismo esquema de regression kriging que precipitación pero **sin corrección de
sesgo** (D6): las normales IDEAM son dato directo de estación, no estimación
satelital. El 14 extrae la elevación del DEM en las estaciones de temperatura;
el 15 hace el regression kriging.

*Decisión implícita:* como la temperatura depende fuertemente de la altitud
(pisos térmicos, ~6 °C/km), el término de regresión explica casi toda la
varianza y el kriging de residuos solo pule detalles locales (valles, inversiones).

Salida: `temp_kriging/` (12 meses + media anual). Rango obtenido ~2.6 a 28.9 °C.

---

## 16 — `16_koppen.py`

**Qué hace:** clasificación **Köppen-Geiger** combinando los 12 rasters de
precipitación corregida y los 12 de temperatura. Aplica el árbol de decisión
celda a celda (prioridad: B árido → A tropical → C templado → E polar; el grupo
D no existe en Colombia por requerir Tfrio ≤ −3 °C). Salidas:
`koppen_colombia.tif` + mapa.

**Convención estacional regionalizada (D7).** El árbol de Köppen necesita saber
qué semestre es "verano" para fijar el umbral de aridez del grupo B
(`Pumbral = 2·TMA {+0/+14/+28}` según dónde caiga ≥70% de la lluvia) y para
distinguir los subtipos Cs/Cw. La decisión central del paso:

- En el trópico la amplitud térmica anual es mínima, así que "verano/invierno"
  **no** se definen por temperatura sino como **época seca/época de lluvia**.
- Con `config.KOPPEN_ESTACIONAL_REGIONAL = True` (por defecto), cada celda toma
  sus meses secos/lluviosos de la **zona estacional** a la que pertenece. La
  zona sale del raster del **paso 22** (`zonas_estacionales.tif`) y los meses
  de la tabla editable `data/raw/regimen_estacional_zonas.csv` (12 zonas:
  región natural + subzona). Los regímenes difieren radicalmente: el Caribe
  norte tiene seca dic-abr (boreal), mientras la Amazonía sur (Leticia) la
  tiene jun-ago (austral), y la Pacífica sur (Nariño) ago-nov.
- Con `False`, se usa la convención global de hemisferio norte (verano =
  abr-sep) para todo el país. Se mantiene como interruptor para comparar
  escenarios y reproducir clasificaciones globales.
- Celdas sin zona asignada (mar, fuera de las regiones) usan el fallback
  global; no hay celdas así dentro de Colombia, así que no afecta el resultado.

*Impacto:* esta regionalización cambia la clasificación de celdas donde el
semestre boreal abr-sep no coincide con la estación seca real — sobre todo en
el sur del país (Amazonía y Pacífico sur), donde la convención global habría
invertido seca y lluvia.

---

## 22 — `22_zonas_estacionales.py`

> **Orden de ejecución:** aunque lleva el número 22, este paso **debe correrse
> antes que el paso 16** cuando `KOPPEN_ESTACIONAL_REGIONAL = True`, porque el
> 16 lee `zonas_estacionales.tif`. Solo hay que volver a correrlo si cambian
> las regiones, los municipios de las subzonas o los cortes de latitud.

**Qué hace:** construye el raster de **zonas estacionales** que el paso 16 usa
para regionalizar el verano/invierno. Cada celda recibe el código de su zona
(región natural + subzona). Es un **insumo interno** del paso 16, no un
producto final.

**Reglas de asignación (12 zonas):**

- **5 regiones naturales** (ANDINA, CARIBE, PACÍFICA, ORINOQUÍA, AMAZONÍA): del
  GeoJSON `colombia_regions.geojson`.
- **Islas** (región Insular): bbox de San Andrés y Providencia (`ISLAS_BBOX`),
  que el GeoJSON no trae separado.
- **Andina**, cuatro franjas por **latitud**: norte >7°, centro norte 5-7°,
  centro sur 3-5°, sur <3° (`ANDINA_CORTES_LAT`). *Decisión:* la latitud es un
  proxy simple y reproducible del desplazamiento del régimen bimodal andino.
- **Subzonas por cuenca/litoral**, recortadas por **municipios DANE**
  (código `mpio_cdpmp` del geopackage de municipios): pacífica sur (litoral de
  Nariño, 7 municipios), caribe sur (cuencas de los ríos Sinú y San Jorge, 24
  municipios), amazonía sur (sector de Leticia: Leticia y Puerto Nariño).
  *Decisión:* delimitar por municipios (unidades oficiales estables) en vez de
  cuencas hidrográficas rasterizables hace la zona auditable y editable.
  El resto de cada región queda como "norte y centro".

Los meses secos/lluviosos de cada zona viven aparte en
`data/raw/regimen_estacional_zonas.csv` (editable, una fila por zona), **no**
quemados en el código: cambiar el régimen no exige tocar el script.

Salidas: `zonas_estacionales.tif` + `zonas_estacionales_leyenda.csv`
(código → región, zona).

---

## 17-18 — Humedad relativa (`17_hr_elevacion.py`, `18_regression_kriging_hr.py`)

Idéntico al flujo de temperatura, para la HR media mensual de las normales
IDEAM (sin corrección de sesgo, D6). *Decisión:* el resultado se **trunca a
[0, 100]** por ser porcentaje — el kriging puede extrapolar ligeramente fuera
del rango físico. La HR depende menos de la altitud que la temperatura, así que
el término de regresión explica menos y el mapa es menos suave.

Salida: `hr_kriging/` (12 + anual), ~62 a 92%.

---

## 19 — Givoni modificado (`19_givoni_mod.py`)

**Qué hace:** clasificación bioclimática de **Givoni modificado**,
reinterpretando las zonas del diagrama psicrométrico (hoja `Givoni Mod` del
Excel `Givonni.xlsx`, **16 zonas** con código de texto: CC, CCH, ..., VN) como
categorías espaciales.

**Decisiones:**

- **(D8) Givoni modificado, no el original.** El Givoni original (20 zonas) se
  retiró del flujo: sus rangos están pensados para climas templados y dejan el
  trópico húmedo colombiano comprimido en pocas zonas. Las 16 zonas
  reorganizadas del Excel redistribuyen el espacio (T, HR) con más detalle en
  el rango cálido-húmedo. El proyecto usa **solo** el Givoni modificado y
  todas las salidas llevan el sufijo `_mod` (D14).
- **(D9) Zonas como polígonos, no como ecuaciones.** Cada zona es un polígono
  en el plano (temperatura, HR) con vértices leídos del Excel
  (`matplotlib.path.Path.contains_points`). Se eligió este enfoque sobre las
  ecuaciones de frontera originales de QGIS porque éstas tenían erratas
  (multiplicaban por `HR` donde debía ser `T`). El polígono es la fuente
  visual de verdad del diagrama.
- **Prioridad por orden de hoja.** Ante fronteras compartidas (un punto que
  cae en dos polígonos), gana la zona de **menor código** (orden de aparición
  en la hoja). Es determinista y documentado.
- **(D10) El raster anual es la MODA mensual, no el promedio.** Se generan dos
  anuales para comparar:
  - *Promedio* (`givoni_mod_00_anual_promedio.tif`): clasifica el promedio
    anual de T y HR. Puede caer en una zona que no domina ningún mes (el
    promedio de dos estados opuestos cae en un punto intermedio que nunca
    ocurre).
  - *Moda* (`givoni_mod_00_anual.tif`): para cada píxel, la zona que más veces
    aparece en los 12 meses. Representa la estrategia bioclimática que
    efectivamente domina el año. **Es el raster que consume la unión del
    paso 21.**
- **Desempate de la moda en dos niveles.** Cuando varias zonas empatan en nº de
  meses: (1) gana la **zona del promedio anual** si está entre las empatadas;
  (2) si no, la de **menor código**. El script reporta cuántos píxeles usó cada
  rama; el desempate por menor código es marginal (≈3 píxeles), casi todo se
  resuelve por el promedio anual.

Salidas: `givoni_mod/` (12 mensuales + 2 anuales), mapas PNG
(`givoni_mod_anual.png` de la moda, `givoni_mod_anual_promedio.png` del
promedio) y `givoni_mod_leyenda.csv` (código entero ↔ código texto ↔
estrategia).

---

## 20 — `20_estilos_qgis.py`

**Qué hace:** genera archivos **`.qml`** (simbología *paletted* con etiqueta y
color) para que QGIS muestre los rásters categóricos con **nombres de clase**
en vez de números. Cubre Köppen y Givoni Mod. Cada `.qml` lleva el mismo
nombre base que su raster, así QGIS lo aplica automáticamente al abrirlo.

---

## 21 — `21_union_koppen_givoni.py`

**Qué hace:** la **zonificación bioclimática**: cruza (intersección) Köppen ×
Givoni modificado anual **por moda mensual** (D10, D11). Cada celda recibe un
código único por combinación (p. ej. "Af | VN").

**Decisiones:**

- **Cruce con el Givoni de moda**, no el del promedio anual, por la D10: la
  combinación debe reflejar la estrategia que domina el año, no un estado
  medio posiblemente inexistente.
- **Codificación `k*100 + g` → reindexado 1..N.** El código provisional
  (Köppen×100 + Givoni) es único por par, pero se reindexa a enteros
  consecutivos 1..38 en orden, para un raster compacto y una leyenda limpia.
- **Salidas con sufijo `_mod` (D14):** `zonificacion_mod.tif`,
  `combinaciones_mod.csv` (código, clase Köppen, zona Givoni, celdas, área %),
  `.qml` para QGIS y mapa `zonificacion_bioclimatica_mod.png` con los mismos
  colores del `.qml` y leyenda ordenada por área descendente.

**Resultado:** 38 combinaciones presentes (de las 18×16 = 288 teóricas);
dominan ampliamente las tropicales húmedas: Af|VN (~45%), Am|VN (~21%),
Aw|VN (~7%).

---

## 23 — `23_reducir_zonas.py`

**Qué hace:** reduce las 38 combinaciones de la zonificación (paso 21) a un
número manejable de **superzonas**, agrupando por **similitud climática** sin
alterar la zonificación base. No reclasifica celdas desde cero: agrupa las
combinaciones existentes, conservando la trazabilidad Köppen-Givoni de cada
superzona.

**Decisiones:**

- **(D12) Clustering sobre perfiles de combinación, no sobre celdas.** El
  perfil de cada combinación es la **media** de 36 variables mensuales
  (12 precip + 12 temp + 12 HR) sobre sus celdas. Agrupar 38 perfiles (en vez
  de ~38 000 celdas) es computacionalmente trivial, mantiene la leyenda
  interpretable ("la superzona X contiene Af|VN, Am|VN, ...") y evita que las
  combinaciones extensas dominen por puro conteo de celdas.
- **Estandarización z-score por variable.** Sin ella, la precipitación (mm,
  rango de miles) dominaría la distancia euclidiana sobre la temperatura (°C)
  y la HR (%). Columnas constantes quedan en 0 (desviación protegida).
- **Ward (mínima varianza).** Produce grupos compactos y un dendrograma con
  saltos de distancia legibles, adecuado para guiar el corte visual. Se usa la
  implementación de `scipy.cluster.hierarchy.linkage`.
- **Flujo en dos pasadas** (`config.REDUCCION_K`):
  - `None` → genera el dendrograma (`outputs/zonificacion_dendrograma.png`) y
    la curva de silueta media (`outputs/zonificacion_silueta.png`), y para. Se
    inspeccionan ambos diagnósticos y se decide *k*.
  - `<int>` → corta el árbol en *k* superzonas y materializa todo el resultado,
    guardando también la curva de silueta con el *k* elegido marcado frente al
    óptimo.
- **Silueta media de Rousseeuw (1987) como diagnóstico de k.** Para cada corte
  k=2..20 (`config.REDUCCION_K_MAX_SILUETA`) se calcula la silueta media con
  distancia euclidiana sobre los perfiles z-score (consistente con Ward):
  s(i) = (b−a)/max(a,b), donde a es la distancia media de i a su propio grupo
  y b la mínima distancia media a otro grupo. El k de máxima silueta se toma
  como sugerencia cuantitativa, a combinar con el dendrograma — la silueta
  tiende a favorecer pocos grupos y no considera el criterio de área mínima.
- **(D13) k=12 + absorción de residuales <0.5%.** El dendrograma mostraba un
  corte natural en ~12 grupos, pero algunos eran manchas climáticas extremas
  minúsculas. **Se probó el corte directo en k=10 (el óptimo de la silueta) y
  se descartó porque fusionaba dos áreas importantes que debían permanecer
  separadas**; el corte más profundo en 12 conserva esa separación y delega la
  limpieza a la absorción por área. Con `config.REDUCCION_AREA_MIN = 0.5`,
  tras el corte toda superzona con área <0.5% del país se absorbe en **la
  primera superzona grande con la que se fusiona al subir por el árbol de
  Ward** (su vecina más cercana en distancia de fusión, de forma
  determinista). Resultado: de las 12 iniciales, 2 se absorben → **10
  superzonas finales**. k=12 queda dentro de la meseta óptima de la silueta
  (0.347 vs máx. 0.355 en k=10), lo que respalda estadísticamente la elección:
  la silueta orienta, pero el criterio experto desempata dentro de la meseta.
- **Renumeración a Z1..Zn por área.** Tras la absorción, las superzonas se
  renumeran a enteros consecutivos ordenados por extensión (la más extensa =
  Z1) y se muestran con ese nombre en la leyenda CSV (columna `nombre`), la
  tabla por celda (`superzona_nombre`), el mapa y el `.qml`.
- **Tabla por celda como producto de análisis.** Además del raster, se exporta
  `zonificacion_reducida_celdas.csv` (~38 000 filas, una por celda de
  Colombia): `lon`, `lat`, `elev` (DEM), precipitación/temperatura/HR anuales,
  los 12 valores mensuales de cada variable (`P01..P12`, `T01..T12`,
  `H01..H12`), la clasificación original de la celda (`combinacion_cod` 1–38
  y `combinacion`, p. ej. "Af | VN"), la `superzona` reducida y su
  `dominante`. Sirve para análisis estadísticos o cruces externos (Excel, R,
  SIG) sin tocar el raster, y es la entrada del paso 24. Hay una versión
  `_excel.csv` (separador `;`, coma decimal) para Excel en español.

**Resultado (k=12, absorción <0.5%):** 10 superzonas; dominan Af|VN (~45%),
Am|VN (~21%) y Aw|VN (~7%), más montaña templada/fría, secos cálidos y zonas
de confort.

Salidas en `data/processed/zonificacion_reducida/`:
`zonificacion_reducida.tif`, `zonificacion_reducida.qml` (simbología paletted
con los **mismos colores tab20 del mapa PNG**: QGIS la aplica por defecto al
cargar la capa), `zonificacion_reducida_leyenda.csv` (composición
y combinación dominante por área de cada superzona),
`zonificacion_reducida_celdas.csv` (+ `_excel.csv`) y el mapa
`outputs/zonificacion_reducida.png`.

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
sea terreno no visto (un split aleatorio inflaría las métricas por
autocorrelación espacial); z-score ajustado solo con train; MLP 37→128→64→10
con dropout y pesos por clase (desbalance); Adam con early stopping.

**Configuración final (búsqueda del paso 26):** MLP 37→148→74→37→10
(19.805 parámetros), dropout 0.1, batch 50, Adam lr=1e-3, SEED=2370.

**Resultado (test espacial):** accuracy 0.903, F1 macro 0.807; accuracy en
train 0.933 (brecha 0.029); mejor val loss 0.242 en la época 13, con ascenso
posterior interceptado por el early stopping en la época 23 (curva
`perdida.png`). Salidas en `data/processed/red_neuronal/`:
`modelo_mlp.pt` + `scaler.pkl` + `clases.csv` (permiten aplicar el modelo a
otros datos sin reentrenar), `metricas.csv`, `confusion.csv/.png`,
`perdida.png` (diagnóstico de sobreajuste), `prediccion.tif`, y los mapas
comparativos `outputs/red_mapa_real.png` y `red_mapa_predicho.png`.

---

## 25 — `25_estadisticas_superzonas.py`

**Qué hace:** resume la tabla por celda del paso 23 en una tabla por superzona
con las columnas de la **Tabla T5** de Resultados del artículo: combinación
dominante, nº de combinaciones, celdas, área %, elevación (mediana, mínimo y
máximo) y medias de precipitación, temperatura y humedad anuales.

Salidas: `data/processed/zonificacion_reducida/superzonas_estadisticas.csv`
(+ `_excel.csv` con separador `;` y coma decimal).

---

## 26 — `26_busqueda_hiperparametros.py`

**Qué hace:** búsqueda sistemática de hiperparámetros del MLP (paso 24).
Recorre una malla editable (arquitectura, dropout, LR, batch) y entrena cada
configuración con **varias semillas** (3 por defecto). *Decisión clave:* la
variación entre corridas de una misma configuración es comparable a la
diferencia entre configuraciones (la inicialización y el ruido de la curva de
validación mueven el test ~±2 puntos), así que comparar corridas sueltas sería
comparar ruido; por eso el resumen es media±std por configuración.

**Reglas para una comparación justa:** el split espacial es fijo (todas las
configs comparten train/val/test) y la selección se hace por **val loss
medio**, nunca por test (el test solo se reporta). Guarda la mejor corrida
individual completa (pesos + hiperparámetros).

Salidas en `data/processed/red_neuronal/busqueda/`: `corridas.csv` (todas las
corridas), `resumen.csv` (media±std ordenado por val), `mejor_modelo.pt` y
`mejor_config.csv`.

---

## Estado del proyecto

**Completo hasta el paso 24.** El flujo va de los datos crudos a la
zonificación bioclimática y su reducción: precipitación corregida
(EQM + regression kriging), temperatura y humedad (regression kriging),
Köppen regionalizado, Givoni modificado (anual por moda), unión (38
combinaciones), reducción por clustering de Ward (10 superzonas) y red
neuronal predictiva. Productos finales en `data/processed/`:
`precip_corregida_kriging/`, `temp_kriging/`, `hr_kriging/`,
`koppen_colombia.tif`, `givoni_mod/`, `zonificacion_bioclimatica/`,
`zonificacion_reducida/`, `red_neuronal/`.

---

## Notas de entorno (para reproducir)

- Entorno conda **`biozona`** (Python 3.12). Ejecutar siempre con el entorno
  activado: `conda activate biozona`.
- Los scripts que usan GEE (01, 09, 12, 14, 17) requieren autenticación de
  Earth Engine (una sola vez) y el proyecto `zonificacion-bioclimatica-col`.
- Ejecutar desde la raíz del proyecto: `python src\NN_script.py`.
- El paso 22 debe ejecutarse **antes** que el 16 (produce su insumo de zonas
  estacionales).
- `config.py` corrige en tiempo de ejecución el conflicto de DLLs del equipo
  (PROJ/GDAL y el PATH que hacía crashear LAPACK); por eso se importa primero.
