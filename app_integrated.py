"""
app_integrated.py
Integração com PyAFAR REAL - Suporte para modelos Adults e Infants
"""
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import os
import json
import logging
from pathlib import Path
import uuid
from datetime import datetime
import threading
import queue
import sys

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__)
CORS(app)

# Configurações de Pastas
BASE_DIR = Path(__file__).parent
UPLOAD_FOLDER = BASE_DIR / 'uploads'
OUTPUT_FOLDER = BASE_DIR / 'outputs'
PYAFAR_CORE_DIR = BASE_DIR / 'pyafar_core'

UPLOAD_FOLDER.mkdir(exist_ok=True)
OUTPUT_FOLDER.mkdir(exist_ok=True)

app.config['UPLOAD_FOLDER'] = str(UPLOAD_FOLDER)
app.config['MAX_CONTENT_LENGTH'] = 2000 * 1024 * 1024  # 2GB

# Jobs em processamento
jobs = {}
jobs_lock = threading.Lock()

class ProcessingJob:
    def __init__(self, job_id, model_type='adults'):
        self.job_id = job_id
        self.model_type = model_type
        self.status = 'queued'
        self.progress = 0
        self.message = 'Aguardando processamento...'
        self.output_video = None
        self.error = None
        self.start_time = datetime.now()

def process_video_job(job_id, video_path):
    """Processa vídeo em thread separada com Lazy Import"""
    global jobs
    job = jobs[job_id]
    job.status = 'processing'
    
    try:
        # ===== LAZY LOADING (IMPORTAÇÃO TARDIA) =====
        sys.path.insert(0, str(PYAFAR_CORE_DIR))
        try:
            from pyafar_extractor import extract_pyafar
            from video_renderer import render_video
            logger.info(f"[{job_id}] Módulos PyAFAR importados com sucesso.")
        except ImportError as e:
            raise ImportError(f"Falha ao importar módulos do PyAFAR: {e}")
        
        # ===== ETAPA 1: Extração PyAFAR =====
        job.progress = 10
        job.message = f"Extraindo Action Units (PyAFAR - Modelo: {job.model_type})..."
        logger.info(f"[{job_id}] {job.message}")
        
        csv_path = OUTPUT_FOLDER / f"{job_id}_pyafar.csv"
        
        # Passa o tipo de modelo para a função
        success, msg = extract_pyafar(str(video_path), str(csv_path), model=job.model_type)
        
        if not success:
            job.status = 'error'
            job.error = f"❌ PyAFAR falhou: {msg}"
            logger.error(f"[{job_id}] {job.error}")
            return
        
        logger.info(f"[{job_id}] ✅ PyAFAR: {msg}")
        
        # ===== ETAPA 2: Renderização =====
        job.progress = 40
        job.message = "Renderizando vídeo com gráficos..."
        logger.info(f"[{job_id}] {job.message}")
        
        output_video = OUTPUT_FOLDER / f"{job_id}_output.mp4"
        
        # Passa o tipo de modelo para renderização
        success, msg = render_video(str(video_path), str(csv_path), str(output_video), model=job.model_type)
        
        if not success:
            job.status = 'error'
            job.error = f"❌ Renderização falhou: {msg}"
            logger.error(f"[{job_id}] {job.error}")
            return
        
        logger.info(f"[{job_id}] ✅ Renderização: {msg}")
        
        # ===== SUCESSO =====
        job.progress = 100
        job.status = 'completed'
        job.output_video = str(output_video)
        job.message = f"✅ Concluído! Vídeo salvo em: {output_video}"
        logger.info(f"[{job_id}] ✅ JOB CONCLUÍDO")
        
    except Exception as e:
        job.status = 'error'
        job.error = f"❌ Erro inesperado: {str(e)}"
        logger.error(f"[{job_id}] ERRO CRÍTICO: {str(e)}", exc_info=True)

@app.route('/api/health', methods=['GET'])
def health():
    """Health check"""
    return jsonify({'status': 'ok', 'message': 'App is running'})

