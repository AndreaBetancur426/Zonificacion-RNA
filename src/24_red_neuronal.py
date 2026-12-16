"""
Paso 24 - Red neuronal (MLP) para la clasificación bioclimática.

Clasificador SUPERVISADO que aprende las superzonas bioclimáticas (paso 23) a
partir del clima de cada celda. Sirve como modelo reproducible y aplicable a
otros datos (p. ej. escenarios climáticos futuros) sin repetir todo el pipeline.

Formulación:
  - Entrada (37 features): 12 precip + 12 temp + 12 HR mensuales + elevación.
    SIN coordenadas (el modelo aprende del clima, no memoriza el mapa).
  - Salida: la superzona (10 clases) de cada celda.
  - Dataset: la tabla por celda del paso 23 (~38 000 muestras).

Diseño:
  - Split ESPACIAL por bloques de ~1° (70% train / 10% val / 20% test), para
    que la prueba sea terreno que el modelo no vio (un split aleatorio inflaría
    las métricas por autocorrelación espacial).
  - Estandarización z-score ajustada SOLO con train (se guarda el scaler).
  - MLP 37 -> 128 -> 64 -> 10 con dropout y pesos por clase (desbalance).
  - Adam, early stopping sobre la pérdida de validación.

Salidas (data/processed/red_neuronal/):
  - modelo_mlp.pt, scaler.pkl, clases.csv (mapeo índice<->superzona)
  - metricas.csv (accuracy, F1 macro, reporte por clase), confusion.csv/.png
  - perdida.png (curva de pérdida train/val: diagnóstico de sobreajuste)
  - prediccion.tif (raster con la clase predicha en todo el país)
  - outputs/red_mapa_real.png y red_mapa_predicho.png (misma paleta)


    python src/24_red_neuronal.py
"""

import config  # primero: fija PROJ/GDAL/PATH

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rioxarray
import xarray as xr
import joblib
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (accuracy_score, f1_score, confusion_matrix,
                             classification_report)

# --- Hiperparámetros --------------------------------------------------------
SEED = 2370          
SEED_SPLIT = 42
BLOQUE_GRADOS = 1.0     # tamaño del bloque espacial para el split
TEST_FRAC = 0.20
VAL_FRAC = 0.10
EPOCAS = 100
BATCH = 50            
LR = 1e-3
PACIENCIA = 10
DROPOUT = 0.1
OCULTAS = (148,74,37)   

torch.manual_seed(SEED)
np.random.seed(SEED)

FEATURES = ([f"P{m:02d}" for m in range(1, 13)]
            + [f"T{m:02d}" for m in range(1, 13)]
            + [f"H{m:02d}" for m in range(1, 13)]
            + ["elev"])


class MLP(nn.Module):
    def __init__(self, n_in, n_out, ocultas=OCULTAS, p_drop=DROPOUT):
        super().__init__()
        capas, anterior = [], n_in
        for h in ocultas:
            capas += [nn.Linear(anterior, h), nn.ReLU(), nn.Dropout(p_drop)]
            anterior = h
        capas.append(nn.Linear(anterior, n_out))
        self.red = nn.Sequential(*capas)

    def forward(self, x):
        return self.red(x)


def cargar_dataset():
    """Lee la tabla por celda del paso 23 -> (X, y_sup, df)."""
    ruta = config.REDUCCION_DIR / "zonificacion_reducida_celdas.csv"
    df = pd.read_csv(ruta)
    X = df[FEATURES].to_numpy(dtype=np.float32)
    y_sup = df["superzona"].astype(int).to_numpy()
    return X, y_sup, df


