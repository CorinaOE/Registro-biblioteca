# routes/users.py
from flask import Blueprint, render_template, request, redirect, url_for, session, current_app, flash
from models import db
from sqlalchemy import text

user_bp = Blueprint("users", __name__, template_folder="../templates")

# Usa exactamente los nombres de columna que tienes en la BD (con guion bajo)
COLUMNS = [
    "codigo", "nombre", "apellido_paterno", "apellido_materno",
    "ocupacion", "semestre", "grupo", "turno", "sexo"
]

def row_to_dict(row):
    """
    Convierte un resultado de SQLAlchemy Row a dict de forma segura.
    Maneja Row._mapping (SQLAlchemy 1.4/2.0) y otros tipos.
    """
    try:
        # Row tiene atribut _mapping que es un Mapping
        return dict(row._mapping)
    except Exception:
        try:
            # Fallback: si row ya es un dict-like
            return dict(row)
        except Exception:
            # Último recurso: construir manualmente si es iterable de pares
            out = {}
            try:
                for k, v in row:
                    out[k] = v
                return out
            except Exception:
                # si todo falla, devolver empty dict y loggear
                current_app.logger.exception("No se pudo convertir row a dict")
                return {}

def _make_like_filters(args):
    """Construye WHERE y params para filtros (usa nombres reales de columnas)."""
    where = []
    params = {}
    idx = 0
    for col in COLUMNS:
        val = args.get(col)
        if val is not None and str(val).strip() != "":
            param_name = f"p{idx}"
            where.append(f"LOWER(`{col}`) LIKE LOWER(:{param_name})")
            params[param_name] = f"%{str(val).strip()}%"
            idx += 1
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    return where_sql, params

def safe_int(v):
    try:
        return int(v)
    except Exception:
        return None

