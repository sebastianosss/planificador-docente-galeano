const DIAS = ["Lun", "Mar", "Mie", "Jue", "Vie"];
const DIAS_NOMBRE = { Lun: "Lunes", Mar: "Martes", Mie: "Miércoles", Jue: "Jueves", Vie: "Viernes" };

const DEFAULTS_CICLO = {
  "1": { ingreso: "07:55", salida_alm: "13:00", regreso: "14:00", salida: "18:30" },
  "2": { ingreso: "08:10", salida_alm: "13:15", regreso: "14:00", salida: "18:30" }
};

const CATEGORIAS = {
  "L": { label: "Lectiva", bg: "#3b6fb6", fg: "#ffffff" },
  "N": { label: "No lectiva", bg: "#2a9d8f", fg: "#ffffff" },
  "P": { label: "Preparación", bg: "#43a047", fg: "#ffffff" },
  "R": { label: "Recreo", bg: "#cfd8dc", fg: "#37474f" },
  "C": { label: "Colación", bg: "#f4a261", fg: "#3b2a17" },
  "D": { label: "Disponible", bg: "#eef2f6", fg: "#5b6b7b" }
};

let estado = {
  ciclo: "1",
  horasContrato: 36,
  horarios: {},
  asignaturas: [],
  asigCounter: 0,
  filas: [],
  gridState: [],    // df codigos
  durState: [],     // duraciones en min
  labelsState: {},  // etiquetas personalizadas
  currentTool: "L",
  isMouseDown: false,
  resultado: null,
  resumen: null
};

// --- Inicialización ---
document.addEventListener("DOMContentLoaded", async () => {
  inicializarHorariosDefault("1");
  renderWizard();
  setupEventListeners();
  await pedirEsqueleto();
  renderPaleta();
  renderGrillaEdit();
});

function inicializarHorariosDefault(ciclo) {
  const defs = DEFAULTS_CICLO[ciclo];
  DIAS.forEach(d => {
    estado.horarios[d] = {
      trabaja: true,
      colacion: true,
      ingreso: defs.ingreso,
      salida_alm: defs.salida_alm,
      regreso: defs.regreso,
      salida: defs.salida
    };
  });
}

