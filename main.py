from fastapi import FastAPI, Response, Body
import os
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import pandas as pd
import core

app = FastAPI(title="Planificador Docente - API Backend")


@app.post("/api/esqueleto")
def api_esqueleto(payload: dict = Body(...)):
    horarios = payload.get("horarios", {})
    ciclo = payload.get("ciclo", "1")
    df, dur, errores = core.construir_esqueleto_pure(horarios, ciclo)
    return {
        "df": df.to_dict(orient="records"),
        "dur": dur.to_dict(orient="records"),
        "errores": errores,
        "filas": core.filas_catalogo(ciclo)
    }

@app.post("/api/optimizar")
def api_optimizar(payload: dict = Body(...)):
    df_data = payload.get("df", [])
    dur_data = payload.get("dur", [])
    horas_contrato = payload.get("horas_contrato", 36)
    
    df = pd.DataFrame(df_data)
    dur = pd.DataFrame(dur_data)
    
    res, resumen = core.optimizar(df, dur, horas_contrato)
    prep_list = core.bloques_preparacion(res, dur)
    
    return {
        "res": res.to_dict(orient="records"),
        "resumen": resumen,
        "prep_list": prep_list
    }

@app.post("/api/pdf")
def api_pdf(payload: dict = Body(...)):
    res_data = payload.get("res", [])
    labels = payload.get("labels", {})
    resumen = payload.get("resumen", {})
    asignaturas = payload.get("asignaturas", [])
    
    df_res = pd.DataFrame(res_data)
    mapa = core.mapa_render(asignaturas)
    
    pdf_bytes = core.generar_pdf(df_res, labels, resumen, mapa)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=horario_optimizado.pdf"}
    )

# Servir carpeta estática (HTML/CSS/JS)
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
