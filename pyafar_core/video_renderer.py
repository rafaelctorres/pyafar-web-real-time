"""
video_renderer.py
Renderização adaptativa: Adults (5x4) ou Infants (4x3)
CORRIGIDO: Proteção contra índices fora do range
"""
import cv2
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvas
import logging
import traceback
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ============================================================================
# FUNÇÕES DE PLOTAGEM
# ============================================================================

def make_plot_image_single(x, y, title="", ylims=None, figsize=(4,2), current_x_limit=None):
    """Renderiza um gráfico único"""
    fig, ax = plt.subplots(figsize=figsize)
    
    if current_x_limit is not None:
        # Encontra índice do frame atual
        data_limit_idx = np.searchsorted(x, current_x_limit, side='right')
        data_limit_idx = min(data_limit_idx, len(x))  # ✅ PROTEÇÃO
    else:
        data_limit_idx = len(x)
    
    ax.plot(x[:data_limit_idx], y[:data_limit_idx], linewidth=1.5, color='tab:purple')
    ax.set_title(title, fontsize=9)
    ax.set_xlim(x.min(), x.max())
    if ylims: 
        ax.set_ylim(ylims)
    ax.tick_params(axis='both', which='major', labelsize=8)
    ax.grid(True, linewidth=0.3, alpha=0.6)
    
    canvas = FigureCanvas(fig)
    canvas.draw()
    w, h = canvas.get_width_height()
    img = np.frombuffer(canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    plt.close(fig)
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)


def make_plot_image_multi(x, ys, labels=None, ylims=None, figsize=(4,2), current_x_limit=None):
    """Renderiza múltiplas linhas no mesmo gráfico"""
    fig, ax = plt.subplots(figsize=figsize)
    
    if current_x_limit is not None:
        data_limit_idx = np.searchsorted(x, current_x_limit, side='right')
        data_limit_idx = min(data_limit_idx, len(x))  # ✅ PROTEÇÃO
    else:
        data_limit_idx = len(x)
    
    for i, y in enumerate(ys):
        label = labels[i] if labels else None
        ax.plot(x[:data_limit_idx], y[:data_limit_idx], label=label, linewidth=1.5)
    
    if labels and len(labels) > 1:
        ax.legend(fontsize=8, loc='upper right')
    
    ax.set_xlim(x.min(), x.max())
    if ylims: 
        ax.set_ylim(ylims)
    ax.tick_params(axis='both', which='major', labelsize=8)
    ax.grid(True, linewidth=0.3, alpha=0.6)
    
    canvas = FigureCanvas(fig)
    canvas.draw()
    w, h = canvas.get_width_height()
    img = np.frombuffer(canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    plt.close(fig)
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)


# ============================================================================
# RENDERIZAÇÃO ADULTS
# ============================================================================

