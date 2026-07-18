import io
import re
import os
import pandas as pd
import pulp
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.pdfgen import canvas

# --- Constantes base ---
DIAS = ["Lun", "Mar", "Mie", "Jue", "Vie"]
DIAS_NOMBRE = {"Lun": "Lunes", "Mar": "Martes", "Mie": "Miércoles",
               "Jue": "Jueves", "Vie": "Viernes"}

CICLOS = {"1": "Primer Ciclo", "2": "Segundo Ciclo"}
DEFAULTS_CICLO = {
    "1": {"ingreso": "07:55", "salida_alm": "13:00", "regreso": "14:00", "salida": "18:30"},
    "2": {"ingreso": "08:10", "salida_alm": "13:15", "regreso": "14:00", "salida": "18:30"},
}

CATEGORIAS = {
    "L": ("Lectiva",                  "#1f78b4", "#ffffff"),
    "N": ("No lectiva",               "#2a9d8f", "#ffffff"),
    "P": ("Preparación",              "#168039", "#ffffff"),
    "R": ("Recreo",                   "#cfd8dc", "#37474f"),
    "C": ("Colación",                 "#f4a261", "#3b2a17"),
    "D": ("Disponible",               "#eef2f6", "#5b6b7b"),
    "":  ("Vacío / fuera de jornada", "#ffffff", "#c3ccd4"),
}

COLORES_ASIG = [
    ("#1f78b4", "Azul Galeano"),      ("#168039", "Verde Bosque Galeano"),
    ("#d32f2f", "Rojo Galeano"),      ("#e6ab09", "Amarillo Dorado Galeano"),
    ("#2b2b52", "Morado Galeano"),    ("#3b6fb6", "Azul Clásico"),
    ("#8e44ad", "Morado Clásico"),    ("#16a085", "Verde Azulado"),
    ("#d35400", "Naranjo"),           ("#7f8c8d", "Gris"),
]

RE_ASIG = re.compile(r"S\d+")

def es_asignatura(code) -> bool:
    return bool(RE_ASIG.fullmatch(str(code).strip()))

def mapa_render(asignaturas: list) -> dict:
    m = {code: (lbl, bg, fg) for code, (lbl, bg, fg) in CATEGORIAS.items()}
    for a in asignaturas:
        m[a["id"]] = (a["nombre"], a["color"], "#ffffff")
    return m

def filas_catalogo(ciclo="1"):
    tarde = [
        ("14:00", "14:45", "Bloque 7",         False),
        ("14:45", "15:30", "Bloque 8",         False),
        ("15:30", "16:30", "Bloque 9",         False),
        ("16:30", "17:30", "Bloque 10",        False),
        ("17:30", "18:30", "Bloque 11",        False),
    ]
    if ciclo == "2":
        return [
            ("08:10", "08:15", "Ingreso / Saludo", False),
            ("08:15", "09:00", "Bloque 1",         False),
            ("09:00", "09:45", "Bloque 2",         False),
            ("09:45", "10:00", "Recreo 1",         True),
            ("10:00", "10:45", "Bloque 3",         False),
            ("10:45", "11:30", "Bloque 4",         False),
            ("11:30", "11:45", "Recreo 2",         True),
            ("11:45", "12:30", "Bloque 5",         False),
            ("12:30", "13:15", "Bloque 6",         False),
            ("13:15", "14:00", "Bloque 6b",        False),
        ] + tarde
    return [
        ("07:55", "08:00", "Ingreso / Saludo", False),
        ("08:00", "08:45", "Bloque 1",         False),
        ("08:45", "09:30", "Bloque 2",         False),
        ("09:30", "09:45", "Recreo 1",         True),
        ("09:45", "10:30", "Bloque 3",         False),
        ("10:30", "11:15", "Bloque 4",         False),
        ("11:15", "11:30", "Recreo 2",         True),
        ("11:30", "12:15", "Bloque 5",         False),
        ("12:15", "13:00", "Bloque 6",         False),
        ("13:00", "14:00", "Bloque 6b",        False),
    ] + tarde

def time_to_mins(s):
    if not s or not isinstance(s, str):
        return None
    s = s.strip()
    if not re.fullmatch(r"\d{1,2}:\d{2}", s):
        return None
    h, m = map(int, s.split(":"))
    if not (0 <= h < 24 and 0 <= m < 60):
        return None
    return h * 60 + m

def fmt_horas(mins):
    if mins is None or mins < 0:
        return "0h 00m"
    h = mins // 60
    m = mins % 60
    return f"{h}h {m:02d}m"

