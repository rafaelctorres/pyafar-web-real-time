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
        ONNX_MODELS_DIR: Diretório com modelos .onnx exportados.
        SKIP_FRAMES: Inferência AU a cada N frames (1 = todos os frames).
        USE_GPU: Usar CUDAExecutionProvider se disponível.
        INTRA_OP_THREADS: Threads internas do ONNX Runtime por sessão.
        ONNX_WARMUP: Executar warmup das sessões no startup.
    """

    # Diretórios base
    BASE_DIR: Path = Path(__file__).parent.parent
    UPLOAD_FOLDER: Path = Path(os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads")))
    OUTPUT_FOLDER: Path = Path(os.getenv("OUTPUT_FOLDER", str(BASE_DIR / "outputs")))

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

    # PyAFAR - Caminho para ambiente Conda (necessário para dlib shape predictor)
    PYAFAR_CONDA_PATH: str = os.getenv(
        "PYAFAR_CONDA_PATH",
        r"/home/rafae/miniconda3/envs/pyafar/lib/python3.10/site-packages"  # Default dev
    )

    # Processamento
    MAX_FRAMES: int = int(os.getenv("MAX_FRAMES", "5000"))
    DEFAULT_FPS: float = float(os.getenv("DEFAULT_FPS", "30.0"))
    BATCH_SIZE: int = int(os.getenv("BATCH_SIZE", "64"))
    PREPROCESSING_BATCH_SIZE: int = int(os.getenv("PREPROCESSING_BATCH_SIZE", "1000"))

    # -------------------------------------------------------------------------
    # ONNX Runtime + GPU
    # -------------------------------------------------------------------------
    # Diretório com os arquivos .onnx gerados pelo converter_onnx.py
    ONNX_MODELS_DIR: Path = Path(
        os.getenv("ONNX_MODELS_DIR", str(BASE_DIR / "models_onnx"))
    )

    # Inferência AU a cada N frames; frames pulados reutilizam o último resultado.
    # 1 = inferência em todos os frames (máxima precisão, menor FPS).
    # 2 = pular 1 frame (dobra o FPS de AU com impacto mínimo na qualidade).
    SKIP_FRAMES: int = int(os.getenv("SKIP_FRAMES", "1"))

    # Usar GPU (CUDAExecutionProvider) se disponível no ambiente.
    # Se False ou se CUDA não estiver disponível, usa CPUExecutionProvider.
    USE_GPU: bool = os.getenv("USE_GPU", "true").lower() in ("true", "1", "yes")

    # Threads internas por sessão ONNX (intra_op_num_threads).
    # 4 é um bom equilíbrio CPU/GPU; aumentar pode ajudar em CPUs com muitos núcleos.
    INTRA_OP_THREADS: int = int(os.getenv("INTRA_OP_THREADS", "4"))

    # Executar warmup das sessões ONNX no startup para compilar kernels CUDA.
    # Recomendado: True em produção. False apenas para testes rápidos.
    ONNX_WARMUP: bool = os.getenv("ONNX_WARMUP", "true").lower() in ("true", "1", "yes")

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
        cls.ONNX_MODELS_DIR.mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_pyafar_path(cls) -> Optional[Path]:
        """Retorna o caminho do PyAFAR se existir.

        Ainda necessário mesmo com ONNX: o dlib shape predictor
        (.dat) é localizado dentro do pacote PyAFAR_GUI.

        Returns:
            Path para site-packages do Conda ou None se não encontrado.
        """
        if cls.PYAFAR_CONDA_PATH and Path(cls.PYAFAR_CONDA_PATH).exists():
            return Path(cls.PYAFAR_CONDA_PATH)
        return None

    @classmethod
    def has_onnx_models(cls) -> bool:
        """Verifica se existem modelos .onnx no diretório configurado.

        Returns:
            True se pelo menos um arquivo .onnx for encontrado.
        """
        if not cls.ONNX_MODELS_DIR.exists():
            return False
        return any(cls.ONNX_MODELS_DIR.glob("*.onnx"))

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
                "Necessário para localizar o dlib shape predictor. "
                "Defina a variável de ambiente ou verifique o caminho."
            )

        if not cls.has_onnx_models():
            warnings.append(
                f"Nenhum modelo .onnx encontrado em: {cls.ONNX_MODELS_DIR}. "
                "Execute 'python converter_onnx.py' para gerar os modelos antes "
                "de iniciar o servidor."
            )

        if cls.SKIP_FRAMES < 1:
            warnings.append(
                f"SKIP_FRAMES={cls.SKIP_FRAMES} inválido. Usando 1 (sem skip)."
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
