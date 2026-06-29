"""
Adapter de inferência de Action Units via ONNX Runtime + GPU.

Substitui a integração direta com PyAFAR/TensorFlow por sessões ONNX
com CUDAExecutionProvider, mantendo a mesma interface pública da versão anterior.

Pipeline por frame:
    1. MediaPipe FaceMesh  → detecção de landmarks
    2. dlib get_face_chip  → alinhamento e crop 250×250
    3. ONNX Runtime (GPU)  → inferência OCC ‖ INT em paralelo

Melhorias sobre a versão CPU:
    - CUDAExecutionProvider elimina overhead do TensorFlow
    - OCC e INT rodam em paralelo (ThreadPoolExecutor, 2 workers)
    - Sessões pré-carregadas no startup — zero reload por job
    - skip_frames configurável para balancear precisão vs FPS

Functions (interface pública inalterada):
    extract_pyafar: Executa extração de Action Units de um vídeo.
    is_pyafar_available: Verifica se o pipeline está pronto.
    get_session_manager: Retorna o singleton de sessões ONNX.

Environment Variables (via Config):
    ONNX_MODELS_DIR: Diretório com arquivos .onnx (padrão: ./models_onnx).
    SKIP_FRAMES: Inferir AU a cada N frames (padrão: 1).
    USE_GPU: Usar CUDA se disponível (padrão: true).
    INTRA_OP_THREADS: Threads internas por sessão (padrão: 4).

Pré-requisito:
    python converter_onnx.py  # gera os .onnx uma única vez
"""

import logging
import os
import sys
import threading
import time
import traceback
import warnings as _warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
import pandas as pd

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
_warnings.filterwarnings("ignore")

from ..config import Config

# app/adapters/pyafar_adapter.py
from app.utils.performance_monitor import monitor

logger = logging.getLogger(__name__)


# =============================================================================
# DEFINIÇÃO DE AUs POR MODELO
# =============================================================================

# Adults — Action Units de ocorrência e intensidade
ADULT_OCC_AUS = [
    "au_1", "au_2", "au_4", "au_6", "au_7", "au_10",
    "au_12", "au_14", "au_15", "au_17", "au_23", "au_24",
]
ADULT_INT_AUS = ["au_6", "au_10", "au_12", "au_14", "au_17"]

# Infants — apenas ocorrência, sem intensidade
INFANT_OCC_AUS = [
    "au_1", "au_2", "au_3", "au_4", "au_6", "au_9",
    "au_12", "au_20", "au_28",
]
INFANT_INT_AUS: list = []


# =============================================================================
# ONNX SESSION MANAGER — singleton de sessões pré-carregadas
# =============================================================================