@app.route('/api/upload', methods=['POST'])
def upload():
    """Upload de vídeo e início do processamento"""
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Nome de arquivo vazio'}), 400
    
    # Recebe o tipo de modelo (padrão: adults)
    model_type = request.form.get('model_type', 'adults')
    if model_type not in ['adults', 'infants']:
        return jsonify({'error': 'Modelo inválido. Use "adults" ou "infants"'}), 400
    
    try:
        # Gera ID baseado no timestamp atual
        job_id = str(int(datetime.now().timestamp() * 1000))
        
        # Define nome do arquivo e caminho
        safe_filename = f"{job_id}_input.mp4"
        video_path = UPLOAD_FOLDER / safe_filename
        
        # Salva o arquivo
        file.save(str(video_path))
        logger.info(f"[{job_id}] 📁 Vídeo salvo: {video_path}")
        logger.info(f"[{job_id}] 🔬 Modelo selecionado: {model_type}")
        
        # Cria o job com tipo de modelo
        with jobs_lock:
            jobs[job_id] = ProcessingJob(job_id, model_type=model_type)
        
        # Inicia processamento em thread separada
        thread = threading.Thread(target=process_video_job, args=(job_id, video_path))
        thread.daemon = True
        thread.start()
        
        return jsonify({
            'job_id': job_id,
            'model_type': model_type,
            'message': f'Upload bem-sucedido. Processamento iniciado com modelo {model_type}!'
        }), 202
        
    except Exception as e:
        logger.error(f"Erro no upload: {str(e)}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/status/<job_id>', methods=['GET'])
def get_status(job_id):
    """Obter status do job"""
    with jobs_lock:
        if job_id not in jobs:
            return jsonify({'error': 'Job não encontrado'}), 404
        
        job = jobs[job_id]
        
        response = {
            'job_id': job_id,
            'status': job.status,
            'progress': job.progress,
            'message': job.message,
            'model_type': job.model_type
        }
        
        # Define qual passo visual está ativo
        if job.status == 'processing':
            if job.progress < 40:
                response['step'] = 'extracting'
            else:
                response['step'] = 'rendering'
        elif job.status == 'completed':
            response['step'] = 'completed'
        
        if job.error:
            response['error'] = job.error
        
        if job.output_video:
            response['output_file'] = Path(job.output_video).name
            response['output_video'] = job.output_video
        
        return jsonify(response), 200

@app.route('/api/download/<filename>', methods=['GET'])
def download_video_file(filename):
    """Download de qualquer arquivo na pasta outputs (vídeo ou CSV)"""
    try:
        file_path = OUTPUT_FOLDER / filename
        if not file_path.exists():
            return jsonify({'error': 'Arquivo não encontrado'}), 404
        
        return send_file(
            file_path,
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/jobs', methods=['GET'])
def list_jobs():
    """Listar todos os jobs"""
    with jobs_lock:
        jobs_list = []
        for job_id, job in jobs.items():
            jobs_list.append({
                'job_id': job_id,
                'status': job.status,
                'progress': job.progress,
                'model_type': job.model_type,
                'created': job.start_time.isoformat(),
            })
        return jsonify({'jobs': jobs_list}), 200

# ============================================================================
# ROTAS DE ARQUIVOS ESTÁTICOS (CORRIGIDO)
# ============================================================================

@app.route('/')
def index():
    """Página principal"""
    html_path = BASE_DIR / 'index_integrated.html'
    if not html_path.exists():
        return jsonify({'error': f'HTML não encontrado em {html_path}'}), 500
    return send_file(html_path)

@app.route('/script.js')
def send_script():
    """Serve o arquivo JavaScript"""
    js_path = BASE_DIR / 'script.js'
    if not js_path.exists():
        return jsonify({'error': f'Script.js não encontrado em {js_path}'}), 404
    return send_file(js_path, mimetype='application/javascript')

@app.route('/static/<path:path>')
def send_static(path):
    """Serve arquivos estáticos"""
    file_path = BASE_DIR / path
    if not file_path.exists():
        return jsonify({'error': f'Arquivo não encontrado: {path}'}), 404
    return send_file(file_path)

# Rotas de atalho (compatibilidade)
@app.route('/upload', methods=['POST'])
def upload_shortcut(): 
    return upload()

@app.route('/status/<job_id>', methods=['GET'])
def status_shortcut(job_id): 
    return get_status(job_id)

@app.route('/download/<filename>', methods=['GET'])
def download_shortcut(filename): 
    return download_video_file(filename)

if __name__ == '__main__':
    print("DEBUG: Iniciando app_integrated.py...")
    logger.info("🚀 Iniciando PyAFAR Web App (Suporte Adults + Infants)")
    app.run(debug=False, host='0.0.0.0', port=5000)
