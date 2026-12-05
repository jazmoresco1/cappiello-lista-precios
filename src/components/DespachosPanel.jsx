import { useEffect, useState } from "react";

// Panel de despachos: lista las ventas de Mercado Libre sin Mercado Envíos,
// deja imprimir el remito y cargar el código de seguimiento.
// El botón "Avisar despacho" queda deshabilitado hasta verificar el endpoint de ML.

// Links genéricos de seguimiento de cada transporte (verificados en sus sitios oficiales).
const LINK_TRANSPORTE = {
  "Andreani": "https://www.andreani.com/?tab=seguir-envio",
  "Vía Cargo": "https://viacargo.com.ar/seguimiento-de-envio/",
};
const LINKS_GENERICOS = Object.values(LINK_TRANSPORTE);

const fmt = (n) => "$ " + Number(n || 0).toLocaleString("es-AR", { maximumFractionDigits: 0 });

// Código del producto en el remito. Los estribos BlackTrend salen como BASE + SOPORTE.
// Base (catálogo Steel Tiger): EBW000 (Wild), EBT000 (acero galvanizado sin Wild), EBWL001 (Silverado Wild).
// Soporte BlackTrend por vehículo (catálogo Steel Tiger). Si el título no alcanza para saber el modelo,
// queda "SEA ???" para completar a mano.
function soporteBlacktrend(t) {
  if (/titano/.test(t)) return "SEA163";
  if (/silverado/.test(t)) return "SEA162";
  if (/toro/.test(t)) return "SEA160";
  if (/rampage/.test(t) || /\bram\b/.test(t)) return "SEA161";
  if (/amarok/.test(t)) return "SEA154";
  if (/np300|frontier|alaskan/.test(t)) return "SEA159";
  if (/\bs10\b/.test(t) && !/2011/.test(t)) return "SEA155";
  if (/ranger/.test(t)) {
    if (/\b23\b|2023/.test(t)) return "SEA157";
    if (/\b12\b|2012/.test(t)) return "SEA156";
    return "SEA ???";
  }
  if (/hilux/.test(t)) {
    if (/\b16\b|2016/.test(t)) return "SEA158";
    if (/0515|2005|2015/.test(t)) return "SEA150";
    return "SEA ???";
  }
  return "SEA ???";
}
// Soportes de aluminio por vehículo (catálogo Steel Tiger). Si no alcanza el título, "SEA ???".
function soporteAluminio(t) {
  if (/titano/.test(t)) return "SEA063";
  if (/amarok/.test(t)) return "SEA054";
  if (/np300|frontier|alaskan/.test(t)) return "SEA059";
  if (/rampage/.test(t) || /\bram\b/.test(t)) return "SEA066";
  if (/\bs10\b/.test(t)) return /2011/.test(t) ? "SEA053" : "SEA055";
  if (/nueva/.test(t) && /ranger/.test(t)) return /\b23\b|2023/.test(t) ? "SEA057" : /\b12\b|2012/.test(t) ? "SEA056" : "SEA ???";
  if (/ranger/.test(t)) return /0011|2011/.test(t) ? "SEA051" : "SEA ???";
  if (/hilux/.test(t)) return /\b16\b|2016/.test(t) ? "SEA058" : /0515|2005|2015/.test(t) ? "SEA050" : "SEA ???";
  return "SEA ???";
}
// Cada producto se separa en dos renglones: el estribo y su soporte.
// Si no se reconoce el soporte, queda "SEA ________" para completar a mano.
function partesRemito(p) {
  const t = (p.titulo || "").toLowerCase();
  if (!/estribo/.test(t)) return { base: p.sku || "", soporte: null };
  const sinHueco = (c) => (c === "SEA ???" ? "SEA ________" : c);
  if (/impactus|optimus|strong|alumin/.test(t)) {
    const negro = /negr/.test(t);
    let baseAl = "SIN BASE ________";
    if (/impactus/.test(t)) baseAl = negro ? "EIMN000N" : "EIM000";
    else if (/optimus/.test(t)) baseAl = negro ? "EOPN000" : "EOP000";
    else if (/strong/.test(t)) baseAl = negro ? "ESGN000" : "ESG000";
    return { base: baseAl, soporte: sinHueco(soporteAluminio(t)) };
  }
  let base = "EBW000";
  if (/silverado|chevrolet|chev /.test(t)) base = "EBWL001";
  else if (/galvaniz/.test(t) && !/wild/.test(t)) base = "EBT000";
  return { base, soporte: sinHueco(soporteBlacktrend(t)) };
}