class OnnxSessionManager:
    """Mantém sessões ONNX carregadas durante toda a vida do servidor.

    Sessões são criadas uma única vez no startup via setup_onnx_sessions()
    em app/__init__.py e reutilizadas por todos os jobs — zero reload.

    Attributes:
        occ_sessions: Dict AU → InferenceSession para modelos de ocorrência.
        int_sessions: Dict AU → InferenceSession para modelos de intensidade.
        active_provider: Provider ONNX ativo ('CUDAExecutionProvider' ou 'CPU...').
    """

    def __init__(self) -> None:
        self.occ_sessions: dict = {}
        self.int_sessions: dict = {}
        self.active_provider: str = "não inicializado"
        self._loaded: bool = False
        self._executor: Optional[ThreadPoolExecutor] = None
        self._lock = threading.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def load_sessions(self, occ_aus: list, int_aus: list) -> None:
        """Carrega sessões ONNX para as AUs especificadas.

        Utiliza CUDAExecutionProvider se disponível (Config.USE_GPU=True),
        caso contrário faz fallback silencioso para CPUExecutionProvider.

        Args:
            occ_aus: Lista de AUs de ocorrência (ex.: ['au_1', 'au_2', ...]).
            int_aus: Lista de AUs de intensidade (ex.: ['au_6', 'au_12', ...]).

        Raises:
            ImportError: Se onnxruntime-gpu não estiver instalado.
            FileNotFoundError: Se algum arquivo .onnx não for encontrado.
        """
        try:
            import onnxruntime as ort
        except ImportError:
            raise ImportError(
                "onnxruntime-gpu não instalado. Execute: pip install onnxruntime-gpu"
            )

        with self._lock:
            # Configurar providers
            available = ort.get_available_providers()
            logger.info("Providers ONNX disponíveis: %s", available)

            if Config.USE_GPU and "CUDAExecutionProvider" in available:
                cuda_opts = {
                    "arena_extend_strategy": "kSameAsRequested",
                    "gpu_mem_limit": 4 * 1024 * 1024 * 1024,
                }
                providers = [("CUDAExecutionProvider", cuda_opts), "CPUExecutionProvider"]
                self.active_provider = "CUDAExecutionProvider"
                logger.info("Usando GPU via CUDAExecutionProvider")
            else:
                providers = ["CPUExecutionProvider"]
                self.active_provider = "CPUExecutionProvider"
                if Config.USE_GPU:
                    logger.warning(
                        "CUDAExecutionProvider não disponível — rodando em CPU. "
                        "Verifique: pip install onnxruntime-gpu (não onnxruntime)"
                    )
                else:
                    logger.info("USE_GPU=false — usando CPUExecutionProvider")

            # Opções de sessão
            sess_opts = ort.SessionOptions()
            sess_opts.graph_optimization_level = (
                ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            )
            sess_opts.intra_op_num_threads = Config.INTRA_OP_THREADS

            models_dir = Config.ONNX_MODELS_DIR

            # Carregar sessões OCC
            logger.info("Carregando %d sessões OCC...", len(occ_aus))
            occ_sessions = {}
            for au in occ_aus:
                path = models_dir / f"occ_{au}.onnx"
                if not path.exists():
                    raise FileNotFoundError(
                        f"Modelo OCC não encontrado: {path}. "
                        "Execute 'python converter_onnx.py' primeiro."
                    )
                occ_sessions[au] = ort.InferenceSession(
                    str(path), sess_opts, providers=providers
                )
                logger.debug("  Carregado: occ_%s.onnx", au)

            # Carregar sessões INT
            logger.info("Carregando %d sessões INT...", len(int_aus))
            int_sessions = {}
            for au in int_aus:
                path = models_dir / f"int_{au}.onnx"
                if not path.exists():
                    raise FileNotFoundError(
                        f"Modelo INT não encontrado: {path}. "
                        "Execute 'python converter_onnx.py' primeiro."
                    )
                int_sessions[au] = ort.InferenceSession(
                    str(path), sess_opts, providers=providers
                )
                logger.debug("  Carregado: int_%s.onnx", au)

            self.occ_sessions = occ_sessions
            self.int_sessions = int_sessions

            # Criar executor compartilhado (reutilizado por todos os jobs)
            if self._executor is not None:
                self._executor.shutdown(wait=False)
            self._executor = ThreadPoolExecutor(max_workers=2)

            self._loaded = True
            logger.info(
                "Sessões ONNX prontas — OCC: %d, INT: %d",
                len(self.occ_sessions),
                len(self.int_sessions),
            )

    def warmup(self) -> None:
        """Executa inferência dummy para compilar kernels CUDA.

        Deve ser chamado uma vez após load_sessions() e antes da primeira
        requisição real, para eliminar latência de compilação JIT.
        """
        if not self._loaded:
            logger.warning("warmup() chamado antes de load_sessions() — ignorado")
            return

        dummy = np.random.rand(1, 250, 250, 3).astype(np.float32)
        t0 = time.perf_counter()

        for sess in self.occ_sessions.values():
            inp = sess.get_inputs()[0].name
            sess.run(None, {inp: dummy})

        for sess in self.int_sessions.values():
            inp = sess.get_inputs()[0].name
            sess.run(None, {inp: dummy})

        elapsed = (time.perf_counter() - t0) * 1000
        logger.info("Warmup concluído em %.1f ms", elapsed)

    def get_executor(self) -> ThreadPoolExecutor:
        """Retorna o executor compartilhado (criado em load_sessions)."""
        if self._executor is None:
            raise RuntimeError("Sessões ONNX não foram carregadas. Chame load_sessions() primeiro.")
        return self._executor

    def shutdown(self) -> None:
        """Encerra o executor de threads. Chamar ao desligar o servidor."""
        if self._executor is not None:
            self._executor.shutdown(wait=False)
            self._executor = None


