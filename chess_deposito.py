"""
TABLERO DEPÓSITO · bajada propia (API de Chess -> Firebase)
------------------------------------------------------------
Por mes y artículo, por FECHA DE ENTREGA:
    hf / bf  HL y bultos facturados
    hd / bd  HL y bultos devueltos (notas de crédito con mercadería: rechazos y devoluciones)
    ne       entregas: cliente-día con factura de ese artículo  (= veces que se pickeó)
    nd       entregas con devolución de ese artículo
Lo sube a Firebase en deposito_docs/m_AAAA-MM (+ deposito_docs/meta). El tablero del depósito lo usa
para la pestaña Devoluciones y para que la frecuencia del ABC deje de ser aproximada.

Va en la carpeta SISTEMA, al lado de chess_acumulado.py (usa su conexión y su cache de ventas).

Uso:
    python chess_deposito.py                               mes en curso (y el anterior hasta el día 10)
    python chess_deposito.py --desde 2025-12 --hasta 2026-05   rearma esos meses (la carga inicial, en 2 o 3 tandas)
    python chess_deposito.py --sin-subir                   arma y muestra los totales, sin subir

Las notas de crédito por rechazo vienen sin fecha de entrega: se usa la fecha del comprobante.
Las cabeceras de combo (esCombo = SI) no se cuentan; sí sus componentes.
"""
import os
import sys
import time
import argparse
from datetime import date, datetime, timedelta

import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
FIREBASE_KEY = os.path.join(AQUI, "firebase_key.json")
COL = "deposito_docs"
DIAS_ANTES = 7      # una entrega del mes puede tener la factura unos días antes...
DIAS_DESPUES = 10   # ...o la nota de crédito unos días después
MESES_ATRAS_DIA = 10


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def fin_de_mes(mes):
    y, m = int(mes[:4]), int(mes[5:])
    return (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))


def sumar_meses(mes, n):
    y, m = int(mes[:4]), int(mes[5:]) + n
    while m > 12:
        y, m = y + 1, m - 12
    while m < 1:
        y, m = y - 1, m + 12
    return f"{y}-{m:02d}"


def es_si(s):
    return s.astype(str).str.strip().str.upper().isin(["SI", "SÍ", "S", "TRUE", "1"])


def agregar_mes(ventas, mes):
    """Líneas de comprobantes (las de /ventas/ detallado) -> resumen por artículo del mes."""
    v = ventas.copy()
    clave = [c for c in ["idDocumento", "letra", "serie", "nrodoc", "idLinea"] if c in v.columns]
    if "_bajado" in v.columns:
        v = v.sort_values("_bajado", kind="stable")
    v = v.drop_duplicates(clave, keep="last")
    v = v[~es_si(v["anulado"])]
    v = v[~es_si(v["esCombo"])]
    fe = v["fechaEntrega"].astype(str).str.slice(0, 10)
    fc = v["fechaComprobate"].astype(str).str.slice(0, 10)
    v["fecha"] = fe.where(fe.str.match(r"^\d{4}-\d{2}-\d{2}$"), fc)
    v = v[v["fecha"].str.slice(0, 7) == mes]
    v["art"] = pd.to_numeric(v["idArticulo"], errors="coerce")
    v["cli"] = pd.to_numeric(v["idCliente"], errors="coerce")
    v = v.dropna(subset=["art"])
    v["art"] = v["art"].astype("int64")
    v["hl"] = pd.to_numeric(v["unimedtotal"], errors="coerce").fillna(0.0)
    v["bu"] = pd.to_numeric(v["cantidadesTotal"], errors="coerce").fillna(0.0)
    v["nc"] = v["dsDocumento"].astype(str).str.upper().str.contains("CREDITO|CRÉDITO", regex=True)
    fac, nc = v[~v["nc"]], v[v["nc"] & ((v["hl"].abs() > 1e-9) | (v["bu"].abs() > 1e-9))]

    out = pd.DataFrame({"art": sorted(set(v["art"]))}).set_index("art")
    out["hf"] = fac.groupby("art")["hl"].sum()
    out["bf"] = fac.groupby("art")["bu"].sum()
    out["ne"] = fac[fac["hl"] > 0].drop_duplicates(["art", "fecha", "cli"]).groupby("art").size()
    out["hd"] = nc.assign(hl=nc["hl"].abs()).groupby("art")["hl"].sum()
    out["bd"] = nc.assign(bu=nc["bu"].abs()).groupby("art")["bu"].sum()
    out["nd"] = nc.drop_duplicates(["art", "fecha", "cli"]).groupby("art").size()
    out = out.fillna(0)
    out = out[(out[["hf", "bf", "hd", "bd"]].abs().sum(axis=1) > 1e-9)]
    return out


