"""
Fixtures para testes pytest.

Este módulo contém fixtures compartilhadas entre os testes,
incluindo cliente de teste Flask e dados de exemplo.
"""

import pytest
import tempfile
from pathlib import Path

from app import create_app
from app.config import Config
from app.models import JobStatus, job_store


class TestConfig(Config):
    """Configuração específica para testes."""
    
    TESTING = True
    DEBUG = True
    
    # Usar diretórios temporários
    UPLOAD_FOLDER = Path(tempfile.mkdtemp()) / "uploads"
    OUTPUT_FOLDER = Path(tempfile.mkdtemp()) / "outputs"
    
    # Desabilitar PyAFAR real para testes
    PYAFAR_CONDA_PATH = ""


@pytest.fixture
def app():
    """Cria instância do app para testes."""
    app = create_app(TestConfig)
    app.config["TESTING"] = True
    
    # Limpar job store
    job_store._jobs.clear()
    
    yield app


@pytest.fixture
def client(app):
    """Cliente de teste Flask."""
    return app.test_client()


@pytest.fixture
def runner(app):
    """CLI runner para testes de comandos."""
    return app.test_cli_runner()


@pytest.fixture
def sample_job():
    """Job de exemplo para testes."""
    return JobStatus(
        job_id="test_123",
        status="pending",
        progress=0,
        model_type="adults",
        video_path="/fake/path/video.mp4",
    )


@pytest.fixture
def sample_job_completed():
    """Job completo para testes."""
    return JobStatus(
        job_id="test_456",
        status="analysis_completed",
        progress=100,
        model_type="adults",
        video_path="/fake/path/video.mp4",
        pyafar_csv="/fake/path/output.csv",
        affective_csv="/fake/path/states.csv",
    )
