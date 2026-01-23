"""
Modelos de dados da aplicação PyAFAR Web.

Este módulo contém as classes de modelo que representam
entidades do domínio, como jobs de processamento.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional
import threading


class JobStatusEnum(str, Enum):
    """Estados possíveis de um job de processamento."""
    
    PENDING = "pending"
    PROCESSING = "processing"
    ANALYZING = "analyzing"
    ANALYSIS_COMPLETED = "analysis_completed"
    RENDERING = "rendering"
    COMPLETED = "completed"
    ERROR = "error"


class JobStepEnum(str, Enum):
    """Etapas do processamento."""
    
    NONE = ""
    EXTRACTING = "extracting"
    ANALYZING = "analyzing"
    RENDERING = "rendering"


@dataclass
class JobStatus:
    """Representa o estado de um job de processamento de vídeo.
    
    Attributes:
        job_id: Identificador único do job.
        status: Estado atual do processamento.
        progress: Percentual de progresso (0-100).
        message: Mensagem descritiva do estado atual.
        step: Etapa atual do processamento.
        model_type: Tipo de modelo PyAFAR ('adults' ou 'infants').
        video_path: Caminho do vídeo de entrada.
        pyafar_csv: Caminho do CSV gerado pelo PyAFAR.
        affective_csv: Caminho do CSV de estados afetivos.
        output_video: Caminho do vídeo renderizado.
        video_rendering_completed: Se a renderização foi concluída.
        rendering_requested: Se a renderização foi solicitada.
        error_message: Mensagem de erro (se houver).
        created_at: Data/hora de criação.
        updated_at: Data/hora da última atualização.
    
    Example:
        >>> job = JobStatus(job_id="123456", video_path="/path/to/video.mp4")
        >>> job.update_progress(50, "Processando frames...")
        >>> print(job.to_dict())
    """
    
    job_id: str
    status: str = JobStatusEnum.PENDING.value
    progress: int = 0
    message: str = ""
    step: str = JobStepEnum.NONE.value
    model_type: str = "adults"
    video_path: Optional[str] = None
    pyafar_csv: Optional[str] = None
    affective_csv: Optional[str] = None
    output_video: Optional[str] = None
    video_rendering_completed: bool = False
    rendering_requested: bool = False
    error_message: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def update_progress(self, progress: int, message: str = "") -> None:
        """Atualiza o progresso do job.
        
        Args:
            progress: Novo percentual de progresso (0-100).
            message: Mensagem descritiva opcional.
        """
        self.progress = max(0, min(100, progress))
        if message:
            self.message = message
        self.updated_at = datetime.now()
    
    def set_status(self, status: str, message: str = "") -> None:
        """Define o status do job.
        
        Args:
            status: Novo status (use JobStatusEnum).
            message: Mensagem descritiva opcional.
        """
        self.status = status
        if message:
            self.message = message
        self.updated_at = datetime.now()
    
    def set_error(self, error_message: str) -> None:
        """Define o job como erro.
        
        Args:
            error_message: Descrição do erro.
        """
        self.status = JobStatusEnum.ERROR.value
        self.error_message = error_message
        self.updated_at = datetime.now()
    
    def to_dict(self) -> dict:
        """Converte o job para dicionário serializável.
        
        Returns:
            Dicionário com todos os campos do job.
        """
        return {
            "job_id": self.job_id,
            "status": self.status,
            "progress": self.progress,
            "message": self.message,
            "step": self.step,
            "model_type": self.model_type,
            "pyafar_csv": self.pyafar_csv,
            "affective_csv": self.affective_csv,
            "output_video": self.output_video,
            "video_rendering_completed": self.video_rendering_completed,
            "rendering_requested": self.rendering_requested,
            "error": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "JobStatus":
        """Cria um JobStatus a partir de um dicionário.
        
        Args:
            data: Dicionário com dados do job.
            
        Returns:
            Instância de JobStatus.
        """
        return cls(
            job_id=data["job_id"],
            status=data.get("status", JobStatusEnum.PENDING.value),
            progress=data.get("progress", 0),
            message=data.get("message", ""),
            step=data.get("step", ""),
            model_type=data.get("model_type", "adults"),
            video_path=data.get("video_path"),
            pyafar_csv=data.get("pyafar_csv"),
            affective_csv=data.get("affective_csv"),
            output_video=data.get("output_video"),
            video_rendering_completed=data.get("video_rendering_completed", False),
            rendering_requested=data.get("rendering_requested", False),
            error_message=data.get("error"),
        )


class JobStore:
    """Armazenamento thread-safe de jobs em memória.
    
    Esta classe gerencia o armazenamento de jobs com acesso
    thread-safe usando locks. Em produção, pode ser substituída
    por uma implementação com Redis ou banco de dados.
    
    Example:
        >>> store = JobStore()
        >>> job = JobStatus(job_id="123")
        >>> store.add(job)
        >>> retrieved = store.get("123")
    """
    
    def __init__(self):
        """Inicializa o store vazio."""
        self._jobs: dict[str, JobStatus] = {}
        self._lock = threading.Lock()
    
    def add(self, job: JobStatus) -> None:
        """Adiciona um job ao store.
        
        Args:
            job: Job a ser adicionado.
        """
        with self._lock:
            self._jobs[job.job_id] = job
    
    def get(self, job_id: str) -> Optional[JobStatus]:
        """Recupera um job pelo ID.
        
        Args:
            job_id: ID do job.
            
        Returns:
            JobStatus ou None se não encontrado.
        """
        with self._lock:
            return self._jobs.get(job_id)
    
    def update(self, job_id: str, **kwargs) -> Optional[JobStatus]:
        """Atualiza campos de um job.
        
        Args:
            job_id: ID do job.
            **kwargs: Campos a atualizar.
            
        Returns:
            Job atualizado ou None se não encontrado.
        """
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                for key, value in kwargs.items():
                    if hasattr(job, key):
                        setattr(job, key, value)
                job.updated_at = datetime.now()
            return job
    
    def delete(self, job_id: str) -> bool:
        """Remove um job do store.
        
        Args:
            job_id: ID do job.
            
        Returns:
            True se removido, False se não encontrado.
        """
        with self._lock:
            if job_id in self._jobs:
                del self._jobs[job_id]
                return True
            return False
    
    def list_all(self) -> list[dict]:
        """Lista todos os jobs.
        
        Returns:
            Lista de dicionários com resumo de cada job.
        """
        with self._lock:
            return [
                {
                    "job_id": job.job_id,
                    "status": job.status,
                    "progress": job.progress,
                    "model": job.model_type,
                    "created": job.created_at.isoformat() if job.created_at else None,
                    "video_rendering_completed": job.video_rendering_completed,
                    "rendering_requested": job.rendering_requested,
                }
                for job in self._jobs.values()
            ]
    
    def __len__(self) -> int:
        """Retorna o número de jobs no store."""
        with self._lock:
            return len(self._jobs)


# Instância global do store (singleton)
job_store = JobStore()
