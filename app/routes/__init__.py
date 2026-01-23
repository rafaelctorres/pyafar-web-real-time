"""
Rotas da aplicação PyAFAR Web.

Este pacote contém os Blueprints Flask que definem
os endpoints da API e páginas web.

Blueprints:
    api_bp: Endpoints da API REST (/api/*)
    pages_bp: Páginas HTML (/, /dashboard)
"""

from .api import api_bp
from .pages import pages_bp

__all__ = ["api_bp", "pages_bp"]
