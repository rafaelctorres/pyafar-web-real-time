"""
affective_detector.py v2.1
OTIMIZADO PARA:
- Vídeos de 30 segundos a 3 minutos
- Contexto educacional (não emoções básicas)
- Baseline individual automático
- Limite PyAFAR: 5000 frames
"""

import pandas as pd
import numpy as np
from scipy.signal import find_peaks
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AffectiveConfig:
    """Configuração otimizada para vídeos educacionais de 30s+"""
    
    # Janela temporal
    WINDOW_SIZE = 30        # 1s @ 30fps
    OVERLAP = 0.5           # 50% overlap
    
    # NOVO: Baseline automático
    BASELINE_FRAMES = 90    # Primeiros 3s como baseline (neutro)
    USE_BASELINE = True     # Ativa normalização por baseline
    
    # Frustração (ajustado para baseline)
    FRUST_OCC_DEVIATION = 2.0   # Desvio de +2.0 do baseline
    FRUST_OCC_ACT = 0.5         # 50% dos frames
    FRUST_VAR_MAX = 3.0         # Permite variação moderada
    FRUST_POS_MAX = 0.5
    
    # Confusão (requer padrão claro)
    CONF_OCC_DEVIATION_MIN = 1.0  # Desvio mínimo do baseline
    CONF_OCC_DEVIATION_MAX = 3.0  # Não muito alto (senão frustração)
    CONF_VAR_MIN = 1.5
    CONF_PEAKS_MIN = 2
    CONF_AU12_DEVIATION = 0.5     # AU1+AU2 acima do baseline
    
    # Engajamento
    ENG_POS_MEAN = 0.8
    ENG_POS_ACT = 0.3
    ENG_ATT_DEVIATION = 0.3  # AU1+AU2 levemente acima baseline
    
    # Limiar global
    GLOBAL_THRESHOLD = 0.3
    
    # Pesos
    W_FRUST = {'dev': 1.2, 'act': 0.6, 'pos': 0.4}
    W_CONF = {'dev': 0.7, 'var': 0.8, 'peaks': 0.5, 'au12': 0.3, 'pos': 0.3}
    W_ENG = {'pos': 1.0, 'att': 0.4, 'au4': 0.4}


def get_au_column(df, au_num, prefer_intensity=True):
    """Retorna AU apropriada"""
    int_col = f'Int_au_{au_num}'
    occ_col = f'Occ_au_{au_num}'
    
    if prefer_intensity and int_col in df.columns:
        return df[int_col].values, 'int'
    elif occ_col in df.columns:
        return df[occ_col].values * 5.0, 'occ_converted'
    else:
        return np.zeros(len(df)), 'missing'


