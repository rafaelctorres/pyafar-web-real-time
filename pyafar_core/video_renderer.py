"""
video_renderer.py
Renderização adaptativa: Adults (5x4) ou Infants (4x3)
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

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def make_plot_image_single(x, y, title="", ylims=None, figsize=(4,2), current_x_limit=None):
    """Renderiza um gráfico único"""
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

def make_plot_image_multi(x, ys, labels=None, ylims=None, figsize=(4,2), current_x_limit=None):
    """Renderiza múltiplas linhas no mesmo gráfico (para Pitch/Yaw/Roll)"""
    fig, ax = plt.subplots(figsize=figsize)
    
    if current_x_limit is not None:
        data_limit_idx = len(x[x <= current_x_limit])
    else:
        data_limit_idx = len(x)
    
    for i, y in enumerate(ys):
        label = labels[i] if labels else None
        ax.plot(x[:data_limit_idx], y[:data_limit_idx], label=label, linewidth=1.5)
    
    if labels and len(labels) > 1:
        ax.legend(fontsize=8, loc='upper right')
    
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

def render_video_adults(video_path, csv_path, output_path):
    """Renderização para ADULTS - 5 linhas x 4 colunas"""
    try:
        logger.info(f"Renderizando (ADULTS): {video_path}")
        
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened(): 
            return False, "Erro ao abrir vídeo"
        
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        df = pd.read_csv(csv_path)
        frames_full = df['Frame'].to_numpy() if 'Frame' in df.columns else np.arange(len(df))
        
        VIDEO_W = 640
        VIDEO_H = 720
        PLOT_W = 1024
        
        ROWS = 5
        COLS = 4
        
        # CORRIGIDO: Define AUs e outros dados conforme algoritmo base
        INT_AUS = ["Int_au_6", "Int_au_10", "Int_au_12", "Int_au_14", "Int_au_17"]
        OCC_AUS = ["Occ_au_1", "Occ_au_2", "Occ_au_4", "Occ_au_6", "Occ_au_7", 
                   "Occ_au_10", "Occ_au_12", "Occ_au_14", "Occ_au_15", "Occ_au_17", 
                   "Occ_au_23", "Occ_au_24"]
        OTHER = ["Mouth Aspect Ratio", "Eye Aspect Ratio"]
        
        # CORRIGIDO: Ordem explícita dos plots (5x4 = 20 slots)
        PLOT_ORDER = [
            # Linha 0: Intensidade (4)
            "Int_au_6", "Int_au_10", "Int_au_12", "Int_au_14",
            # Linha 1: Intensidade (1) + Ocorrência (3)
            "Int_au_17", "Occ_au_1", "Occ_au_2", "Occ_au_4",
            # Linha 2: Ocorrência (4)
            "Occ_au_6", "Occ_au_7", "Occ_au_10", "Occ_au_12",
            # Linha 3: Ocorrência (4)
            "Occ_au_14", "Occ_au_15", "Occ_au_17", "Occ_au_23",
            # Linha 4: Ocorrência (1) + Outros (3)
            "Occ_au_24", "Mouth Aspect Ratio", "Eye Aspect Ratio", "PitchYawRoll"
        ]
        
        # NOVO: Coleta todas as séries temporais
        series = {}
        for name in INT_AUS + OCC_AUS + OTHER:
            if name in df.columns:
                series[name] = df[name].to_numpy()
            else:
                logger.warning(f"Coluna '{name}' não encontrada. Usando zeros.")
                series[name] = np.zeros(len(df))
        
        # NOVO: Head pose
        pitch_full = df['Pitch'].to_numpy() if 'Pitch' in df.columns else np.zeros(len(df))
        yaw_full = df['Yaw'].to_numpy() if 'Yaw' in df.columns else np.zeros(len(df))
        roll_full = df['Roll'].to_numpy() if 'Roll' in df.columns else np.zeros(len(df))
        
        logger.info(f"Renderizando grade 5x4 com {len(PLOT_ORDER)} plots")
        
        # Cálculo correto de dimensões das células
        cell_w_base = PLOT_W // COLS
        cell_h_base = VIDEO_H // ROWS
        cell_widths = [cell_w_base + (1 if i < PLOT_W % COLS else 0) for i in range(COLS)]
        cell_heights = [cell_h_base + (1 if i < VIDEO_H % ROWS else 0) for i in range(ROWS)]
        
        # Video writer com largura dinâmica do vídeo
        scale = VIDEO_H / height
        VIDEO_W_ACTUAL = int(width * scale)
        
        out = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*'mp4v'), fps, 
                             (VIDEO_W_ACTUAL + PLOT_W, VIDEO_H))
        
        # Ylims conforme base
        YLIMS_INTENSITY = (-0.25, 5.25)
        YLIMS_OCCURRENCE = (-0.05, 1.05)
        YLIMS_AR = (0.4, 1.0)
        
        frame_idx = 0
        while True:
            ret, frame = cap.read()
            if not ret: break
            
            frame_resized = cv2.resize(frame, (VIDEO_W_ACTUAL, VIDEO_H))
            x_current = frames_full[frame_idx]
            
            rendered_plots = []
            
            for r in range(ROWS):
                current_cell_h = cell_heights[r]
                for c in range(COLS):
                    current_cell_w = cell_widths[c]
                    slot = PLOT_ORDER[r * COLS + c]
                    figsize = (current_cell_w/100.0, current_cell_h/100.0)
                    
                    # CORRIGIDO: Lógica de renderização por tipo
                    if slot.startswith("Int_"):
                        y = series.get(slot, np.zeros(len(df)))
                        img = make_plot_image_single(frames_full, y, title=slot, 
                                                    ylims=YLIMS_INTENSITY, figsize=figsize, 
                                                    current_x_limit=x_current)
                    
                    elif slot.startswith("Occ_"):
                        y = series.get(slot, np.zeros(len(df)))
                        img = make_plot_image_single(frames_full, y, title=slot, 
                                                    ylims=YLIMS_OCCURRENCE, figsize=figsize, 
                                                    current_x_limit=x_current)
                    
                    elif slot == "Mouth Aspect Ratio":
                        y = series.get("Mouth Aspect Ratio", np.zeros(len(df)))
                        img = make_plot_image_single(frames_full, y, title="Mouth AR",
                                                    ylims=YLIMS_AR, figsize=figsize,
                                                    current_x_limit=x_current)
                    
                    elif slot == "Eye Aspect Ratio":
                        y = series.get("Eye Aspect Ratio", np.zeros(len(df)))
                        img = make_plot_image_single(frames_full, y, title="Eye AR",
                                                    ylims=YLIMS_AR, figsize=figsize,
                                                    current_x_limit=x_current)
                    
                    elif slot == "PitchYawRoll":
                        # Multi-linha para head pose
                        max_val = max(np.max(pitch_full), np.max(yaw_full), np.max(roll_full))
                        min_val = min(np.min(pitch_full), np.min(yaw_full), np.min(roll_full))
                        ylims = (min_val - 1, max_val + 1)
                        img = make_plot_image_multi(frames_full, [pitch_full, yaw_full, roll_full],
                                                   labels=['Pitch', 'Yaw', 'Roll'], ylims=ylims,
                                                   figsize=figsize, current_x_limit=x_current)
                    
                    else:
                        # Slot vazio ou não reconhecido
                        img = np.ones((current_cell_h, current_cell_w, 3), dtype=np.uint8) * 255
                    
                    img = cv2.resize(img, (current_cell_w, current_cell_h))
                    rendered_plots.append(img)
            
            rows_imgs = [np.hstack(rendered_plots[r*COLS:(r+1)*COLS]) for r in range(ROWS)]
            combined = np.hstack((frame_resized, np.vstack(rows_imgs)))
            out.write(combined)
            
            frame_idx += 1
            if frame_idx % 30 == 0: 
                logger.info(f"Frame {frame_idx}/{total_frames}")
        
        cap.release()
        out.release()
        plt.close('all')
        return True, "Sucesso"
        
    except Exception as e:
        logger.error(traceback.format_exc())
        return False, str(e)

def render_video_infants(video_path, csv_path, output_path):
    """Renderização para INFANTS - 4 linhas x 3 colunas (baseado em overlay_graphic_child.py)"""
    try:
        logger.info(f"Renderizando (INFANTS): {video_path}")
        
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return False, "Erro ao abrir vídeo"
        
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        df = pd.read_csv(csv_path)
        frames_full = df['Frame'].to_numpy() if 'Frame' in df.columns else np.arange(len(df))
        
        VIDEO_W = 640
        VIDEO_H = 720
        PLOT_W = 768
        
        ROWS = 4
        COLS = 3
        
        # AUs específicas para infants
        OCC_AUS = [f"Occ_au_{au}" for au in [1, 2, 3, 4, 6, 9, 12, 20, 28]]
        OTHER = ["Mouth Aspect Ratio", "Eye Aspect Ratio"]
        HEAD = ["Pitch", "Yaw", "Roll"]
        
        # Ordem dos plots (4x3 = 12 slots)
        PLOT_ORDER = (
            OCC_AUS[:3] +          # Linha 0: AU 1,2,3
            OCC_AUS[3:6] +         # Linha 1: AU 4,6,9
            OCC_AUS[6:9] +         # Linha 2: AU 12,20,28
            OTHER + ["PitchYawRoll"]  # Linha 3: Mouth AR, Eye AR, Head Pose
        )
        
        # Coleta dados
        series = {}
        for name in OCC_AUS + OTHER:
            if name in df.columns:
                series[name] = df[name].to_numpy()
            else:
                logger.warning(f"Coluna '{name}' não encontrada. Usando zeros.")
                series[name] = np.zeros(len(df))
        
        # Head pose
        pitch_full = df['Pitch'].to_numpy() if 'Pitch' in df.columns else np.zeros(len(df))
        yaw_full = df['Yaw'].to_numpy() if 'Yaw' in df.columns else np.zeros(len(df))
        roll_full = df['Roll'].to_numpy() if 'Roll' in df.columns else np.zeros(len(df))
        
        # Dimensões das células
        cell_w_base = PLOT_W // COLS
        cell_h_base = VIDEO_H // ROWS
        cell_widths = [cell_w_base + (1 if i < PLOT_W % COLS else 0) for i in range(COLS)]
        cell_heights = [cell_h_base + (1 if i < VIDEO_H % ROWS else 0) for i in range(ROWS)]
        
        # Video writer
        scale = VIDEO_H / height
        VIDEO_W_ACTUAL = int(width * scale)
        
        out = cv2.VideoWriter(output_path, cv2.VideoWriter_fourcc(*'mp4v'), fps,
                             (VIDEO_W_ACTUAL + PLOT_W, VIDEO_H))
        
        frame_idx = 0
        while True:
            ret, frame = cap.read()
            if not ret: break
            
            frame_resized = cv2.resize(frame, (VIDEO_W_ACTUAL, VIDEO_H))
            x_current = frames_full[frame_idx]
            
            rendered_plots = []
            
            for r in range(ROWS):
                current_cell_h = cell_heights[r]
                for c in range(COLS):
                    current_cell_w = cell_widths[c]
                    slot = PLOT_ORDER[r * COLS + c]
                    figsize = (current_cell_w/100.0, current_cell_h/100.0)
                    
                    if slot.startswith("Occ_"):
                        y = series.get(slot, np.zeros(len(df)))
                        img = make_plot_image_single(frames_full, y, title=slot, 
                                                    ylims=(-0.05, 1.05), figsize=figsize, 
                                                    current_x_limit=x_current)
                    
                    elif slot == "Mouth Aspect Ratio":
                        y = series.get("Mouth Aspect Ratio", np.zeros(len(df)))
                        img = make_plot_image_single(frames_full, y, title="Mouth AR",
                                                    ylims=(0.4, 1.0), figsize=figsize,
                                                    current_x_limit=x_current)
                    
                    elif slot == "Eye Aspect Ratio":
                        y = series.get("Eye Aspect Ratio", np.zeros(len(df)))
                        img = make_plot_image_single(frames_full, y, title="Eye AR",
                                                    ylims=(0.4, 1.0), figsize=figsize,
                                                    current_x_limit=x_current)
                    
                    elif slot == "PitchYawRoll":
                        max_val = max(np.max(pitch_full), np.max(yaw_full), np.max(roll_full))
                        min_val = min(np.min(pitch_full), np.min(yaw_full), np.min(roll_full))
                        ylims = (min_val - 1, max_val + 1)
                        img = make_plot_image_multi(frames_full, [pitch_full, yaw_full, roll_full],
                                                   labels=['Pitch', 'Yaw', 'Roll'], ylims=ylims,
                                                   figsize=figsize, current_x_limit=x_current)
                    else:
                        img = np.ones((current_cell_h, current_cell_w, 3), dtype=np.uint8) * 255
                    
                    img = cv2.resize(img, (current_cell_w, current_cell_h))
                    rendered_plots.append(img)
            
            rows_imgs = [np.hstack(rendered_plots[r*COLS:(r+1)*COLS]) for r in range(ROWS)]
            combined = np.hstack((frame_resized, np.vstack(rows_imgs)))
            out.write(combined)
            
            frame_idx += 1
            if frame_idx % 50 == 0:
                logger.info(f"Frame {frame_idx}/{total_frames}")
        
        cap.release()
        out.release()
        plt.close('all')
        return True, "Sucesso"
        
    except Exception as e:
        logger.error(traceback.format_exc())
        return False, str(e)

def render_video(video_path, csv_path, output_path, model='adults'):
    """
    Wrapper principal - escolhe renderização adequada
    
    Args:
        video_path: Caminho do vídeo
        csv_path: Caminho do CSV
        output_path: Caminho de saída
        model: 'adults' ou 'infants'
    """
    if model == 'infants':
        return render_video_infants(video_path, csv_path, output_path)
    else:
        return render_video_adults(video_path, csv_path, output_path)

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 4:
        print("Uso: python video_renderer.py <video> <csv> <output> [model]")
        sys.exit(1)
    
    model = sys.argv[4] if len(sys.argv) > 4 else 'adults'
    success, msg = render_video(sys.argv[1], sys.argv[2], sys.argv[3], model=model)
    print(msg)
