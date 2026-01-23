"""
Adapter para biblioteca PyAFAR.

Este módulo isola a integração com PyAFAR, tornando-a:
- Configurável via variáveis de ambiente
- Testável com mocks
- Resiliente a falhas de importação

Functions:
    extract_pyafar: Executa extração de Action Units.
    is_pyafar_available: Verifica se PyAFAR está disponível.

Environment Variables:
    PYAFAR_CONDA_PATH: Caminho para site-packages do Conda.
    BATCH_SIZE: Tamanho do batch de processamento.
    MAX_FRAMES: Limite máximo de frames a processar.
"""

import logging
import sys
import traceback
from pathlib import Path
from typing import Optional, Tuple

import pandas as pd

from ..config import Config


logger = logging.getLogger(__name__)

# =============================================================================
# CONFIGURAÇÃO DO PATH
# =============================================================================

_pyafar_loaded = False
_adult_afar = None
_infant_afar = None


def _setup_pyafar_path() -> bool:
    """Configura o path do PyAFAR e tenta importar módulos.
    
    Returns:
        True se os módulos foram carregados com sucesso.
    """
    global _pyafar_loaded, _adult_afar, _infant_afar
    
    if _pyafar_loaded:
        return True
    
    pyafar_path = Config.get_pyafar_path()
    
    if pyafar_path and str(pyafar_path) not in sys.path:
        sys.path.insert(0, str(pyafar_path))
        logger.info("PyAFAR path adicionado: %s", pyafar_path)
    
    try:
        from PyAFAR_GUI.adult_afar import adult_afar
        from PyAFAR_GUI.infant_afar import infant_afar
        
        _adult_afar = adult_afar
        _infant_afar = infant_afar
        _pyafar_loaded = True
        
        logger.info("PyAFAR carregado com sucesso (Adult + Infant)")
        return True
        
    except ImportError as e:
        logger.error("Falha ao carregar PyAFAR: %s", e)
        logger.error("Verifique se PYAFAR_CONDA_PATH está configurado corretamente")
        return False


def is_pyafar_available() -> bool:
    """Verifica se PyAFAR está disponível.
    
    Returns:
        True se PyAFAR pode ser usado.
    """
    return _setup_pyafar_path()


# =============================================================================
# DEFINIÇÃO DE AUs POR MODELO
# =============================================================================

# AUs para ADULTS
ADULT_OCC_AUS = [
    "au_1", "au_2", "au_4", "au_6", "au_7", "au_10",
    "au_12", "au_14", "au_15", "au_17", "au_23", "au_24"
]
ADULT_INT_AUS = ["au_6", "au_10", "au_12", "au_14", "au_17"]

# AUs para INFANTS
INFANT_OCC_AUS = [
    "au_1", "au_2", "au_3", "au_4", "au_6", "au_9",
    "au_12", "au_20", "au_28"
]
INFANT_INT_AUS = []  # Não há intensidades em infants


# =============================================================================
# EXTRAÇÃO
# =============================================================================