def split_espacial(df):
    """Asigna cada bloque de ~1° a train/val/test (70/10/20) con semilla fija.

    Devuelve máscaras booleanas (train, val, test) por fila del DataFrame.
    """
    bx = np.floor((df["lon"] - df["lon"].min()) / BLOQUE_GRADOS).astype(int)
    by = np.floor((df["lat"] - df["lat"].min()) / BLOQUE_GRADOS).astype(int)
    bloques = pd.Series(bx * 1000 + by)
    ids = bloques.unique()
    rng = np.random.default_rng(SEED_SPLIT)
    rng.shuffle(ids)
    n_test = int(round(len(ids) * TEST_FRAC))
    n_val = int(round(len(ids) * VAL_FRAC))
    id_test = set(ids[:n_test])
    id_val = set(ids[n_test:n_test + n_val])
    es_test = bloques.isin(id_test).to_numpy()
    es_val = bloques.isin(id_val).to_numpy()
    es_train = ~es_test & ~es_val
    return es_train, es_val, es_test


def tensores(X, y):
    return (torch.from_numpy(X.astype(np.float32)),
            torch.from_numpy(y.astype(np.int64)))


def entrenar(modelo, Xt, yt, Xv, yv, pesos):
    """Entrena con early stopping y devuelve (modelo, historial).

    historial = {"train": [...], "val": [...]} con la pérdida por época, para
    diagnosticar sobreajuste: val que baja y luego SUBE = el modelo empezaba a
    sobreentrenarse y el early stopping lo rescató en el mínimo; val que solo
    se aplana = no hubo sobreajuste.
    """
    criterio = nn.CrossEntropyLoss(weight=pesos)
    opt = torch.optim.Adam(modelo.parameters(), lr=LR)
    mejor_val, mejor_estado, sin_mejora = np.inf, None, 0
    hist = {"train": [], "val": []}
    n = len(Xt)
    for epoca in range(1, EPOCAS + 1):
        modelo.train()
        perm = torch.randperm(n)
        perdidas = []
        for i in range(0, n, BATCH):
            idx = perm[i:i + BATCH]
            opt.zero_grad()
            perdida = criterio(modelo(Xt[idx]), yt[idx])
            perdida.backward()
            opt.step()
            perdidas.append(perdida.item())
        hist["train"].append(float(np.mean(perdidas)))
        modelo.eval()
        with torch.no_grad():
            val = criterio(modelo(Xv), yv).item()
        hist["val"].append(val)
        if val < mejor_val - 1e-4:
            mejor_val, sin_mejora = val, 0
            mejor_estado = {k: v.clone() for k, v in modelo.state_dict().items()}
        else:
            sin_mejora += 1
            if sin_mejora >= PACIENCIA:
                print(f"  early stopping en época {epoca} (val={mejor_val:.4f})")
                break
    if mejor_estado:
        modelo.load_state_dict(mejor_estado)
    return modelo, hist


def guardar_curva_perdida(hist, ruta_png):
    """Curva de pérdida train vs val por época (diagnóstico de sobreajuste)."""
    fig, ax = plt.subplots(figsize=(7, 5))
    ep = range(1, len(hist["train"]) + 1)
    ax.plot(ep, hist["train"], label="train", lw=1.5)
    ax.plot(ep, hist["val"], label="validación", lw=1.5)
    ax.axvline(np.argmin(hist["val"]) + 1, color="green", ls="--", lw=1,
               label=f"mejor val (época {np.argmin(hist['val']) + 1})")
    ax.set_xlabel("época"); ax.set_ylabel("pérdida (cross-entropy)")
    ax.set_title("Curva de aprendizaje — diagnóstico de sobreajuste\n"
                 "(val que sube tras el mínimo = sobreentrenamiento)")
    ax.legend(); ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(ruta_png, dpi=140, bbox_inches="tight")
    plt.close(fig)


def mapa_de_clase(codigo, plantilla, supers, titulo, ruta_png, dom):
    """Mapa cartográfico con la misma paleta por superzona (real y predicho)."""
    import matplotlib.colors as mcolors
    import mapa_base
    base = (plt.get_cmap("tab20").colors + plt.get_cmap("tab20b").colors)
    colores = {s: base[i % len(base)] for i, s in enumerate(supers)}
    hexcol = {s: "#%02x%02x%02x" % tuple(int(255 * c) for c in colores[s])
              for s in supers}
    cmap = mcolors.ListedColormap([colores[s] for s in supers])
    fronteras = [s - 0.5 for s in supers] + [supers[-1] + 0.5]
    norm = mcolors.BoundaryNorm(fronteras, cmap.N)
    leyenda = [(hexcol[s], f"{s} - {dom.get(s, '')}") for s in supers]
    mapa_base.dibujar_mapa(codigo, plantilla, cmap, norm, titulo,
                           leyenda, ruta_png)


