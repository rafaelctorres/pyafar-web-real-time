"""
API REST endpoints para PyAFAR Web.

Este módulo define todos os endpoints da API REST,
incluindo upload, status, dashboard e downloads.

Endpoints:
    GET  /api/health         - Health check
    POST /api/upload         - Upload de vídeo para processamento
    POST /api/quick-upload   - Upload rápido (CSV + vídeo)  (desabilitado quando affect off)
    GET  /api/status/<id>    - Status de um job
    GET  /api/jobs           - Lista todos os jobs
    POST /api/render/<id>    - Solicita renderização
    GET  /api/dashboard/<id> - Dados para o dashboard
    GET  /api/download/<file>- Download de arquivo
    GET  /api/video/<file>   - Stream de vídeo
"""
from flask import jsonify
from app.utils.analyze_performance import PerformanceAnalyzer
import logging
import re
import time
import threading
import base64
import cv2
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import Optional


import pandas as pd
from flask import Blueprint, request, jsonify, send_file

from ..config import Config
from ..models import JobStatus, JobStatusEnum, job_store
from ..services.job_manager import (
    create_job,
    process_video_analysis,
    render_video_job,
    process_quick_upload,
)
from ..services.file_manager import validate_upload, save_upload_file

logger = logging.getLogger(__name__)

api_bp = Blueprint("api", __name__)




# =============================================================================
# HEALTH CHECK
# =============================================================================


@api_bp.route("/health", methods=["GET"])
def health():
    """Health check endpoint.

    Returns:
        JSON com status da aplicação.
    """
    return jsonify({
        "status": "ok",
        "message": "PyAFAR Web App",
        "timestamp": datetime.now().isoformat(),
        "version": "3.5.0",
        "affect_detection_enabled": bool(Config.ENABLE_AFFECT_DETECTION),
        "features": {
            "affect_detection": bool(Config.ENABLE_AFFECT_DETECTION),
            "video_rendering": True,
            "quick_upload": bool(Config.ENABLE_AFFECT_DETECTION)
        }
    }), 200


# =============================================================================
# UPLOAD E PROCESSAMENTO
# =============================================================================


@api_bp.route("/upload", methods=["POST"])
def upload():
    """Upload de vídeo para processamento completo.

    Form Data:
        video: Arquivo de vídeo (obrigatório)
        model: Tipo de modelo - 'adults' ou 'infants' (default: 'adults')

    Returns:
        JSON com job_id e mensagem de confirmação.
    """
    # Validar arquivo
    if "video" not in request.files:
        return jsonify({"error": "Nenhum arquivo enviado"}), 400

    file = request.files["video"]
    is_valid, error_msg = validate_upload(file)
    if not is_valid:
        return jsonify({"error": error_msg}), 400

    # Extrair parâmetros
    model_type = request.form.get("model", "adults").lower()
    if model_type not in ["adults", "infants"]:
        model_type = "adults"

    try:
        # Criar job e salvar arquivo
        job_id = str(int(time.time() * 1000))
        video_path = save_upload_file(file, job_id)

        # Registrar job
        job = create_job(job_id, str(video_path), model_type)

        # Iniciar processamento em thread
        thread = threading.Thread(
            target=process_video_analysis,
            args=(job_id, video_path, model_type),
            daemon=True
        )
        thread.start()

        logger.info("Upload aceito: job_id=%s, model=%s", job_id, model_type)

        return jsonify({
            "job_id": job_id,
            "message": "Upload bem-sucedido. Análise iniciada!",
            "model": model_type
        }), 202

    except Exception as e:
        logger.error("Erro no upload: %s", e, exc_info=True)
        return jsonify({"error": str(e)}), 500


