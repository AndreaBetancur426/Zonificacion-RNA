"""
Paso 26 - Búsqueda de hiperparámetros para el MLP del paso 24.

Recorre una malla de configuraciones (arquitectura, dropout, LR, batch)
entrenando cada una con VARIAS semillas: la variación entre corridas de una
misma configuración es comparable a la diferencia entre configuraciones, así
que comparar corridas sueltas sería comparar ruido. Con 3 semillas por
configuración, el resumen da media±std y permite elegir con criterio.

Reglas del juego (para que la comparación sea justa y honesta):
  - El split espacial es FIJO (misma semilla): todas las configuraciones
    comparten exactamente el mismo train/val/test.
  - La selección se hace por VALIDACIÓN (val loss medio). El test solo se
    reporta; usarlo para elegir filtraría información del test a la selección.
  - Cada corrida usa early stopping como en el paso 24.

Edita la malla (OCULTAS/DROPOUT/LR/BATCH/SEMILLAS) según lo que quieras
explorar; el tiempo total es ~configs x semillas x una corrida del paso 24.

Salidas (data/processed/red_neuronal/busqueda/):
  - corridas.csv     : una fila por (configuración, semilla) con todo el detalle
  - resumen.csv      : media±std por configuración, ordenada por val loss
  - mejor_modelo.pt  : pesos de la mejor corrida individual (menor val loss)
  - mejor_config.csv : los hiperparámetros y métricas de esa corrida

    python src/26_busqueda_hiperparametros.py
"""

import config  # primero: fija PROJ/GDAL/PATH

import time
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, f1_score

# --- Malla de búsqueda (edítala a gusto) -------------------------------------
OCULTAS_OPCIONES = [(74,148,74,37), (148,74,37), (74,37)]
DROPOUT_OPCIONES = [0.1, 0.3]
LR_OPCIONES = [1e-3]
BATCH_OPCIONES = [250,150,50]
SEMILLAS = [27,2370,142]

EPOCAS = 100
PACIENCIA = 10
SEED_SPLIT = 42          # split espacial fijo: todas las configs lo comparten
BLOQUE_GRADOS = 1.0
TEST_FRAC = 0.20
VAL_FRAC = 0.10

FEATURES = ([f"P{m:02d}" for m in range(1, 13)]
            + [f"T{m:02d}" for m in range(1, 13)]
            + [f"H{m:02d}" for m in range(1, 13)]
            + ["elev"])


class MLP(nn.Module):
    def __init__(self, n_in, n_out, ocultas, p_drop):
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
    ruta = config.REDUCCION_DIR / "zonificacion_reducida_celdas.csv"
    df = pd.read_csv(ruta)
    X = df[FEATURES].to_numpy(dtype=np.float32)
    y_sup = df["superzona"].astype(int).to_numpy()
    return X, y_sup, df


def split_espacial(df):
    """Mismo criterio del paso 24 (semilla fija): train/val/test idénticos
    para todas las configuraciones."""
    bx = np.floor((df["lon"] - df["lon"].min()) / BLOQUE_GRADOS).astype(int)
    by = np.floor((df["lat"] - df["lat"].min()) / BLOQUE_GRADOS).astype(int)
    bloques = pd.Series(bx * 1000 + by)
    ids = bloques.unique()
    rng = np.random.default_rng(SEED_SPLIT)
    rng.shuffle(ids)
    n_test = int(round(len(ids) * TEST_FRAC))
    n_val = int(round(len(ids) * VAL_FRAC))
    es_test = bloques.isin(set(ids[:n_test])).to_numpy()
    es_val = bloques.isin(set(ids[n_test:n_test + n_val])).to_numpy()
    return ~es_test & ~es_val, es_val, es_test


def tensores(X, y):
    return (torch.from_numpy(X.astype(np.float32)),
            torch.from_numpy(y.astype(np.int64)))


def entrenar(modelo, Xt, yt, Xv, yv, pesos, lr, batch):
    """Mismo esquema del paso 24, parametrizado en lr y batch.
    Devuelve (modelo con el mejor estado, mejor_val, época del mejor val)."""
    criterio = nn.CrossEntropyLoss(weight=pesos)
    opt = torch.optim.Adam(modelo.parameters(), lr=lr)
    mejor_val, mejor_estado, mejor_epoca, sin_mejora = np.inf, None, 0, 0
    n = len(Xt)
    for epoca in range(1, EPOCAS + 1):
        modelo.train()
        perm = torch.randperm(n)
        for i in range(0, n, batch):
            idx = perm[i:i + batch]
            opt.zero_grad()
            perdida = criterio(modelo(Xt[idx]), yt[idx])
            perdida.backward()
            opt.step()
        modelo.eval()
        with torch.no_grad():
            val = criterio(modelo(Xv), yv).item()
        if val < mejor_val - 1e-4:
            mejor_val, mejor_epoca, sin_mejora = val, epoca, 0
            mejor_estado = {k: v.clone() for k, v in modelo.state_dict().items()}
        else:
            sin_mejora += 1
            if sin_mejora >= PACIENCIA:
                break
    if mejor_estado:
        modelo.load_state_dict(mejor_estado)
    return modelo, mejor_val, mejor_epoca


