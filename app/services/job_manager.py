"""
Gerenciamento de jobs de processamento.

Este módulo contém a lógica de criação e execução de jobs,
incluindo o pipeline de processamento ONNX (GPU) e análise afetiva.

Functions:
    create_job: Cria um novo job de processamento.
    process_video_analysis: Executa análise ONNX + afetiva (se habilitada).
    render_video_job: Executa renderização de vídeo.
    process_quick_upload: Processa upload rápido (só análise afetiva se habilitada).
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from ..config import Config
from ..models import JobStatus, JobStatusEnum, JobStepEnum, job_store


logger = logging.getLogger(__name__)


def create_job(
    job_id: str,
    video_path: str,
    model_type: str = "adults",
    skip_frames: Optional[int] = None,
) -> JobStatus:
    """Cria e registra um novo job de processamento.

    Args:
        job_id: Identificador único do job.
        video_path: Caminho do vídeo de entrada.
        model_type: Tipo de modelo ('adults' ou 'infants').
        skip_frames: Inferir AU a cada N frames (None = usar Config.SKIP_FRAMES).

    Returns:
        Instância do JobStatus criado.
    """
    job = JobStatus(
        job_id=job_id,
        status=JobStatusEnum.PENDING.value,
        progress=0,
        video_path=video_path,
        model_type=model_type,
    )
    job_store.add(job)
    logger.info(
        "Job criado: %s (model=%s, skip_frames=%s)",
        job_id, model_type, skip_frames or Config.SKIP_FRAMES,
    )
    return job


def process_video_analysis(
    job_id: str,
    video_path: Path,
    model_type: str = "adults",
    skip_frames: Optional[int] = None,
) -> None:
    """Executa o pipeline de análise: ONNX GPU + estados afetivos (se habilitado).

    Esta função é executada em uma thread separada e atualiza
    o status do job conforme o progresso.

    O parâmetro skip_frames controla a frequência de inferência AU:
        skip_frames=1 → inferência em todos os frames (máxima precisão)
        skip_frames=2 → inferência a cada 2 frames (~2× mais rápido)
        skip_frames=3 → inferência a cada 3 frames (~3× mais rápido)

    Frames pulados reutilizam o último resultado AU — o CSV de saída
    mantém densidade temporal completa (uma linha por frame com face).

    Args:
        job_id: ID do job.
        video_path: Caminho do vídeo.
        model_type: Tipo de modelo PyAFAR ('adults' ou 'infants').
        skip_frames: Frequência de inferência (None = Config.SKIP_FRAMES).

    Note:
        Esta função não retorna valores; atualiza o job_store diretamente.
    """
    job = job_store.get(job_id)
    if not job:
        logger.error("Job não encontrado: %s", job_id)
        return

    # Resolver skip_frames com fallback para configuração global
    effective_skip = max(1, skip_frames or Config.SKIP_FRAMES)

    # Atualizar status inicial
    job.status = JobStatusEnum.PROCESSING.value
    job.progress = 0
    job.step = JobStepEnum.EXTRACTING.value
    job.model_type = model_type
    job.video_path = str(video_path)
    job.message = "Iniciando extração ONNX (GPU)..."
    job.updated_at = datetime.now()

    try:
        from ..adapters.pyafar_adapter import extract_pyafar

        # =====================================================================
        # ETAPA 1: Extração de Action Units via ONNX Runtime (GPU)
        # =====================================================================
        pyafar_csv = Config.OUTPUT_FOLDER / f"{job_id}_pyafar.csv"

        job.progress = 20
        job.message = (
            f"Extraindo Action Units via ONNX GPU "
            f"(skip_frames={effective_skip})..."
        )
        job.updated_at = datetime.now()

        logger.info(
            "[%s] Iniciando extração ONNX — model=%s, skip_frames=%d",
            job_id, model_type, effective_skip,
        )

        success, msg = extract_pyafar(
            str(video_path),
            str(pyafar_csv),
            model=model_type,
            skip_frames=effective_skip,
        )

        if not success:
            job.set_error(f"Extração ONNX falhou: {msg}")
            logger.error("[%s] Extração ONNX falhou: %s", job_id, msg)
            return

        job.pyafar_csv = str(pyafar_csv)
        logger.info("[%s] Extração ONNX concluída: %s", job_id, msg)

        # =====================================================================
        # ETAPA 2: Análise de estados afetivos (CONDICIONAL À FLAG)
        # =====================================================================
        if Config.ENABLE_AFFECT_DETECTION:
            job.progress = 50
            job.step = JobStepEnum.ANALYZING.value
            job.message = "Analisando estados afetivo-cognitivos..."
            job.updated_at = datetime.now()

            logger.info("[%s] Iniciando análise afetiva", job_id)

            states_csv = Config.OUTPUT_FOLDER / f"{job_id}_affective_states.csv"

            try:
                from ..analysis.affective_detector import analyze_affective_states

                fps = _get_video_fps(video_path)

                states_df = analyze_affective_states(
                    csv_path=str(pyafar_csv),
                    output_path=str(states_csv),
                    model_type=model_type,
                    fps=fps,
                )

                if states_df is not None:
                    job.affective_csv = str(states_csv)
                    logger.info("[%s] Análise afetiva concluída", job_id)

            except Exception as exc:
                # Análise afetiva é opcional — continuar mesmo se falhar
                logger.warning(
                    "[%s] Análise afetiva falhou (continuando): %s",
                    job_id, exc,
                )
        else:
            logger.info(
                "[%s] Análise afetiva desabilitada (ENABLE_AFFECT_DETECTION=false)",
                job_id,
            )

        # =====================================================================
        # FINALIZAÇÃO
        # =====================================================================
        job.progress = 100
        job.status = JobStatusEnum.ANALYSIS_COMPLETED.value
        job.step = JobStepEnum.NONE.value

        if Config.ENABLE_AFFECT_DETECTION:
            job.message = (
                "Análise concluída (ONNX GPU)! "
                "Abra o dashboard ou solicite renderização."
            )
        else:
            job.message = (
                "Extração ONNX GPU concluída! "
                "Abra o dashboard ou solicite renderização."
            )

        job.updated_at = datetime.now()
        logger.info("[%s] Processamento concluído com sucesso", job_id)

    except Exception as exc:
        job.set_error(f"Erro inesperado: {str(exc)}")
        logger.error("[%s] Erro crítico: %s", job_id, exc, exc_info=True)


def render_video_job(job_id: str) -> None:
    """Executa a renderização de vídeo com gráficos.

    Esta função é executada em uma thread separada após a análise
    ser concluída e o usuário solicitar a renderização.

    Args:
        job_id: ID do job.
    """
    job = job_store.get(job_id)
    if not job:
        logger.error("Job não encontrado para renderização: %s", job_id)
        return

    if job.status != JobStatusEnum.ANALYSIS_COMPLETED.value:
        logger.warning(
            "[%s] Renderização solicitada mas status é %s",
            job_id, job.status,
        )
        return

    # Atualizar status
    job.status = JobStatusEnum.RENDERING.value
    job.progress = 0
    job.step = JobStepEnum.RENDERING.value
    job.message = "Renderizando vídeo com gráficos..."
    job.updated_at = datetime.now()

    try:
        from ..analysis.video_renderer import render_video

        output_video = Config.OUTPUT_FOLDER / f"{job_id}_output.mp4"

        logger.info("[%s] Iniciando renderização", job_id)

        success, msg = render_video(
            job.video_path,
            job.pyafar_csv,
            str(output_video),
            model=job.model_type,
            states_csv_path=(
                job.affective_csv if Config.ENABLE_AFFECT_DETECTION else None
            ),
        )

        if not success:
            job.set_error(f"Renderização falhou: {msg}")
            logger.error("[%s] Renderização falhou: %s", job_id, msg)
            return

        # Sucesso
        job.output_video = str(output_video)
        job.video_rendering_completed = True
        job.progress = 100
        job.status = JobStatusEnum.COMPLETED.value
        job.step = JobStepEnum.NONE.value
        job.message = "Vídeo renderizado com sucesso!"
        job.updated_at = datetime.now()

        logger.info("[%s] Renderização concluída", job_id)

    except Exception as exc:
        job.set_error(f"Erro na renderização: {str(exc)}")
        logger.error("[%s] Erro na renderização: %s", job_id, exc, exc_info=True)


def process_quick_upload(job_id: str) -> None:
    """Processa upload rápido (apenas análise afetiva se habilitada).

    Usado quando o usuário já tem o CSV do PyAFAR.
    Se ENABLE_AFFECT_DETECTION=false, apenas registra como concluído.

    Args:
        job_id: ID do job.
    """
    job = job_store.get(job_id)
    if not job:
        logger.error("Job não encontrado: %s", job_id)
        return

    try:
        if Config.ENABLE_AFFECT_DETECTION:
            from ..analysis.affective_detector import analyze_affective_states

            fps = (
                _get_video_fps(Path(job.video_path))
                if job.video_path
                else Config.DEFAULT_FPS
            )

            states_csv = Config.OUTPUT_FOLDER / f"{job_id}_affective_states.csv"

            logger.info("[%s] Quick upload: iniciando análise afetiva", job_id)

            analyze_affective_states(
                csv_path=str(job.pyafar_csv),
                output_path=str(states_csv),
                model_type=job.model_type,
                fps=fps,
            )

            job.affective_csv = str(states_csv)
            job.message = "Análise afetiva concluída!"

            logger.info("[%s] Quick upload concluído", job_id)
        else:
            logger.info(
                "[%s] Quick upload: análise afetiva desabilitada", job_id
            )
            job.message = "Upload rápido concluído (CSV PyAFAR aceito)!"

        job.status = JobStatusEnum.ANALYSIS_COMPLETED.value
        job.progress = 100
        job.step = JobStepEnum.NONE.value
        job.updated_at = datetime.now()

    except Exception as exc:
        job.set_error(str(exc))
        logger.error("[%s] Erro no quick upload: %s", job_id, exc, exc_info=True)


def _get_video_fps(video_path: Path) -> float:
    """Extrai FPS do vídeo.

    Args:
        video_path: Caminho do vídeo.

    Returns:
        FPS do vídeo ou valor default se não disponível.
    """
    try:
        import cv2
        cap = cv2.VideoCapture(str(video_path))
        fps = cap.get(cv2.CAP_PROP_FPS) or Config.DEFAULT_FPS
        cap.release()
        return fps
    except Exception:
        return Config.DEFAULT_FPS