@api_bp.route("/quick-upload", methods=["POST"])
def quick_upload():
    """Upload rápido com CSV PyAFAR pré-processado.

    Quando ENABLE_AFFECT_DETECTION=false:
        Este endpoint funciona como "upload rápido PyAFAR": registra o job como concluído
        e libera o dashboard (sem gerar estados afetivos).
    """
    if "csv" not in request.files or "video" not in request.files:
        return jsonify({"error": "CSV e vídeo são obrigatórios"}), 400

    csv_file = request.files["csv"]
    video_file = request.files["video"]

    if csv_file.filename == "" or video_file.filename == "":
        return jsonify({"error": "Arquivos inválidos"}), 400

    model_type = request.form.get("model", "adults").lower()
    if model_type not in ["adults", "infants"]:
        model_type = "adults"

    try:
        job_id = str(int(time.time() * 1000))

        # Salvar arquivos
        csv_path = Config.OUTPUT_FOLDER / f"{job_id}_pyafar.csv"
        video_path = Config.UPLOAD_FOLDER / f"{job_id}_input.mp4"

        csv_file.save(str(csv_path))
        video_file.save(str(video_path))

        # Se affect estiver desativado, conclui aqui (PyAFAR-only)
        if not Config.ENABLE_AFFECT_DETECTION:
            job = JobStatus(
                job_id=job_id,
                status=JobStatusEnum.ANALYSIS_COMPLETED.value,
                progress=100,
                video_path=str(video_path),
                model_type=model_type,
                pyafar_csv=str(csv_path),
                affective_csv=None,
                message="Upload rápido concluído (PyAFAR).",
                step="none",
            )
            job_store.add(job)

            logger.info("Quick upload (PyAFAR-only) aceito: job_id=%s", job_id)

            return jsonify({
                "job_id": job_id,
                "message": "Upload rápido concluído (PyAFAR).",
                "model": model_type
            }), 200

        # Caso affect esteja habilitado, mantém o fluxo antigo
        job = JobStatus(
            job_id=job_id,
            status=JobStatusEnum.ANALYZING.value,
            progress=60,
            video_path=str(video_path),
            model_type=model_type,
            pyafar_csv=str(csv_path),
            message="Analisando estados afetivos...",
            step="analyzing",
        )
        job_store.add(job)

        thread = threading.Thread(
            target=process_quick_upload,
            args=(job_id,),
            daemon=True
        )
        thread.start()

        logger.info("Quick upload (affect) aceito: job_id=%s", job_id)

        return jsonify({
            "job_id": job_id,
            "message": "Upload rápido iniciado",
            "model": model_type
        }), 200

    except Exception as e:
        logger.error("Erro no quick upload: %s", e, exc_info=True)
        return jsonify({"error": str(e)}), 500



# =============================================================================
# STATUS E LISTAGEM
# =============================================================================


@api_bp.route("/status/<job_id>", methods=["GET"])
def get_status(job_id: str):
    """Retorna o status de um job.

    Args:
        job_id: ID do job.

    Returns:
        JSON com status completo do job.
    """
    job = job_store.get(job_id)
    if not job:
        return jsonify({"error": "Job não encontrado"}), 404

    payload = job.to_dict()

    # Ocultar qualquer vestígio de affect no app final
    if not Config.ENABLE_AFFECT_DETECTION:
        payload.pop("affective_csv", None)
        payload.pop("affective_states", None)

    return jsonify(payload), 200


@api_bp.route("/jobs", methods=["GET"])
def list_jobs():
    """Lista todos os jobs.

    Returns:
        JSON com lista de jobs e seus status resumidos.
    """
    jobs = job_store.list_all()

    if not Config.ENABLE_AFFECT_DETECTION and isinstance(jobs, list):
        for j in jobs:
            if isinstance(j, dict):
                j.pop("affective_csv", None)
                j.pop("affective_states", None)

    return jsonify({"jobs": jobs}), 200


# =============================================================================
# RENDERIZAÇÃO
# =============================================================================


@api_bp.route("/render/<job_id>", methods=["POST"])
def request_render(job_id: str):
    """Solicita renderização de vídeo com gráficos.

    Args:
        job_id: ID do job.

    Returns:
        JSON com confirmação ou erro.
    """
    job = job_store.get(job_id)
    if not job:
        return jsonify({"error": "Job não encontrado"}), 404

    if job.status != JobStatusEnum.ANALYSIS_COMPLETED.value:
        return jsonify({
            "error": "Análise não concluída ou render já em andamento",
            "status": job.status
        }), 400

    job.rendering_requested = True
    job.updated_at = datetime.now()

    thread = threading.Thread(
        target=render_video_job,
        args=(job_id,),
        daemon=True
    )
    thread.start()

    logger.info("Renderização solicitada: job_id=%s", job_id)

    return jsonify({
        "message": "Renderização iniciada!",
        "job_id": job_id
    }), 202


# =============================================================================
# DASHBOARD DATA
# =============================================================================