def main():
    config.RED_DIR.mkdir(parents=True, exist_ok=True)
    X, y_sup, df = cargar_dataset()

    # mapeo superzona -> índice de clase 0..n-1 (estable, guardado en clases.csv)
    supers = sorted(set(y_sup.tolist()))
    sup2idx = {s: i for i, s in enumerate(supers)}
    y = np.array([sup2idx[s] for s in y_sup], dtype=np.int64)
    dom = (df.drop_duplicates("superzona").set_index("superzona")["dominante"]
             .to_dict())
    pd.DataFrame({"indice": [sup2idx[s] for s in supers],
                  "superzona": supers,
                  "dominante": [dom.get(s, "") for s in supers]}
                 ).to_csv(config.RED_DIR / "clases.csv", index=False,
                          encoding="utf-8")
    print(f"Muestras: {len(y)} | clases: {len(supers)} | features: {X.shape[1]}")

    es_train, es_val, es_test = split_espacial(df)
    print(f"Split espacial: train={es_train.sum()}, val={es_val.sum()}, "
          f"test={es_test.sum()}")

    scaler = StandardScaler().fit(X[es_train])
    joblib.dump(scaler, config.RED_DIR / "scaler.pkl")
    Xs = scaler.transform(X).astype(np.float32)

    # pesos por clase (frecuencia inversa en train)
    cuenta = np.bincount(y[es_train], minlength=len(supers)).astype(np.float32)
    pesos = torch.from_numpy(cuenta.sum() / (len(supers) * np.maximum(cuenta, 1)))

    modelo = MLP(X.shape[1], len(supers))
    Xt, yt = tensores(Xs[es_train], y[es_train])
    Xv, yv = tensores(Xs[es_val], y[es_val])
    modelo, hist = entrenar(modelo, Xt, yt, Xv, yv, pesos)
    guardar_curva_perdida(hist, config.RED_DIR / "perdida.png")

    # evaluación en train y test: la brecha train-test mide el sobreajuste
    modelo.eval()
    with torch.no_grad():
        pred_train = modelo(Xt).argmax(1).numpy()
        pred_test = modelo(tensores(Xs[es_test], y[es_test])[0]).argmax(1).numpy()
    y_test = y[es_test]
    nombres = [f"{s} {dom.get(s, '')}" for s in supers]
    acc_train = accuracy_score(yt.numpy(), pred_train)
    acc = accuracy_score(y_test, pred_test)
    f1 = f1_score(y_test, pred_test, average="macro")
    print("-" * 55)
    print(f"TRAIN accuracy={acc_train:.4f}")
    print(f"TEST  accuracy={acc:.4f}  F1 macro={f1:.4f}  "
          f"brecha train-test={acc_train - acc:+.4f}")
    reporte = classification_report(y_test, pred_test, target_names=nombres,
                                    output_dict=True, zero_division=0)
    rep_df = pd.DataFrame(reporte).T
    rep_df.to_csv(config.RED_DIR / "metricas.csv", encoding="utf-8")
    cm = confusion_matrix(y_test, pred_test)
    pd.DataFrame(cm, index=nombres, columns=nombres).to_csv(
        config.RED_DIR / "confusion.csv", encoding="utf-8")

    fig, ax = plt.subplots(figsize=(8, 7))
    ax.imshow(cm, cmap="Blues")
    ax.set_title(f"Matriz de confusión (test)  acc={acc:.3f}  F1={f1:.3f}")
    ax.set_xticks(range(len(supers))); ax.set_yticks(range(len(supers)))
    ax.set_xticklabels([str(s) for s in supers], rotation=90, fontsize=7)
    ax.set_yticklabels([str(s) for s in supers], fontsize=7)
    ax.set_xlabel("Predicha"); ax.set_ylabel("Real")
    for i in range(len(supers)):
        for j in range(len(supers)):
            ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=6)
    fig.tight_layout()
    fig.savefig(config.RED_DIR / "confusion.png", dpi=140, bbox_inches="tight")
    plt.close(fig)

    # predicción sobre TODO el país (clase + probabilidades softmax)
    with torch.no_grad():
        probs = torch.softmax(modelo(torch.from_numpy(Xs)), dim=1).numpy()
    pred_all = probs.argmax(1)
    sup_pred = np.array([supers[i] for i in pred_all], dtype=np.int16)

    # tabla por celda: real vs predicha + confianza (probabilidades)
    orden = np.argsort(-probs, axis=1)          # clases por prob. descendente
    df_pred = pd.DataFrame({
        "lon": df["lon"],
        "lat": df["lat"],
        "superzona_real": y_sup,
        "real_dom": [dom.get(s, "") for s in y_sup],
        "superzona_predicha": sup_pred,
        "predicha_dom": [dom.get(s, "") for s in sup_pred],
        "acierto": (sup_pred == y_sup).astype(int),
        "prob_predicha": np.round(probs[np.arange(len(probs)), pred_all], 3),
        "segunda_superzona": [supers[orden[i, 1]] for i in range(len(probs))],
        "prob_segunda": np.round(
            probs[np.arange(len(probs)), orden[:, 1]], 3),
    })
    pred_csv = config.RED_DIR / "red_predicciones_celdas.csv"
    df_pred.to_csv(pred_csv, index=False, encoding="utf-8")
    df_pred.to_csv(pred_csv.with_name(pred_csv.stem + "_excel.csv"),
                   index=False, sep=";", decimal=",", encoding="utf-8-sig")

    plantilla = rioxarray.open_rasterio(
        config.REDUCCION_DIR / "zonificacion_reducida.tif",
        masked=True).squeeze()
    ny, nx = plantilla.rio.height, plantilla.rio.width
    idx_lon = {round(v, 4): j for j, v in enumerate(plantilla.x.values)}
    idx_lat = {round(v, 4): i for i, v in enumerate(plantilla.y.values)}

    def a_grilla(valores):
        g = np.zeros((ny, nx), dtype=np.int16)
        for (lon, lat), v in zip(zip(df["lon"], df["lat"]), valores):
            i, j = idx_lat.get(round(lat, 4)), idx_lon.get(round(lon, 4))
            if i is not None and j is not None:
                g[i, j] = v
        return g

    real_g = a_grilla(y_sup)
    pred_g = a_grilla(sup_pred)

    da = xr.DataArray(pred_g, coords={"y": plantilla.y, "x": plantilla.x},
                      dims=("y", "x")).rio.write_crs(config.CRS_SALIDA)
    da = da.rio.write_nodata(0)
    da.rio.to_raster(config.RED_DIR / "prediccion.tif")

    mapa_de_clase(real_g, plantilla, supers,
                  "Superzonas reales (zonificación reducida)",
                  config.RED_MAPA_REAL_PNG, dom)
    mapa_de_clase(pred_g, plantilla, supers,
                  f"Superzonas predichas (MLP)  acc={acc:.3f}  F1={f1:.3f}",
                  config.RED_MAPA_PRED_PNG, dom)

    torch.save(modelo.state_dict(), config.RED_DIR / "modelo_mlp.pt")
    print("-" * 55)
    print("Archivos en data/processed/red_neuronal/:")
    print("  modelo_mlp.pt, scaler.pkl, clases.csv, metricas.csv,")
    print("  confusion.csv/.png, perdida.png (curva train/val), prediccion.tif")
    print(f"  {pred_csv.name} (+ _excel.csv): {len(df_pred)} filas")
    print(f"Mapas: {config.RED_MAPA_REAL_PNG.name}, {config.RED_MAPA_PRED_PNG.name}")


if __name__ == "__main__":
    main()