def catalogo_vacio(ciclo="1") -> pd.DataFrame:
    filas = filas_catalogo(ciclo)
    data = {"Inicio": [f[0] for f in filas],
            "Fin": [f[1] for f in filas],
            "Bloque": [f[2] for f in filas]}
    for d in DIAS:
        data[d] = ["" for _ in filas]
    return pd.DataFrame(data)

def catalogo_vacio_duraciones(ciclo="1") -> pd.DataFrame:
    filas = filas_catalogo(ciclo)
    nominal = [time_to_mins(f[1]) - time_to_mins(f[0]) for f in filas]
    data = {"Inicio": [f[0] for f in filas],
            "Fin": [f[1] for f in filas],
            "Bloque": [f[2] for f in filas]}
    for d in DIAS:
        data[d] = list(nominal)
    return pd.DataFrame(data)

def _solapa(a_ini, a_fin, b_ini, b_fin):
    if a_ini is None or a_fin is None or b_ini is None or b_fin is None:
        return 0
    return max(0, min(a_fin, b_fin) - max(a_ini, b_ini))

def nominal_min(df: pd.DataFrame, i: int):
    ini = time_to_mins(df.at[i, "Inicio"])
    fin = time_to_mins(df.at[i, "Fin"])
    if ini is None or fin is None or fin <= ini:
        return None
    return fin - ini

def minutos_celda(df: pd.DataFrame, dur_df: pd.DataFrame, i: int, d: str) -> int:
    try:
        v = float(dur_df.at[i, d])
    except (KeyError, TypeError, ValueError):
        v = None
    if v is None or v != v:
        nb = nominal_min(df, i)
        v = nb if nb is not None else 0
    return max(0, int(round(v)))

def construir_esqueleto_pure(horarios_por_dia: dict, ciclo="1") -> tuple[pd.DataFrame, pd.DataFrame, list]:
    filas = filas_catalogo(ciclo)
    df = catalogo_vacio(ciclo)
    dur = catalogo_vacio(ciclo)
    for d in DIAS:
        dur[d] = [0 for _ in filas]
    errores = []

    for d in DIAS:
        cfg = horarios_por_dia.get(d, {})
        if not cfg.get("trabaja", False):
            continue
        ing = time_to_mins(cfg.get("ingreso", ""))
        sal = time_to_mins(cfg.get("salida", ""))
        if ing is None or sal is None or sal <= ing:
            errores.append(f"{DIAS_NOMBRE[d]}: formato de hora inválido o salida anterior al ingreso.")
            continue
        c_ini = time_to_mins(cfg.get("salida_alm", "")) if cfg.get("colacion", False) else None
        c_fin = time_to_mins(cfg.get("regreso", "")) if cfg.get("colacion", False) else None

        for i, (f_ini_s, f_fin_s, _, es_rec) in enumerate(filas):
            b_ini = time_to_mins(f_ini_s)
            b_fin = time_to_mins(f_fin_s)
            ef = _solapa(ing, sal, b_ini, b_fin)
            dur.at[i, d] = ef
            if ef <= 0:
                df.at[i, d] = ""
                continue
            if cfg.get("colacion", False) and c_ini is not None and c_fin is not None and c_fin > c_ini:
                sc = _solapa(c_ini, c_fin, b_ini, b_fin)
                if sc >= (b_fin - b_ini) / 2:
                    df.at[i, d] = "C"
                    continue
            if es_rec:
                df.at[i, d] = "R"
            else:
                df.at[i, d] = "D"
    return df, dur, errores

def fusionar_pintura(nuevo_df: pd.DataFrame, anterior_df: pd.DataFrame) -> pd.DataFrame:
    df = nuevo_df.copy()
    if anterior_df is None or anterior_df.empty:
        return df
    dias_comunes = [d for d in DIAS if d in anterior_df.columns and d in df.columns]
    for i in range(min(len(df), len(anterior_df))):
        for d in dias_comunes:
            val_ant = anterior_df.at[i, d]
            if val_ant in ("L", "N") or es_asignatura(val_ant):
                if df.at[i, d] == "D":
                    df.at[i, d] = val_ant
    return df

def bloques_preparacion(df_res: pd.DataFrame, dur_df: pd.DataFrame) -> list[dict]:
    bloques = []
    for d in DIAS:
        for i in range(len(df_res)):
            if df_res.at[i, d] == "P":
                m = minutos_celda(df_res, dur_df, i, d)
                bloques.append({
                    "dia": d, "dia_nombre": DIAS_NOMBRE[d],
                    "bloque": df_res.at[i, "Bloque"],
                    "horario": f"{df_res.at[i, 'Inicio']}–{df_res.at[i, 'Fin']}",
                    "min": m,
                })
    return bloques

