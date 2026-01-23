"""
Renderizador de Vídeo com Gráficos de Action Units.

Este módulo renderiza vídeos com overlays de gráficos de AUs,
permitindo visualização sincronizada do vídeo com os dados PyAFAR.

Features:
    - Layout adaptativo: Adults (5x4) ou Infants (4x3)
    - Gráficos progressivos (linha avança com o tempo)
    - Proteção contra dessincronia vídeo/CSV
    - Suporte a múltiplas AUs de intensidade e ocorrência

Version: 2.1
"""

from __future__ import annotations

import logging
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import List, Literal, Optional, Tuple, Union

import cv2
import matplotlib
import numpy as np
import pandas as pd

# Configurar matplotlib para backend sem GUI
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvas


logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURAÇÃO
# =============================================================================

@dataclass
class RenderConfig:
    """Configuração para renderização de vídeo.
    
    Attributes:
        video_height: Altura do vídeo no output.
        plot_width: Largura total da área de gráficos.
        rows: Número de linhas de gráficos.
        cols: Número de colunas de gráficos.
    """
    video_height: int = 720
    plot_width: int = 1024
    rows: int = 5
    cols: int = 4


# AUs para modelo Adults
ADULT_INT_AUS = ["Int_au_6", "Int_au_10", "Int_au_12", "Int_au_14", "Int_au_17"]
ADULT_OCC_AUS = [
    "Occ_au_1", "Occ_au_2", "Occ_au_4", "Occ_au_6", "Occ_au_7",
    "Occ_au_10", "Occ_au_12", "Occ_au_14", "Occ_au_15", "Occ_au_17",
    "Occ_au_23", "Occ_au_24"
]
ADULT_OTHER = ["Mouth Aspect Ratio", "Eye Aspect Ratio"]

# Ordem preferencial de plotagem para Adults
ADULT_PLOT_ORDER = [
    "Int_au_6", "Int_au_10", "Int_au_12", "Int_au_14",
    "Int_au_17", "Occ_au_1", "Occ_au_2", "Occ_au_4",
    "Occ_au_6", "Occ_au_7", "Occ_au_10", "Occ_au_12",
    "Occ_au_14", "Occ_au_15", "Occ_au_17", "Occ_au_23",
    "Occ_au_24", "Mouth Aspect Ratio", "Eye Aspect Ratio", "PitchYawRoll"
]

# AUs para modelo Infants
INFANT_OCC_AUS = [
    "Occ_au_1", "Occ_au_2", "Occ_au_3", "Occ_au_4", "Occ_au_6",
    "Occ_au_9", "Occ_au_12", "Occ_au_20", "Occ_au_28"
]


# =============================================================================
# FUNÇÕES DE PLOTAGEM
# =============================================================================

def make_plot_image_single(
    x: np.ndarray,
    y: np.ndarray,
    title: str = "",
    ylims: Optional[Tuple[float, float]] = None,
    figsize: Tuple[float, float] = (4, 2),
    current_x_limit: Optional[float] = None
) -> np.ndarray:
    """Renderiza um gráfico de linha única.
    
    Args:
        x: Array com valores do eixo X (frames ou tempo).
        y: Array com valores do eixo Y (valores da AU).
        title: Título do gráfico.
        ylims: Limites do eixo Y (min, max).
        figsize: Tamanho da figura em polegadas (largura, altura).
        current_x_limit: Limite X até onde desenhar a linha (None = completo).
    
    Returns:
        Imagem BGR do gráfico como numpy array.
    """
    fig, ax = plt.subplots(figsize=figsize)
    
    # Determina até onde plotar
    if current_x_limit is not None:
        data_limit_idx = np.searchsorted(x, current_x_limit, side='right')
        data_limit_idx = min(data_limit_idx, len(x))
    else:
        data_limit_idx = len(x)
    
    # Plota linha progressiva
    ax.plot(
        x[:data_limit_idx],
        y[:data_limit_idx],
        linewidth=1.5,
        color='tab:purple'
    )
    
    ax.set_title(title, fontsize=9)
    ax.set_xlim(x.min(), x.max())
    
    if ylims:
        ax.set_ylim(ylims)
    
    ax.tick_params(axis='both', which='major', labelsize=8)
    ax.grid(True, linewidth=0.3, alpha=0.6)
    
    # Converte para imagem
    canvas = FigureCanvas(fig)
    canvas.draw()
    w, h = canvas.get_width_height()
    img = np.frombuffer(canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    
    plt.close(fig)
    
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)


