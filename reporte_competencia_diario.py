#!/usr/bin/env python3
"""Reporte diario: precios de la competencia en ML vs. los de Monster Trail.

Solo LEE de Supabase (no cambia precios ni publica nada):
  - competencia_ventas_dia : lo carga todos los dias el workflow "Radar de competencia" (n8n, 9:00)
  - productos              : tus precios ML (precio_ml)

Familias: tapas, lonas, estribos, alfombras.
Competidores: "misma marca" (venden Steel/Kraken/Coverbox/etc.) vs "alternativa".
Salida: reportes_competencia/competencia_AAAAMMDD.md (+ .csv) y un resumen por pantalla.
"""
import csv
import json
import os
import re
import statistics as st
import sys
import urllib.request
from collections import defaultdict
from datetime import date

AQUI = os.path.dirname(os.path.abspath(__file__))


def leer_config():
    """En la nube usa las variables de entorno; en la Mac, supabase_config.txt."""
    claves = ("SUPABASE_URL", "SUPABASE_KEY")
    if all(os.environ.get(k) for k in claves):
        return {k: os.environ[k] for k in claves}
    ruta = os.path.join(AQUI, "supabase_config.txt")
    if not os.path.exists(ruta):
        sys.exit("Faltan SUPABASE_URL y SUPABASE_KEY (variables de entorno o supabase_config.txt).")
    with open(ruta, encoding="utf-8") as fh:
        cfg = dict(l.strip().split("=", 1) for l in fh if "=" in l and not l.lstrip().startswith("#"))
    return {k: cfg[k].strip() for k in claves}


SB = leer_config()
CATS_MIAS = {"tapa_rigida": "Tapas", "lona": "Lonas", "estribo": "Estribos", "cubre_alfombras": "Alfombras"}

FAMILIAS = [  # (nombre, regex sobre el titulo)
    ("Tapas", r"tapa|cubre ?caja|cobertor"),
    ("Lonas", r"lona"),
    ("Estribos", r"estribo"),
    ("Alfombras", r"alfombra"),
]
VEHICULOS = ["hilux", "amarok", "ranger", "toro", "titano", "s10", "frontier", "saveiro", "strada",
             "oroch", "dakota", "montana", "maverick", "np300", "l200", "triton", "d22", "bt-50", "bt50",
             "colorado", "cabina", "partner", "berlingo", "kangoo"]
# Marcas que vos vendes (para detectar "misma marca" en la competencia)
MARCAS_MIAS = ["steel", "tiger", "kraken", "flashcover", "coverbox", "cover box", "bepo", "ziel",
               "dp20", "dp-20", "titanium", "coversax", "bracco"]
UMBRAL_CARO = 0.10  # avisar si estoy >10% arriba
# precio minimo para considerar una publicacion como el producto real (descarta fundas, accesorios, repuestos)
PISO = {"Tapas": 800000, "Lonas": 150000, "Estribos": 150000, "Alfombras": 40000}


def sb(path):
    req = urllib.request.Request(
        SB["SUPABASE_URL"].rstrip("/") + "/rest/v1/" + path,
        headers={"apikey": SB["SUPABASE_KEY"], "Authorization": "Bearer " + SB["SUPABASE_KEY"]},
    )
    return json.load(urllib.request.urlopen(req, timeout=60))


def familia(t):
    for n, rx in FAMILIAS:
        if re.search(rx, t or "", re.I):
            return n
    return None


def vehiculo(t):
    t = (t or "").lower().replace("-", " ")
    for v in VEHICULOS:
        if re.search(r"\b" + v.replace("-", " ") + r"\b", t):
            return v
    return "otros"


def money(x):
    return "-" if x is None else "$" + f"{x:,.0f}".replace(",", ".")


