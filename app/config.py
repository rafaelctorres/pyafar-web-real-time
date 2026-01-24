"""
Configurações centralizadas da aplicação PyAFAR Web.

Este módulo carrega configurações de variáveis de ambiente,
permitindo diferentes configurações para desenvolvimento e produção.

Usage:
    from app.config import Config

    upload_folder = Config.UPLOAD_FOLDER
"""

import os
from pathlib import Path
from typing import Optional


class Config:
    """Configurações da aplicação carregadas de variáveis de ambiente.

    Attributes:
        BASE_DIR: Diretório raiz do projeto.
        UPLOAD_FOLDER: Diretório para uploads de vídeos.
        OUTPUT_FOLDER: Diretório para arquivos de saída.
        MAX_CONTENT_LENGTH: Tamanho máximo de upload em bytes.
        ALLOWED_EXTENSIONS: Extensões de arquivo permitidas.
        PYAFAR_CONDA_PATH: Caminho para site-packages do Conda (opcional).
        DEBUG: Modo debug ativo.
        HOST: Host do servidor.
        PORT: Porta do servidor.
    """

    # Diretórios base
    BASE_DIR: Path = Path(__file__).parent.parent
    UPLOAD_FOLDER: Path = Path(os.getenv("UPLOAD_FOLDER", BASE_DIR / "uploads"))
    OUTPUT_FOLDER: Path = Path(os.getenv("OUTPUT_FOLDER", BASE_DIR / "outputs"))

    # Limites de upload
    MAX_CONTENT_MB: int = int(os.getenv("MAX_CONTENT_MB", "2000"))
    MAX_CONTENT_LENGTH: int = MAX_CONTENT_MB * 1024 * 1024  # Em bytes

    # Validação de arquivos
    ALLOWED_EXTENSIONS: set = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
    MAX_FILENAME_LENGTH: int = 200

    # Feature flag: Affect detection (default desativado)
    ENABLE_AFFECT_DETECTION: bool = os.getenv(
        "ENABLE_AFFECT_DETECTION", "false"
    ).lower() in ("true", "1", "yes")

    # PyAFAR - Caminho para ambiente Conda (vazio = tentar auto-detectar)
    PYAFAR_CONDA_PATH: str = os.getenv(
        "PYAFAR_CONDA_PATH",
        r"C:\Users\rafae\.conda\envs\pyafar\Lib\site-packages"  # Default dev
    )

    # Processamento
    MAX_FRAMES: int = int(os.getenv("MAX_FRAMES", "5000"))
    DEFAULT_FPS: float = float(os.getenv("DEFAULT_FPS", "30.0"))
    BATCH_SIZE: int = int(os.getenv("BATCH_SIZE", "64"))
    PREPROCESSING_BATCH_SIZE: int = int(os.getenv("PREPROCESSING_BATCH_SIZE", "1000"))

    # Servidor
    DEBUG: bool = os.getenv("DEBUG", "false").lower() in ("true", "1", "yes")
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "5000"))

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    @classmethod
    def ensure_directories(cls) -> None:
        """Garante que os diretórios necessários existam."""
        cls.UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
        cls.OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_pyafar_path(cls) -> Optional[Path]:
        """Retorna o caminho do PyAFAR se existir.

        Returns:
            Path para site-packages do Conda ou None se não encontrado.
        """
        if cls.PYAFAR_CONDA_PATH and Path(cls.PYAFAR_CONDA_PATH).exists():
            return Path(cls.PYAFAR_CONDA_PATH)
        return None

    @classmethod
    def validate(cls) -> list[str]:
        """Valida configurações e retorna lista de warnings.

        Returns:
            Lista de mensagens de warning (vazia se tudo OK).
        """
        warnings = []

        if not cls.get_pyafar_path():
            warnings.append(
                f"PYAFAR_CONDA_PATH não encontrado: {cls.PYAFAR_CONDA_PATH}. "
                "Defina a variável de ambiente ou verifique o caminho."
            )

        if cls.MAX_CONTENT_MB > 5000:
            warnings.append(
                f"MAX_CONTENT_MB={cls.MAX_CONTENT_MB} é muito alto. "
                "Considere limitar a 2000-5000 MB."
            )

        return warnings


# Aliases para compatibilidade
UPLOAD_FOLDER = Config.UPLOAD_FOLDER
OUTPUT_FOLDER = Config.OUTPUT_FOLDER
MAX_CONTENT_LENGTH = Config.MAX_CONTENT_LENGTH
