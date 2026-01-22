"""
pyafar_extractor.py
Versão: ANACONDA LINK
Descrição: Wrapper que utiliza a instalação oficial do PyAFAR no ambiente Conda.
Caminho Base: C:\\Users\\rafae\\.conda\\envs\\pyafar\\Lib\\site-packages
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
# Apontamos para a pasta 'site-packages', que é o pai de 'PyAFAR_GUI'
# Isso permite que o Python faça: from PyAFAR_GUI.adult_afar import ...
CONDA_SITE_PACKAGES = r"C:\Users\rafae\.conda\envs\pyafar\Lib\site-packages"

try:
    if os.path.exists(CONDA_SITE_PACKAGES):
        # Adiciona o site-packages do Conda ao topo da lista de busca do Python
        sys.path.insert(0, CONDA_SITE_PACKAGES)
        logger.info(f"🔗 Caminho adicionado: {CONDA_SITE_PACKAGES}")
    else:
        logger.warning(f"⚠️ Caminho não encontrado: {CONDA_SITE_PACKAGES}")

    # Tenta importar usando o caminho adicionado
    from PyAFAR_GUI.adult_afar import adult_afar
    logger.info("✅ PyAFAR Nativo (Instalação Conda) carregado com sucesso.")

except ImportError as e:
    logger.error("❌ ERRO CRÍTICO: Não foi possível carregar o PyAFAR do Conda.")
    logger.error(f"Erro: {e}")
    logger.error("Verifique se o caminho está 100% correto e se o ambiente 'pyafar' tem dlib instalado.")

# Definição das AUs (Strings exatas que o script original usa)
ADULT_OCC_AUS = ["au_1", "au_2", "au_4", "au_6", "au_7", "au_10", "au_12", "au_14", "au_15", "au_17", "au_23", "au_24"]
ADULT_INT_AUS = ["au_6", "au_10", "au_12", "au_14", "au_17"]

def extract_pyafar_real(video_path, output_csv):
    try:
        # Verifica se a função existe antes de começar
        if 'adult_afar' not in globals():
            return False, "A biblioteca PyAFAR falhou ao carregar. Verifique os logs.", None

        logger.info(f"🚀 Iniciando Pipeline Nativo (Conda) para: {video_path}")
        
        # --- PARÂMETROS NATIVOS ---
        # Mapeando para: adult_afar(filename, AUs, GPU, max_frames, AU_Int, batch_size, PID)
        
        filename = video_path
        AUs = ADULT_OCC_AUS
        GPU = False  # Mantenha False para evitar conflitos de DLL da NVIDIA no servidor Web
        max_frames = 5000 
        AU_Int = ADULT_INT_AUS
        batch_size = 15
        PID = False # Desativa tracking (FaceNet) para evitar erros de versão do Keras
        
        # --- EXECUÇÃO ---
        # Chama a função original instalada no seu Conda
        result_dict = adult_afar(filename, AUs, GPU, max_frames, AU_Int, batch_size, PID)
        
        if not result_dict or "Frame" not in result_dict:
            return False, "O PyAFAR rodou mas retornou dados vazios.", None
            
        # Converter para DataFrame
        df = pd.DataFrame.from_dict(result_dict)
        
        # Salvar CSV
        df.to_csv(output_csv, index=False)
        logger.info(f"✅ CSV Nativo Gerado: {output_csv}")
        
        return True, "Processamento nativo concluído.", df

    except Exception as e:
        logger.error("❌ Erro durante execução do PyAFAR Nativo:")
        logger.error(traceback.format_exc())
        return False, f"Erro interno: {str(e)}", None

def extract_pyafar(video_path, output_csv=None):
    if output_csv is None:
        output_csv = str(Path(video_path).stem) + "_pyafar.csv"
    success, msg, df = extract_pyafar_real(video_path, output_csv)
    return success, msg

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python pyafar_extractor.py <video_path>")
        sys.exit(1)
    s, m = extract_pyafar(sys.argv[1])
    print(m)