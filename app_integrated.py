"""
app_integrated.py v3.4
Integração PyAFAR + Painel Interativo

Correções/novidades:
- Endpoint /api/dashboard/<job_id> agora retorna:
  action_units.geometry (Pitch/Yaw/Roll, Mouth AR, Eye AR)
  action_units.occ (AUs Occ_au_X)
  action_units.int (AUs Int_au_X)
  action_units.available_aus_occ, action_units.available_aus_int
- Mantém compatibilidade com o player/estado/downloads do dashboard.js
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS

import os
import re
import time
import logging
import threading
from pathlib import Path
from datetime import datetime

import pandas as pd

# -----------------------------------------------------------------------------
# APP / LOG
# -----------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# -----------------------------------------------------------------------------
# PATHS
# -----------------------------------------------------------------------------

BASE_DIR = Path(__file__).parent
UPLOAD_FOLDER = BASE_DIR / "uploads"
OUTPUT_FOLDER = BASE_DIR / "outputs"
PYAFAR_CORE_DIR = BASE_DIR / "pyafar_core"

UPLOAD_FOLDER.mkdir(exist_ok=True)
OUTPUT_FOLDER.mkdir(exist_ok=True)

app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = 2000 * 1024 * 1024  # 2GB

if PYAFAR_CORE_DIR.exists():
    # opcional: permite import local de módulos em pyafar_core
    import sys
    sys.path.insert(0, str(PYAFAR_CORE_DIR))
    logger.info(f"pyafar_core adicionado ao PYTHONPATH: {PYAFAR_CORE_DIR}")
else:
    logger.warning(f"pyafar_core não encontrado em: {PYAFAR_CORE_DIR}")

# -----------------------------------------------------------------------------
# JOB MODEL
# -----------------------------------------------------------------------------

jobs = {}
jobs_lock = threading.Lock()


class JobStatus:
    def __init__(self, job_id, status="pending", progress=0, video_path=None, model_type="adults"):
        self.job_id = job_id
        self.status = status  # pending, processing, analyzing, analysis_completed, rendering, completed, error
        self.progress = progress
        self.message = ""
        self.step = ""  # extracting, analyzing, rendering
        self.video_path = str(video_path) if video_path else None
        self.model_type = model_type

        self.pyafar_csv = None
        self.affective_csv = None
        self.output_video = None

        self.video_rendering_completed = False
        self.rendering_requested = False

        self.error_message = None

        self.created_at = datetime.now()
        self.updated_at = datetime.now()

    def to_dict(self):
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


# -----------------------------------------------------------------------------
# WORKERS
# -----------------------------------------------------------------------------

def process_video_analysis(job_id, video_path, model_type="adults"):
    """
    ETAPA 1: PyAFAR + Análise afetiva (se disponível)
    """
    with jobs_lock:
        job = jobs[job_id]
        job.status = "processing"
        job.progress = 0
        job.step = "extracting"
        job.model_type = model_type
        job.video_path = str(video_path)
        job.message = "Iniciando..."
        job.updated_at = datetime.now()

    try:
        # Importa módulos locais
        from pyafar_extractor import extract_pyafar
        from affective_detector import analyze_affective_states

        # PyAFAR
        pyafar_csv = OUTPUT_FOLDER / f"{job_id}_pyafar.csv"
        with jobs_lock:
            job = jobs[job_id]
            job.progress = 20
            job.message = "Extraindo Action Units (PyAFAR)..."
            job.updated_at = datetime.now()

        ok, msg = extract_pyafar(str(video_path), str(pyafar_csv), model=model_type)
        if not ok:
            with jobs_lock:
                job = jobs[job_id]
                job.status = "error"
                job.error_message = f"PyAFAR falhou: {msg}"
                job.updated_at = datetime.now()
            return

        with jobs_lock:
            job = jobs[job_id]
            job.pyafar_csv = str(pyafar_csv)
            job.progress = 50
            job.step = "analyzing"
            job.message = "Analisando estados afetivo-cognitivos..."
            job.updated_at = datetime.now()

        # Estados afetivos (opcional)
        states_csv = OUTPUT_FOLDER / f"{job_id}_affective_states.csv"
        try:
            import cv2
            cap = cv2.VideoCapture(str(video_path))
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            cap.release()

            states_df = analyze_affective_states(
                csv_path=str(pyafar_csv),
                output_path=str(states_csv),
                model_type=model_type,
                fps=fps,
            )

            if states_df is not None:
                with jobs_lock:
                    job = jobs[job_id]
                    job.affective_csv = str(states_csv)
                    job.updated_at = datetime.now()

        except Exception as e:
            logger.warning(f"[{job_id}] análise afetiva falhou (seguindo sem): {e}", exc_info=True)

        with jobs_lock:
            job = jobs[job_id]
            job.progress = 100
            job.status = "analysis_completed"
            job.step = ""
            job.message = "Análise concluída! Abra o dashboard ou solicite renderização."
            job.updated_at = datetime.now()

    except Exception as e:
        with jobs_lock:
            job = jobs[job_id]
            job.status = "error"
            job.error_message = f"Erro inesperado: {str(e)}"
            job.updated_at = datetime.now()
        logger.error(f"[{job_id}] erro crítico: {e}", exc_info=True)


def render_video_job(job_id):
    """
    ETAPA 2 (opcional): renderização do vídeo com gráficos.
    """
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return
        if job.status != "analysis_completed":
            return

        job.status = "rendering"
        job.progress = 0
        job.step = "rendering"
        job.message = "Renderizando vídeo com gráficos..."
        job.updated_at = datetime.now()

    try:
        from video_renderer import render_video

        output_video = OUTPUT_FOLDER / f"{job_id}_output.mp4"
        ok, msg = render_video(
            jobs[job_id].video_path,
            jobs[job_id].pyafar_csv,
            str(output_video),
            model=jobs[job_id].model_type,
            states_csv_path=jobs[job_id].affective_csv,
        )

        if not ok:
            with jobs_lock:
                job = jobs[job_id]
                job.status = "error"
                job.error_message = f"Renderização falhou: {msg}"
                job.updated_at = datetime.now()
            return

        with jobs_lock:
            job = jobs[job_id]
            job.output_video = str(output_video)
            job.video_rendering_completed = True
            job.progress = 100
            job.status = "completed"
            job.step = ""
            job.message = "Vídeo renderizado com sucesso!"
            job.updated_at = datetime.now()

    except Exception as e:
        with jobs_lock:
            job = jobs[job_id]
            job.status = "error"
            job.error_message = f"Erro na renderização: {str(e)}"
            job.updated_at = datetime.now()
        logger.error(f"[{job_id}] erro na renderização: {e}", exc_info=True)


# -----------------------------------------------------------------------------
# API
# -----------------------------------------------------------------------------

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "message": "PyAFAR Web App - Interactive Dashboard",
        "timestamp": datetime.now().isoformat(),
    }), 200


@app.route("/api/upload", methods=["POST"])
def upload():
    if "video" not in request.files:
        return jsonify({"error": "Nenhum arquivo enviado"}), 400

    file = request.files["video"]
    if not file or file.filename == "":
        return jsonify({"error": "Nome de arquivo vazio"}), 400

    model_type = request.form.get("model", "adults").lower()
    if model_type not in ["adults", "infants"]:
        model_type = "adults"

    job_id = str(int(time.time() * 1000))
    safe_filename = f"{job_id}_input.mp4"
    video_path = UPLOAD_FOLDER / safe_filename

    try:
        file.save(str(video_path))
        with jobs_lock:
            jobs[job_id] = JobStatus(
                job_id=job_id,
                status="pending",
                progress=0,
                video_path=str(video_path),
                model_type=model_type,
            )

        th = threading.Thread(target=process_video_analysis, args=(job_id, video_path, model_type), daemon=True)
        th.start()

        return jsonify({"job_id": job_id, "message": "Upload bem-sucedido. Análise iniciada!", "model": model_type}), 202

    except Exception as e:
        logger.error(f"erro no upload: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@app.route("/api/status/<job_id>", methods=["GET"])
def get_status(job_id):
    with jobs_lock:
        if job_id not in jobs:
            return jsonify({"error": "Job não encontrado"}), 404
        return jsonify(jobs[job_id].to_dict()), 200


@app.route("/api/jobs", methods=["GET"])
def list_jobs():
    with jobs_lock:
        jobs_list = []
        for jid, job in jobs.items():
            jobs_list.append({
                "job_id": jid,
                "status": job.status,
                "progress": job.progress,
                "model": job.model_type,
                "created": job.created_at.isoformat() if job.created_at else None,
                "video_rendering_completed": job.video_rendering_completed,
                "rendering_requested": job.rendering_requested,
            })
        return jsonify({"jobs": jobs_list}), 200


@app.route("/api/render/<job_id>", methods=["POST"])
def request_render(job_id):
    with jobs_lock:
        if job_id not in jobs:
            return jsonify({"error": "Job não encontrado"}), 404

        job = jobs[job_id]
        if job.status != "analysis_completed":
            return jsonify({"error": "Análise não concluída ou render já em andamento", "status": job.status}), 400

        job.rendering_requested = True
        job.updated_at = datetime.now()

    th = threading.Thread(target=render_video_job, args=(job_id,), daemon=True)
    th.start()
    return jsonify({"message": "Renderização iniciada!", "job_id": job_id}), 202


@app.route("/api/dashboard/<job_id>", methods=["GET"])
def get_dashboard_data(job_id):
    """
    Retorna dados estruturados para o dashboard.

    action_units:
      - timestamps (segundos) e frames
      - geometry: pitch/yaw/roll + mouth_ar/eye_ar
      - occ: dict {au_num: series}
      - int: dict {au_num: series}
      - available_aus_occ / available_aus_int
      - escalas com buffer (similar ao overlay_graphic.py)
    """
    with jobs_lock:
        if job_id not in jobs:
            return jsonify({"error": "Job não encontrado"}), 404
        job = jobs[job_id]
        if job.status not in ["analysis_completed", "rendering", "completed"]:
            return jsonify({"error": "Análise ainda não concluída", "status": job.status}), 400

        pyafar_csv_path = Path(job.pyafar_csv) if job.pyafar_csv else (OUTPUT_FOLDER / f"{job_id}_pyafar.csv")
        states_csv_path = Path(job.affective_csv) if job.affective_csv else (OUTPUT_FOLDER / f"{job_id}_affective_states.csv")
        video_path = Path(job.video_path) if job.video_path else (UPLOAD_FOLDER / f"{job_id}_input.mp4")

    if not pyafar_csv_path.exists():
        return jsonify({"error": "Arquivo PyAFAR não encontrado"}), 404

    try:
        df = pd.read_csv(pyafar_csv_path)

        # FPS/duração
        fps = 30.0
        total_frames = len(df)
        duration = 0.0
        try:
            import cv2
            cap = cv2.VideoCapture(str(video_path))
            if cap.isOpened():
                fps = cap.get(cv2.CAP_PROP_FPS) or fps
                total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or total_frames
            cap.release()
        except Exception:
            pass

        duration = (total_frames / fps) if fps else 0.0

        frames = df["Frame"].tolist() if "Frame" in df.columns else list(range(len(df)))
        timestamps = [f / fps for f in frames] if fps else list(range(len(frames)))

        def safe_series(colname, default=0.0):
            if colname not in df.columns:
                return [float(default)] * len(df)
            raw = df[colname].fillna(default).tolist()
            out = []
            for v in raw:
                try:
                    out.append(float(v))
                except (ValueError, TypeError):
                    out.append(float(default))
            return out

        # --- geometry (nomes alinhados ao renderer-base)
        geometry = {
            "pitch": safe_series("Pitch", 0.0),
            "yaw": safe_series("Yaw", 0.0),
            "roll": safe_series("Roll", 0.0),
            "mouth_ar": safe_series("Mouth Aspect Ratio", 0.0),
            "eye_ar": safe_series("Eye Aspect Ratio", 0.0),
        }

        # --- AUs occ/int por detecção de colunas
        occ = {}
        intensity = {}
        available_aus_occ = []
        available_aus_int = []

        occ_re = re.compile(r"^Occ_au_(\d+)$")
        int_re = re.compile(r"^Int_au_(\d+)$")

        for col in df.columns:
            c = str(col).strip()
            m1 = occ_re.match(c)
            if m1:
                au = int(m1.group(1))
                occ[au] = safe_series(c, 0.0)
                available_aus_occ.append(au)
                continue

            m2 = int_re.match(c)
            if m2:
                au = int(m2.group(1))
                intensity[au] = safe_series(c, 0.0)
                available_aus_int.append(au)

        available_aus_occ = sorted(set(available_aus_occ))
        available_aus_int = sorted(set(available_aus_int))

        # --- affective states
        affective_states = {"windows": []}
        if states_csv_path.exists():
            try:
                df_states = pd.read_csv(states_csv_path)
                affective_states["windows"] = df_states.to_dict("records")
            except Exception:
                affective_states["windows"] = []

        # --- download links
        download_links = {
            "pyafar_csv": f"/api/download/{pyafar_csv_path.name}",
            "states_csv": f"/api/download/{states_csv_path.name}" if states_csv_path.exists() else None,
        }
        with jobs_lock:
            job = jobs[job_id]
            if job.video_rendering_completed and job.output_video:
                download_links["video"] = f"/api/download/{Path(job.output_video).name}"

        response = {
            "job_id": job_id,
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
                "available_aus_occ": available_aus_occ,
                "available_aus_int": available_aus_int,
                # escalas/buffers (iguais à lógica do overlay_graphic.py)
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

        return jsonify(response), 200

    except Exception as e:
        logger.error(f"erro ao montar dashboard data: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


@app.route("/api/download/<path:filename>", methods=["GET"])
def download_file(filename):
    try:
        file_path = OUTPUT_FOLDER / filename
        if not file_path.exists():
            return jsonify({"error": "Arquivo não encontrado"}), 404
        return send_file(file_path, as_attachment=True, download_name=file_path.name)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/video/<path:filename>", methods=["GET"])
def stream_video(filename):
    try:
        file_path = UPLOAD_FOLDER / filename
        if not file_path.exists():
            return jsonify({"error": "Vídeo não encontrado"}), 404
        return send_file(file_path, mimetype="video/mp4")
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# -----------------------------------------------------------------------------
# PAGES / ASSETS
# -----------------------------------------------------------------------------

@app.route("/")
def index():
    html_path = BASE_DIR / "index_integrated.html"
    if not html_path.exists():
        return jsonify({"error": f"HTML não encontrado: {html_path}"}), 500
    return send_file(html_path)


@app.route("/dashboard")
def dashboard():
    html_path = BASE_DIR / "dashboard.html"
    if not html_path.exists():
        return jsonify({"error": f"dashboard.html não encontrado: {html_path}"}), 500
    return send_file(html_path)


@app.route("/script.js")
def send_script():
    js_path = BASE_DIR / "script.js"
    if not js_path.exists():
        return jsonify({"error": f"script.js não encontrado: {js_path}"}), 404
    return send_file(js_path, mimetype="application/javascript")


@app.route("/dashboard.js")
def send_dashboard_script():
    js_path = BASE_DIR / "dashboard.js"
    if not js_path.exists():
        return jsonify({"error": f"dashboard.js não encontrado: {js_path}"}), 404
    return send_file(js_path, mimetype="application/javascript")


# -----------------------------------------------------------------------------
# QUICK UPLOAD (CSV + vídeo)
# -----------------------------------------------------------------------------

@app.route("/api/quick-upload", methods=["POST"])
def quick_upload():
    try:
        if "csv" not in request.files or "video" not in request.files:
            return jsonify({"error": "CSV e vídeo são obrigatórios"}), 400

        csv_file = request.files["csv"]
        video_file = request.files["video"]
        if csv_file.filename == "" or video_file.filename == "":
            return jsonify({"error": "Arquivos inválidos"}), 400

        model_type = request.form.get("model", "adults").lower()
        if model_type not in ["adults", "infants"]:
            model_type = "adults"

        job_id = str(int(time.time() * 1000))

        csv_path = OUTPUT_FOLDER / f"{job_id}_pyafar.csv"
        video_path = UPLOAD_FOLDER / f"{job_id}_input.mp4"

        csv_file.save(str(csv_path))
        video_file.save(str(video_path))

        with jobs_lock:
            jobs[job_id] = JobStatus(job_id=job_id, status="analyzing", progress=60, video_path=str(video_path), model_type=model_type)
            jobs[job_id].pyafar_csv = str(csv_path)
            jobs[job_id].message = "Analisando estados afetivos..."
            jobs[job_id].step = "analyzing"

        th = threading.Thread(target=process_quick_upload, args=(job_id,), daemon=True)
        th.start()

        return jsonify({"job_id": job_id, "message": "Upload rápido iniciado", "model": model_type}), 200

    except Exception as e:
        logger.error(f"erro no quick upload: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500


def process_quick_upload(job_id):
    try:
        from affective_detector import analyze_affective_states
    except Exception as e:
        with jobs_lock:
            jobs[job_id].status = "error"
            jobs[job_id].error_message = f"Falha ao importar affective_detector: {e}"
            jobs[job_id].updated_at = datetime.now()
        return

    try:
        with jobs_lock:
            job = jobs[job_id]
            pyafar_csv = job.pyafar_csv
            video_path = job.video_path
            model_type = job.model_type

        fps = 30.0
        try:
            import cv2
            cap = cv2.VideoCapture(str(video_path))
            fps = cap.get(cv2.CAP_PROP_FPS) or fps
            cap.release()
        except Exception:
            pass

        states_csv = OUTPUT_FOLDER / f"{job_id}_affective_states.csv"
        analyze_affective_states(
            csv_path=str(pyafar_csv),
            output_path=str(states_csv),
            model_type=model_type,
            fps=fps,
        )

        with jobs_lock:
            job = jobs[job_id]
            job.status = "analysis_completed"
            job.progress = 100
            job.message = "Análise afetiva concluída!"
            job.affective_csv = str(states_csv)
            job.step = ""
            job.updated_at = datetime.now()

    except Exception as e:
        logger.error(f"[{job_id}] erro no quick upload: {e}", exc_info=True)
        with jobs_lock:
            jobs[job_id].status = "error"
            jobs[job_id].error_message = str(e)
            jobs[job_id].updated_at = datetime.now()


if __name__ == "__main__":
    logger.info("Servidor iniciando em http://0.0.0.0:5000")
    logger.info("Dashboard: http://localhost:5000/dashboard?job_id=SEU_ID")
    app.run(debug=False, host="0.0.0.0", port=5000, threaded=True)