def render_video_adults(video_path, csv_path, output_path, states_csv_path=None):
    """
    Renderização para ADULTS - 5 linhas x 4 colunas
    """
    try:
        logger.info(f"Renderizando (ADULTS): {video_path}")
        
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened(): 
            return False, "Erro ao abrir vídeo"
        
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames_video = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        df = pd.read_csv(csv_path)
        total_frames_csv = len(df)
        
        # ✅ CORREÇÃO: Usa o mínimo entre vídeo e CSV
        total_frames = min(total_frames_video, total_frames_csv)
        logger.info(f"📹 Vídeo: {total_frames_video} frames")
        logger.info(f"📊 CSV: {total_frames_csv} linhas")
        logger.info(f"✂️ Renderizando: {total_frames} frames")
        
        frames_full = df['Frame'].to_numpy() if 'Frame' in df.columns else np.arange(len(df))
        
        VIDEO_H = 720
        scale = VIDEO_H / height
        VIDEO_W_ACTUAL = int(width * scale)
        PLOT_W = 1024
        
        ROWS = 5
        COLS = 4
        
        # Definições de AUs
        INT_AUS = ["Int_au_6", "Int_au_10", "Int_au_12", "Int_au_14", "Int_au_17"]
        OCC_AUS = ["Occ_au_1", "Occ_au_2", "Occ_au_4", "Occ_au_6", "Occ_au_7", 
                   "Occ_au_10", "Occ_au_12", "Occ_au_14", "Occ_au_15", "Occ_au_17", 
                   "Occ_au_23", "Occ_au_24"]
        OTHER = ["Mouth Aspect Ratio", "Eye Aspect Ratio"]
        
        PLOT_ORDER = [
            "Int_au_6", "Int_au_10", "Int_au_12", "Int_au_14",
            "Int_au_17", "Occ_au_1", "Occ_au_2", "Occ_au_4",
            "Occ_au_6", "Occ_au_7", "Occ_au_10", "Occ_au_12",
            "Occ_au_14", "Occ_au_15", "Occ_au_17", "Occ_au_23",
            "Occ_au_24", "Mouth Aspect Ratio", "Eye Aspect Ratio", "PitchYawRoll"
        ]
        
        # Filtra apenas as que existem no CSV
        au_cols = [col for col in PLOT_ORDER if col in df.columns or col == "PitchYawRoll"]
        au_cols = au_cols[:20]  # Limita a 20
        
        logger.info(f"Colunas para plotagem: {au_cols}")
        
        # Calcula dimensões das células
        cell_w_base = PLOT_W // COLS
        cell_h_base = VIDEO_H // ROWS
        
        cell_widths = [cell_w_base + (1 if i < (PLOT_W % COLS) else 0) for i in range(COLS)]
        cell_heights = [cell_h_base + (1 if i < (VIDEO_H % ROWS) else 0) for i in range(ROWS)]
        
        # VideoWriter
        out = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*'mp4v'), fps, 
                             (VIDEO_W_ACTUAL + PLOT_W, VIDEO_H))
        
        frame_idx = 0
        
        while frame_idx < total_frames:  # ✅ LIMITE EXPLÍCITO
            ret, frame = cap.read()
            if not ret:
                logger.warning(f"⚠️ Vídeo terminou em frame {frame_idx}")
                break
            
            # ✅ PROTEÇÃO: Verifica se ainda há dados
            if frame_idx >= total_frames_csv:
                logger.warning(f"⚠️ CSV terminou em {total_frames_csv}, mas vídeo continua")
                break
            
            frame_resized = cv2.resize(frame, (VIDEO_W_ACTUAL, VIDEO_H))
            
            # ✅ SEGURO: frame_idx garantidamente < total_frames_csv
            x_current = frames_full[frame_idx]
            
            # Renderiza plots
            rendered_plots = []
            plot_col_idx = 0
            
            for r in range(ROWS):
                current_cell_h = cell_heights[r]
                
                for c in range(COLS):
                    current_cell_w = cell_widths[c]
                    
                    if plot_col_idx >= len(au_cols):
                        img = np.ones((current_cell_h, current_cell_w, 3), dtype=np.uint8) * 255
                    else:
                        col = au_cols[plot_col_idx]
                        
                        if col == "PitchYawRoll":
                            # Gráfico múltiplo
                            pitch = df['Pitch'].to_numpy()[:total_frames_csv]
                            yaw = df['Yaw'].to_numpy()[:total_frames_csv]
                            roll = df['Roll'].to_numpy()[:total_frames_csv]
                            
                            img = make_plot_image_multi(
                                frames_full[:total_frames_csv],
                                [pitch, yaw, roll],
                                labels=['Pitch', 'Yaw', 'Roll'],
                                ylims=(-90, 90),
                                figsize=(current_cell_w//100, current_cell_h//100),
                                current_x_limit=x_current
                            )
                        else:
                            # Gráfico único
                            y = df[col].to_numpy()[:total_frames_csv]
                            ylims = (-0.25, 5.25) if col.startswith('Int') else (-0.05, 1.05)
                            
                            img = make_plot_image_single(
                                frames_full[:total_frames_csv],
                                y,
                                col,
                                ylims,
                                (current_cell_w//100, current_cell_h//100),
                                x_current
                            )
                        
                        img = cv2.resize(img, (current_cell_w, current_cell_h))
                    
                    rendered_plots.append(img)
                    plot_col_idx += 1
            
            # Combina
            rows_imgs = [np.hstack(rendered_plots[r*COLS:(r+1)*COLS]) for r in range(ROWS)]
            combined = np.hstack([frame_resized, np.vstack(rows_imgs)])
            out.write(combined)
            
            frame_idx += 1
            
            if frame_idx % 30 == 0:
                logger.info(f"Frame {frame_idx}/{total_frames}")
        
        cap.release()
        out.release()
        plt.close('all')
        
        logger.info(f"✅ Renderização concluída: {frame_idx} frames processados")
        return True, f"Sucesso - {frame_idx} frames"
        
    except Exception as e:
        logger.error(f"Erro na renderização: {e}")
        logger.error(traceback.format_exc())
        return False, str(e)


# ============================================================================
# RENDERIZAÇÃO INFANTS (simplificada)
# ============================================================================

def render_video_infants(video_path, csv_path, output_path, states_csv_path=None):
    """
    Renderização para INFANTS - 4 linhas x 3 colunas
    """
    # Implementação similar com ROWS=4, COLS=3
    # Por enquanto, redireciona para adults
    logger.info("⚠️ Renderização de infants usando layout adults temporariamente")
    return render_video_adults(video_path, csv_path, output_path, states_csv_path)


# ============================================================================
# WRAPPER PRINCIPAL
# ============================================================================

def render_video(video_path, csv_path, output_path, model='adults', states_csv_path=None):
    """
    Wrapper principal - escolhe renderização adequada
    """
    if model == 'infants':
        return render_video_infants(video_path, csv_path, output_path, states_csv_path)
    else:
        return render_video_adults(video_path, csv_path, output_path, states_csv_path)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 4:
        print("Uso: python video_renderer.py <video> <csv> <output> [model]")
        sys.exit(1)
    
    model = sys.argv[4] if len(sys.argv) > 4 else 'adults'
    success, msg = render_video(sys.argv[1], sys.argv[2], sys.argv[3], model=model)
    print(msg)