def extract_pyafar(
    video_path: str,
    output_csv: Optional[str] = None,
    model: str = "adults",
    batch_size: Optional[int] = None,
    preprocessing_batch_size: Optional[int] = None,
    max_frames: Optional[int] = None,
) -> Tuple[bool, str]:
    """Executa extração de Action Units usando PyAFAR.
    
    Args:
        video_path: Caminho do vídeo de entrada.
        output_csv: Caminho do CSV de saída (auto se None).
        model: Tipo de modelo - 'adults' ou 'infants'.
        batch_size: Tamanho do batch (None = usar config).
        preprocessing_batch_size: Batch de pré-processamento.
        max_frames: Limite de frames (None = usar config).
    
    Returns:
        Tupla (success, message).
        Se sucesso: (True, "mensagem")
        Se falha: (False, "mensagem de erro")
    
    Example:
        >>> success, msg = extract_pyafar("video.mp4", "output.csv")
        >>> if success:
        ...     print("Extração concluída")
    """
    # Validar modelo
    if model not in ["adults", "infants"]:
        return False, f"Modelo inválido: {model}. Use 'adults' ou 'infants'."
    
    # Configurar PyAFAR
    if not _setup_pyafar_path():
        return False, "PyAFAR não está disponível. Verifique a configuração."
    
    # Defaults
    if output_csv is None:
        output_csv = str(Path(video_path).stem) + "_pyafar.csv"
    
    batch_size = batch_size or Config.BATCH_SIZE
    preprocessing_batch_size = preprocessing_batch_size or Config.PREPROCESSING_BATCH_SIZE
    max_frames = max_frames or Config.MAX_FRAMES
    
    logger.info(
        "Iniciando extração PyAFAR: video=%s, model=%s, max_frames=%d",
        video_path, model, max_frames
    )
    
    try:
        if model == "infants":
            result_dict = _extract_infant(video_path, max_frames)
        else:
            result_dict = _extract_adult(
                video_path, max_frames, batch_size, preprocessing_batch_size
            )
        
        if not result_dict or "Frame" not in result_dict:
            return False, "PyAFAR retornou dados vazios"
        
        # Converter para DataFrame e salvar
        df = pd.DataFrame.from_dict(result_dict)
        
        au_cols = [c for c in df.columns if c.startswith(("Occ_", "Int_"))]
        logger.info("AUs detectadas (%d): %s", len(au_cols), au_cols)
        logger.info("Total de frames processados: %d", len(df))
        
        df.to_csv(output_csv, index=False)
        logger.info("CSV gerado: %s", output_csv)
        
        return True, f"Processamento concluído ({model}). {len(df)} frames."
        
    except Exception as e:
        logger.error("Erro na extração PyAFAR: %s", e)
        logger.error(traceback.format_exc())
        return False, f"Erro interno: {str(e)}"


def _extract_adult(
    video_path: str,
    max_frames: int,
    batch_size: int,
    preprocessing_batch_size: int,
) -> dict:
    """Executa extração para modelo adults.
    
    Args:
        video_path: Caminho do vídeo.
        max_frames: Limite de frames.
        batch_size: Tamanho do batch.
        preprocessing_batch_size: Batch de pré-processamento.
    
    Returns:
        Dicionário com resultados.
    """
    logger.info("Usando ADULT AUs (Occ): %s", ADULT_OCC_AUS)
    logger.info("Usando ADULT AUs (Int): %s", ADULT_INT_AUS)
    logger.info(
        "Config: batch_size=%d, preprocessing_batch=%d, max_frames=%d",
        batch_size, preprocessing_batch_size, max_frames
    )
    
    # Tentar com preprocessing_batch_size primeiro
    try:
        result_dict = _adult_afar(
            filename=video_path,
            AUs=ADULT_OCC_AUS,
            GPU=False,
            max_frames=max_frames,
            AU_Int=ADULT_INT_AUS,
            batch_size=batch_size,
            PID=False,
            preprocessing_batch_size=preprocessing_batch_size
        )
        logger.info("Usando preprocessing_batch_size otimizado")
        return result_dict
        
    except TypeError:
        # Fallback: versões antigas do PyAFAR sem preprocessing_batch_size
        logger.warning("preprocessing_batch_size não suportado, usando fallback")
        return _adult_afar(
            filename=video_path,
            AUs=ADULT_OCC_AUS,
            GPU=False,
            max_frames=max_frames,
            AU_Int=ADULT_INT_AUS,
            batch_size=batch_size,
            PID=False
        )


def _extract_infant(video_path: str, max_frames: int) -> dict:
    """Executa extração para modelo infants.
    
    Args:
        video_path: Caminho do vídeo.
        max_frames: Limite de frames.
    
    Returns:
        Dicionário com resultados.
    """
    logger.info("Usando INFANT AUs: %s", INFANT_OCC_AUS)
    logger.info("Config: max_frames=%d", max_frames)
    
    return _infant_afar(
        filename=video_path,
        AUs=INFANT_OCC_AUS,
        GPU=False,
        max_frames=max_frames
    )
