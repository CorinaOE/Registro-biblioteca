# routes/visitas.py
from flask import Blueprint, render_template, request, jsonify, current_app
from models import db
from sqlalchemy import text
from datetime import datetime

visitas_bp = Blueprint("visitas", __name__, template_folder="../templates")


@visitas_bp.route("/", methods=["GET"])
def index():
    """Muestra la página principal (usa templates/index.html existente)."""
    try:
        sql = text("""
            SELECT
              COALESCE(`nombre`, '') AS nombre,
              COALESCE(`apellido paterno`, '') AS apellido_paterno,
              COALESCE(`apellido materno`, '') AS apellido_materno,
              COALESCE(`fecha`, '') AS fecha,
              COALESCE(`hora`, '') AS hora,
              COALESCE(`consultas`, '') AS consultas
            FROM visitas
            ORDER BY fecha DESC, hora DESC
            LIMIT 7
        """)
        filas = db.session.execute(sql).fetchall()
        registros = []
        for r in filas:
            m = r._mapping  # seguro para Row objects
            registros.append({
                "nombre": m.get("nombre") or "",
                "apellido_paterno": m.get("apellido_paterno") or "",
                "apellido_materno": m.get("apellido_materno") or "",
                "fecha": m.get("fecha") or "",
                "hora": m.get("hora") or "",
                "consultas": m.get("consultas") or ""
            })
    except Exception:
        current_app.logger.exception("Error leyendo últimos registros de visitas")
        registros = []

    return render_template("index.html", registros=registros)


@visitas_bp.route("/api/register", methods=["POST"], endpoint="api_registrar")
def api_registrar():
    """
    Endpoint AJAX para registrar visitas.
    - POST parameters: hora, consulta.
    - Opcional: codigo  (interno)  OR  nombre_externo + sexo_externo (externo).
    Devuelve JSON {status:, mensaje:, ...}
    """
    hora = request.form.get("hora", "").strip()
    consulta = request.form.get("consulta", "").strip()

    if not hora or not consulta:
        return jsonify({"status": "error", "mensaje": "Faltan campos hora/consulta"}), 400

    try:
        # --------- Préstamo externo ----------
        if consulta.lower().replace(" ", "") in ("prestamoexterno", "préstamoexterno"):
            nombre_externo = request.form.get("nombre_externo", "").strip()
            sexo_externo = request.form.get("sexo_externo", "").strip()
            if not nombre_externo:
                return jsonify({"status": "error", "mensaje": "⚠️ Ingresa el nombre del visitante externo."}), 400
            if not sexo_externo:
                return jsonify({"status": "error", "mensaje": "⚠️ Selecciona el sexo del visitante externo."}), 400

            sexo_map = "masculino" if sexo_externo.lower() == "m" else ("femenino" if sexo_externo.lower() == "f" else sexo_externo)
            fecha = datetime.utcnow().date().isoformat()  # yyyy-mm-dd

            params = {
                "codigo": None,
                "nombre": nombre_externo,
                "apellido_paterno": "",
                "apellido_materno": "",
                "ocupacion": "Externo",
                "semestre": None,
                "grupo": None,
                "turno": None,
                "sexo": sexo_map,
                "fecha": fecha,
                "hora": hora,
                "consultas": consulta
            }

            # INSERT usando nombres reales de tu tabla `visitas` (col con espacio y 'Ocupacion')
            insert_sql = text("""
                INSERT INTO visitas
                (`codigo`, `nombre`, `apellido paterno`, `apellido materno`, `Ocupacion`, `semestre`, `grupo`, `turno`, `sexo`, `fecha`, `hora`, `consultas`)
                VALUES (:codigo, :nombre, :apellido_paterno, :apellido_materno, :ocupacion, :semestre, :grupo, :turno, :sexo, :fecha, :hora, :consultas)
            """)
            db.session.execute(insert_sql, params)
            db.session.commit()

            return jsonify({
                "status": "success",
                "mensaje": "✅ Visita externa registrada",
                "usuario": nombre_externo,
                "ocupacion": "Externo",
                "semestre": "",
                "fecha": fecha,
                "hora": hora,
                "consulta": consulta
            })

        # --------- Interno por código ----------
        codigo = request.form.get("codigo", "").strip()
        if not codigo:
            return jsonify({"status": "error", "mensaje": "⚠️ Ingresa un código de usuario o selecciona 'Préstamo externo'."}), 400

        # buscar usuario en tabla usuarios (tu schema tiene columnas con guion_bajo)
        usuario_sql = text("""
            SELECT nombre, apellido_paterno, apellido_materno, ocupacion, semestre, grupo, turno, sexo
            FROM usuarios
            WHERE codigo = :c
            LIMIT 1
        """)
        row = db.session.execute(usuario_sql, {"c": codigo}).fetchone()
        if not row:
            return jsonify({"status": "error", "mensaje": "⚠️ Usuario no encontrado."}), 404

        u = row._mapping
        nombre = u.get("nombre") or ""
        apellido_paterno = u.get("apellido_paterno") or ""
        apellido_materno = u.get("apellido_materno") or ""
        ocupacion = u.get("ocupacion") or ""
        semestre = u.get("semestre") or None
        grupo = u.get("grupo") or None
        turno = u.get("turno") or None
        sexo = u.get("sexo") or ""

        fecha = datetime.utcnow().date().isoformat()

        insert_params = {
            "codigo": int(codigo),
            "nombre": nombre,
            "apellido_paterno": apellido_paterno,
            "apellido_materno": apellido_materno,
            "ocupacion": ocupacion,
            "semestre": semestre,
            "grupo": grupo,
            "turno": turno,
            "sexo": sexo,
            "fecha": fecha,
            "hora": hora,
            "consultas": consulta
        }

        insert_sql = text("""
            INSERT INTO visitas
            (`codigo`, `nombre`, `apellido paterno`, `apellido materno`, `Ocupacion`, `semestre`, `grupo`, `turno`, `sexo`, `fecha`, `hora`, `consultas`)
            VALUES (:codigo, :nombre, :apellido_paterno, :apellido_materno, :ocupacion, :semestre, :grupo, :turno, :sexo, :fecha, :hora, :consultas)
        """)
        db.session.execute(insert_sql, insert_params)
        db.session.commit()

        return jsonify({
            "status": "success",
            "mensaje": "✅ Registro exitoso",
            "usuario": f"{nombre} {apellido_paterno} {apellido_materno}".strip(),
            "ocupacion": ocupacion,
            "semestre": semestre or "",
            "fecha": fecha,
            "hora": hora,
            "consulta": consulta
        })

    except Exception as e:
        current_app.logger.exception("Error registrando visita")
        db.session.rollback()
        return jsonify({"status": "error", "mensaje": f"❌ Error al registrar: {str(e)}"}), 500
