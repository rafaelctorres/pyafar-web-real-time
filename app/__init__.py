"""
PyAFAR Web Application.

Sistema de Detecção Automática de Action Units e Análise Afetiva.

Este módulo fornece a factory function para criar a aplicação Flask,
seguindo o padrão Application Factory recomendado pelo Flask.

Example:
    >>> from app import create_app
    >>> app = create_app()
    >>> app.run()
"""

import logging
import sys
from flask import Flask
from flask_cors import CORS

from .config import Config


def setup_logging(level: str = "INFO") -> None:
    """Configura o sistema de logging.
    
    Args:
        level: Nível de log (DEBUG, INFO, WARNING, ERROR, CRITICAL).
    """
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
        ]
    )


def setup_pyafar_path() -> bool:
    """Configura o path do PyAFAR no sys.path.
    
    Returns:
        True se o path foi configurado, False caso contrário.
    """
    logger = logging.getLogger(__name__)
    pyafar_path = Config.get_pyafar_path()
    
    if pyafar_path:
        if str(pyafar_path) not in sys.path:
            sys.path.insert(0, str(pyafar_path))
        logger.info("PyAFAR path configurado: %s", pyafar_path)
        return True
    else:
        logger.warning(
            "PyAFAR path não encontrado. Defina PYAFAR_CONDA_PATH ou "
            "certifique-se de que o ambiente Conda está ativo."
        )
        return False


def create_app(config_class: type = Config) -> Flask:
    """Cria e configura a aplicação Flask.
    
    Esta é a factory function que cria instâncias da aplicação.
    Usar factory permite criar múltiplas instâncias para testes
    e configurações diferentes.
    
    Args:
        config_class: Classe de configuração a usar.
        
    Returns:
        Instância configurada do Flask app.
        
    Example:
        >>> app = create_app()
        >>> app.run(debug=True)
    """
    # Setup inicial
    setup_logging(config_class.LOG_LEVEL)
    logger = logging.getLogger(__name__)
    
    # Validar configurações
    warnings = config_class.validate()
    for warning in warnings:
        logger.warning(warning)
    
    # Criar diretórios necessários
    config_class.ensure_directories()
    
    # Configurar PyAFAR path
    setup_pyafar_path()
    
    # Criar app Flask
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    
    # Aplicar configurações
    app.config["UPLOAD_FOLDER"] = str(config_class.UPLOAD_FOLDER)
    app.config["OUTPUT_FOLDER"] = str(config_class.OUTPUT_FOLDER)
    app.config["MAX_CONTENT_LENGTH"] = config_class.MAX_CONTENT_LENGTH
    
    # Habilitar CORS
    CORS(app)
    
    # Registrar blueprints
    _register_blueprints(app)
    
    # Registrar handlers de erro
    _register_error_handlers(app)
    
    logger.info("Aplicação PyAFAR Web inicializada")
    logger.info("Upload folder: %s", config_class.UPLOAD_FOLDER)
    logger.info("Output folder: %s", config_class.OUTPUT_FOLDER)
    
    return app


def _register_blueprints(app: Flask) -> None:
    """Registra os blueprints da aplicação.
    
    Args:
        app: Instância do Flask app.
    """
    # Import aqui para evitar imports circulares
    from .routes.api import api_bp
    from .routes.pages import pages_bp
    
    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(pages_bp)


def _register_error_handlers(app: Flask) -> None:
    """Registra handlers de erro globais.
    
    Args:
        app: Instância do Flask app.
    """
    from flask import jsonify
    
    @app.errorhandler(413)
    def request_entity_too_large(error):
        """Handler para arquivos muito grandes."""
        return jsonify({
            "error": "Arquivo muito grande",
            "max_size_mb": Config.MAX_CONTENT_MB
        }), 413
    
    @app.errorhandler(500)
    def internal_error(error):
        """Handler para erros internos."""
        logging.getLogger(__name__).error("Erro interno: %s", error)
        return jsonify({
            "error": "Erro interno do servidor"
        }), 500


# Versão da aplicação
__version__ = "3.5.0"
