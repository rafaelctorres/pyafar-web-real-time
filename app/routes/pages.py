"""
Rotas de páginas HTML para PyAFAR Web.

Este módulo define as rotas para servir páginas HTML
e assets estáticos.

Endpoints:
    GET /           - Página principal (upload)
    GET /dashboard  - Página do dashboard interativo
"""

import logging
from flask import Blueprint, render_template, send_from_directory

from ..config import Config


logger = logging.getLogger(__name__)

pages_bp = Blueprint(
    "pages",
    __name__,
    template_folder="../templates",
    static_folder="../static",
)


@pages_bp.route("/")
def index():
    """Página principal - Upload de vídeo.
    
    Returns:
        HTML da página de upload.
    """
    return render_template("index.html", config=Config)


@pages_bp.route("/dashboard")
def dashboard():
    """Página do dashboard interativo.
    
    Query Params:
        job_id: ID do job a visualizar.
    
    Returns:
        HTML do dashboard.
    """
    return render_template("dashboard.html", config=Config)


# =============================================================================
# CÂMERA EM TEMPO REAL — adicionar em pages.py
# =============================================================================


@pages_bp.route("/camera")
def camera():
    """Página de processamento em tempo real via câmera.

    Returns:
        HTML da página de câmera.
    """
    return render_template("camera.html", config=Config)

# =============================================================================
# ASSETS ESTÁTICOS (fallback se não servidos pelo static/)
# =============================================================================

@pages_bp.route("/script.js")
def send_script():
    """Serve o script principal."""
    return send_from_directory(
        pages_bp.static_folder,
        "js/script.js",
        mimetype="application/javascript"
    )


@pages_bp.route("/dashboard.js")
def send_dashboard_script():
    """Serve o script do dashboard."""
    return send_from_directory(
        pages_bp.static_folder,
        "js/dashboard.js",
        mimetype="application/javascript"
    )