# Singleton global — inicializado em app/__init__.py via setup_onnx_sessions()
_session_manager: Optional[OnnxSessionManager] = None
_manager_lock = threading.Lock()


def get_session_manager() -> OnnxSessionManager:
    """Retorna o singleton de sessões ONNX, criando-o se necessário.

    Returns:
        Instância única do OnnxSessionManager.
    """
    global _session_manager
    if _session_manager is None:
        with _manager_lock:
            if _session_manager is None:
                _session_manager = OnnxSessionManager()
    return _session_manager


# =============================================================================
# PIPELINE: MediaPipe + dlib
# =============================================================================

def find_pyafar_models_dir() -> str:
    """Localiza o diretório de modelos do PyAFAR (contém o shape predictor dlib).

    Returns:
        Caminho para o diretório de modelos.

    Raises:
        RuntimeError: Se PyAFAR não estiver instalado ou o diretório não existir.
    """
    try:
        import PyAFAR_GUI
        pkg_dir = Path(PyAFAR_GUI.__file__).parent
        models_dir = pkg_dir / "models"
        if models_dir.exists():
            return str(models_dir)
        raise RuntimeError(
            f"Diretório de modelos PyAFAR não encontrado em: {models_dir}"
        )
    except ImportError:
        raise RuntimeError(
            "PyAFAR_GUI não encontrado. Verifique PYAFAR_CONDA_PATH. "
            "Necessário para o dlib shape predictor."
        )


def setup_mediapipe():
    """Inicializa e retorna instância do MediaPipe FaceMesh.

    Returns:
        Instância configurada de mp.solutions.face_mesh.FaceMesh.
    """
    import mediapipe as mp
    return mp.solutions.face_mesh.FaceMesh(
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )


def setup_dlib(models_dir: str):
    """Inicializa o shape predictor dlib de 5 pontos.

    Args:
        models_dir: Caminho para o diretório com shape_predictor_5_face_landmarks.dat.

    Returns:
        Instância de dlib.shape_predictor.
    """
    import dlib
    path = os.path.join(models_dir, "shape_predictor_5_face_landmarks.dat")
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"shape_predictor_5_face_landmarks.dat não encontrado em: {path}"
        )
    return dlib.shape_predictor(path)


def process_mediapipe(face_mesh, frame: np.ndarray):
    """Processa um frame com MediaPipe FaceMesh.

    Args:
        face_mesh: Instância do FaceMesh.
        frame: Frame BGR (numpy array HxWx3).

    Returns:
        Resultado do MediaPipe com multi_face_landmarks.
    """
    image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    image.flags.writeable = False
    results = face_mesh.process(image)
    image.flags.writeable = True
    return results


def process_dlib_normalize(
    sp,
    frame: np.ndarray,
    face_landmarks,
    img_w: int,
    img_h: int,
) -> Tuple[np.ndarray, list]:
    """Alinha e normaliza a face usando dlib get_face_chip.

    Produz crop 250×250 alinhado, igual ao input esperado pelos modelos ONNX.

    Args:
        sp: Instância do dlib.shape_predictor.
        frame: Frame BGR original.
        face_landmarks: Landmarks retornados pelo MediaPipe.
        img_w: Largura do frame em pixels.
        img_h: Altura do frame em pixels.

    Returns:
        Tupla (aligned_face, landmarks):
            aligned_face: ndarray (250, 250, 3) BGR.
            landmarks: Lista de [x, y] de cada landmark.

    Raises:
        Exception: Se o alinhamento falhar (frame sem face válida).
    """
    import dlib

    landmarks = [
        [int(lm.x * img_w), int(lm.y * img_h)]
        for lm in face_landmarks.landmark
    ]

    convexhull = cv2.convexHull(np.array(landmarks))
    mask = np.zeros((img_h, img_w), np.uint8)
    cv2.fillConvexPoly(mask, convexhull, 255)
    face_extracted = cv2.bitwise_and(frame, frame, mask=mask)

    arr = np.array(landmarks)
    landmax = np.amax(arr, axis=0)
    landmin = np.amin(arr, axis=0)
    detection = dlib.rectangle(
        left=int(landmin[0]), top=int(landmin[1]),
        right=int(landmax[0]), bottom=int(landmax[1]),
    )

    faces = dlib.full_object_detections()
    faces.append(sp(face_extracted, detection))
    aligned_face = dlib.get_face_chip(face_extracted, faces[0], size=250)

    return aligned_face, landmarks