@api_bp.route("/dashboard/<job_id>", methods=["GET"])
def get_dashboard_data(job_id: str):
    """Retorna dados estruturados para o dashboard interativo.

    Args:
        job_id: ID do job.

    Returns:
        JSON com dados de AUs, geometria e links.
        (Estados afetivos só aparecem se ENABLE_AFFECT_DETECTION=true.)
    """
    job = job_store.get(job_id)
    if not job:
        return jsonify({"error": "Job não encontrado"}), 404

    valid_statuses = [
        JobStatusEnum.ANALYSIS_COMPLETED.value,
        JobStatusEnum.RENDERING.value,
        JobStatusEnum.COMPLETED.value,
    ]
    if job.status not in valid_statuses:
        return jsonify({
            "error": "Análise ainda não concluída",
            "status": job.status
        }), 400

    # Paths
    pyafar_csv_path = Path(job.pyafar_csv) if job.pyafar_csv else (
        Config.OUTPUT_FOLDER / f"{job_id}_pyafar.csv"
    )
    video_path = Path(job.video_path) if job.video_path else (
        Config.UPLOAD_FOLDER / f"{job_id}_input.mp4"
    )

    # states_csv só é relevante quando affect está habilitado
    states_csv_path = None
    if Config.ENABLE_AFFECT_DETECTION:
        states_csv_path = Path(job.affective_csv) if job.affective_csv else (
            Config.OUTPUT_FOLDER / f"{job_id}_affective_states.csv"
        )

    if not pyafar_csv_path.exists():
        return jsonify({"error": "Arquivo PyAFAR não encontrado"}), 404

    try:
        response_data = _build_dashboard_response(
            job, pyafar_csv_path, states_csv_path, video_path
        )
        return jsonify(response_data), 200

    except Exception as e:
        logger.error("Erro ao montar dashboard data: %s", e, exc_info=True)
        return jsonify({"error": str(e)}), 500


def _build_dashboard_response(
    job: JobStatus,
    pyafar_csv_path: Path,
    states_csv_path: Optional[Path],
    video_path: Path
) -> dict:
    """Constrói o dicionário de resposta do dashboard."""
    df = pd.read_csv(pyafar_csv_path)

    # Extrair metadados do vídeo
    fps, total_frames = _get_video_metadata(video_path, len(df))
    duration = total_frames / fps if fps > 0 else 0.0

    # Timestamps e frames
    frames = df["Frame"].tolist() if "Frame" in df.columns else list(range(len(df)))
    timestamps = [f / fps for f in frames] if fps > 0 else list(range(len(frames)))

    # Geometria
    geometry = _extract_geometry(df)

    # AUs
    occ, intensity, available_occ, available_int = _extract_aus(df)

    # Estados afetivos (ocultos quando flag off)
    affective_states = {"windows": []}
    if Config.ENABLE_AFFECT_DETECTION and states_csv_path is not None:
        affective_states = _extract_affective_states(states_csv_path)

    # Links de download (states_csv só quando flag on)
    download_links = _build_download_links(job, pyafar_csv_path, states_csv_path)

    return {
        "job_id": job.job_id,
        "video_url": f"/api/video/{video_path.name}",
        "fps": float(fps),
        "duration": float(duration),
        "total_frames": int(total_frames),
        "model": job.model_type,
        "action_units": {
            "timestamps": timestamps,
            "frames": frames,
            "geometry": geometry,
            "occ": occ,
            "int": intensity,
            "available_aus_occ": available_occ,
            "available_aus_int": available_int,
            "meta": {
                "occ_scale": [-0.05, 1.05],
                "int_scale": [-0.25, 5.25],
                "ar_scale": [0.4, 1.0],
                "head_buffer": 1.0,
            },
        },
        "affective_states": affective_states,
        "download_links": download_links,
        "video_rendering_completed": job.video_rendering_completed,
    }


def _get_video_metadata(video_path: Path, df_len: int) -> tuple[float, int]:
    """Extrai metadados do vídeo (FPS e total de frames)."""
    fps = Config.DEFAULT_FPS
    total_frames = df_len

    try:
        import cv2
        cap = cv2.VideoCapture(str(video_path))
        if cap.isOpened():
            fps = cap.get(cv2.CAP_PROP_FPS) or fps
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or total_frames
        cap.release()
    except Exception:
        pass

    return fps, total_frames


def _extract_geometry(df: pd.DataFrame) -> dict:
    """Extrai dados de geometria do DataFrame."""
    def safe_series(col: str, default: float = 0.0) -> list:
        if col not in df.columns:
            return [float(default)] * len(df)
        return df[col].fillna(default).tolist()

    return {
        "pitch": safe_series("Pitch", 0.0),
        "yaw": safe_series("Yaw", 0.0),
        "roll": safe_series("Roll", 0.0),
        "mouth_ar": safe_series("Mouth Aspect Ratio", 0.0),
        "eye_ar": safe_series("Eye Aspect Ratio", 0.0),
    }


