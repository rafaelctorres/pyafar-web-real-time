"""
video_renderer.py
Correção: Prioriza colunas com dados (Ocorrência) na plotagem.
"""
import cv2
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg as FigureCanvas
import logging
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

VIDEO_W = 640
PLOT_W = 1024
ROWS = 5
COLS = 4

def make_plot_image_single(x, y, title="", ylims=None, figsize=(4,2), current_x_limit=None):
    fig, ax = plt.subplots(figsize=figsize)
    if current_x_limit is not None:
        data_limit_idx = len(x[x <= current_x_limit])
    else:
        data_limit_idx = len(x)
    
    ax.plot(x[:data_limit_idx], y[:data_limit_idx], linewidth=1.5, color='tab:purple')
    ax.set_title(title, fontsize=9)
    ax.set_xlim(x.min(), x.max())
    if ylims: ax.set_ylim(ylims)
    
    ax.tick_params(axis='both', which='major', labelsize=8)
    ax.grid(True, linewidth=0.3, alpha=0.6)
    
    canvas = FigureCanvas(fig)
    canvas.draw()
    w, h = canvas.get_width_height()
    img = np.frombuffer(canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    plt.close(fig)
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)

def render_video(video_path, csv_path, output_path):
    try:
        logger.info(f"Renderizando: {video_path}")
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened(): return False, "Erro abrir vídeo"
        
        fps = cap.get(cv2.CAP_PROP_FPS)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        df = pd.read_csv(csv_path)
        frames_full = df['Frame'].to_numpy() if 'Frame' in df.columns else np.arange(len(df))
        
        VIDEO_H = 720
        scale = VIDEO_H / height
        VIDEO_W_ACTUAL = int(width * scale)
        
        # --- CORREÇÃO DE SELEÇÃO DE COLUNAS ---
        # Filtra apenas colunas que realmente existem no PyAFAR (AUs suportadas)
        # E garante que Occurência apareça
        valid_occ = [f"Occ_au_{i}" for i in [1, 2, 4, 6, 7, 10, 12, 14, 15, 17, 23, 24]]
        valid_int = [f"Int_au_{i}" for i in [6, 10, 12, 14, 17]]
        
        # Seleciona apenas as que estão no CSV
        present_occ = [c for c in valid_occ if c in df.columns]
        present_int = [c for c in valid_int if c in df.columns]
        
        # Combina: Primeiro Intensidade (mais ricas), depois Ocorrência
        au_cols = present_int + present_occ
        au_cols = au_cols[:20] # Limita a 20 plots
        
        logger.info(f"Colunas para plot: {au_cols}")

        cell_w_base = PLOT_W // COLS
        cell_h_base = VIDEO_H // ROWS
        cell_widths = [cell_w_base + (1 if i < PLOT_W % COLS else 0) for i in range(COLS)]
        cell_heights = [cell_h_base + (1 if i < VIDEO_H % ROWS else 0) for i in range(ROWS)]
        
        out = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*'mp4v'), fps, (VIDEO_W_ACTUAL + PLOT_W, VIDEO_H))
        
        frame_idx = 0
        while True:
            ret, frame = cap.read()
            if not ret: break
            
            frame_resized = cv2.resize(frame, (VIDEO_W_ACTUAL, VIDEO_H))
            x_current = frames_full[frame_idx]
            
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
                        y = df[col].to_numpy()
                        ylims = (-0.25, 5.25) if col.startswith('Int_') else (-0.05, 1.05)
                        
                        img = make_plot_image_single(frames_full, y, col, ylims, (current_cell_w/100, current_cell_h/100), x_current)
                    
                    img = cv2.resize(img, (current_cell_w, current_cell_h))
                    rendered_plots.append(img)
                    plot_col_idx += 1
            
            rows_imgs = [np.hstack(rendered_plots[r*COLS:(r+1)*COLS]) for r in range(ROWS)]
            combined = np.hstack((frame_resized, np.vstack(rows_imgs)))
            out.write(combined)
            
            frame_idx += 1
            if frame_idx % 30 == 0: logger.info(f"Frame {frame_idx}/{total_frames}")
        
        cap.release(); out.release(); plt.close('all')
        return True, "Sucesso"
    
    except Exception as e:
        logger.error(traceback.format_exc())
        return False, str(e)

if __name__ == "__main__":
    import sys
    success, msg = render_video(sys.argv[1], sys.argv[2], sys.argv[3])
    print(msg)