# =============================================================================
# INFERÊNCIA ONNX — OCC e INT em paralelo
# =============================================================================

def run_au_parallel(
    input_np: np.ndarray,
    occ_sessions: dict,
    int_sessions: dict,
    executor: ThreadPoolExecutor,
) -> Tuple[dict, dict]:
    """Executa inferência OCC e INT em paralelo via ThreadPoolExecutor.

    OCC e INT são operações de GPU independentes. Ao dispará-las em
    threads simultâneas, o tempo total é max(t_occ, t_int) em vez de
    t_occ + t_int.

    Args:
        input_np: Array float32 de shape (1, 250, 250, 3).
                  Compartilhado entre threads — apenas leitura, thread-safe.
        occ_sessions: Dict AU → InferenceSession (ocorrência).
        int_sessions: Dict AU → InferenceSession (intensidade).
        executor: ThreadPoolExecutor compartilhado.

    Returns:
        Tupla (occ_results, int_results):
            occ_results: Dict AU → int (0 ou 1).
            int_results: Dict AU → int (classe 0-5, argmax do softmax).
    """

    def infer_occ() -> dict:
        """Roda todos os modelos OCC sequencialmente na thread OCC."""
        results = {}
        for au, sess in occ_sessions.items():
            inp_name = sess.get_inputs()[0].name
            pred = sess.run(None, {inp_name: input_np})[0]
            # pred shape: (1, 1) — valor escalar de probabilidade
            results[au] = float(pred[0][0])
        return results

    def infer_int() -> dict:
        """Roda todos os modelos INT sequencialmente na thread INT."""
        results = {}
        for au, sess in int_sessions.items():
            inp_name = sess.get_inputs()[0].name
            pred = sess.run(None, {inp_name: input_np})[0]
            # pred shape: (1, N) — distribuição de classes; argmax = intensidade 0-5
            results[au] = int(np.argmax(pred[0]))
        return results

    # Dispara OCC e INT simultaneamente
    fut_occ = executor.submit(infer_occ)
    fut_int = executor.submit(infer_int)

    occ_results = fut_occ.result()
    int_results = fut_int.result()

    return occ_results, int_results


# =============================================================================
# VERIFICAÇÃO DE DISPONIBILIDADE
# =============================================================================

def is_pyafar_available() -> bool:
    """Verifica se o pipeline ONNX está pronto para inferência.

    Returns:
        True se as sessões ONNX estiverem carregadas.
    """
    return get_session_manager().is_loaded


# =============================================================================
# PROCESSAMENTO DE VÍDEO — LOOP PRINCIPAL
# =============================================================================

