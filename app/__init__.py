"""The application factory.

Everything the app is made of is wired together here and nowhere else: config,
the database hooks, the six blueprints, the error pages, and the nav helper
that tells every template who is logged in.
"""
from flask import Flask, redirect, render_template, url_for

from config import Config
from app import db, security
from app.admin import bp as admin_bp
from app.auth import bp as auth_bp
from app.courses import bp as courses_bp
from app.finance import bp as finance_bp
from app.grades import bp as grades_bp
from app.students import bp as students_bp

BLUEPRINTS = (auth_bp, students_bp, courses_bp, grades_bp, finance_bp, admin_bp)


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)

    db.init_app(app)
    security.init_app(app)

    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)

    @app.context_processor
    def inject_current_user():
        """So layout.html can ask for current_user.role without being passed it."""
        return {"current_user": security.current_user()}

    @app.route("/")
    def home():
        return redirect(url_for("auth.login"))

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template("errors/500.html"), 500

    return app