function setupEventListeners() {
  // Toggle de ciclos
  document.querySelectorAll(".cycle-btn").forEach(btn => {
    btn.addEventListener("click", async (e) => {
      document.querySelectorAll(".cycle-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      estado.ciclo = btn.dataset.ciclo;
      inicializarHorariosDefault(estado.ciclo);
      renderWizard();
      await pedirEsqueleto();
      renderGrillaEdit();
    });
  });

  document.getElementById("horas_contrato").addEventListener("change", (e) => {
    estado.horasContrato = parseInt(e.target.value) || 36;
  });

  document.getElementById("btn-reset").addEventListener("click", async () => {
    if (!confirm("¿Reiniciar toda la planificación?")) return;
    estado.asignaturas = [];
    estado.asigCounter = 0;
    estado.labelsState = {};
    estado.resultado = null;
    document.getElementById("card-resultado").classList.add("hidden");
    inicializarHorariosDefault(estado.ciclo);
    renderWizard();
    renderAsignaturas();
    renderPaleta();
    await pedirEsqueleto();
    renderGrillaEdit();
  });

  document.getElementById("btn-copiar-dia").addEventListener("click", () => {
    const base = document.getElementById("sel-dia-base").value;
    const ref = estado.horarios[base];
    DIAS.forEach(d => {
      if (d !== base) {
        estado.horarios[d] = { ...ref };
      }
    });
    renderWizard();
  });

  document.getElementById("btn-aplicar").addEventListener("click", async () => {
    // Leer valores de los inputs del wizard
    DIAS.forEach(d => {
      estado.horarios[d] = {
        trabaja: document.getElementById(`w-tr-${d}`).checked,
        colacion: document.getElementById(`w-col-${d}`).checked,
        ingreso: document.getElementById(`w-ing-${d}`).value,
        salida_alm: document.getElementById(`w-salm-${d}`).value,
        regreso: document.getElementById(`w-reg-${d}`).value,
        salida: document.getElementById(`w-sal-${d}`).value
      };
    });
    await pedirEsqueleto();
    renderGrillaEdit();
  });

  // Agregar asignatura
  document.getElementById("btn-add-asig").addEventListener("click", () => {
    const nom = document.getElementById("asig-nombre").value.trim();
    const hrs = parseInt(document.getElementById("asig-horas").value) || 6;
    const color = document.getElementById("asig-color").value;
    if (!nom) return alert("Ingresa un nombre para la asignatura");
    estado.asigCounter++;
    const id = `S${estado.asigCounter}`;
    estado.asignaturas.push({ id, nombre: nom, color, horas: hrs });
    document.getElementById("asig-nombre").value = "";
    renderAsignaturas();
    renderPaleta();
  });

  // Arrastre con mouse en grilla
  document.addEventListener("mousedown", () => { estado.isMouseDown = true; });
  document.addEventListener("mouseup", () => { estado.isMouseDown = false; });

  // Botón optimizar
  document.getElementById("btn-optimizar").addEventListener("click", optimizarHorario);

  // Botón PDF
  document.getElementById("btn-pdf").addEventListener("click", descargarPDF);
}

// --- Wizard ---
function renderWizard() {
  const tbody = document.getElementById("wizard-tbody");
  tbody.innerHTML = DIAS.map(d => {
    const h = estado.horarios[d];
    return `
      <tr>
        <td><strong>${DIAS_NOMBRE[d]}</strong></td>
        <td><input type="checkbox" id="w-tr-${d}" ${h.trabaja ? "checked" : ""} /></td>
        <td><input type="text" id="w-ing-${d}" value="${h.ingreso}" /></td>
        <td><input type="checkbox" id="w-col-${d}" ${h.colacion ? "checked" : ""} /></td>
        <td><input type="text" id="w-salm-${d}" value="${h.salida_alm}" /></td>
        <td><input type="text" id="w-reg-${d}" value="${h.regreso}" /></td>
        <td><input type="text" id="w-sal-${d}" value="${h.salida}" /></td>
      </tr>
    `;
  }).join("");
}

// --- Asignaturas ---
function renderAsignaturas() {
  const cont = document.getElementById("lista-asig");
  if (estado.asignaturas.length === 0) {
    cont.innerHTML = `<span style="color:#94a3b8;font-size:13px;">No has agregado asignaturas aún.</span>`;
    return;
  }
  cont.innerHTML = estado.asignaturas.map(a => `
    <div class="asig-card" style="background:${a.color};">
      <span>${a.nombre} (${a.horas} bloques)</span>
      <button type="button" class="btn-del-asig" onclick="delAsig('${a.id}')">×</button>
    </div>
  `).join("");
}

window.delAsig = function(id) {
  estado.asignaturas = estado.asignaturas.filter(a => a.id !== id);
  if (estado.currentTool === id) estado.currentTool = "L";
  renderAsignaturas();
  renderPaleta();
};

// --- Paleta ---
function getMapaColores() {
  const m = { ...CATEGORIAS };
  estado.asignaturas.forEach(a => {
    m[a.id] = { label: a.nombre, bg: a.color, fg: "#ffffff" };
  });
  return m;
}

function renderPaleta() {
  const cont = document.getElementById("paleta-container");
  const mapa = getMapaColores();
  const keys = ["L", "N", "D", "", ...estado.asignaturas.map(a => a.id)];
  cont.innerHTML = keys.map(k => {
    const info = mapa[k];
    const sel = estado.currentTool === k ? "selected" : "";
    const border = k === "" ? "border: 1px solid #cbd5e1;" : "";
    return `
      <div class="tool-chip ${sel}" style="background:${info.bg};color:${info.fg};${border}" onclick="selectTool('${k}')">
        <span>${info.label}</span>
      </div>
    `;
  }).join("");
}

window.selectTool = function(code) {
  estado.currentTool = code;
  renderPaleta();
};

// --- Backend API ---
async function pedirEsqueleto() {
  try {
    const res = await fetch("/api/esqueleto", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ horarios: estado.horarios, ciclo: estado.ciclo })
    });
    const data = await res.json();
    estado.filas = data.filas;
    estado.gridState = data.df;
    estado.durState = data.dur;
    
    const errBox = document.getElementById("wizard-errors");
    if (data.errores && data.errores.length > 0) {
      errBox.innerHTML = `<strong>Atención:</strong> ${data.errores.join("<br/>")}`;
      errBox.classList.remove("hidden");
    } else {
      errBox.classList.add("hidden");
    }
  } catch (e) {
    console.error("Error pidiendo esqueleto:", e);
  }
}