def _process_video_onnx(
    video_path: str,
    occ_sessions: dict,
    int_sessions: dict,
    occ_aus: list,
    int_aus: list,
    executor: ThreadPoolExecutor,
    max_frames: int,
    skip_frames: int,
) -> Optional[dict]:
    import queue
    import threading

    models_dir = find_pyafar_models_dir()
    face_mesh = setup_mediapipe()
    sp = setup_dlib(models_dir)

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Não foi possível abrir o vídeo: {video_path}")

    total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps_video = cap.get(cv2.CAP_PROP_FPS)
    logger.info(
        "Vídeo: %d frames totais | %.1f FPS | skip_frames=%d",
        total_video_frames, fps_video, skip_frames,
    )

    # Fila entre produtor (CPU) e consumidor (GPU)
    # maxsize=4 evita que o produtor dispare muito à frente e consuma RAM
    crop_queue = queue.Queue(maxsize=4)
    SENTINEL = object()  # sinal de fim de stream

    results: dict = {
        "Frame": [],
        **{f"Occ_{au}": [] for au in occ_aus},
        **{f"Int_{au}": [] for au in int_aus},
    }

    last_occ: dict = {au: 0 for au in occ_aus}
    last_int: dict = {au: 0 for au in int_aus}
    producer_error: list = []  # captura exceção da thread produtora

    # ------------------------------------------------------------------
    # THREAD PRODUTORA — lê frames, roda MediaPipe + dlib, enfileira crop
    # ------------------------------------------------------------------
    def producer():
        frame_counter = 0
        try:
            while cap.isOpened():
                ret, frame = cap.read()
                if not ret:
                    break

                frame_counter += 1
                img_h, img_w = frame.shape[:2]

                mp_results = process_mediapipe(face_mesh, frame)
                if not mp_results.multi_face_landmarks:
                    continue

                face_landmarks = mp_results.multi_face_landmarks[0]
                try:
                    aligned_face, _ = process_dlib_normalize(
                        sp, frame, face_landmarks, img_w, img_h
                    )
                except Exception:
                    continue

                deve_inferir = (frame_counter % skip_frames == 0)
                input_np = np.expand_dims(aligned_face, axis=0).astype(np.float32)

                # bloqueia se a fila estiver cheia (back-pressure)
                crop_queue.put((frame_counter, input_np, deve_inferir))

        except Exception as exc:
            producer_error.append(exc)
        finally:
            cap.release()
            face_mesh.close()
            crop_queue.put(SENTINEL)

    # ------------------------------------------------------------------
    # THREAD CONSUMIDORA (GPU) — retira crops, roda ONNX, grava resultado
    # ------------------------------------------------------------------
    def consumer():
        nonlocal last_occ, last_int
        processed = 0

        while processed < max_frames:
            item = crop_queue.get()
            if item is SENTINEL:
                break

            frame_counter, input_np, deve_inferir = item

            if deve_inferir:
                last_occ, last_int = run_au_parallel(
                    input_np, occ_sessions, int_sessions, executor
                )

            results["Frame"].append(processed + 1)
            for au in occ_aus:
                results[f"Occ_{au}"].append(last_occ.get(au, 0))
            for au in int_aus:
                results[f"Int_{au}"].append(last_int.get(au, 0))

            processed += 1

            if processed % 100 == 0 or processed <= 5:
                logger.debug("Frame %d processado", processed)

        logger.info(
            "Vídeo concluído: %d frames gravados", processed
        )

    # Inicia produtor em thread separada; consumidor roda na thread atual
    prod_thread = threading.Thread(target=producer, daemon=True)
    prod_thread.start()
    consumer()
    prod_thread.join()

    if producer_error:
        raise producer_error[0]

    return results if results["Frame"] else None


# =============================================================================
# FUNÇÕES INTERNAS POR MODELO
# =============================================================================

@monitor.measure_function("_extract_adult_onnx", "pyafar")
def _extract_adult_onnx(
    video_path: str,
    max_frames: int,
    skip_frames: int,
) -> Optional[dict]:
    """Pipeline ONNX para modelo adults.

    Args:
        video_path: Caminho do vídeo.
        max_frames: Limite de frames.
        skip_frames: Inferir AU a cada N frames.

    Returns:
        Dict de resultados ou None se sem frames válidos.
    """
    manager = get_session_manager()
    if not manager.is_loaded:
        raise RuntimeError(
            "Sessões ONNX não carregadas. Verifique os logs de startup."
        )

    # Se as sessões foram carregadas com AUs diferentes (ex.: infant → adult),
    # verificar se as AUs necessárias estão disponíveis.
    missing_occ = [au for au in ADULT_OCC_AUS if au not in manager.occ_sessions]
    if missing_occ:
        raise RuntimeError(
            f"Sessões OCC ausentes para adults: {missing_occ}. "
            "Recarregue as sessões com ADULT_OCC_AUS."
        )

    logger.info(
        "Extraindo adults — OCC: %s | INT: %s | skip_frames: %d",
        ADULT_OCC_AUS, ADULT_INT_AUS, skip_frames,
    )

    return _process_video_onnx(
        video_path=video_path,
        occ_sessions={au: manager.occ_sessions[au] for au in ADULT_OCC_AUS},
        int_sessions={au: manager.int_sessions[au] for au in ADULT_INT_AUS
                      if au in manager.int_sessions},
        occ_aus=ADULT_OCC_AUS,
        int_aus=ADULT_INT_AUS,
        executor=manager.get_executor(),
        max_frames=max_frames,
        skip_frames=skip_frames,
    )