def calculate_baseline(au_data, n_frames):
    """
    Calcula baseline individual nos primeiros N frames
    
    PREMISSA: Primeiros 3-5s do vídeo = expressão neutra/relaxada
    """
    if len(au_data) < n_frames:
        n_frames = max(len(au_data) // 4, 10)  # Fallback: 25% ou mínimo 10
    
    baseline = {
        'mean': np.mean(au_data[:n_frames]),
        'std': np.std(au_data[:n_frames]),
        'median': np.median(au_data[:n_frames])
    }
    
    return baseline


def extract_window_features(au_data, au_baseline, au_type, use_baseline=True):
    """
    Extrai features com normalização por baseline individual
    
    Returns:
        dict com μ, deviation, σ², α, n_peaks
    """
    mu = np.mean(au_data)
    var = np.var(au_data)
    
    # NOVO: Desvio do baseline individual
    if use_baseline:
        deviation = mu - au_baseline['mean']
    else:
        deviation = mu
    
    # Proporção de ativação
    threshold = 1.0 if au_type == 'int' else 3.0
    alpha = np.sum(au_data > threshold) / len(au_data)
    
    # Picos
    peaks, _ = find_peaks(au_data, height=threshold, distance=3)
    n_peaks = len(peaks)
    
    return {
        'mu': mu,
        'deviation': deviation,  # NOVO
        'var': var,
        'alpha': alpha,
        'n_peaks': n_peaks
    }


def calculate_frustration_score(features_au4, features_au6, features_au12, config):
    """
    Frustração: AU4 AUMENTA significativamente em relação ao baseline
    """
    dev4 = features_au4['deviation']
    
    # Requisito: AU4 aumentou bastante
    if dev4 < config.FRUST_OCC_DEVIATION:
        return 0
    
    # Score baseado em DESVIO, não valor absoluto
    score = (
        config.W_FRUST['dev'] * (dev4 / 5.0) +
        config.W_FRUST['act'] * features_au4['alpha']
    )
    
    # Penaliza sorriso
    score -= config.W_FRUST['pos'] * (
        (features_au6['mu'] + features_au12['mu']) / 10.0
    )
    
    # Penaliza variância excessiva
    if features_au4['var'] > config.FRUST_VAR_MAX:
        score *= 0.7
    
    return max(0, score)


def calculate_confusion_score(features_au4, features_au1, features_au2,
                               features_au6, features_au12, config):
    """
    Confusão: AU4 aumenta moderadamente + AU1/AU2 aumentam + alta variância
    """
    dev4 = features_au4['deviation']
    dev12 = features_au1['deviation'] + features_au2['deviation']
    var4 = features_au4['var']
    n_peaks = features_au4['n_peaks']
    
    # Regra 1: AU4 na faixa moderada de aumento
    if dev4 < config.CONF_OCC_DEVIATION_MIN or dev4 > config.CONF_OCC_DEVIATION_MAX:
        return 0
    
    # Regra 2: OBRIGATÓRIO - Variância alta
    if var4 < config.CONF_VAR_MIN:
        return 0
    
    # Regra 3: OBRIGATÓRIO - Picos múltiplos
    if n_peaks < config.CONF_PEAKS_MIN:
        return 0
    
    # Score
    score = (
        config.W_CONF['dev'] * (dev4 / 5.0) +
        config.W_CONF['var'] * min(var4 / 3.0, 1.0) +
        config.W_CONF['peaks'] * min(n_peaks / 6.0, 1.0) +
        config.W_CONF['au12'] * max(dev12 / 5.0, 0)  # Só se aumentou
    )
    
    # Penaliza sorriso
    score -= config.W_CONF['pos'] * (
        (features_au6['mu'] + features_au12['mu']) / 10.0
    )
    
    return max(0, score)


def calculate_engagement_score(features_au6, features_au12,
                                features_au1, features_au2, features_au4, config):
    """Engajamento: sorriso OU atenção aumentada"""
    
    # Engajamento emocional (sorriso)
    pos_component = config.W_ENG['pos'] * (
        (features_au6['mu'] + features_au12['mu']) / 10.0
    )
    
    # Engajamento atencional (AU1+AU2 levemente elevados, não muito)
    dev12 = features_au1['deviation'] + features_au2['deviation']
    if 0 < dev12 < config.ENG_ATT_DEVIATION * 10:  # Leve aumento
        att_component = config.W_ENG['att'] * (dev12 / 10.0)
    else:
        att_component = 0
    
    # Penaliza AU4 alto (contradiz engajamento)
    neg_component = config.W_ENG['au4'] * max(features_au4['deviation'] / 5.0, 0)
    
    score = max(0, pos_component + att_component - neg_component)
    
    return score


def analyze_affective_states(csv_path, output_path, model_type='adults', fps=30):
    """
    Pipeline otimizado para vídeos de 30s-3min em contexto educacional
    """
    logger.info("=" * 70)
    logger.info("AFFECTIVE DETECTOR v2.1 - Otimizado para Vídeos Educacionais")
    logger.info("=" * 70)
    
    df = pd.read_csv(csv_path)
    total_frames = len(df)
    duration_s = total_frames / fps
    
    logger.info(f"📊 Vídeo: {total_frames} frames ({duration_s:.1f}s @ {fps}fps)")
    
    config = AffectiveConfig()
    
    # Extrai AUs
    logger.info("\n🎭 MAPEAMENTO DE AUs:")
    au4, au4_type = get_au_column(df, 4)
    au1, au1_type = get_au_column(df, 1)
    au2, au2_type = get_au_column(df, 2)
    au6, au6_type = get_au_column(df, 6)
    au12, au12_type = get_au_column(df, 12)
    
    for num, typ in [(4, au4_type), (1, au1_type), (2, au2_type), 
                     (6, au6_type), (12, au12_type)]:
        logger.info(f"  AU{num}: {typ}")
    
    # NOVO: Calcula baseline individual
    baseline_frames = min(config.BASELINE_FRAMES, total_frames // 4)
    
    logger.info(f"\n📏 BASELINE INDIVIDUAL (primeiros {baseline_frames} frames = {baseline_frames/fps:.1f}s):")
    
    baseline_au4 = calculate_baseline(au4, baseline_frames)
    baseline_au1 = calculate_baseline(au1, baseline_frames)
    baseline_au2 = calculate_baseline(au2, baseline_frames)
    baseline_au6 = calculate_baseline(au6, baseline_frames)
    baseline_au12 = calculate_baseline(au12, baseline_frames)
    
    logger.info(f"  AU4: μ={baseline_au4['mean']:.2f}, σ={baseline_au4['std']:.2f}")
    logger.info(f"  AU1: μ={baseline_au1['mean']:.2f}, σ={baseline_au1['std']:.2f}")
    logger.info(f"  AU2: μ={baseline_au2['mean']:.2f}, σ={baseline_au2['std']:.2f}")
    
    # Processa janelas
    window_size = config.WINDOW_SIZE
    step = int(window_size * (1 - config.OVERLAP))
    
    results = []
    
    logger.info(f"\n🔬 JANELAS: {window_size} frames (~{window_size/fps:.1f}s), overlap {config.OVERLAP*100:.0f}%")
    
    for start in range(0, total_frames - window_size + 1, step):
        end = min(start + window_size, total_frames)
        
        # Features com baseline
        feat_au4 = extract_window_features(au4[start:end], baseline_au4, au4_type, 
                                           config.USE_BASELINE)
        feat_au1 = extract_window_features(au1[start:end], baseline_au1, au1_type, 
                                           config.USE_BASELINE)
        feat_au2 = extract_window_features(au2[start:end], baseline_au2, au2_type, 
                                           config.USE_BASELINE)
        feat_au6 = extract_window_features(au6[start:end], baseline_au6, au6_type, 
                                           config.USE_BASELINE)
        feat_au12 = extract_window_features(au12[start:end], baseline_au12, au12_type, 
                                            config.USE_BASELINE)
        
        # Scores
        s_frust = calculate_frustration_score(feat_au4, feat_au6, feat_au12, config)
        s_conf = calculate_confusion_score(feat_au4, feat_au1, feat_au2,
                                           feat_au6, feat_au12, config)
        s_eng = calculate_engagement_score(feat_au6, feat_au12, feat_au1,
                                           feat_au2, feat_au4, config)
        
        # Estado dominante
        scores = {'frustration': s_frust, 'confusion': s_conf, 'engagement': s_eng}
        
        if max(scores.values()) < config.GLOBAL_THRESHOLD:
            dominant = 'neutral'
        else:
            dominant = max(scores, key=scores.get)
        
        results.append({
            'frame_start': start,
            'frame_end': end,
            'time_start': start / fps,
            'time_end': end / fps,
            'frustration_score': s_frust,
            'confusion_score': s_conf,
            'engagement_score': s_eng,
            'dominant_state': dominant
        })
    
    df_results = pd.DataFrame(results)
    df_results.to_csv(output_path, index=False)
    
    logger.info(f"\n✅ ANÁLISE CONCLUÍDA: {output_path}")
    logger.info(f"📊 Janelas analisadas: {len(df_results)}")
    
    logger.info("\n📈 DISTRIBUIÇÃO DE ESTADOS:")
    for state, count in df_results['dominant_state'].value_counts().items():
        pct = count / len(df_results) * 100
        duration = count * (window_size / fps) * (1 - config.OVERLAP)
        logger.info(f"  {state.upper():12s}: {count:2d} janelas ({pct:5.1f}%) ≈ {duration:.1f}s")
    
    return df_results


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 3:
        print("Uso: python affective_detector.py <pyafar_csv> <output_csv> [fps]")
        sys.exit(1)
    
    analyze_affective_states(sys.argv[1], sys.argv[2],
                            fps=float(sys.argv[3]) if len(sys.argv) > 3 else 30.0)