// --- Grilla Edit ---
function renderGrillaEdit() {
  const tbody = document.getElementById("grid-edit-tbody");
  const mapa = getMapaColores();

  tbody.innerHTML = estado.filas.map((f, i) => {
    const nom = f[2];
    const horario = `${f[0]}–${f[1]}`;
    const celdasDias = DIAS.map(d => {
      const code = estado.gridState[i][d] || "";
      const mins = estado.durState[i][d] || 0;
      if (mins <= 0 || code === "") {
        return `<td style="background:#ffffff;color:#cbd5e1;">-</td>`;
      }
      if (code === "R" || code === "C") {
        const info = mapa[code];
        return `<td style="background:${info.bg};color:${info.fg};">${info.label} (${mins}')</td>`;
      }
      const info = mapa[code] || { label: code, bg: "#333", fg: "#fff" };
      const esD = code === "D";
      const nomMin = (parseInt(f[1].split(":")[0])*60 + parseInt(f[1].split(":")[1])) - (parseInt(f[0].split(":")[0])*60 + parseInt(f[0].split(":")[1]));
      const dist = mins !== nomMin ? `<span class="cell-distintivo">${mins}'</span>` : "";

      return `
        <td class="cell-paintable" style="background:${info.bg};color:${info.fg};" 
            onmousedown="pintarCelda(${i}, '${d}')" 
            onmouseover="if(estado.isMouseDown) pintarCelda(${i}, '${d}')">
          <div>${info.label} ${dist}</div>
          ${esD ? `<span class="cell-badge-mins">Clic para pintar</span>` : ""}
        </td>
      `;
    }).join("");

    return `
      <tr>
        <td><strong>${nom}</strong></td>
        <td>${horario}</td>
        ${celdasDias}
      </tr>
    `;
  }).join("");
}

window.pintarCelda = function(i, d) {
  const code = estado.gridState[i][d];
  if (code === "R" || code === "C" || code === "" || estado.durState[i][d] <= 0) return;
  estado.gridState[i][d] = estado.currentTool;
  renderGrillaEdit();
};

// --- Optimización ---
async function optimizarHorario() {
  try {
    const res = await fetch("/api/optimizar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        df: estado.gridState,
        dur: estado.durState,
        horas_contrato: estado.horasContrato
      })
    });
    const data = await res.json();
    estado.resultado = data.res;
    estado.resumen = data.resumen;
    renderResultados(data.prep_list);
    document.getElementById("card-resultado").classList.remove("hidden");
    document.getElementById("card-resultado").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    console.error("Error optimizando:", e);
  }
}

function fmtH(mins) {
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return `${h}h ${m < 10 ? "0"+m : m}m`;
}

