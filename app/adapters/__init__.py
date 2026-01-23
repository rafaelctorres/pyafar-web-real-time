"""
Adapters para integrações externas.

Este pacote contém wrappers para bibliotecas e serviços externos,
isolando dependências e facilitando testes com mocks.

Modules:
    pyafar_adapter: Wrapper para biblioteca PyAFAR.
"""

from .pyafar_adapter import extract_pyafar

__all__ = ["extract_pyafar"]