@monitor.measure_function("_extract_infant_onnx", "pyafar")
def _extract_infant_onnx(
    video_path: str,
    max_frames: int,
    skip_frames: int,
) -> Optional[dict]:
    """Pipeline ONNX para modelo infants.

    Carrega sessões de infant sob demanda se ainda não estiverem disponíveis
    (infant_occ_au_X.onnx — gerados pelo converter_onnx.py com --model infants).

    Args:
        video_path: Caminho do vídeo.
        max_frames: Limite de frames.
        skip_frames: Inferir AU a cada N frames.

    Returns:
        Dict de resultados ou None se sem frames válidos.
    """
    manager = get_session_manager()

    # Carregar sessões infant sob demanda
    missing = [au for au in INFANT_OCC_AUS if au not in manager.occ_sessions]
    if missing:
        logger.info(
            "Sessões ONNX para infants não encontradas (%s). Carregando agora...",
            missing,
        )
        manager.load_sessions(occ_aus=INFANT_OCC_AUS, int_aus=INFANT_INT_AUS)
        if Config.ONNX_WARMUP:
            manager.warmup()

    logger.info(
        "Extraindo infants — OCC: %s | skip_frames: %d",
        INFANT_OCC_AUS, skip_frames,
    )

    return _process_video_onnx(
        video_path=video_path,
        occ_sessions={au: manager.occ_sessions[au] for au in INFANT_OCC_AUS
                      if au in manager.occ_sessions},
        int_sessions={},
        occ_aus=INFANT_OCC_AUS,
        int_aus=INFANT_INT_AUS,
        executor=manager.get_executor(),
        max_frames=max_frames,
        skip_frames=skip_frames,
    )


# =============================================================================
# INTERFACE PÚBLICA — mantém assinatura da versão anterior
# =============================================================================

@monitor.measure_function("extract_pyafar", "pyafar")
def extract_pyafar(
    video_path: str,
    output_csv: Optional[str] = None,
    model: str = "adults",
    batch_size: Optional[int] = None,             # mantido por compatibilidade
    preprocessing_batch_size: Optional[int] = None,  # mantido por compatibilidade
    max_frames: Optional[int] = None,
    skip_frames: Optional[int] = None,
) -> Tuple[bool, str]:
    """Executa extração de Action Units via ONNX Runtime + GPU.

    Interface idêntica à versão anterior (PyAFAR/TensorFlow), permitindo
    uso como drop-in replacement sem alterar job_manager.py além do
    parâmetro skip_frames.

    Args:
        video_path: Caminho do vídeo de entrada.
        output_csv: Caminho do CSV de saída (auto se None).
        model: Tipo de modelo — 'adults' ou 'infants'.
        batch_size: Ignorado (mantido para compatibilidade de assinatura).
        preprocessing_batch_size: Ignorado (mantido para compatibilidade).
        max_frames: Limite de frames (None = usar Config.MAX_FRAMES).
        skip_frames: Inferir AU a cada N frames (None = usar Config.SKIP_FRAMES).

    Returns:
        Tupla (success, message):
            (True, "mensagem de sucesso") em caso de sucesso.
            (False, "mensagem de erro") em caso de falha.

    Example:
        >>> success, msg = extract_pyafar("video.mp4", "output.csv")
        >>> if success:
        ...     print("Extração concluída")
    """
    # Validações
    if model not in ("adults", "infants"):
        return False, f"Modelo inválido: '{model}'. Use 'adults' ou 'infants'."

    if not get_session_manager().is_loaded:
        return False, (
            "Sessões ONNX não inicializadas. Verifique os logs de startup "
            "e se os modelos .onnx foram gerados (converter_onnx.py)."
        )

    # Defaults
    if output_csv is None:
        output_csv = str(Path(video_path).stem) + "_pyafar.csv"
    max_frames = max_frames or Config.MAX_FRAMES
    skip_frames = max(1, skip_frames or Config.SKIP_FRAMES)

    logger.info(
        "Iniciando extração ONNX: video=%s, model=%s, max_frames=%d, skip_frames=%d",
        video_path, model, max_frames, skip_frames,
    )

    try:
        if model == "infants":
            result_dict = _extract_infant_onnx(video_path, max_frames, skip_frames)
        else:
            result_dict = _extract_adult_onnx(video_path, max_frames, skip_frames)

        if not result_dict or "Frame" not in result_dict:
            return False, "Nenhum frame com face detectada foi processado."

        # Converter para DataFrame e salvar
        df = pd.DataFrame.from_dict(result_dict)

        au_cols = [c for c in df.columns if c.startswith(("Occ_", "Int_"))]
        logger.info("AUs extraídas (%d): %s", len(au_cols), au_cols)
        logger.info("Total de frames processados: %d", len(df))

        df.to_csv(output_csv, index=False)
        logger.info("CSV gerado: %s", output_csv)

        return True, (
            f"Extração ONNX concluída ({model}, GPU). "
            f"{len(df)} frames | {len(au_cols)} AUs."
        )

    except Exception as exc:
        logger.error("Erro na extração ONNX: %s", exc)
        logger.error(traceback.format_exc())
        return False, f"Erro interno: {str(exc)}"