function renderResultados(prepList) {
  const r = estado.resumen;
  // Métricas
  const mBox = document.getElementById("resumen-metrics");
  mBox.innerHTML = `
    <div class="metric-box primary">
      <div class="metric-label">Horas de Contrato</div>
      <div class="metric-value">${fmtH(r.contrato)}</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">Jornada Total Trabajada</div>
      <div class="metric-value">${fmtH(r.total)}</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">Lectiva</div>
      <div class="metric-value">${fmtH(r.lectiva)}</div>
    </div>
    <div class="metric-box">
      <div class="metric-label">No Lectiva</div>
      <div class="metric-value">${fmtH(r.no_lectiva)}</div>
    </div>
    <div class="metric-box success">
      <div class="metric-label">Preparación (Asignada)</div>
      <div class="metric-value">${fmtH(r.prep)}</div>
    </div>
  `;

  // Grilla de resultados con campos de texto editables
  const tbody = document.getElementById("grid-result-tbody");
  const mapa = getMapaColores();
  tbody.innerHTML = estado.filas.map((f, i) => {
    const nom = f[2];
    const celdasDias = DIAS.map(d => {
      const code = estado.resultado[i][d] || "";
      const mins = estado.durState[i][d] || 0;
      if (mins <= 0 || code === "") return `<td style="background:#ffffff;color:#cbd5e1;">-</td>`;
      if (code === "R" || code === "C") {
        const info = mapa[code];
        return `<td style="background:${info.bg};color:${info.fg};">${info.label} (${mins}')</td>`;
      }
      const info = mapa[code] || { label: code, bg: "#333", fg: "#fff" };
      const customLabel = estado.labelsState[`${i}_${d}`] || "";
      return `
        <td style="background:${info.bg};color:${info.fg};vertical-align:top;padding:8px;">
          <div style="font-weight:700;">${info.label} <small style="opacity:0.85;">(${mins}')</small></div>
          <input type="text" 
                 class="cell-label-input" 
                 placeholder="+ Nombre/curso (opcional)" 
                 value="${customLabel}" 
                 oninput="updateCellLabel(${i}, '${d}', this.value)" />
        </td>
      `;
    }).join("");
    return `<tr><td><strong>${nom}</strong></td><td>${f[0]}–${f[1]}</td>${celdasDias}</tr>`;
  }).join("");

  // Detalle de preparación organizado por tarjetas de día
  const det = document.getElementById("tabla-horas-detalle");
  if (prepList.length === 0) {
    det.innerHTML = `<p style="color:#64748b;font-size:13px;margin:0;">No se asignaron bloques de preparación de enseñanza.</p>`;
  } else {
    const porDia = {};
    DIAS.forEach(d => porDia[d] = []);
    prepList.forEach(p => {
      if (porDia[p.dia]) porDia[p.dia].push(p);
    });

    const tarjetas = DIAS.map(d => {
      const lista = porDia[d];
      if (!lista || lista.length === 0) return "";
      const totalDia = lista.reduce((sum, item) => sum + item.min, 0);
      return `
        <div class="prep-day-card">
          <div class="prep-day-card-header">
            <strong>${DIAS_NOMBRE[d]}</strong>
            <span>${fmtH(totalDia)}</span>
          </div>
          <div class="prep-day-list">
            ${lista.map(p => `
              <div class="prep-block-item">
                <div><strong>${p.bloque}</strong> <small>(${p.horario})</small></div>
                <strong style="color:#10b981;">${p.min}'</strong>
              </div>
            `).join("")}
          </div>
        </div>
      `;
    }).join("");

    det.innerHTML = `
      <div class="prep-header">
        <h4>📋 Desglose por Día de los Bloques de Preparación (P)</h4>
        <span>Total asignado: <strong>${fmtH(r.prep)}</strong> en ${prepList.length} bloques</span>
      </div>
      <div class="prep-days-grid">
        ${tarjetas}
      </div>
    `;
  }
}

window.updateCellLabel = function(i, d, val) {
  estado.labelsState[`${i}_${d}`] = val.trim();
};

// --- PDF ---
async function descargarPDF() {
  if (!estado.resultado) return alert("Primero debes optimizar el horario.");
  try {
    const res = await fetch("/api/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        res: estado.resultado,
        labels: estado.labelsState,
        resumen: estado.resumen,
        asignaturas: estado.asignaturas
      })
    });
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "horario_optimizado.pdf";
    document.body.appendChild(a);
    a.click();
    a.remove();
  } catch (e) {
    console.error("Error descargando PDF:", e);
  }
}
