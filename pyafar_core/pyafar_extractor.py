"""
pyafar_extractor.py
Versão: ANACONDA LINK com suporte para Adults e Infants
CORRIGIDO: Assinaturas corretas para cada módulo
"""
import logging
import sys
import os
import pandas as pd
import traceback
from pathlib import Path

# Configuração de Logs
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==============================================================================
# 🔗 CONFIGURAÇÃO DE CAMINHO (LINK PARA O CONDA)
# ==============================================================================
CONDA_SITE_PACKAGES = r"C:\Users\rafae\.conda\envs\pyafar\Lib\site-packages"

try:
    if os.path.exists(CONDA_SITE_PACKAGES):
        sys.path.insert(0, CONDA_SITE_PACKAGES)
        logger.info(f"🔗 Caminho adicionado: {CONDA_SITE_PACKAGES}")
    else:
        logger.warning(f"⚠️ Caminho não encontrado: {CONDA_SITE_PACKAGES}")
    
    # Importa AMBOS os módulos
    from PyAFAR_GUI.adult_afar import adult_afar
    from PyAFAR_GUI.infant_afar import infant_afar
    logger.info("✅ PyAFAR Nativo (Adult + Infant) carregado com sucesso.")
    
except ImportError as e:
    logger.error("❌ ERRO CRÍTICO: Não foi possível carregar o PyAFAR do Conda.")
    logger.error(f"Erro: {e}")

# ==============================================================================
# DEFINIÇÃO DAS AUs POR MODELO
# ==============================================================================

# AUs para ADULTS
ADULT_OCC_AUS = ["au_1", "au_2", "au_4", "au_6", "au_7", "au_10", "au_12", "au_14", "au_15", "au_17", "au_23", "au_24"]
ADULT_INT_AUS = ["au_6", "au_10", "au_12", "au_14", "au_17"]

# AUs para INFANTS (baseado no código-fonte)
INFANT_OCC_AUS = ["au_1", "au_2", "au_3", "au_4", "au_6", "au_9", "au_12", "au_20", "au_28"]
INFANT_INT_AUS = []  # Não há intensidades em infants


def extract_pyafar_real(video_path, output_csv, model='adults'):
    """Extração PyAFAR - usa módulo específico para adults ou infants"""
    try:
        if model == 'adults' and 'adult_afar' not in globals():
            return False, "Módulo adult_afar não carregado.", None
        if model == 'infants' and 'infant_afar' not in globals():
            return False, "Módulo infant_afar não carregado.", None
        
        logger.info(f"🚀 Iniciando Pipeline Nativo (Conda) para: {video_path} [Modelo: {model}]")
        
        # Parâmetros comuns
        filename = video_path
        GPU = False
        max_frames = 5000
        
        # EXECUÇÃO COM ASSINATURA CORRETA
        if model == 'infants':
            logger.info(f"📊 Usando INFANT AUs: {INFANT_OCC_AUS}")
            
            # infant_afar(filename, AUs, GPU, max_frames)
            result_dict = infant_afar(
                filename=filename,
                AUs=INFANT_OCC_AUS,
                GPU=GPU,
                max_frames=max_frames
            )
            
        else:  # adults
            batch_size = 15
            PID = False
            
            logger.info(f"📊 Usando ADULT AUs (Occ): {ADULT_OCC_AUS}")
            logger.info(f"📊 Usando ADULT AUs (Int): {ADULT_INT_AUS}")
            
            # adult_afar(filename, AUs, GPU, max_frames, AU_Int, batch_size, PID)
            result_dict = adult_afar(
                filename=filename,
                AUs=ADULT_OCC_AUS,
                GPU=GPU,
                max_frames=max_frames,
                AU_Int=ADULT_INT_AUS,
                batch_size=batch_size,
                PID=PID
            )
        
        if not result_dict or "Frame" not in result_dict:
            return False, "O PyAFAR rodou mas retornou dados vazios.", None
        
        # Converter para DataFrame
        df = pd.DataFrame.from_dict(result_dict)
        
        # Log das colunas AU geradas
        au_cols = [c for c in df.columns if c.startswith('Occ_') or c.startswith('Int_')]
        logger.info(f"📋 AUs detectadas: {au_cols}")
        logger.info(f"📋 Total de frames processados: {len(df)}")
        
        # Salvar CSV
        df.to_csv(output_csv, index=False)
        logger.info(f"✅ CSV Nativo Gerado: {output_csv}")
        
        return True, f"Processamento nativo concluído ({model}).", df
        
    except Exception as e:
        logger.error("❌ Erro durante execução do PyAFAR Nativo:")
        logger.error(traceback.format_exc())
        return False, f"Erro interno: {str(e)}", None


def extract_pyafar(video_path, output_csv=None, model='adults'):
    """
    Wrapper principal - suporta adults e infants
    
    Args:
        video_path: Caminho do vídeo
        output_csv: Caminho do CSV de saída
        model: 'adults' ou 'infants'
    """
    if output_csv is None:
        output_csv = str(Path(video_path).stem) + "_pyafar.csv"
    
    if model not in ['adults', 'infants']:
        return False, f"Modelo inválido: {model}. Use 'adults' ou 'infants'."
    
    success, msg, df = extract_pyafar_real(video_path, output_csv, model=model)
    return success, msg


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python pyafar_extractor.py <video> [model]")
        print("  model: 'adults' (padrão) ou 'infants'")
        sys.exit(1)
    
    video = sys.argv[1]
    model = sys.argv[2] if len(sys.argv) > 2 else 'adults'
    
    s, m = extract_pyafar(video, model=model)
    print(m)