# =============================================================================
# CÂMERA EM TEMPO REAL — adicionar ao final de pyafar_adapter.py
# =============================================================================

# Instâncias reutilizadas entre frames (inicializadas no primeiro uso)
_camera_face_mesh = None
_camera_sp = None
_camera_lock = threading.Lock()


def _get_camera_pipeline():
    """Retorna MediaPipe e dlib reutilizáveis entre frames da câmera.

    Inicializa na primeira chamada e reutiliza nas seguintes,
    eliminando o overhead de setup por frame.
    """
    global _camera_face_mesh, _camera_sp

    if _camera_face_mesh is None:
        with _camera_lock:
            if _camera_face_mesh is None:
                _camera_face_mesh = setup_mediapipe()
                models_dir = find_pyafar_models_dir()
                _camera_sp = setup_dlib(models_dir)

    return _camera_face_mesh, _camera_sp


def process_camera_frame(frame: np.ndarray, model: str = "adults") -> dict:
    """Processa um único frame da câmera e retorna os AUs detectados.

    Reutiliza instâncias de MediaPipe e dlib entre chamadas para
    eliminar overhead de inicialização por frame.

    Args:
        frame: Frame BGR capturado pelo browser (numpy array HxWx3).
        model: 'adults' ou 'infants'.

    Returns:
        Dict com:
            face_detected (bool): True se face foi detectada.
            occ (dict): AU → float [0,1] de ocorrência.
            int (dict): AU → int [0,5] de intensidade.
        Em caso de erro ou sem face:
            face_detected: False
    """
    manager = get_session_manager()
    if not manager.is_loaded:
        return {"face_detected": False, "error": "sessões ONNX não carregadas"}

    occ_aus = ADULT_OCC_AUS if model == "adults" else INFANT_OCC_AUS
    int_aus = ADULT_INT_AUS if model == "adults" else INFANT_INT_AUS

    try:
        face_mesh, sp = _get_camera_pipeline()
        img_h, img_w = frame.shape[:2]

        # Etapa 1: MediaPipe
        mp_results = process_mediapipe(face_mesh, frame)
        if not mp_results.multi_face_landmarks:
            return {"face_detected": False}

        face_landmarks = mp_results.multi_face_landmarks[0]

        # Etapa 2: dlib align + crop 250×250
        try:
            aligned_face, _ = process_dlib_normalize(
                sp, frame, face_landmarks, img_w, img_h
            )
        except Exception:
            return {"face_detected": False}

        # Etapa 3: ONNX OCC ‖ INT
        input_np = np.expand_dims(aligned_face, axis=0).astype(np.float32)

        occ_sessions = {au: manager.occ_sessions[au] for au in occ_aus
                        if au in manager.occ_sessions}
        int_sessions = {au: manager.int_sessions[au] for au in int_aus
                        if au in manager.int_sessions}

        occ_results, int_results = run_au_parallel(
            input_np, occ_sessions, int_sessions, manager.get_executor()
        )

        return {
            "face_detected": True,
            "occ": occ_results,
            "int": int_results,
        }

    except Exception as exc:
        logger.error("Erro em process_camera_frame: %s", exc)
        return {"face_detected": False, "error": str(exc)}