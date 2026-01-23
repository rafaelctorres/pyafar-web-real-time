#!/usr/bin/env python
"""
Entrypoint da aplicação PyAFAR Web.

Este script inicia o servidor de desenvolvimento Flask.

Usage:
    python run.py
    python run.py --debug
    python run.py --port 8080

Environment Variables:
    DEBUG: Ativa modo debug (default: false)
    HOST: Host do servidor (default: 0.0.0.0)
    PORT: Porta do servidor (default: 5000)
"""

import argparse
import logging

from app import create_app
from app.config import Config


def main():
    """Função principal que inicia o servidor."""
    parser = argparse.ArgumentParser(description="PyAFAR Web Application")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Ativa modo debug"
    )
    parser.add_argument(
        "--host",
        type=str,
        default=None,
        help=f"Host do servidor (default: {Config.HOST})"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"Porta do servidor (default: {Config.PORT})"
    )
    
    args = parser.parse_args()
    
    # Sobrescrever configurações via args
    debug = args.debug or Config.DEBUG
    host = args.host or Config.HOST
    port = args.port or Config.PORT
    
    # Criar app
    app = create_app()
    
    # Log de inicialização
    logger = logging.getLogger(__name__)
    logger.info("=" * 60)
    logger.info("PyAFAR Web Application v3.5.0")
    logger.info("=" * 60)
    logger.info("Servidor iniciando em http://%s:%d", host, port)
    logger.info("Dashboard: http://localhost:%d/dashboard?job_id=SEU_ID", port)
    logger.info("Debug mode: %s", debug)
    logger.info("=" * 60)
    
    # Iniciar servidor
    app.run(
        debug=debug,
        host=host,
        port=port,
        threaded=True
    )


if __name__ == "__main__":
    main()
