"""Grades and GPA blueprint."""
from flask import Blueprint

bp = Blueprint("grades", __name__, url_prefix="/grades")

from app.grades import routes  # noqa: E402,F401
