# app.py
from flask import Flask, render_template
from config import Config
from models import db
from routes.users import user_bp
from routes.visitas import visitas_bp

# Intentamos importar reporte; si no existe, avisamos pero seguimos
try:
    from routes.reporte import reporte_bp
    REPORT_MODULE_AVAILABLE = True
except ModuleNotFoundError:
    reporte_bp = None
    REPORT_MODULE_AVAILABLE = False

import sys, traceback

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    # registrar blueprints que sí existen (usuarios y visitas)
    app.register_blueprint(user_bp, url_prefix="/users")
    app.register_blueprint(visitas_bp, url_prefix="/visitas")

    # registrar reporte solo si está disponible (una sola vez, y en /reporte)
    if REPORT_MODULE_AVAILABLE and reporte_bp is not None:
        try:
            # registramos en /reporte para no pisar /visitas
            # si el nombre del blueprint ya existe, registrar con un nombre alternativo
            if reporte_bp.name in app.blueprints:
                alt_name = f"{reporte_bp.name}_alt"
                app.register_blueprint(reporte_bp, url_prefix="/reporte", name=alt_name)
                print(f"⚠️ El blueprint '{reporte_bp.name}' ya existía; registrado como '{alt_name}' en /reporte")
            else:
                app.register_blueprint(reporte_bp, url_prefix="/reporte")
                print("✅ Blueprint reporte registrado en /reporte")
        except Exception:
            # caso difícil: forzamos nombre alternativo para asegurar registro
            import traceback as tb
            tb.print_exc()
            alt_name = f"{reporte_bp.name}_{id(reporte_bp)}"
            try:
                app.register_blueprint(reporte_bp, url_prefix="/reporte", name=alt_name)
                print(f"⚠️ Registrado reporte con nombre alternativo '{alt_name}' en /reporte")
            except Exception as e:
                print("❌ No se pudo registrar reporte:", e)
    else:
        # fallback seguro: avisar una vez si falta el módulo
        _warning_printed = {"done": False}
        @app.before_request
        def _reporte_missing_warning_once():
            if not _warning_printed["done"]:
                print("⚠️ El módulo routes.reporte no se encontró. Si quieres usar /reporte, crea routes/reporte.py")
                _warning_printed["done"] = True

    # exponer flag a plantillas (puedes usar REPORT_MODULE_AVAILABLE si lo necesitas)
    @app.context_processor
    def inject_flags():
        return {"REPORT_MODULE_AVAILABLE": REPORT_MODULE_AVAILABLE}

    # ruta home (usa templates/index.html)
    @app.route("/")
    def home():
        return render_template("index.html")

    # Ruta de depuración para ver endpoints (BORRAR después)
    @app.route("/_debug_endpoints")
    def _debug_endpoints():
        # muestra reglas registradas y endpoint names
        rules = []
        for rule in sorted(app.url_map.iter_rules(), key=lambda r: (r.endpoint, str(r))):
            rules.append(f"{rule.endpoint} -> {rule} ")
        return "<br>".join(rules)

    return app

if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        try:
            db.create_all()
            print("Tablas creadas/verificadas correctamente.")
        except Exception:
            print("⚠️ No se pudieron crear/verificar tablas con db.create_all().")
            traceback.print_exc(file=sys.stdout)
    app.run(debug=True)