@user_bp.route("/", methods=["GET", "POST"], endpoint="crud")
def crud():
    # CSRF simple en sesión
    if 'csrf_token' not in session:
        import os
        session['csrf_token'] = os.urandom(16).hex()

    # --- eliminar por GET ?eliminar=...
    eliminar = request.args.get("eliminar")
    if eliminar:
        try:
            db.session.execute(text("DELETE FROM usuarios WHERE codigo = :c"), {"c": eliminar})
            db.session.commit()
            return redirect(url_for("users.crud", msg="Usuario eliminado correctamente"))
        except Exception:
            db.session.rollback()
            current_app.logger.exception("Error eliminando usuario")
            return redirect(url_for("users.crud", msg="Error al eliminar usuario"))

    # --- POST: crear / actualizar
    if request.method == "POST":
        form_token = request.form.get("csrf_token")
        if not form_token or form_token != session.get("csrf_token"):
            return redirect(url_for("users.crud", msg="Token CSRF inválido"))

        form = {k: v for k, v in request.form.items()}

        # --- CREAR
        if "crear" in form:
            codigo = safe_int(form.get("codigo", "").strip())
            nombre = form.get("nombre", "").strip()
            # campos opcionales
            apellido_paterno = form.get("apellido_paterno", "").strip() or None
            apellido_materno = form.get("apellido_materno", "").strip() or None
            ocupacion = form.get("ocupacion", "").strip() or None
            semestre = form.get("semestre", "").strip() or None
            grupo = form.get("grupo", "").strip() or None
            turno = form.get("turno", "").strip() or None
            sexo = form.get("sexo", "").strip() or None

            if codigo is None:
                return redirect(url_for("users.crud", msg="⚠️ El código es obligatorio y debe ser numérico"))
            if nombre == "":
                return redirect(url_for("users.crud", msg="⚠️ El nombre es obligatorio"))

            # comprobar duplicado de codigo
            exists = db.session.execute(text("SELECT 1 FROM usuarios WHERE codigo = :c LIMIT 1"), {"c": codigo}).fetchone()
            if exists:
                return redirect(url_for("users.crud", msg="⚠️ Ya existe un usuario con ese código"))

            try:
                db.session.execute(text("""
                    INSERT INTO usuarios (codigo, nombre, apellido_paterno, apellido_materno, ocupacion, semestre, grupo, turno, sexo)
                    VALUES (:codigo, :nombre, :apellido_paterno, :apellido_materno, :ocupacion, :semestre, :grupo, :turno, :sexo)
                """), {
                    "codigo": codigo, "nombre": nombre,
                    "apellido_paterno": apellido_paterno, "apellido_materno": apellido_materno,
                    "ocupacion": ocupacion, "semestre": semestre, "grupo": grupo,
                    "turno": turno, "sexo": sexo
                })
                db.session.commit()
                return redirect(url_for("users.crud", msg="✅ Usuario creado"))
            except Exception:
                db.session.rollback()
                current_app.logger.exception("Error creando usuario")
                return redirect(url_for("users.crud", msg="❌ Error creando usuario"))

        # --- ACTUALIZAR
        if "actualizar" in form:
            orig = form.get("orig_codigo", "").strip()
            codigo_new = safe_int(form.get("codigo", "").strip())
            if not orig:
                return redirect(url_for("users.crud", msg="⚠️ Código original faltante"))
            if codigo_new is None:
                return redirect(url_for("users.crud", msg="⚠️ Código nuevo inválido"))

            # preparar params
            params = {"orig": orig, "codigo": codigo_new}
            set_parts = ["`codigo` = :codigo"]
            for fld in ["nombre","apellido_paterno","apellido_materno","ocupacion","semestre","grupo","turno","sexo"]:
                params[fld] = form.get(fld, "").strip() or None
                set_parts.append(f"`{fld}` = :{fld}")

            set_sql = ", ".join(set_parts)
            try:
                db.session.execute(text(f"UPDATE usuarios SET {set_sql} WHERE codigo = :orig"), params)
                db.session.commit()
                return redirect(url_for("users.crud", msg="✅ Usuario actualizado"))
            except Exception:
                db.session.rollback()
                current_app.logger.exception("Error actualizando usuario")
                return redirect(url_for("users.crud", msg="❌ Error al actualizar"))

    # --- mostrar listado y/o formulario
    where_sql, where_params = _make_like_filters(request.args)
    select_cols = ", ".join([f"`{c}`" for c in COLUMNS])
    sql = f"SELECT {select_cols} FROM usuarios {where_sql} ORDER BY nombre LIMIT 200"
    try:
        result = db.session.execute(text(sql), where_params).fetchall()
    except Exception:
        current_app.logger.exception("Error leyendo usuarios")
        result = []

    # Normalizar keys para templates (usar guion_bajo)
    all_rows = []
    for row in result:
        d = row_to_dict(row)
        all_rows.append(d)

    # Form defaults
    form_data = {col: "" for col in COLUMNS}
    show_form = False
    editing = False

    if request.args.get("crear"):
        show_form = True
    if request.args.get("editar"):
        code = request.args.get("editar")
        try:
            r = db.session.execute(text(f"SELECT {select_cols} FROM usuarios WHERE codigo = :c LIMIT 1"), {"c": code}).fetchone()
            if r:
                form_data = row_to_dict(r)
                show_form = True
                editing = True
            else:
                return redirect(url_for("users.crud", msg="⚠️ Usuario no encontrado."))
        except Exception:
            current_app.logger.exception("Error al cargar usuario para editar")
            return redirect(url_for("users.crud", msg="❌ Error al buscar usuario"))

    msg = request.args.get("msg", "")

    return render_template("crud-usuarios.html",
                           all=all_rows,
                           columns=COLUMNS,
                           show_form=show_form,
                           editing=editing,
                           form_data=form_data,
                           flash=msg,
                           csrf_token=session.get("csrf_token"))
# crea un alias `users.index` apuntando a la misma view que `users.crud`
user_bp.add_url_rule("/", endpoint="index", view_func=crud)
