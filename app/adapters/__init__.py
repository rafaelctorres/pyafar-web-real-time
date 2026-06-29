"""
PyAFAR Web Application.

Sistema de Detecção Automática de Action Units e Análise Afetiva.
Pipeline de inferência: MediaPipe → dlib → ONNX Runtime (GPU).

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

from ..config import Config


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

    Ainda necessário com ONNX: o dlib shape predictor (.dat) é localizado
    dentro do pacote PyAFAR_GUI via importação do módulo.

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
            "certifique-se de que o ambiente Conda está ativo. "
            "O dlib shape predictor pode não ser encontrado."
        )
        return False


def setup_onnx_sessions() -> bool:
    """Inicializa e aquece as sessões ONNX Runtime na GPU.

    Carrega todos os modelos .onnx uma única vez no startup da aplicação.
    Sessões reutilizadas durante toda a vida do servidor (zero reload).

    O warmup executa uma inferência dummy por sessão para compilar os kernels
    CUDA, eliminando latência na primeira requisição real.

    Returns:
        True se as sessões foram carregadas com sucesso, False caso contrário.
    """
    logger = logging.getLogger(__name__)

    if not Config.has_onnx_models():
        logger.warning(
            "Nenhum modelo .onnx encontrado em '%s'. "
            "Execute 'python converter_onnx.py' para gerar os modelos. "
            "A extração de AU não estará disponível.",
            Config.ONNX_MODELS_DIR,
        )
        return False

    try:
        from .adapters.pyafar_adapter import get_session_manager

        manager = get_session_manager()

        # Carregar sessões para o modelo adults (padrão) no startup.
        # Sessões para infants são carregadas sob demanda na primeira chamada.
        from .adapters.pyafar_adapter import ADULT_OCC_AUS, ADULT_INT_AUS

        logger.info("Carregando sessões ONNX Runtime (adults)...")
        manager.load_sessions(
            occ_aus=ADULT_OCC_AUS,
            int_aus=ADULT_INT_AUS,
        )

        if Config.ONNX_WARMUP:
            import threading
            def _warmup():
                logger.info("Aquecendo kernels CUDA (warmup em background)...")
                manager.warmup()
                logger.info("Warmup concluído.")
            threading.Thread(target=_warmup, daemon=True).start()

        logger.info(
            "Sessões ONNX prontas — OCC: %d, INT: %d | Provider: %s",
            len(manager.occ_sessions),
            len(manager.int_sessions),
            manager.active_provider,
        )
        return True

    except ImportError as exc:
        logger.warning(
            "onnxruntime-gpu não instalado: %s. "
            "Execute: pip install onnxruntime-gpu",
            exc,
        )
        return False

    except Exception as exc:
        logger.error(
            "Falha ao inicializar sessões ONNX: %s. "
            "Verifique ONNX_MODELS_DIR e se os modelos foram gerados.",
            exc,
            exc_info=Config.DEBUG,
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

    # Criar diretórios necessários (incluindo models_onnx)
    config_class.ensure_directories()

    # Configurar path do PyAFAR (necessário para dlib shape predictor)
    setup_pyafar_path()

    # Inicializar sessões ONNX Runtime uma única vez no startup.
    # Após esta chamada, sessões ficam disponíveis via get_session_manager()
    # em qualquer parte da aplicação sem reload.
    onnx_ok = setup_onnx_sessions()
    if not onnx_ok:
        logger.warning(
            "Sessões ONNX não inicializadas. "
            "A extração de AU usará fallback ou falhará."
        )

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
    app.config["ONNX_READY"] = onnx_ok

    # Habilitar CORS
    CORS(app)

    # Registrar blueprints
    _register_blueprints(app)

    # Registrar handlers de erro
    _register_error_handlers(app)

    logger.info("Aplicação PyAFAR Web inicializada (ONNX GPU pipeline)")
    logger.info("Upload folder: %s", config_class.UPLOAD_FOLDER)
    logger.info("Output folder: %s", config_class.OUTPUT_FOLDER)
    logger.info("ONNX models dir: %s", config_class.ONNX_MODELS_DIR)
    logger.info("Skip frames: %d", config_class.SKIP_FRAMES)
    logger.info("GPU habilitada: %s", config_class.USE_GPU)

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
__version__ = "4.0.0"