def evaluar(modelo, X, y):
    modelo.eval()
    with torch.no_grad():
        pred = modelo(X).argmax(1).numpy()
    return accuracy_score(y.numpy(), pred), pred


def main():
    t0 = time.time()
    out_dir = config.RED_DIR / "busqueda"
    out_dir.mkdir(parents=True, exist_ok=True)

    X, y_sup, df = cargar_dataset()
    supers = sorted(set(y_sup.tolist()))
    sup2idx = {s: i for i, s in enumerate(supers)}
    y = np.array([sup2idx[s] for s in y_sup], dtype=np.int64)

    es_train, es_val, es_test = split_espacial(df)
    scaler = StandardScaler().fit(X[es_train])
    Xs = scaler.transform(X).astype(np.float32)
    Xt, yt = tensores(Xs[es_train], y[es_train])
    Xv, yv = tensores(Xs[es_val], y[es_val])
    Xte, yte = tensores(Xs[es_test], y[es_test])
    cuenta = np.bincount(y[es_train], minlength=len(supers)).astype(np.float32)
    pesos = torch.from_numpy(cuenta.sum() / (len(supers) * np.maximum(cuenta, 1)))

    configs = [(oc, dr, lr, ba) for oc in OCULTAS_OPCIONES
               for dr in DROPOUT_OPCIONES for lr in LR_OPCIONES
               for ba in BATCH_OPCIONES]
    total = len(configs) * len(SEMILLAS)
    print(f"Configuraciones: {len(configs)} x {len(SEMILLAS)} semillas "
          f"= {total} corridas")

    filas, mejor = [], None   # mejor = (val_loss, state_dict, fila)
    i = 0
    for ocultas, dropout, lr, batch in configs:
        for sem in SEMILLAS:
            i += 1
            torch.manual_seed(sem)
            np.random.seed(sem)
            modelo = MLP(X.shape[1], len(supers), ocultas, dropout)
            n_params = sum(p.numel() for p in modelo.parameters())
            modelo, val_loss, epoca = entrenar(modelo, Xt, yt, Xv, yv,
                                               pesos, lr, batch)
            acc_train, _ = evaluar(modelo, Xt, yt)
            acc_val, _ = evaluar(modelo, Xv, yv)
            acc_test, pred_test = evaluar(modelo, Xte, yte)
            f1 = f1_score(yte.numpy(), pred_test, average="macro")
            fila = {
                "arquitectura": "x".join(str(h) for h in ocultas),
                "dropout": dropout, "lr": lr, "batch": batch,
                "semilla": sem, "n_params": n_params,
                "epoca_mejor": epoca, "val_loss": round(val_loss, 4),
                "acc_train": round(acc_train, 4),
                "acc_val": round(acc_val, 4),
                "acc_test": round(acc_test, 4),
                "f1_test": round(f1, 4),
                "brecha": round(acc_train - acc_test, 4),
            }
            filas.append(fila)
            print(f"  [{i:2d}/{total}] {fila['arquitectura']:>10s} "
                  f"dr={dropout} sem={sem:4d}  val={val_loss:.4f} "
                  f"test={acc_test:.4f} f1={f1:.4f}")
            if mejor is None or val_loss < mejor[0]:
                mejor = (val_loss,
                         {k: v.clone() for k, v in modelo.state_dict().items()},
                         fila)

    corridas = pd.DataFrame(filas)
    corridas.to_csv(out_dir / "corridas.csv", index=False, encoding="utf-8")

    # resumen por configuración: media±std entre semillas
    claves = ["arquitectura", "dropout", "lr", "batch"]
    resumen = (corridas.groupby(claves)
               .agg(semillas=("semilla", "count"),
                    n_params=("n_params", "first"),
                    val_media=("val_loss", "mean"),
                    val_std=("val_loss", "std"),
                    test_media=("acc_test", "mean"),
                    test_std=("acc_test", "std"),
                    f1_media=("f1_test", "mean"),
                    f1_std=("f1_test", "std"),
                    brecha_media=("brecha", "mean"))
               .reset_index()
               .sort_values("val_media"))
    for c in ("val_media", "val_std", "test_media", "test_std",
              "f1_media", "f1_std", "brecha_media"):
        resumen[c] = resumen[c].round(4)
    resumen.to_csv(out_dir / "resumen.csv", index=False, encoding="utf-8")

    # mejor corrida individual
    val_loss, estado, fila = mejor
    torch.save(estado, out_dir / "mejor_modelo.pt")
    pd.DataFrame([fila]).to_csv(out_dir / "mejor_config.csv",
                                index=False, encoding="utf-8")

    minutos = (time.time() - t0) / 60
    print("-" * 65)
    print(f"Listo en {minutos:.1f} min. Resumen (ordenado por val loss medio):")
    print(resumen.to_string(index=False))
    print("-" * 65)
    print(f"Mejor corrida: {fila['arquitectura']} dropout={fila['dropout']} "
          f"lr={fila['lr']} batch={fila['batch']} semilla={fila['semilla']}  "
          f"val={fila['val_loss']} test={fila['acc_test']} f1={fila['f1_test']}")
    print(f"Archivos en {out_dir.relative_to(config.ROOT)}: corridas.csv, "
          f"resumen.csv, mejor_modelo.pt, mejor_config.csv")


if __name__ == "__main__":
    main()