def optimizar(df_codigos: pd.DataFrame, dur_df: pd.DataFrame, horas_contrato: int) -> tuple[pd.DataFrame, dict]:
    filas = range(len(df_codigos))
    jornada_total = 0
    lectiva_min = 0
    no_lectiva_min = 0
    disponible_min = 0
    candidatos = []

    for d in DIAS:
        col = list(df_codigos[d])
        for i in filas:
            c = col[i]
            m = minutos_celda(df_codigos, dur_df, i, d)
            if m <= 0 or c == "":
                continue
            if c != "C":
                jornada_total += m
            if c == "L" or es_asignatura(c):
                lectiva_min += m
            elif c in ("N", "R"):
                no_lectiva_min += m
            elif c == "D":
                disponible_min += m
                candidatos.append((i, d, m))

    contrato_min = int(round(float(horas_contrato) * 60))
    saldo_min = contrato_min - (lectiva_min + no_lectiva_min)
    sobrante_min = max(0, jornada_total - contrato_min)

    resumen_base = {
        "status": "ok", "contrato": contrato_min, "total": jornada_total,
        "lectiva": lectiva_min, "no_lectiva": no_lectiva_min, "prep": 0,
        "disponible": disponible_min, "saldo_necesario": max(0, saldo_min),
        "sobrante": sobrante_min, "sobrante_bloques": 0,
    }

    if saldo_min <= 0 or not candidatos:
        if saldo_min < 0:
            resumen_base["status"] = "sobrecarga"
        res = df_codigos.copy()
        resumen_base["sobrante_bloques"] = len([1 for d in DIAS for i in filas if res.at[i, d] == "D"])
        return res, resumen_base

    total_candidatos_min = sum(m for _, _, m in candidatos)
    if total_candidatos_min <= saldo_min:
        res = df_codigos.copy()
        prep = 0
        for i, d, m in candidatos:
            res.at[i, d] = "P"
            prep += m
        resumen_base["prep"] = prep
        if total_candidatos_min < saldo_min:
            resumen_base["status"] = "inviable"
        return res, resumen_base

    prob = pulp.LpProblem("MaxPrep", pulp.LpMaximize)
    vars_dict = {}
    for idx, (i, d, m) in enumerate(candidatos):
        vars_dict[idx] = pulp.LpVariable(f"x_{idx}", cat="Binary")

    bonus = {}
    for idx, (i, d, m) in enumerate(candidatos):
        col = list(df_codigos[d])
        izq = any((col[k] == "L" or es_asignatura(col[k])) for k in range(0, i))
        der = any((col[k] == "L" or es_asignatura(col[k])) for k in range(i + 1, len(col)))
        bonus[idx] = 0.1 if (izq and der) else 0.0

    prob += pulp.lpSum(vars_dict[idx] * (m + bonus[idx]) for idx, (_, _, m) in enumerate(candidatos))
    prob += pulp.lpSum(vars_dict[idx] * m for idx, (_, _, m) in enumerate(candidatos)) <= saldo_min
    prob.solve(pulp.PULP_CBC_CMD(msg=False))

    res = df_codigos.copy()
    prep = 0
    for idx, (i, d, m) in enumerate(candidatos):
        if pulp.value(vars_dict[idx]) == 1:
            res.at[i, d] = "P"
            prep += m

    resumen_base["prep"] = prep
    resumen_base["sobrante_bloques"] = len([1 for d in DIAS for i in filas if res.at[i, d] == "D"])
    return res, resumen_base