def make_plot_image_multi(
    x: np.ndarray,
    ys: List[np.ndarray],
    labels: Optional[List[str]] = None,
    ylims: Optional[Tuple[float, float]] = None,
    figsize: Tuple[float, float] = (4, 2),
    current_x_limit: Optional[float] = None
) -> np.ndarray:
    """Renderiza múltiplas linhas no mesmo gráfico.
    
    Args:
        x: Array com valores do eixo X.
        ys: Lista de arrays com valores do eixo Y.
        labels: Lista de labels para a legenda.
        ylims: Limites do eixo Y (min, max).
        figsize: Tamanho da figura em polegadas.
        current_x_limit: Limite X até onde desenhar as linhas.
    
    Returns:
        Imagem BGR do gráfico como numpy array.
    """
    fig, ax = plt.subplots(figsize=figsize)
    
    # Determina até onde plotar
    if current_x_limit is not None:
        data_limit_idx = np.searchsorted(x, current_x_limit, side='right')
        data_limit_idx = min(data_limit_idx, len(x))
    else:
        data_limit_idx = len(x)
    
    # Plota cada série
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
    
    # Converte para imagem
    canvas = FigureCanvas(fig)
    canvas.draw()
    w, h = canvas.get_width_height()
    img = np.frombuffer(canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    
    plt.close(fig)
    
    return cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)


# =============================================================================
# RENDERIZAÇÃO ADULTS
# =============================================================================

