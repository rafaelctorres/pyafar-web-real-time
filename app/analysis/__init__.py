"""
Módulos de análise científica.

Este pacote contém os algoritmos científicos para análise
de Action Units e estados afetivo-cognitivos.

Modules:
    affective_detector: Detecção de estados afetivos.
    video_renderer: Renderização de vídeo com gráficos.
"""

from .affective_detector import analyze_affective_states
from .video_renderer import render_video

__all__ = ["analyze_affective_states", "render_video"]