function remitoHtml(v, seg) {
  const fila = (cod, desc, cant, tot) =>
    `<tr><td>${cod}</td><td>${desc}</td><td style="text-align:center">${cant}</td><td style="text-align:right">${tot}</td></tr>`;
  const filas = (v.productos || []).map((p) => {
    const partes = partesRemito(p);
    const principal = fila(partes.base, p.titulo || "", p.cantidad, fmt(p.precio_unitario * p.cantidad));
    return partes.soporte
      ? principal + fila(partes.soporte, "Soporte estribo", p.cantidad, "")
      : principal;
  }).join("");
  const total = (v.productos || []).reduce((s, p) => s + p.precio_unitario * p.cantidad, 0);
  const dir = v.envio?.direccion;
  const direccion = dir ? [dir.address_line, dir.city?.name, dir.state?.name, dir.comment && `Obs: ${dir.comment}`].filter(Boolean).join(", ") : "";
  return `<!doctype html><html><head><meta charset="utf-8"><title>Remito ${v.orden}</title>
<style>
body{font-family:Arial,sans-serif;margin:24px;color:#000}
.rojo{color:#9E1B1F}
h1{font-size:34px;font-weight:400;margin:0}
table{width:100%;border-collapse:collapse;margin-top:14px}
th{background:#9E1B1F;color:#fff;padding:6px;font-size:13px}
td{border:1px solid #9E1B1F;padding:6px;font-size:12px}
.tot td{background:#9E1B1F;color:#fff;font-weight:700}
.campos p{margin:6px 0;font-size:14px}
.lbl{display:inline-block;width:160px}
.obs{margin-top:16px}
.linea{border-bottom:1px solid #000;height:26px}
</style></head><body>
<div style="display:flex;justify-content:space-between">
  <div><div class="rojo" style="font-size:26px;font-weight:900;font-style:italic">MONSTERTRAIL</div>
  <div class="rojo" style="font-size:11px;letter-spacing:2px">4X4 ACCESSORIES HARDTOPS</div>
  <div class="rojo" style="font-size:12px;margin-top:6px">Cuit : 20-39120619-9</div>
  <div class="rojo" style="font-size:12px">Razon Social: Andres Jorge Moresco</div></div>
  <div style="text-align:right"><h1>REMITO</h1><p>N°: ${v.orden}</p><p>Fecha: ${new Date(v.fecha).toLocaleDateString("es-AR")}</p></div>
</div>
<h3 style="font-weight:400;letter-spacing:3px;margin-top:24px">DATOS DEL CLIENTE:</h3>
<div class="campos">
  <p><span class="lbl">Nombre:</span> ${v.comprador || ""}</p>
  <p><span class="lbl">DNI:</span> ${v.documento || ""}</p>
  <p><span class="lbl">Telefono:</span> </p>
  <p><span class="lbl">Direccion:</span> ${direccion}</p>
  <p><span class="lbl">Codigo postal:</span> ${dir?.zip_code || ""}</p>
  <p><span class="lbl">Transporte:</span> ${seg.transporte || v.envio?.transporte || "A definir"}</p>
  <p><span class="lbl">Nro de seguimiento:</span> ${seg.codigo || ""}</p>
</div>
<table><thead><tr><th>CODIGO</th><th>DESCRIPCIÓN</th><th>CANT.</th><th>TOTAL</th></tr></thead>
<tbody>${filas}<tr><td>&nbsp;</td><td></td><td></td><td></td></tr><tr><td>&nbsp;</td><td></td><td></td><td></td></tr><tr><td>&nbsp;</td><td></td><td></td><td></td></tr><tr><td>&nbsp;</td><td></td><td></td><td></td></tr><tr><td>&nbsp;</td><td></td><td></td><td></td></tr><tr><td>&nbsp;</td><td></td><td></td><td></td></tr><tr><td>&nbsp;</td><td></td><td></td><td></td></tr><tr><td>&nbsp;</td><td></td><td></td><td></td></tr></tbody>
<tfoot><tr class="tot"><td colspan="3" style="text-align:right">TOTAL</td><td style="text-align:right">${fmt(total)}</td></tr></tfoot></table>

</body></html>`;
}