def render_video_adults(
    video_path: Union[str, Path],
    csv_path: Union[str, Path],
    output_path: Union[str, Path],
    states_csv_path: Optional[Union[str, Path]] = None,
    config: Optional[RenderConfig] = None
) -> Tuple[bool, str]:
    """Renderiza vídeo com layout para modelo Adults (5x4 grid).
    
    Layout: 5 linhas x 4 colunas = 20 gráficos
    - Linha 1-2: AUs de intensidade
    - Linha 2-4: AUs de ocorrência  
    - Linha 5: Aspect ratios e Pitch/Yaw/Roll
    
    Args:
        video_path: Caminho do vídeo de entrada.
        csv_path: Caminho do CSV PyAFAR.
        output_path: Caminho do vídeo de saída.
        states_csv_path: Caminho do CSV de estados afetivos (opcional).
        config: Configuração de renderização (None = usar padrão).
    
    Returns:
        Tupla (success, message).
        
    Example:
        >>> success, msg = render_video_adults("input.mp4", "data.csv", "output.mp4")
        >>> if success:
        ...     print("Renderização concluída!")
    """
    if config is None:
        config = RenderConfig(rows=5, cols=4)
    
    try:
        logger.info("Renderizando (ADULTS): %s", video_path)
        
        # Abre vídeo
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False, "Erro ao abrir vídeo"
        
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames_video = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        # Carrega CSV
        df = pd.read_csv(csv_path)
        total_frames_csv = len(df)
        
        # Usa o mínimo entre vídeo e CSV para evitar dessincronia
        total_frames = min(total_frames_video, total_frames_csv)
        
        logger.info("Vídeo: %d frames | CSV: %d linhas | Renderizando: %d frames",
                    total_frames_video, total_frames_csv, total_frames)
        
        # Prepara dados
        frames_full = (
            df['Frame'].to_numpy()
            if 'Frame' in df.columns
            else np.arange(len(df))
        )
        
        # Calcula dimensões
        video_h = config.video_height
        scale = video_h / height
        video_w_actual = int(width * scale)
        plot_w = config.plot_width
        
        rows = config.rows
        cols = config.cols
        
        # Filtra colunas disponíveis
        au_cols = [
            col for col in ADULT_PLOT_ORDER
            if col in df.columns or col == "PitchYawRoll"
        ]
        au_cols = au_cols[:rows * cols]  # Limita ao grid
        
        logger.info("Colunas para plotagem: %s", au_cols)
        
        # Calcula dimensões das células (distribuição uniforme)
        cell_w_base = plot_w // cols
        cell_h_base = video_h // rows
        
        cell_widths = [
            cell_w_base + (1 if i < (plot_w % cols) else 0)
            for i in range(cols)
        ]
        cell_heights = [
            cell_h_base + (1 if i < (video_h % rows) else 0)
            for i in range(rows)
        ]
        
        # Configura VideoWriter
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(
            str(output_path),
            fourcc,
            fps,
            (video_w_actual + plot_w, video_h)
        )
        
        frame_idx = 0
        
        while frame_idx < total_frames:
            ret, frame = cap.read()
            if not ret:
                logger.warning("Vídeo terminou em frame %d", frame_idx)
                break
            
            # Proteção contra dessincronia
            if frame_idx >= total_frames_csv:
                logger.warning(
                    "CSV terminou em %d, mas vídeo continua",
                    total_frames_csv
                )
                break
            
            # Redimensiona frame do vídeo
            frame_resized = cv2.resize(frame, (video_w_actual, video_h))
            
            # Posição atual no eixo X
            x_current = frames_full[frame_idx]
            
            # Renderiza cada gráfico
            rendered_plots = []
            plot_col_idx = 0
            
            for r in range(rows):
                current_cell_h = cell_heights[r]
                
                for c in range(cols):
                    current_cell_w = cell_widths[c]
                    
                    if plot_col_idx >= len(au_cols):
                        # Célula vazia
                        img = np.ones(
                            (current_cell_h, current_cell_w, 3),
                            dtype=np.uint8
                        ) * 255
                    else:
                        col = au_cols[plot_col_idx]
                        
                        if col == "PitchYawRoll":
                            # Gráfico múltiplo para orientação da cabeça
                            pitch = df['Pitch'].to_numpy()[:total_frames_csv]
                            yaw = df['Yaw'].to_numpy()[:total_frames_csv]
                            roll = df['Roll'].to_numpy()[:total_frames_csv]
                            
                            img = make_plot_image_multi(
                                frames_full[:total_frames_csv],
                                [pitch, yaw, roll],
                                labels=['Pitch', 'Yaw', 'Roll'],
                                ylims=(-90, 90),
                                figsize=(current_cell_w / 100, current_cell_h / 100),
                                current_x_limit=x_current
                            )
                        else:
                            # Gráfico único para AU
                            y = df[col].to_numpy()[:total_frames_csv]
                            
                            # Define limites Y baseado no tipo de AU
                            if col.startswith('Int'):
                                ylims = (-0.25, 5.25)
                            else:
                                ylims = (-0.05, 1.05)
                            
                            img = make_plot_image_single(
                                frames_full[:total_frames_csv],
                                y,
                                title=col,
                                ylims=ylims,
                                figsize=(current_cell_w / 100, current_cell_h / 100),
                                current_x_limit=x_current
                            )
                        
                        # Redimensiona para tamanho da célula
                        img = cv2.resize(img, (current_cell_w, current_cell_h))
                    
                    rendered_plots.append(img)
                    plot_col_idx += 1
            
            # Combina frame do vídeo com gráficos
            rows_imgs = [
                np.hstack(rendered_plots[r * cols:(r + 1) * cols])
                for r in range(rows)
            ]
            combined = np.hstack([frame_resized, np.vstack(rows_imgs)])
            out.write(combined)
            
            frame_idx += 1
            
            # Log de progresso
            if frame_idx % 30 == 0:
                logger.info("Frame %d/%d", frame_idx, total_frames)
        
        # Finaliza
        cap.release()
        out.release()
        plt.close('all')
        
        logger.info("Renderização concluída: %d frames processados", frame_idx)
        return True, f"Sucesso - {frame_idx} frames"
        
    except Exception as e:
        logger.error("Erro na renderização: %s", e)
        logger.error(traceback.format_exc())
        return False, str(e)