def main():
    hoy = date.today().isoformat()
    ult = sb("competencia_ventas_dia?select=fecha&order=fecha.desc&limit=1")
    if not ult:
        print("Sin datos de competencia en Supabase.")
        return 1
    fecha = ult[0]["fecha"]
    comp = sb(f"competencia_ventas_dia?select=titulo,precio,alias,nombre_editado,cantidad_ventas_mes,"
              f"ventas_brutas_mes,visitas,conversion_pct,envio_gratis,full_ml,publicidad,venta_dia,facturacion_dia,categoria_id&es_propio=eq.false&tipo=eq.producto&fecha=eq.{fecha}"
              f"&precio=gt.0&limit=5000")
    mios = sb("productos?select=sku,nombre,precio_ml,costo_base,categoria,proveedor&activo=eq.true&precio_ml=gt.0"
              "&categoria=in.(" + ",".join(CATS_MIAS) + ")&limit=2000")


    # la categoria "estribo" de productos trae cosas que no son estribos (DP-20: motores, modulos, teclas; soportes sueltos)
    mios = [p_ for p_ in mios if p_["proveedor"] != "dp20"
            and not re.search(r"soporte|modulo|módulo|apertura|motor|tecla|incluye", p_["nombre"], re.I)]

    # totales por vendedor (tipo=total) y dia anterior para tendencias
    tot = {(t["alias"], t["categoria_id"]): t for t in sb(
        f"competencia_ventas_dia?select=alias,categoria_id,cantidad_ventas_mes,ventas_brutas_mes,ticket_promedio,publicaciones_total,venta_dia,facturacion_dia"
        f"&es_propio=eq.false&tipo=eq.total&fecha=eq.{fecha}&limit=5000")}
    propios = sb(f"competencia_ventas_dia?select=categoria_nombre,posicion,cantidad_ventas_mes,ventas_brutas_mes,visitas,conversion_pct"
                 f"&es_propio=eq.true&fecha=eq.{fecha}&limit=100")
    prev_f = sb(f"competencia_ventas_dia?select=fecha&fecha=lt.{fecha}&order=fecha.desc&limit=1")
    prev_f = prev_f[0]["fecha"] if prev_f else None
    prev = {}
    if prev_f:
        for r in sb(f"competencia_ventas_dia?select=alias,categoria_id,titulo,precio&es_propio=eq.false&tipo=eq.producto"
                    f"&fecha=eq.{prev_f}&precio=gt.0&limit=5000"):
            prev[(r["alias"], r["categoria_id"], r["titulo"])] = r["precio"]
    mi_prod = {}
    for p_ in mios:
        k_ = (CATS_MIAS[p_["categoria"]], vehiculo(p_["nombre"]))
        if k_ not in mi_prod or p_["precio_ml"] < mi_prod[k_]["precio_ml"]:
            mi_prod[k_] = p_

    # mis precios por familia + vehiculo
    mi = defaultdict(list)
    costo_de = {}
    cuotas = {r["clave"]: float(r["valor"]) for r in sb("config_cuotas_ml?select=clave,valor")}
    descuento = 1 - 0.145 - cuotas.get("3_cuotas", 0.084) - cuotas.get("costos_financieros_venta", 0.05)
    ganancia = lambda precio, costo: (precio * descuento - costo) / 1.21  # ganancia neta de IVA s/ rentabilidad
    for p in mios:
        mi[(CATS_MIAS[p["categoria"]], vehiculo(p["nombre"]))].append(p["precio_ml"])
        if p.get("costo_base"):
            costo_de[(CATS_MIAS[p["categoria"]], vehiculo(p["nombre"]), p["precio_ml"])] = p["costo_base"]

    # competencia por familia + vehiculo + tipo
    co = defaultdict(lambda: {"misma": [], "alt": []})
    for c in comp:
        f = familia(c["titulo"])
        if not f or c["precio"] < PISO[f]:
            continue
        txt = f"{c['titulo']} {c['alias']} {c['nombre_editado']}".lower()
        tipo = "misma" if any(m in txt for m in MARCAS_MIAS) else "alt"
        co[(f, vehiculo(c["titulo"]))][tipo].append(c)

    filas, alertas = [], []
    for k in sorted(set(mi) | set(co)):
        f, v = k
        mis = mi.get(k, [])
        d = co.get(k, {"misma": [], "alt": []})
        if not mis or not (d["misma"] or d["alt"]):
            continue
        mp = min(mis)  # mi opcion mas barata del vehiculo
        fila = {"familia": f, "vehiculo": v, "mis_productos": len(mis), "mi_mediana": st.median(mis),
                "mi_min": mp, "mi_max": max(mis)}
        for t in ("misma", "alt"):
            pr = [c["precio"] for c in d[t]]
            fila[f"{t}_n"] = len(pr)
            fila[f"{t}_min"] = min(pr) if pr else None
            fila[f"{t}_mediana"] = st.median(pr) if pr else None
            fila[f"{t}_dif_pct"] = (mp / fila[f"{t}_mediana"] - 1) if pr else None
        costo = costo_de.get((f, v, mp))
        fila["mi_costo"] = costo
        if costo:
            fila["mi_ganancia"] = ganancia(mp, costo)
            fila["mi_margen_pct"] = fila["mi_ganancia"] / mp
            ref = [fila[f"{t}_mediana"] for t in ("misma", "alt") if fila[f"{t}_mediana"]]
            fila["precio_ref"] = min(ref)  # el mas exigente
            fila["ganancia_a_ref"] = ganancia(fila["precio_ref"], costo)
            fila["margen_a_ref_pct"] = fila["ganancia_a_ref"] / fila["precio_ref"]
            fila["precio_piso_5pct"] = costo / (descuento - 0.05 * 1.21)
        filas.append(fila)
        for t, etq in (("alt", "alternativas"), ("misma", "misma marca")):
            if fila[f"{t}_n"] and fila[f"{t}_dif_pct"] > UMBRAL_CARO:
                alertas.append((fila[f"{t}_dif_pct"], f"{f} {v}: mi más barato {money(mp)} vs {etq} {money(fila[f'{t}_mediana'])} "
                                f"(+{fila[f'{t}_dif_pct']*100:.0f}%, {fila[f'{t}_n']} pub.)"))

    # ranking de competidores con mas ventas (solo familias objetivo)
    top = sorted((c for c in comp if familia(c["titulo"])),
                 key=lambda c: c.get("ventas_brutas_mes") or 0, reverse=True)[:10]


    # ---- fichas de competidores (top por ventas del mes en cada familia) ----
    def ficha(c, f):
        v = vehiculo(c["titulo"])
        mis = mi.get((f, v), []) if v != "otros" else []  # sin modelo claro no comparo con un producto puntual
        mio = min(mis) if mis else None
        dif = (c["precio"] / mio - 1) if mio else None
        pro, con = [], []  # pro/con = desde MI punto de vista frente a este competidor
        if mio and dif is not None:
            if dif < -0.10:
                con.append(f"su precio es {abs(dif)*100:.0f}% menor que mi opción más barata")
            elif dif > 0.10:
                pro.append(f"mi precio es {dif*100:.0f}% menor que el suyo")
            else:
                con.append("precios parejos: se define por otros factores") if False else pro.append("precio parejo (±10%)")
        if c.get("full_ml"):
            con.append("está en Full (entrega rápida y mejor posición en ML)")
        if c.get("envio_gratis"):
            con.append("ofrece envío gratis visible")
        if c.get("publicidad"):
            con.append("paga publicidad (Product Ads): más exposición")
        conv = c.get("conversion_pct")
        if conv is not None and conv >= 8:
            con.append(f"convierte {conv:.0f}% de las visitas (alta)")
        # --- extra: igualar su precio ---
        mp_ = mi_prod.get((f, v)) if v != "otros" else None
        if mp_ and c["precio"] < mp_["precio_ml"]:
            baja = mp_["precio_ml"] - c["precio"]
            gf = {"Tapas": 150000, "Estribos": 80000}.get(f)
            ganancia_ref = gf if gf else 0.15 * mp_["precio_ml"]
            if baja >= ganancia_ref:
                con.append(f"igualar su precio (−{money(baja)}) se come toda mi ganancia de referencia (~{money(ganancia_ref)}): no conviene")
            else:
                con.append(f"igualar su precio me baja la ganancia ~{money(baja)} por unidad (de ~{money(ganancia_ref)} de referencia)")
        marca = any(m in f"{c['titulo']} {c['alias']} {c['nombre_editado']}".lower() for m in MARCAS_MIAS)
        (pro if not marca else con).append(
            "vende una marca alternativa: diferenciarme por calidad/garantía de marca" if not marca
            else "vende una marca que yo también vendo: compite casi solo por precio y servicio")
        return mio, dif, pro, con, mp_


    def tendencia(c):
        partes = []
        if c.get("venta_dia") is not None:
            partes.append(f"vendió {c['venta_dia']} unid. desde ayer")
        antes = prev.get((c["alias"], c["categoria_id"], c["titulo"]))
        if prev_f and antes is None:
            partes.append("publicación NUEVA (no estaba el " + prev_f + ")")
        elif antes and antes != c["precio"]:
            partes.append(f"cambió precio {money(antes)} → {money(c['precio'])} ({(c['precio']/antes-1)*100:+.0f}%)")
        elif antes:
            partes.append("precio sin cambios")
        return "; ".join(partes) or "s/d (primer día de datos)"

    def vendedor_resumen(c):
        t = tot.get((c["alias"], c["categoria_id"]))
        if not t:
            return "s/d"
        return (f"{t['publicaciones_total'] or 's/d'} publicaciones, {t['cantidad_ventas_mes'] or 0} ventas en el mes "
                f"({money(t['ventas_brutas_mes'])}), ticket promedio {money(t['ticket_promedio'])}")

    FICHAS = []
    for fam, _ in FAMILIAS:
        cs = [c for c in comp if familia(c["titulo"]) == fam and c["precio"] >= PISO[fam]]
        cs.sort(key=lambda c: (c.get("ventas_brutas_mes") or 0, c.get("visitas") or 0), reverse=True)
        FICHAS += [(fam, c) for c in cs[:8]]

    # ---- salida ----
    os.makedirs(os.path.join(AQUI, "reportes_competencia"), exist_ok=True)
    base = os.path.join(AQUI, "reportes_competencia", "competencia_" + hoy.replace("-", ""))
    with open(base + ".csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()) if filas else ["sin_datos"])
        w.writeheader()
        w.writerows(filas)

    L = [f"# Competencia en ML vs. Monster Trail — {hoy}", "",
         f"Datos del radar del **{fecha}** ({len(comp)} publicaciones, {len(mios)} productos propios)."]
    if fecha != hoy:
        L.append(f"\n> ⚠️ El radar no cargó datos hoy; el último es del {fecha}. Revisar el workflow de n8n.")
    L += ["", "## Donde estoy más caro (mi opción más barata vs. mediana de ellos, >10%)", ""]
    L += [f"- {t}" for _, t in sorted(alertas, reverse=True)[:15]] or ["- Ninguno: no estoy más de 10% arriba en nada."]
    for fam, _ in FAMILIAS:
        rows = [r for r in filas if r["familia"] == fam]
        if not rows:
            continue
        L += ["", f"## {fam}", "",
              "| Vehículo | Mi más barato | Misma marca (n) | Mediana | Yo vs ella | Alternativas (n) | Mediana | Yo vs ella |",
              "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            pct = lambda x: "-" if x is None else f"{x*100:+.0f}%"
            L.append(f"| {r['vehiculo']} | {money(r['mi_min'])} | {r['misma_n']} | {money(r['misma_mediana'])} | "
                     f"{pct(r['misma_dif_pct'])} | {r['alt_n']} | {money(r['alt_mediana'])} | {pct(r['alt_dif_pct'])} |")
    L += ["", "## Margen para competir (igualando el precio de la competencia)", "",
          "Ganancia = precio × (1 − comisión 14,5% − 3 cuotas − costo financiero) − costo base, menos IVA sobre la ganancia. Usa mi opción más barata de cada vehículo y la mediana más baja entre misma marca y alternativas.", "",
          "| Familia | Vehículo | Mi precio | Mi ganancia | Precio competencia | Ganancia si igualo | Margen si igualo | Piso (5% margen) | Veredicto |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted((r for r in filas if r.get("precio_ref")), key=lambda r: -r["margen_a_ref_pct"]):
        if r["precio_ref"] >= r["mi_min"]:
            veredicto = "Ya estoy igual o más barato"
        elif r["margen_a_ref_pct"] >= 0.08:
            veredicto = "✅ Hay margen: puedo igualar"
        elif r["margen_a_ref_pct"] >= 0.0:
            veredicto = "⚠️ Justo: igualar deja margen mínimo"
        else:
            veredicto = "❌ Sin margen: igualar da pérdida"
        L.append(f"| {r['familia']} | {r['vehiculo']} | {money(r['mi_min'])} | {money(r['mi_ganancia'])} | {money(r['precio_ref'])} | "
                 f"{money(r['ganancia_a_ref'])} | {r['margen_a_ref_pct']*100:.0f}% | {money(r['precio_piso_5pct'])} | {veredicto} |")
    L += ["", "## Detalle de publicaciones de la competencia (por familia y vehículo)", ""]
    for fam, _ in FAMILIAS:
        pubs = [(vehiculo(c["titulo"]), c) for c in comp if familia(c["titulo"]) == fam and c["precio"] >= PISO[fam]]
        if not pubs:
            continue
        L += [f"### {fam}", "", "| Vehículo | Publicación | Vendedor | Tipo | Precio | Ventas mes | Facturación mes | Envío gratis | Full |", "|---|---|---|---|---|---|---|---|---|"]
        for v, c in sorted(pubs, key=lambda x: (x[0], -(x[1].get("ventas_brutas_mes") or 0))):
            txt = f"{c['titulo']} {c['alias']} {c['nombre_editado']}".lower()
            tipo = "misma marca" if any(m in txt for m in MARCAS_MIAS) else "alternativa"
            L.append(f"| {v} | {c['titulo']} | {c['nombre_editado'] or c['alias']} | {tipo} | {money(c['precio'])} | {c['cantidad_ventas_mes'] or 0} | "
                     f"{money(c.get('ventas_brutas_mes'))} | {'Sí' if c.get('envio_gratis') else 'No'} | {'Sí' if c.get('full_ml') else 'No'} |")
        L.append("")
    L += ["", "## Top 10 competidores por ventas del mes", "", "| Publicación | Vendedor | Precio | Ventas mes |", "|---|---|---|---|"]
    for c in top:
        L.append(f"| {c['titulo']} | {c['nombre_editado'] or c['alias']} | {money(c['precio'])} | {c['cantidad_ventas_mes'] or 0} |")


    L += ["", "## Mi posición en el radar (mes en curso)", "", "| Categoría | Posición | Ventas | Facturación | Visitas |", "|---|---|---|---|---|"]
    for q in sorted(propios, key=lambda q: q["categoria_nombre"]):
        L.append(f"| {q['categoria_nombre']} | {q['posicion'] or 's/d'} | {q['cantidad_ventas_mes'] or 0} | {money(q['ventas_brutas_mes'])} | {q['visitas'] or 's/d'} |")
    movs = []
    for c in comp:
        f = familia(c["titulo"])
        if not f or c["precio"] < PISO[f] or not prev_f:
            continue
        antes = prev.get((c["alias"], c["categoria_id"], c["titulo"]))
        if antes is None:
            movs.append(("NUEVA", f, c, None))
        elif antes != c["precio"]:
            movs.append(("PRECIO", f, c, antes))
    L += ["", f"## Movimientos vs. el {prev_f or 's/d'}", ""]
    if not movs:
        L.append("- Sin publicaciones nuevas ni cambios de precio.")
    for tipo_, f, c, antes in sorted(movs, key=lambda m: m[0])[:30]:
        vend = c["nombre_editado"] or c["alias"]
        L.append(f"- {tipo_}: {f} — {c['titulo']} ({vend}) " + (f"{money(c['precio'])}" if antes is None else f"{money(antes)} → {money(c['precio'])}"))
    L += ["", "## Fichas de competidores (top 8 por familia, según ventas del mes)", "",
          "_Datos del radar: no incluye fotos, peso, medidas ni materiales (ver nota al final)._"]
    fam_act = None
    for fam, c in FICHAS:
        if fam != fam_act:
            L += ["", f"### {fam}"]
            fam_act = fam
        mio, dif, pro, con, mp_ = ficha(c, fam)
        vend = c["nombre_editado"] or c["alias"]
        L += ["", f"**{c['titulo']}** — vendedor: {vend}",
              f"- Precio: {money(c['precio'])}" + (f" · mi más barato para ese modelo: {money(mio)} ({dif*100:+.0f}% el suyo vs el mío)" if mio else " · no tengo producto comparable"),
              f"- Vendió en el mes: {c['cantidad_ventas_mes'] if c['cantidad_ventas_mes'] is not None else 's/d'} unid. "
              f"({money(c['ventas_brutas_mes'])}) · visitas: {c['visitas'] if c['visitas'] is not None else 's/d'} · "
              f"conversión: {str(round(c['conversion_pct']))+'%' if c['conversion_pct'] is not None else 's/d'}",
              f"- Envío gratis: {'sí' if c.get('envio_gratis') else 'no'} · Full: {'sí' if c.get('full_ml') else 'no'} · Publicidad: {'sí' if c.get('publicidad') else 'no'}",
              f"- Mi producto comparable: {mp_['nombre'][:60]} ({money(mp_['precio_ml'])}, costo {money(mp_['costo_base'])})" if mp_ else "- Mi producto comparable: s/d",
              "- Tendencia: " + tendencia(c),
              "- Vendedor en la categoría: " + vendedor_resumen(c),
              "- A mi favor: " + ("; ".join(pro) or "s/d"),
              "- En mi contra: " + ("; ".join(con) or "s/d")]
    L += ["", "_Compara mi opción más barata de cada vehículo contra la mediana de la competencia (publicaciones bajo un piso de precio se descartan por ser accesorios): sirve para ver tendencia, no para fijar precios modelo por modelo. "
              "No se cambió ningún precio. Fotos, peso, medidas y calidad del material no están en el radar: requieren abrir cada publicación en ML._"]
    with open(base + ".md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    print("\n".join(L))
    print("\nGuardado en", base + ".md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