class _NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_number(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_number(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#7a8a99"))
        self.drawRightString(landscape(letter)[0] - 36, 20, f"Página {self._pageNumber} de {page_count}")
        self.restoreState()

def generar_pdf(df_res: pd.DataFrame, labels: dict, resumen: dict, mapa_colores: dict, titulo: str = "Horario semanal") -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(letter),
        leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("T", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=15, textColor=colors.HexColor("#1e293b"), spaceAfter=2)
    sub_style = ParagraphStyle("S", parent=styles["Normal"], fontName="Helvetica", fontSize=9, textColor=colors.HexColor("#64748b"), spaceAfter=12)
    cell_style = ParagraphStyle("C", fontName="Helvetica-Bold", fontSize=8, alignment=1, textColor=colors.white)
    lbl_style = ParagraphStyle("L", fontName="Helvetica-Oblique", fontSize=6.5, alignment=1, textColor=colors.white)
    hdr_style = ParagraphStyle("H", fontName="Helvetica-Bold", fontSize=9, alignment=1, textColor=colors.HexColor("#1e293b"))

    logo_path = os.path.join(os.path.dirname(__file__), "static", "logo.png")
    if not os.path.exists(logo_path) and os.path.exists("static/logo.png"):
        logo_path = "static/logo.png"

    tot_h = fmt_horas(resumen["total"])
    c_h = fmt_horas(resumen["contrato"])
    info_p = Paragraph(f"<b>COLEGIO EDUARDO GALEANO</b><br/><font size=13><b>{titulo}</b></font><br/><font color='#64748b'><b>Jornada laboral:</b> {tot_h} &nbsp;|&nbsp; <b>Contrato:</b> {c_h} &nbsp;|&nbsp; <b>Lectiva:</b> {fmt_horas(resumen['lectiva'])} &nbsp;|&nbsp; <b>No Lectiva:</b> {fmt_horas(resumen['no_lectiva'])} &nbsp;|&nbsp; <b>Preparación:</b> {fmt_horas(resumen['prep'])}</font>", title_style)

    if os.path.exists(logo_path):
        img_logo = Image(logo_path, width=46, height=46)
        hdr_table = Table([[img_logo, info_p]], colWidths=[54, landscape(letter)[0] - 72 - 54])
        hdr_table.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
            ('ALIGN', (0,0), (0,0), 'CENTER'),
            ('LEFTPADDING', (1,0), (1,0), 12),
            ('BOTTOMPADDING', (0,0), (-1,-1), 10),
        ]))
        story = [hdr_table, Spacer(1, 6)]
    else:
        story = [Paragraph(f"<b>COLEGIO EDUARDO GALEANO</b> - {titulo}", title_style)]
        story.append(Paragraph(f"<b>Jornada laboral:</b> {tot_h} &nbsp;|&nbsp; <b>Contrato:</b> {c_h} &nbsp;|&nbsp; <b>Lectiva:</b> {fmt_horas(resumen['lectiva'])} &nbsp;|&nbsp; <b>No Lectiva:</b> {fmt_horas(resumen['no_lectiva'])} &nbsp;|&nbsp; <b>Preparación:</b> {fmt_horas(resumen['prep'])}", sub_style))

    data = [[Paragraph(f"<b>{col}</b>", hdr_style) for col in ["Bloque", "Horario"] + DIAS_NOMBRE_LIST()]]
    for i in range(len(df_res)):
        row = [Paragraph(df_res.at[i, "Bloque"], ParagraphStyle("X", fontSize=8, alignment=1, fontName="Helvetica-Bold")),
               Paragraph(f"{df_res.at[i, 'Inicio']} - {df_res.at[i, 'Fin']}", ParagraphStyle("Y", fontSize=7.5, alignment=1, fontName="Helvetica"))]
        for d in DIAS:
            c = df_res.at[i, d]
            if c in ("R", "C", "D", ""):
                txt, bg, fg = CATEGORIAS[c]
                style_c = ParagraphStyle("Z", fontName="Helvetica", fontSize=7.5, alignment=1, textColor=colors.HexColor(fg))
                row.append(Paragraph(txt if c != "" else "-", style_c))
            else:
                lbl, bg, fg = mapa_colores.get(c, ("?", "#333", "#fff"))
                et = labels.get(f"{i}_{d}", "")
                p_c = ParagraphStyle("W", fontName="Helvetica-Bold", fontSize=8, alignment=1, textColor=colors.HexColor(fg))
                content = f"<b>{lbl}</b><br/><font size=6>{et}</font>" if et else f"<b>{lbl}</b>"
                row.append(Paragraph(content, p_c))
        data.append(row)

    col_w = [65, 75] + [(landscape(letter)[0] - 72 - 140) / 5] * 5
    t = Table(data, colWidths=col_w, repeatRows=1)
    ts = [("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
          ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9"))]
    for i in range(len(df_res)):
        for j, d in enumerate(DIAS):
            c = df_res.at[i, d]
            if c in ("R", "C", "D", ""):
                _, bg, _ = CATEGORIAS[c]
            else:
                _, bg, _ = mapa_colores.get(c, ("?", "#ffffff", "#000000"))
            ts.append(("BACKGROUND", (j + 2, i + 1), (j + 2, i + 1), colors.HexColor(bg)))
    t.setStyle(TableStyle(ts))
    story.append(t)
    doc.build(story, canvasmaker=_NumberedCanvas)
    return buffer.getvalue()

def DIAS_NOMBRE_LIST():
    return [DIAS_NOMBRE[d] for d in DIAS]
