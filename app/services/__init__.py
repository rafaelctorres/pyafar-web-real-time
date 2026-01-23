"""
Serviços de negócio da aplicação PyAFAR Web.

Este pacote contém a lógica de negócio separada das rotas HTTP,
facilitando testes e manutenção.

Modules:
    job_manager: Gerenciamento de jobs de processamento
    file_manager: Gerenciamento de arquivos (upload/download)
"""

from .job_manager import (
    create_job,
    process_video_analysis,
    render_video_job,
    process_quick_upload,
)
from .file_manager import (
    validate_upload,
    save_upload_file,
)

__all__ = [
    "create_job",
    "process_video_analysis",
    "render_video_job",
    "process_quick_upload",
    "validate_upload",
    "save_upload_file",
]