def _extract_aus(df: pd.DataFrame) -> tuple[dict, dict, list, list]:
    """Extrai dados de AUs (ocorrência e intensidade)."""
    occ = {}
    intensity = {}
    available_occ = []
    available_int = []

    occ_re = re.compile(r"^Occ_au_(\d+)$")
    int_re = re.compile(r"^Int_au_(\d+)$")

    def safe_series(col: str, default: float = 0.0) -> list:
        if col not in df.columns:
            return [float(default)] * len(df)
        raw = df[col].fillna(default).tolist()
        return [float(v) if v is not None else float(default) for v in raw]

    for col in df.columns:
        col_str = str(col).strip()

        match_occ = occ_re.match(col_str)
        if match_occ:
            au = int(match_occ.group(1))
            occ[au] = safe_series(col_str, 0.0)
            available_occ.append(au)
            continue

        match_int = int_re.match(col_str)
        if match_int:
            au = int(match_int.group(1))
            intensity[au] = safe_series(col_str, 0.0)
            available_int.append(au)

    return occ, intensity, sorted(set(available_occ)), sorted(set(available_int))


def _extract_affective_states(states_csv_path: Path) -> dict:
    """Extrai dados de estados afetivos."""
    if not Config.ENABLE_AFFECT_DETECTION:
        return {"windows": []}

    if not states_csv_path.exists():
        return {"windows": []}

    try:
        df_states = pd.read_csv(states_csv_path)
        return {"windows": df_states.to_dict("records")}
    except Exception:
        return {"windows": []}


def _build_download_links(
    job: JobStatus,
    pyafar_csv_path: Path,
    states_csv_path: Optional[Path]
) -> dict:
    """Constrói links de download."""
    links = {
        "pyafar_csv": f"/api/download/{pyafar_csv_path.name}",
        "states_csv": None,
    }

    if Config.ENABLE_AFFECT_DETECTION and states_csv_path is not None and states_csv_path.exists():
        links["states_csv"] = f"/api/download/{states_csv_path.name}"

    if job.video_rendering_completed and job.output_video:
        links["video"] = f"/api/download/{Path(job.output_video).name}"

    return links


# =============================================================================
# DOWNLOADS E STREAMING
# =============================================================================


@api_bp.route("/download/<path:filename>", methods=["GET"])
def download_file(filename: str):
    """Download de arquivo gerado."""
    try:
        file_path = Config.OUTPUT_FOLDER / filename
        if not file_path.exists():
            return jsonify({"error": "Arquivo não encontrado"}), 404

        return send_file(
            file_path,
            as_attachment=True,
            download_name=file_path.name
        )
    except Exception as e:
        logger.error("Erro no download: %s", e)
        return jsonify({"error": str(e)}), 500


@api_bp.route("/video/<path:filename>", methods=["GET"])
def stream_video(filename: str):
    """Stream de vídeo."""
    try:
        file_path = Config.UPLOAD_FOLDER / filename
        if not file_path.exists():
            return jsonify({"error": "Vídeo não encontrado"}), 404

        return send_file(file_path, mimetype="video/mp4")
    except Exception as e:
        logger.error("Erro no streaming: %s", e)
        return jsonify({"error": str(e)}), 500
    

@api_bp.route("/camera/frame", methods=["POST"])
def camera_frame():
    """Processa um frame da câmera e retorna os AUs detectados.
 
    Body JSON:
        frame: string base64 de imagem JPEG capturada pelo browser.
        model: 'adults' ou 'infants' (default: 'adults').
 
    Returns:
        JSON com AUs de ocorrência e intensidade, ou erro se sem face.
    """
    try:
        data = request.get_json(force=True)
        if not data or "frame" not in data:
            return jsonify({"error": "frame ausente"}), 400
 
        model_type = data.get("model", "adults")
 
        # Decodificar base64 → numpy BGR
        b64 = data["frame"]
        if "," in b64:          # remove prefixo "data:image/jpeg;base64,"
            b64 = b64.split(",", 1)[1]
 
        img_bytes = base64.b64decode(b64)
        img_array = np.frombuffer(img_bytes, dtype=np.uint8)
        frame = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
 
        if frame is None:
            return jsonify({"error": "frame inválido"}), 400
 
        # Processar via pipeline ONNX
        from ..adapters.pyafar_adapter import process_camera_frame
        result = process_camera_frame(frame, model_type)
 
        return jsonify(result), 200
 
    except Exception as e:
        logger.error("Erro no processamento de frame: %s", e)
        return jsonify({"error": str(e)}), 500
 

@api_bp.route('/api/performance/summary')
def get_performance_summary():
    """Endpoint para obter resumo de performance"""
    analyzer = PerformanceAnalyzer()
    try:
        summary = analyzer.get_summary()
        return jsonify(summary)
    except FileNotFoundError:
        return jsonify({'error': 'Nenhum log de performance encontrado'}), 404

@api_bp.route('/api/performance/logs')
def get_performance_logs():
    """Endpoint para obter logs completos"""
    analyzer = PerformanceAnalyzer()
    try:
        logs = analyzer.load_logs()
        return jsonify(logs)
    except FileNotFoundError:
        return jsonify({'error': 'Nenhum log de performance encontrado'}), 404
    