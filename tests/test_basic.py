"""
Testes básicos de verificação da estrutura.

Estes testes validam que a aplicação pode ser importada
e inicializada corretamente.
"""

import pytest


class TestAppInit:
    """Testes de inicialização da aplicação."""
    
    def test_app_exists(self, app):
        """Verifica que o app é criado."""
        assert app is not None
    
    def test_app_is_testing(self, app):
        """Verifica que está em modo de teste."""
        assert app.config["TESTING"] is True
    
    def test_client_exists(self, client):
        """Verifica que o cliente de teste funciona."""
        assert client is not None


class TestHealthEndpoint:
    """Testes do endpoint de health check."""
    
    def test_health_returns_200(self, client):
        """Health check deve retornar 200."""
        response = client.get("/api/health")
        assert response.status_code == 200
    
    def test_health_returns_json(self, client):
        """Health check deve retornar JSON."""
        response = client.get("/api/health")
        data = response.get_json()
        assert data is not None
        assert "status" in data
        assert data["status"] == "ok"


class TestJobStatus:
    """Testes do modelo JobStatus."""
    
    def test_job_creation(self, sample_job):
        """Verifica criação de job."""
        assert sample_job.job_id == "test_123"
        assert sample_job.status == "pending"
        assert sample_job.progress == 0
    
    def test_job_to_dict(self, sample_job):
        """Verifica serialização para dict."""
        data = sample_job.to_dict()
        assert isinstance(data, dict)
        assert data["job_id"] == "test_123"
        assert "created_at" in data
    
    def test_job_update_progress(self, sample_job):
        """Verifica atualização de progresso."""
        sample_job.update_progress(50, "Processando...")
        assert sample_job.progress == 50
        assert sample_job.message == "Processando..."
    
    def test_job_set_error(self, sample_job):
        """Verifica definição de erro."""
        sample_job.set_error("Algo deu errado")
        assert sample_job.status == "error"
        assert sample_job.error_message == "Algo deu errado"


class TestJobStore:
    """Testes do JobStore."""
    
    def test_add_and_get(self, sample_job):
        """Verifica add e get de jobs."""
        from app.models import job_store
        
        job_store._jobs.clear()
        job_store.add(sample_job)
        
        retrieved = job_store.get("test_123")
        assert retrieved is not None
        assert retrieved.job_id == "test_123"
    
    def test_get_nonexistent(self):
        """Get de job inexistente retorna None."""
        from app.models import job_store
        
        retrieved = job_store.get("nonexistent")
        assert retrieved is None
    
    def test_list_all(self, sample_job):
        """Verifica listagem de jobs."""
        from app.models import job_store
        
        job_store._jobs.clear()
        job_store.add(sample_job)
        
        jobs = job_store.list_all()
        assert len(jobs) == 1
        assert jobs[0]["job_id"] == "test_123"


class TestConfig:
    """Testes de configuração."""
    
    def test_config_has_required_attrs(self):
        """Verifica atributos obrigatórios."""
        from app.config import Config
        
        assert hasattr(Config, "UPLOAD_FOLDER")
        assert hasattr(Config, "OUTPUT_FOLDER")
        assert hasattr(Config, "MAX_CONTENT_LENGTH")
        assert hasattr(Config, "ALLOWED_EXTENSIONS")
    
    def test_allowed_extensions(self):
        """Verifica extensões permitidas."""
        from app.config import Config
        
        assert ".mp4" in Config.ALLOWED_EXTENSIONS
        assert ".avi" in Config.ALLOWED_EXTENSIONS
