"""
Detector de Estados Afetivo-Cognitivos.

Este módulo implementa a detecção de estados afetivos a partir
de dados de Action Units extraídos pelo PyAFAR.

Estados detectados:
    - Frustração: AU4 elevado sustentado
    - Confusão: AU4 moderado + alta variância + AU1/AU2
    - Engajamento: AU6/AU12 (sorriso) ou atenção
    - Neutro: nenhum estado acima do limiar

Otimizado para:
    - Vídeos de 30 segundos a 3 minutos
    - Contexto educacional (não emoções básicas)
    - Baseline individual automático
    - Limite PyAFAR: 5000 frames

References:
    - FACS (Facial Action Coding System)
    - D'Mello & Graesser (2012) - Affective states in learning

Version: 2.2
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple, Union

import numpy as np
import pandas as pd
from scipy.signal import find_peaks


logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURAÇÃO
# =============================================================================

@dataclass
class AffectiveConfig:
    """Configuração para detecção de estados afetivos.
    
    Otimizada para vídeos educacionais de 30s a 3 minutos.
    
    Attributes:
        WINDOW_SIZE: Tamanho da janela em frames.
        OVERLAP: Proporção de sobreposição entre janelas.
        BASELINE_FRAMES: Frames iniciais usados como baseline.
        USE_BASELINE: Se deve usar normalização por baseline.
        GLOBAL_THRESHOLD: Limiar mínimo para classificar um estado.
    """
    
    # Janela temporal
    WINDOW_SIZE: int = 30           # 1s @ 30fps
    OVERLAP: float = 0.5            # 50% overlap
    
    # Baseline automático
    BASELINE_FRAMES: int = 90       # Primeiros 3s como baseline (neutro)
    USE_BASELINE: bool = True       # Ativa normalização por baseline
    
    # Frustração (ajustado para baseline)
    FRUST_OCC_DEVIATION: float = 2.0    # Desvio de +2.0 do baseline
    FRUST_OCC_ACT: float = 0.5          # 50% dos frames
    FRUST_VAR_MAX: float = 3.0          # Permite variação moderada
    FRUST_POS_MAX: float = 0.5
    
    # Confusão (requer padrão claro)
    CONF_OCC_DEVIATION_MIN: float = 1.0   # Desvio mínimo do baseline
    CONF_OCC_DEVIATION_MAX: float = 3.0   # Não muito alto (senão frustração)
    CONF_VAR_MIN: float = 1.5
    CONF_PEAKS_MIN: int = 2
    CONF_AU12_DEVIATION: float = 0.5      # AU1+AU2 acima do baseline
    
    # Engajamento
    ENG_POS_MEAN: float = 0.8
    ENG_POS_ACT: float = 0.3
    ENG_ATT_DEVIATION: float = 0.3   # AU1+AU2 levemente acima baseline
    
    # Limiar global
    GLOBAL_THRESHOLD: float = 0.3
    
    # Pesos para cálculo de scores
    W_FRUST: Dict[str, float] = field(default_factory=lambda: {
        'dev': 1.2, 'act': 0.6, 'pos': 0.4
    })
    W_CONF: Dict[str, float] = field(default_factory=lambda: {
        'dev': 0.7, 'var': 0.8, 'peaks': 0.5, 'au12': 0.3, 'pos': 0.3
    })
    W_ENG: Dict[str, float] = field(default_factory=lambda: {
        'pos': 1.0, 'att': 0.4, 'au4': 0.4
    })


@dataclass
class Baseline:
    """Estatísticas de baseline para uma AU.
    
    Attributes:
        mean: Média dos valores no período de baseline.
        std: Desvio padrão no período de baseline.
        median: Mediana no período de baseline.
    """
    mean: float
    std: float
    median: float


@dataclass
class WindowFeatures:
    """Features extraídas de uma janela temporal.
    
    Attributes:
        mu: Média dos valores na janela.
        deviation: Desvio em relação ao baseline.
        var: Variância na janela.
        alpha: Proporção de frames com ativação.
        n_peaks: Número de picos detectados.
    """
    mu: float
    deviation: float
    var: float
    alpha: float
    n_peaks: int


# Type aliases
AUType = Literal['int', 'occ_converted', 'missing']
StateType = Literal['frustration', 'confusion', 'engagement', 'neutral']


# =============================================================================
# FUNÇÕES DE EXTRAÇÃO
# =============================================================================

def get_au_column(
    df: pd.DataFrame,
    au_num: int,
    prefer_intensity: bool = True
) -> Tuple[np.ndarray, AUType]:
    """Extrai coluna de AU do DataFrame.
    
    Prioriza intensidade sobre ocorrência quando disponível,
    convertendo ocorrência para escala de intensidade se necessário.
    
    Args:
        df: DataFrame com dados PyAFAR.
        au_num: Número da AU (ex: 4, 6, 12).
        prefer_intensity: Se deve preferir intensidade sobre ocorrência.
    
    Returns:
        Tupla (array de valores, tipo da AU).
        
    Example:
        >>> au4_data, au4_type = get_au_column(df, 4)
        >>> print(f"AU4 ({au4_type}): {au4_data.mean():.2f}")
    """
    int_col = f'Int_au_{au_num}'
    occ_col = f'Occ_au_{au_num}'
    
    if prefer_intensity and int_col in df.columns:
        return df[int_col].values.astype(float), 'int'
    elif occ_col in df.columns:
        # Converte ocorrência (0-1) para escala de intensidade (0-5)
        return df[occ_col].values.astype(float) * 5.0, 'occ_converted'
    else:
        logger.warning("AU%d não encontrada no DataFrame", au_num)
        return np.zeros(len(df)), 'missing'


def calculate_baseline(au_data: np.ndarray, n_frames: int) -> Baseline:
    """Calcula baseline individual nos primeiros N frames.
    
    Premissa: Os primeiros 3-5 segundos do vídeo representam
    a expressão neutra/relaxada do participante.
    
    Args:
        au_data: Array com valores da AU.
        n_frames: Número de frames para calcular baseline.
    
    Returns:
        Baseline com média, desvio padrão e mediana.
        
    Note:
        Se n_frames > len(au_data), usa 25% dos dados ou mínimo 10 frames.
    """
    if len(au_data) < n_frames:
        n_frames = max(len(au_data) // 4, 10)
    
    baseline_data = au_data[:n_frames]
    
    return Baseline(
        mean=float(np.mean(baseline_data)),
        std=float(np.std(baseline_data)),
        median=float(np.median(baseline_data))
    )


def extract_window_features(
    au_data: np.ndarray,
    au_baseline: Baseline,
    au_type: AUType,
    use_baseline: bool = True
) -> WindowFeatures:
    """Extrai features de uma janela temporal.
    
    Calcula estatísticas da janela com normalização opcional
    pelo baseline individual.
    
    Args:
        au_data: Array com valores da AU na janela.
        au_baseline: Baseline calculado para esta AU.
        au_type: Tipo da AU ('int', 'occ_converted', 'missing').
        use_baseline: Se deve calcular desvio em relação ao baseline.
    
    Returns:
        WindowFeatures com mu, deviation, var, alpha, n_peaks.
    """
    mu = float(np.mean(au_data))
    var = float(np.var(au_data))
    
    # Desvio do baseline individual
    deviation = mu - au_baseline.mean if use_baseline else mu
    
    # Limiar de ativação depende do tipo
    threshold = 1.0 if au_type == 'int' else 3.0
    alpha = float(np.sum(au_data > threshold) / len(au_data))
    
    # Detecção de picos
    peaks, _ = find_peaks(au_data, height=threshold, distance=3)
    n_peaks = len(peaks)
    
    return WindowFeatures(
        mu=mu,
        deviation=deviation,
        var=var,
        alpha=alpha,
        n_peaks=n_peaks
    )


# =============================================================================
# CÁLCULO DE SCORES
# =============================================================================

def calculate_frustration_score(
    features_au4: WindowFeatures,
    features_au6: WindowFeatures,
    features_au12: WindowFeatures,
    config: AffectiveConfig
) -> float:
    """Calcula score de frustração.
    
    Frustração é caracterizada por AU4 (corrugador/testa franzida)
    significativamente elevado em relação ao baseline individual,
    sem presença de sorriso (AU6/AU12).
    
    Args:
        features_au4: Features da AU4 (Brow Lowerer).
        features_au6: Features da AU6 (Cheek Raiser).
        features_au12: Features da AU12 (Lip Corner Puller).
        config: Configuração de parâmetros.
    
    Returns:
        Score de frustração (0.0 a ~2.0).
    """
    dev4 = features_au4.deviation
    
    # Requisito: AU4 deve ter aumentado significativamente
    if dev4 < config.FRUST_OCC_DEVIATION:
        return 0.0
    
    # Score baseado em DESVIO, não valor absoluto
    score = (
        config.W_FRUST['dev'] * (dev4 / 5.0) +
        config.W_FRUST['act'] * features_au4.alpha
    )
    
    # Penaliza presença de sorriso
    smile_intensity = (features_au6.mu + features_au12.mu) / 10.0
    score -= config.W_FRUST['pos'] * smile_intensity
    
    # Penaliza variância excessiva (frustração é sustentada)
    if features_au4.var > config.FRUST_VAR_MAX:
        score *= 0.7
    
    return max(0.0, score)


def calculate_confusion_score(
    features_au4: WindowFeatures,
    features_au1: WindowFeatures,
    features_au2: WindowFeatures,
    features_au6: WindowFeatures,
    features_au12: WindowFeatures,
    config: AffectiveConfig
) -> float:
    """Calcula score de confusão.
    
    Confusão é caracterizada por:
    - AU4 moderadamente elevado (não tanto quanto frustração)
    - Alta variância (expressão oscilante)
    - Múltiplos picos (franzir repetido)
    - Opcionalmente AU1/AU2 (sobrancelhas levantadas)
    
    Args:
        features_au4: Features da AU4 (Brow Lowerer).
        features_au1: Features da AU1 (Inner Brow Raiser).
        features_au2: Features da AU2 (Outer Brow Raiser).
        features_au6: Features da AU6 (Cheek Raiser).
        features_au12: Features da AU12 (Lip Corner Puller).
        config: Configuração de parâmetros.
    
    Returns:
        Score de confusão (0.0 a ~2.5).
    """
    dev4 = features_au4.deviation
    dev12 = features_au1.deviation + features_au2.deviation
    var4 = features_au4.var
    n_peaks = features_au4.n_peaks
    
    # Regra 1: AU4 na faixa moderada de aumento
    if dev4 < config.CONF_OCC_DEVIATION_MIN or dev4 > config.CONF_OCC_DEVIATION_MAX:
        return 0.0
    
    # Regra 2: OBRIGATÓRIO - Variância alta
    if var4 < config.CONF_VAR_MIN:
        return 0.0
    
    # Regra 3: OBRIGATÓRIO - Picos múltiplos
    if n_peaks < config.CONF_PEAKS_MIN:
        return 0.0
    
    # Calcula score
    score = (
        config.W_CONF['dev'] * (dev4 / 5.0) +
        config.W_CONF['var'] * min(var4 / 3.0, 1.0) +
        config.W_CONF['peaks'] * min(n_peaks / 6.0, 1.0) +
        config.W_CONF['au12'] * max(dev12 / 5.0, 0)  # Só se aumentou
    )
    
    # Penaliza presença de sorriso
    smile_intensity = (features_au6.mu + features_au12.mu) / 10.0
    score -= config.W_CONF['pos'] * smile_intensity
    
    return max(0.0, score)


def calculate_engagement_score(
    features_au6: WindowFeatures,
    features_au12: WindowFeatures,
    features_au1: WindowFeatures,
    features_au2: WindowFeatures,
    features_au4: WindowFeatures,
    config: AffectiveConfig
) -> float:
    """Calcula score de engajamento.
    
    Engajamento pode ser:
    - Emocional: presença de sorriso (AU6 + AU12)
    - Atencional: sobrancelhas levemente elevadas (AU1 + AU2)
    
    É penalizado pela presença de AU4 elevado (contradiz engajamento).
    
    Args:
        features_au6: Features da AU6 (Cheek Raiser).
        features_au12: Features da AU12 (Lip Corner Puller).
        features_au1: Features da AU1 (Inner Brow Raiser).
        features_au2: Features da AU2 (Outer Brow Raiser).
        features_au4: Features da AU4 (Brow Lowerer).
        config: Configuração de parâmetros.
    
    Returns:
        Score de engajamento (0.0 a ~1.5).
    """
    # Componente emocional (sorriso)
    pos_component = config.W_ENG['pos'] * (
        (features_au6.mu + features_au12.mu) / 10.0
    )
    
    # Componente atencional (AU1+AU2 levemente elevados)
    dev12 = features_au1.deviation + features_au2.deviation
    if 0 < dev12 < config.ENG_ATT_DEVIATION * 10:
        att_component = config.W_ENG['att'] * (dev12 / 10.0)
    else:
        att_component = 0.0
    
    # Penaliza AU4 alto (contradiz engajamento)
    neg_component = config.W_ENG['au4'] * max(features_au4.deviation / 5.0, 0)
    
    score = pos_component + att_component - neg_component
    
    return max(0.0, score)


def determine_dominant_state(
    scores: Dict[str, float],
    threshold: float
) -> StateType:
    """Determina o estado afetivo dominante.
    
    Args:
        scores: Dicionário com scores de cada estado.
        threshold: Limiar mínimo para classificar um estado.
    
    Returns:
        Estado dominante ou 'neutral' se nenhum atingir o limiar.
    """
    if max(scores.values()) < threshold:
        return 'neutral'
    return max(scores, key=scores.get)  # type: ignore


# =============================================================================
# PIPELINE PRINCIPAL
# =============================================================================

def analyze_affective_states(
    csv_path: Union[str, Path],
    output_path: Union[str, Path],
    model_type: str = 'adults',
    fps: float = 30.0,
    config: Optional[AffectiveConfig] = None
) -> pd.DataFrame:
    """Analisa estados afetivo-cognitivos a partir de dados PyAFAR.
    
    Pipeline otimizado para vídeos de 30s-3min em contexto educacional.
    
    Args:
        csv_path: Caminho do CSV com dados PyAFAR.
        output_path: Caminho para salvar o CSV de resultados.
        model_type: Tipo de modelo PyAFAR ('adults' ou 'infants').
        fps: Frames por segundo do vídeo.
        config: Configuração customizada (None = usar padrão).
    
    Returns:
        DataFrame com estados detectados por janela temporal.
        Colunas: frame_start, frame_end, time_start, time_end,
                 frustration_score, confusion_score, engagement_score,
                 dominant_state.
    
    Raises:
        FileNotFoundError: Se csv_path não existir.
        ValueError: Se o CSV não contiver as colunas esperadas.
        
    Example:
        >>> df = analyze_affective_states(
        ...     "video_pyafar.csv",
        ...     "video_states.csv",
        ...     fps=30.0
        ... )
        >>> print(df['dominant_state'].value_counts())
    """
    logger.info("=" * 70)
    logger.info("AFFECTIVE DETECTOR v2.2 - Análise de Estados Afetivo-Cognitivos")
    logger.info("=" * 70)
    
    # Configuração
    if config is None:
        config = AffectiveConfig()
    
    # Carrega dados
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {csv_path}")
    
    df = pd.read_csv(csv_path)
    total_frames = len(df)
    duration_s = total_frames / fps
    
    logger.info("Vídeo: %d frames (%.1fs @ %.0ffps)", total_frames, duration_s, fps)
    logger.info("Modelo: %s", model_type)
    
    # Extrai AUs
    logger.info("Extraindo Action Units...")
    au4, au4_type = get_au_column(df, 4)
    au1, au1_type = get_au_column(df, 1)
    au2, au2_type = get_au_column(df, 2)
    au6, au6_type = get_au_column(df, 6)
    au12, au12_type = get_au_column(df, 12)
    
    logger.info("  AU4: %s | AU1: %s | AU2: %s | AU6: %s | AU12: %s",
                au4_type, au1_type, au2_type, au6_type, au12_type)
    
    # Calcula baselines
    baseline_frames = min(config.BASELINE_FRAMES, total_frames // 4)
    logger.info("Calculando baseline (%d frames = %.1fs)...",
                baseline_frames, baseline_frames / fps)
    
    baseline_au4 = calculate_baseline(au4, baseline_frames)
    baseline_au1 = calculate_baseline(au1, baseline_frames)
    baseline_au2 = calculate_baseline(au2, baseline_frames)
    baseline_au6 = calculate_baseline(au6, baseline_frames)
    baseline_au12 = calculate_baseline(au12, baseline_frames)
    
    logger.info("  AU4 baseline: mean=%.2f, std=%.2f",
                baseline_au4.mean, baseline_au4.std)
    
    # Processa janelas
    window_size = config.WINDOW_SIZE
    step = int(window_size * (1 - config.OVERLAP))
    
    logger.info("Processando janelas de %d frames (%.1fs), overlap %.0f%%...",
                window_size, window_size / fps, config.OVERLAP * 100)
    
    results: List[Dict] = []
    
    for start in range(0, total_frames - window_size + 1, step):
        end = min(start + window_size, total_frames)
        
        # Extrai features da janela
        feat_au4 = extract_window_features(
            au4[start:end], baseline_au4, au4_type, config.USE_BASELINE
        )
        feat_au1 = extract_window_features(
            au1[start:end], baseline_au1, au1_type, config.USE_BASELINE
        )
        feat_au2 = extract_window_features(
            au2[start:end], baseline_au2, au2_type, config.USE_BASELINE
        )
        feat_au6 = extract_window_features(
            au6[start:end], baseline_au6, au6_type, config.USE_BASELINE
        )
        feat_au12 = extract_window_features(
            au12[start:end], baseline_au12, au12_type, config.USE_BASELINE
        )
        
        # Calcula scores
        s_frust = calculate_frustration_score(feat_au4, feat_au6, feat_au12, config)
        s_conf = calculate_confusion_score(
            feat_au4, feat_au1, feat_au2, feat_au6, feat_au12, config
        )
        s_eng = calculate_engagement_score(
            feat_au6, feat_au12, feat_au1, feat_au2, feat_au4, config
        )
        
        # Determina estado dominante
        scores = {
            'frustration': s_frust,
            'confusion': s_conf,
            'engagement': s_eng
        }
        dominant = determine_dominant_state(scores, config.GLOBAL_THRESHOLD)
        
        results.append({
            'frame_start': start,
            'frame_end': end,
            'time_start': round(start / fps, 3),
            'time_end': round(end / fps, 3),
            'frustration_score': round(s_frust, 4),
            'confusion_score': round(s_conf, 4),
            'engagement_score': round(s_eng, 4),
            'dominant_state': dominant
        })
    
    # Cria DataFrame de resultados
    df_results = pd.DataFrame(results)
    
    # Salva resultados
    output_path = Path(output_path)
    df_results.to_csv(output_path, index=False)
    
    # Log de resumo
    logger.info("Análise concluída: %s", output_path)
    logger.info("Janelas analisadas: %d", len(df_results))
    
    logger.info("Distribuição de estados:")
    for state, count in df_results['dominant_state'].value_counts().items():
        pct = count / len(df_results) * 100
        duration = count * (window_size / fps) * (1 - config.OVERLAP)
        logger.info("  %s: %d janelas (%.1f%%) = %.1fs",
                    state.upper(), count, pct, duration)
    
    return df_results


# =============================================================================
# CLI
# =============================================================================

if __name__ == "__main__":
    import sys
    
    # Configurar logging para CLI
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )
    
    if len(sys.argv) < 3:
        print("Uso: python affective_detector.py <pyafar_csv> <output_csv> [fps]")
        print()
        print("Argumentos:")
        print("  pyafar_csv  Arquivo CSV gerado pelo PyAFAR")
        print("  output_csv  Arquivo de saída com estados detectados")
        print("  fps         Frames por segundo (default: 30.0)")
        sys.exit(1)
    
    fps = float(sys.argv[3]) if len(sys.argv) > 3 else 30.0
    
    analyze_affective_states(
        csv_path=sys.argv[1],
        output_path=sys.argv[2],
        fps=fps
    )
