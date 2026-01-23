"""
Gerenciamento de arquivos (upload/download).

Este módulo contém funções para validação e manipulação
de arquivos de upload e download.

Functions:
    validate_upload: Valida arquivo de upload.
    save_upload_file: Salva arquivo de upload.
    get_safe_filename: Gera nome de arquivo seguro.
"""

import logging
from pathlib import Path
from typing import Tuple
from werkzeug.datastructures import FileStorage

from ..config import Config


logger = logging.getLogger(__name__)


def validate_upload(file: FileStorage) -> Tuple[bool, str]:
    """Valida um arquivo de upload.
    
    Verifica:
    - Se o arquivo foi enviado
    - Se o nome não está vazio
    - Se a extensão é permitida
    - Se o nome não é muito longo
    
    Args:
        file: Arquivo de upload do Flask/Werkzeug.
    
    Returns:
        Tupla (is_valid, message).
        Se válido: (True, "OK")
        Se inválido: (False, "mensagem de erro")
    
    Example:
        >>> is_valid, msg = validate_upload(request.files["video"])
        >>> if not is_valid:
        ...     return jsonify({"error": msg}), 400
    """
    if not file:
        return False, "Nenhum arquivo enviado"
    
    if file.filename == "":
        return False, "Nome de arquivo vazio"
    
    # Verificar extensão
    ext = Path(file.filename).suffix.lower()
    if ext not in Config.ALLOWED_EXTENSIONS:
        allowed = ", ".join(Config.ALLOWED_EXTENSIONS)
        return False, f"Extensão não permitida: {ext}. Use: {allowed}"
    
    # Verificar tamanho do nome
    if len(file.filename) > Config.MAX_FILENAME_LENGTH:
        return False, f"Nome do arquivo muito longo (máx: {Config.MAX_FILENAME_LENGTH})"
    
    return True, "OK"


def save_upload_file(file: FileStorage, job_id: str) -> Path:
    """Salva um arquivo de upload no diretório de uploads.
    
    Args:
        file: Arquivo de upload.
        job_id: ID do job para nomear o arquivo.
    
    Returns:
        Path do arquivo salvo.
    
    Raises:
        IOError: Se falhar ao salvar o arquivo.
    
    Example:
        >>> video_path = save_upload_file(file, "123456")
        >>> print(video_path)  # /path/to/uploads/123456_input.mp4
    """
    # Determinar extensão original
    original_ext = Path(file.filename).suffix.lower()
    if not original_ext:
        original_ext = ".mp4"  # Default
    
    # Gerar nome seguro
    safe_filename = f"{job_id}_input{original_ext}"
    file_path = Config.UPLOAD_FOLDER / safe_filename
    
    # Garantir que o diretório existe
    Config.UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    
    # Salvar arquivo
    file.save(str(file_path))
    
    logger.info("Arquivo salvo: %s (%s)", file_path, file.filename)
    
    return file_path


def get_safe_filename(original_name: str, job_id: str, prefix: str = "") -> str:
    """Gera um nome de arquivo seguro baseado no job_id.
    
    Args:
        original_name: Nome original do arquivo.
        job_id: ID do job.
        prefix: Prefixo opcional.
    
    Returns:
        Nome de arquivo seguro.
    
    Example:
        >>> get_safe_filename("meu video.mp4", "123", "input")
        "123_input.mp4"
    """
    ext = Path(original_name).suffix.lower() or ".mp4"
    
    if prefix:
        return f"{job_id}_{prefix}{ext}"
    return f"{job_id}{ext}"


def file_exists(filename: str, folder: str = "output") -> bool:
    """Verifica se um arquivo existe.
    
    Args:
        filename: Nome do arquivo.
        folder: 'upload' ou 'output'.
    
    Returns:
        True se existe, False caso contrário.
    """
    if folder == "upload":
        return (Config.UPLOAD_FOLDER / filename).exists()
    return (Config.OUTPUT_FOLDER / filename).exists()


def get_file_path(filename: str, folder: str = "output") -> Path:
    """Retorna o caminho completo de um arquivo.
    
    Args:
        filename: Nome do arquivo.
        folder: 'upload' ou 'output'.
    
    Returns:
        Path completo do arquivo.
    """
    if folder == "upload":
        return Config.UPLOAD_FOLDER / filename
    return Config.OUTPUT_FOLDER / filename
