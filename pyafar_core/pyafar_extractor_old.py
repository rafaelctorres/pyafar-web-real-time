"""
pyafar_extractor.py
Extrai Action Units usando PyAFAR (SEM FALLBACK - FORÇA O USO REAL)
"""

import cv2
import numpy as np
import pandas as pd
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

def extract_pyafar_real(video_path: str, output_csv: str) -> tuple:
    """
    Extrai Action Units usando PyAFAR REAL (sem dados fake).
    
    Args:
        video_path: Caminho do vídeo
        output_csv: Onde salvar o CSV com resultados
        
    Returns:
        (success: bool, message: str, df: pd.DataFrame or None)
    """
    
    try:
        logger.info(f"🔍 Importando PyAFAR...")
        from pyafar.au_detection import AUDetector
        from pyafar.face_detection import MediaPipeFaceDetector
        
        logger.info(f"📹 Abrindo vídeo: {video_path}")
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return False, "❌ Não conseguiu abrir vídeo", None
        
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        logger.info(f"✅ Vídeo aberto: {total_frames} frames")
        
        # Inicializar detectores
        logger.info(f"🤖 Inicializando detectores PyAFAR...")
        face_detector = MediaPipeFaceDetector()
        au_detector = AUDetector()
        
        results = []
        frame_idx = 0
        
        logger.info(f"⚙️  Processando frames...")
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            
            # Detectar faces
            faces = face_detector.detect(frame)
            
            if len(faces) > 0:
                # Usar primeira face detectada
                face = faces[0]
                
                # Extrair Action Units
                aus = au_detector.detect(frame, face)
                
                # Formatar resultado
                result = {
                    'Frame': frame_idx,
                }
                
                # Adicionar cada AU (occurrence e intensity)
                for au_num, au_data in aus.items():
                    if isinstance(au_data, dict):
                        result[f'Occ_au_{au_num}'] = au_data.get('occurrence', 0)
                        result[f'Int_au_{au_num}'] = au_data.get('intensity', 0)
                    else:
                        result[f'Occ_au_{au_num}'] = au_data
                
                # Head pose se disponível
                if hasattr(face, 'head_pose'):
                    result['Pitch'] = face.head_pose[0]
                    result['Yaw'] = face.head_pose[1]
                    result['Roll'] = face.head_pose[2]
                
                results.append(result)
            else:
                # Se nenhuma face detectada, preencher com zeros
                result = {'Frame': frame_idx}
                for au_num in range(1, 25):
                    result[f'Occ_au_{au_num}'] = 0
                    result[f'Int_au_{au_num}'] = 0
                result['Pitch'] = 0
                result['Yaw'] = 0
                result['Roll'] = 0
                results.append(result)
            
            frame_idx += 1
            if frame_idx % 30 == 0:
                logger.info(f"   ⏳ Frame {frame_idx}/{total_frames}")
        
        cap.release()
        
        if len(results) == 0:
            return False, "❌ Nenhum resultado de PyAFAR gerado", None
        
        # Criar DataFrame
        df = pd.DataFrame(results)
        
        # Preencher colunas faltantes com 0
        all_aus = [f'Occ_au_{i}' for i in range(1, 25)] + [f'Int_au_{i}' for i in range(1, 25)]
        for col in all_aus:
            if col not in df.columns:
                df[col] = 0
        
        # Garantir colunas de head pose
        for col in ['Pitch', 'Yaw', 'Roll']:
            if col not in df.columns:
                df[col] = 0
        
        # Salvar CSV
        df.to_csv(output_csv, index=False)
        logger.info(f"✅ CSV salvo: {output_csv}")
        
        return True, f"✅ PyAFAR extraiu com sucesso ({total_frames} frames)", df
    
    except ImportError as e:
        logger.error(f"❌ ERRO: PyAFAR não está instalado!")
        logger.error(f"   Instale com: pip install pyafar")
        return False, f"❌ PyAFAR não importado: {str(e)}", None
    
    except Exception as e:
        logger.error(f"❌ ERRO na extração: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return False, f"❌ Erro: {str(e)}", None


def extract_pyafar(video_path: str, output_csv: str = None) -> tuple:
    """
    Wrapper que FORÇA o uso de PyAFAR real.
    
    Args:
        video_path: Caminho do vídeo
        output_csv: Onde salvar (default: vídeo.csv)
        
    Returns:
        (success: bool, message: str)
    """
    
    if output_csv is None:
        output_csv = str(Path(video_path).stem) + "_pyafar.csv"
    
    success, msg, df = extract_pyafar_real(video_path, output_csv)
    
    return success, msg


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Uso: python pyafar_extractor.py <video_path> [output_csv]")
        sys.exit(1)
    
    video = sys.argv[1]
    output = sys.argv[2] if len(sys.argv) > 2 else None
    
    success, msg = extract_pyafar(video, output)
    print(msg)
    sys.exit(0 if success else 1)
