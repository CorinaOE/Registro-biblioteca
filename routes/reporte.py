# routes/reporte.py
from flask import Blueprint, render_template, request, current_app, send_file
from io import BytesIO
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from models import db
from sqlalchemy import text
from datetime import datetime

reporte_bp = Blueprint("reporte", __name__, template_folder="../templates", url_prefix="/reporte")

def _build_where_and_params(form):
    where_parts = []
    params = {}
    idx = 0

    def add(condition, value):
        nonlocal idx
        key = f"p{idx}"
        idx += 1
        # condition should contain a single placeholder '?'
        where_parts.append(condition.replace("?", f":{key}"))
        params[key] = value

    fecha = form.get("fecha", "").strip()
    if fecha:
        add("fecha = ?", fecha)

    sexo = form.get("sexo", "").strip()
    if sexo:
        add("sexo = ?", sexo)

    semestre = form.get("semestre", "").strip()
    if semestre:
        add("semestre = ?", semestre)

    turno = form.get("turno", "").strip()
    if turno:
        add("turno = ?", turno)

    grupo = form.get("grupo", "").strip()
    if grupo:
        add("`grupo` = ?", grupo)

    ocupacion = form.get("ocupacion", "").strip()
    if ocupacion:
        add("ocupacion = ?", ocupacion)

    mes = form.get("mes", "").strip()
    if mes:
        add("MONTH(fecha) = ?", mes)

    anio = form.get("anio", "").strip()
    if anio:
        add("YEAR(fecha) = ?", anio)

    consulta = form.get("consulta", "").strip()
    if consulta:
        # aceptar ambas variantes para "Prestamo externo"
        if consulta == "Prestamo externo":
            # append compound condition, using two params
            # we add two entries
            add("consultas = ?", "Prestamo externo")
            add("consultas = ?", "Préstamo externo")
        else:
            add("consultas = ?", consulta)

    return where_parts, params

def _fetch_records(where_parts, params):
    select = (
        "SELECT codigo, nombre, `apellido paterno` as apellido_paterno, "
        "`apellido materno` as apellido_materno, ocupacion, sexo, semestre, `grupo`, turno, fecha, hora, consultas "
        "FROM visitas WHERE 1=1"
    )
    if where_parts:
        select += " AND " + " AND ".join(where_parts)
    select += " ORDER BY fecha DESC, hora DESC"
    try:
        res = db.session.execute(text(select), params).fetchall()
        return [dict(r) for r in res]
    except Exception:
        current_app.logger.exception("Error ejecutando consulta de reporte")
        return []

def _generate_pdf_bytes(registros):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18, rightMargin=18, topMargin=24, bottomMargin=18)
    styles = getSampleStyleSheet()
    elements = []

    title = Paragraph("Reporte de Visitas", styles["Title"])
    elements.append(title)
    elements.append(Spacer(1, 12))

    # Table header
    data = [["Código", "Nombre", "Ocupación", "Sexo", "Semestre", "Grupo", "Turno", "Fecha", "Hora", "Consulta"]]

    for r in registros:
        nombre = (r.get("nombre") or "") + (" " + (r.get("apellido_paterno") or "") if r.get("apellido_paterno") else "")
        nombre = nombre + (" " + (r.get("apellido_materno") or "") if r.get("apellido_materno") else "")
        row = [
            str(r.get("codigo") or ""),
            nombre.strip(),
            str(r.get("ocupacion") or ""),
            str(r.get("sexo") or ""),
            str(r.get("semestre") or ""),
            str(r.get("grupo") or ""),
            str(r.get("turno") or ""),
            str(r.get("fecha") or ""),
            str(r.get("hora") or ""),
            str(r.get("consultas") or ""),
        ]
        data.append(row)

    table = Table(data, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#f0f0f0")),
        ("GRID", (0,0), (-1,-1), 0.5, colors.black),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("LEFTPADDING", (0,0), (-1,-1), 4),
        ("RIGHTPADDING", (0,0), (-1,-1), 4),
    ]))

    elements.append(table)
    doc.build(elements)
    buffer.seek(0)
    return buffer

@reporte_bp.route("/reporte", methods=["GET", "POST"])
def index():
    try:
        where_parts, params = _build_where_and_params(request.form if request.method == "POST" else request.args)
        registros = _fetch_records(where_parts, params)

        # si se recibió POST con el botón generar report (campo name=generate_report), devolvemos PDF
        if request.method == "POST" and ("generate_report" in request.form):
            pdf_buffer = _generate_pdf_bytes(registros)
            # enviar como attachment para forzar descarga
            return send_file(pdf_buffer, mimetype="application/pdf", as_attachment=True, download_name=f"reporte_visitas_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.pdf")

        # si no, mostramos la página con el formulario y lista lateral
        return render_template("reporte.html", registros=registros, message="", now=datetime.utcnow())

    except Exception:
        current_app.logger.exception("Error en reporte.index")
        return render_template("reporte.html", registros=[], message="❌ Ocurrió un error. Revisa el log."), 500