# =============================================================================
# RENDERIZAÇÃO INFANTS
# =============================================================================

def render_video_infants(
    video_path: Union[str, Path],
    csv_path: Union[str, Path],
    output_path: Union[str, Path],
    states_csv_path: Optional[Union[str, Path]] = None,
    config: Optional[RenderConfig] = None
) -> Tuple[bool, str]:
    """Renderiza vídeo com layout para modelo Infants (4x3 grid).
    
    Layout: 4 linhas x 3 colunas = 12 gráficos
    - Apenas AUs de ocorrência (Infants não tem intensidade)
    
    Args:
        video_path: Caminho do vídeo de entrada.
        csv_path: Caminho do CSV PyAFAR.
        output_path: Caminho do vídeo de saída.
        states_csv_path: Caminho do CSV de estados afetivos (opcional).
        config: Configuração de renderização (None = usar padrão).
    
    Returns:
        Tupla (success, message).
        
    Note:
        Atualmente redireciona para layout Adults. Implementação específica
        para Infants será adicionada em versão futura.
    """
    # TODO: Implementar layout específico para Infants (4x3)
    # Por enquanto, usa o layout Adults
    logger.info("Renderização de infants usando layout adults temporariamente")
    return render_video_adults(video_path, csv_path, output_path, states_csv_path)


# =============================================================================
# WRAPPER PRINCIPAL
# =============================================================================

def render_video(
    video_path: Union[str, Path],
    csv_path: Union[str, Path],
    output_path: Union[str, Path],
    model: Literal['adults', 'infants'] = 'adults',
    states_csv_path: Optional[Union[str, Path]] = None
) -> Tuple[bool, str]:
    """Renderiza vídeo com gráficos de Action Units.
    
    Seleciona automaticamente o layout apropriado baseado no modelo.
    
    Args:
        video_path: Caminho do vídeo de entrada.
        csv_path: Caminho do CSV PyAFAR.
        output_path: Caminho do vídeo de saída.
        model: Tipo de modelo ('adults' ou 'infants').
        states_csv_path: Caminho do CSV de estados afetivos (opcional).
    
    Returns:
        Tupla (success, message).
        
    Example:
        >>> success, msg = render_video(
        ...     "video.mp4",
        ...     "video_pyafar.csv",
        ...     "video_output.mp4",
        ...     model="adults"
        ... )
    """
    if model == 'infants':
        return render_video_infants(
            video_path, csv_path, output_path, states_csv_path
        )
    else:
        return render_video_adults(
            video_path, csv_path, output_path, states_csv_path
        )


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
    
    if len(sys.argv) < 4:
        print("Uso: python video_renderer.py <video> <csv> <output> [model]")
        print()
        print("Argumentos:")
        print("  video   Arquivo de vídeo de entrada")
        print("  csv     Arquivo CSV gerado pelo PyAFAR")
        print("  output  Arquivo de vídeo de saída")
        print("  model   Tipo de modelo: 'adults' ou 'infants' (default: adults)")
        sys.exit(1)
    
    model = sys.argv[4] if len(sys.argv) > 4 else 'adults'
    
    success, msg = render_video(
        video_path=sys.argv[1],
        csv_path=sys.argv[2],
        output_path=sys.argv[3],
        model=model
    )
    
    print(msg)
    sys.exit(0 if success else 1)