def doc_mes(mes, out, corte):
    r = lambda s, d: [round(float(x), d) for x in s]        # noqa: E731
    return {"mes": mes, "a": [int(x) for x in out.index], "hf": r(out["hf"], 3), "bf": r(out["bf"], 2), "ne": [int(x) for x in out["ne"]],
            "hd": r(out["hd"], 3), "bd": r(out["bd"], 2), "nd": [int(x) for x in out["nd"]],
            "corte": corte.isoformat(), "generado": datetime.now().isoformat(timespec="seconds")}


def firestore():
    if not os.path.exists(FIREBASE_KEY):
        return None
    import firebase_admin
    from firebase_admin import credentials, firestore as fs
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(FIREBASE_KEY))
    return fs.client()


def main():
    ap = argparse.ArgumentParser(description="Datos del tablero depósito")
    ap.add_argument("--desde", help="primer mes a armar AAAA-MM")
    ap.add_argument("--hasta", help="último mes a armar AAAA-MM (default: el de hoy)")
    ap.add_argument("--sin-subir", action="store_true")
    a = ap.parse_args()

    import chess_acumulado as ca
    t0, hoy = time.time(), date.today()
    mes_hoy = hoy.strftime("%Y-%m")
    if a.desde:
        meses, m = [], a.desde
        while m <= (a.hasta or mes_hoy):
            meses.append(m)
            m = sumar_meses(m, 1)
    else:
        meses = ([sumar_meses(mes_hoy, -1)] if hoy.day <= MESES_ATRAS_DIA else []) + [mes_hoy]

    api = ca.Chess()
    db = None if a.sin_subir else firestore()
    if not a.sin_subir and db is None:
        sys.exit("Falta firebase_key.json")
    subidos = {}
    for mes in meses:
        ini = date.fromisoformat(mes + "-01") - timedelta(days=DIAS_ANTES)
        fin = min(fin_de_mes(mes) + timedelta(days=DIAS_DESPUES), hoy)
        partes, dia = [], ini
        while dia <= fin:
            partes.append(ca.ventas_dia(api, dia, hoy))
            dia += timedelta(days=1)
        ventas = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()
        if ventas.empty:
            log(f"{mes}: sin comprobantes")
            continue
        out = agregar_mes(ventas, mes)
        log(f"{mes}: {len(out)} artículos | facturado {out['hf'].sum():,.1f} HL / {out['bf'].sum():,.0f} bultos | "
            f"devuelto {out['hd'].sum():,.1f} HL ({out['hd'].sum() / max(out['hf'].sum(), 1e-9):.1%}) | {int(out['ne'].sum()):,} entregas")
        if db is not None:
            d = doc_mes(mes, out, min(hoy, fin_de_mes(mes)))
            db.collection(COL).document("m_" + mes).set(d)
            subidos[mes] = d["generado"]
    if db is not None and subidos:
        db.collection(COL).document("meta").set({"meses": subidos, "actualizado": datetime.now().isoformat(timespec="seconds")}, merge=True)
        log(f"Firebase: {len(subidos)} mes(es) subidos")
    log(f"Listo en {round(time.time() - t0)} s")


if __name__ == "__main__":
    main()