// Filtros por estado del envío. "Entregadas" sale de la vista de pendientes.
const FILTROS = [
  { id: "pendientes", label: "Pendientes de despacho", fn: (s) => !s.despachado },
  { id: "camino", label: "En camino", fn: (s) => s.despachado && !s.entregado },
  { id: "entregadas", label: "Entregadas", fn: (s) => s.entregado },
  { id: "todas", label: "Todas", fn: () => true },
];

// Estado real del envío: lo que figura en Mercado Libre manda sobre lo cargado en el panel.
// Si ML ya dice "shipped" o "delivered", no se puede volver a avisar despacho.
function estadoEfectivo(v, seg) {
  const estadoML = v.envio?.estado;
  return {
    ...seg,
    despachado: !!seg.despachado || estadoML === "shipped" || estadoML === "delivered",
    entregado: !!seg.entregado || estadoML === "delivered",
  };
}

export default function DespachosPanel({ onClose }) {
  const [ventas, setVentas] = useState(null);
  const [error, setError] = useState(null);
  const [seguimientos, setSeguimientos] = useState({}); // { [orden]: { codigo, link } }
  const [filtro, setFiltro] = useState("pendientes");

  useEffect(() => {
    fetch("/api/ml/ordenes?dias=30")
      .then((r) => r.json())
      .then((d) => {
        if (d.error) throw new Error(d.error);
        setVentas(d.ventas || []);
        // Cargar los seguimientos ya guardados en Supabase.
        const iniciales = {};
        (d.ventas || []).forEach((v) => { if (v.seguimiento) iniciales[v.orden] = v.seguimiento; });
        setSeguimientos(iniciales);
      })
      .catch((e) => setError(e.message));
  }, []);

  const cambiarSeg = (orden, campo, valor) =>
    setSeguimientos((s) => ({ ...s, [orden]: { ...(s[orden] || {}), [campo]: valor } }));

  // Guarda código y link en Supabase (se llama al salir del campo).
  const guardarSeg = (orden) => {
    const s = seguimientos[orden] || {};
    fetch("/api/ml/seguimiento", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ orden, codigo: s.codigo || "", link: s.link || "", transporte: s.transporte || "" }),
    })
      .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); })
      .catch(() => alert(`No se pudo guardar el seguimiento de la orden ${orden}.`));
  };

  // Marca el despacho en Mercado Libre y avisa al comprador. Pide confirmación antes.
  const avisar = (orden, estado) => {
    const s = seguimientos[orden] || {};
    if (estado === "shipped" && !s.codigo) {
      alert("Cargá primero el código de seguimiento.");
      return;
    }
    const texto = estado === "shipped"
      ? `¿Avisar el despacho de la orden ${orden} al comprador con el código ${s.codigo}?`
      : `¿Avisar al comprador que la orden ${orden} fue entregada?`;
    if (!window.confirm(texto + "\n\nEsto cambia la orden en Mercado Libre y el comprador recibe el aviso.")) return;
    fetch("/api/ml/despacho", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ orden, estado, codigo: s.codigo || "", link: s.link || "" }),
    })
      .then(async (r) => {
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
        cambiarSeg(orden, estado === "shipped" ? "despachado" : "entregado", true);
        alert(estado === "shipped" ? "Despacho avisado a Mercado Libre." : "Entrega avisada a Mercado Libre.");
      })
      .catch((e) => alert("No se pudo avisar: " + e.message));
  };
  const avisarDespacho = (orden) => avisar(orden, "shipped");
  const avisarEntrega = (orden) => avisar(orden, "delivered");

  const fnFiltro = FILTROS.find((f) => f.id === filtro).fn;
  const visibles = (ventas || []).filter((v) => fnFiltro(estadoEfectivo(v, seguimientos[v.orden] || {})));
  const cuenta = (fn) => (ventas || []).filter((v) => fn(estadoEfectivo(v, seguimientos[v.orden] || {}))).length;

  const imprimir = (v) => {
    const w = window.open("", "_blank");
    if (!w) return;
    w.document.write(remitoHtml(v, seguimientos[v.orden] || {}));
    w.document.close();
    w.focus();
    w.print();
  };

  return (
    <div className="modal-overlay" style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.5)", zIndex: 50, overflow: "auto" }}>
      <div style={{ background: "#fff", maxWidth: 900, margin: "24px auto", padding: 20, borderRadius: 8 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <h2 style={{ margin: 0 }}>Despachos (sin Mercado Envíos)</h2>
          <button onClick={onClose}>Cerrar</button>
        </div>

        {error && <p style={{ color: "#9E1B1F" }}>No se pudo cargar: {error}</p>}
        {!ventas && !error && <p>Cargando ventas...</p>}
        {ventas && ventas.length === 0 && <p>No hay ventas pendientes de despacho.</p>}
        {ventas && ventas.length > 0 && (
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 12 }}>
            {FILTROS.map((f) => (
              <button key={f.id} onClick={() => setFiltro(f.id)}
                style={{
                  padding: "6px 10px", borderRadius: 16, cursor: "pointer",
                  border: "1px solid #9E1B1F",
                  background: filtro === f.id ? "#9E1B1F" : "#fff",
                  color: filtro === f.id ? "#fff" : "#9E1B1F",
                }}>
                {f.label} ({cuenta(f.fn)})
              </button>
            ))}
          </div>
        )}
        {ventas && ventas.length > 0 && visibles.length === 0 && <p>No hay ventas en este filtro.</p>}
        <datalist id="transportes-lista">
          <option value="Andreani" />
          <option value="Vía Cargo" />
          <option value="Correo Argentino" />
        </datalist>

        {visibles.map((v) => {
          const seg = seguimientos[v.orden] || {};
          const est = estadoEfectivo(v, seg);
          return (
            <div key={v.orden} style={{ border: "1px solid #ddd", borderRadius: 6, padding: 12, marginTop: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <strong>Orden {v.orden}</strong>
                <span>{new Date(v.fecha).toLocaleString("es-AR")}</span>
              </div>
              <div>Comprador: {v.comprador}{v.documento ? ` (${v.documento})` : ""} · Transporte: {seg.transporte || v.envio?.transporte || "A definir"} · Estado: {v.envio?.estado}</div>
              <ul style={{ margin: "6px 0" }}>
                {(v.productos || []).map((p, i) => (
                  <li key={i}>{p.cantidad} × {p.titulo} ({p.sku || "sin SKU"})</li>
                ))}
              </ul>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <input placeholder="Código de seguimiento" value={seg.codigo || ""}
                  onChange={(e) => cambiarSeg(v.orden, "codigo", e.target.value)}
                  onBlur={() => guardarSeg(v.orden)} />
                <input placeholder="Link de seguimiento" value={seg.link || ""} style={{ minWidth: 260 }}
                  onChange={(e) => cambiarSeg(v.orden, "link", e.target.value)}
                  onBlur={() => guardarSeg(v.orden)} />
                <input list="transportes-lista" placeholder="Transporte (Andreani, Vía Cargo…)"
                  value={seg.transporte || ""}
                  onChange={(e) => {
                    const t = e.target.value;
                    cambiarSeg(v.orden, "transporte", t);
                    // Si el link está vacío o es uno genérico, lo completa con el del transporte elegido.
                    const linkActual = seg.link || "";
                    if (LINK_TRANSPORTE[t] && (!linkActual || LINKS_GENERICOS.includes(linkActual))) {
                      cambiarSeg(v.orden, "link", LINK_TRANSPORTE[t]);
                    }
                  }}
                  onBlur={() => guardarSeg(v.orden)} />
                <button onClick={() => imprimir(v)}>Imprimir remito</button>
                {!est.despachado && (
                  <button onClick={() => avisarDespacho(v.orden)}
                    title="Marca la venta como despachada en Mercado Libre y avisa al comprador">
                    Avisar despacho
                  </button>
                )}
                {est.despachado && !est.entregado && (
                  <button onClick={() => avisarEntrega(v.orden)}
                    title="Avisa al comprador que el paquete fue entregado">
                    Avisar entrega
                  </button>
                )}
                {est.despachado && <span style={{ color: "#2e7d32" }}>✔ Despacho avisado</span>}
                {est.entregado && <span style={{ color: "#2e7d32" }}>✔ Entrega avisada</span>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
