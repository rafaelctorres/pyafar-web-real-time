# app/utils/performance_monitor.py
"""
Monitor de performance para aplicações Python.

IMPORTANTE: 
- CPU é medido como % do total de recursos disponíveis (0-100%)
- Em um sistema com N núcleos, 100% = uso total de todos os núcleos
- Valores acima de 100% indicam uso de múltiplos threads/processos
"""

import time
import psutil
import threading
from datetime import datetime
from functools import wraps
import json
import os

class PerformanceMonitor:
    def __init__(self, log_file='performance_logs.json'):
        self.log_file = log_file
        self.process = psutil.Process()
        self.monitoring = False
        self.metrics = []
        # Armazena número de núcleos para informação contextual
        self.cpu_count = os.cpu_count() or 1
        
    def start_monitoring(self, interval=0.1):
        """Inicia monitoramento contínuo em thread separada"""
        self.monitoring = True
        self.metrics = []  # Limpa métricas anteriores
        self.monitor_thread = threading.Thread(target=self._monitor_loop, args=(interval,))
        self.monitor_thread.daemon = True
        self.monitor_thread.start()
        
    def stop_monitoring(self):
        """Para o monitoramento"""
        self.monitoring = False
        if hasattr(self, 'monitor_thread'):
            self.monitor_thread.join(timeout=1)
    
    def _monitor_loop(self, interval):
        """Loop de monitoramento contínuo
        
        IMPORTANTE: cpu_percent() precisa ser chamado com intervalo > 0
        para calcular a média no período, não valor instantâneo.
        """
        while self.monitoring:
            try:
                # CORREÇÃO: usar interval mínimo para captura precisa
                # O primeiro valor sempre será 0, mas os subsequentes serão corretos
                cpu_percent = self.process.cpu_percent(interval=0.01)
                memory_info = self.process.memory_info()
                
                self.metrics.append({
                    'timestamp': time.time(),
                    'cpu_percent': cpu_percent,
                    'memory_mb': memory_info.rss / 1048576,
                })
                time.sleep(interval)
            except Exception as e:
                print(f"[WARN] Erro no monitoramento: {e}")
                break
    
    def measure_function(self, func_name, component):
        """Decorator para medir funções específicas
        
        Captura:
        - Tempo de execução
        - Uso de CPU (média, máximo, mínimo) durante a execução
        - Uso de memória (inicial, final, delta, pico)
        
        Os valores de CPU representam % do total de recursos do sistema.
        """
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                # Captura estado inicial
                start_time = time.time()
                start_memory = self.process.memory_info().rss / 1048576
                
                # IMPORTANTE: Resetar cpu_percent() antes de começar
                # Isso garante que a primeira medida no loop será precisa
                self.process.cpu_percent()
                
                # Inicia monitoramento detalhado
                self.start_monitoring(interval=0.1)
                
                # Pequeno delay para coletar primeira métrica válida
                time.sleep(0.15)
                
                try:
                    result = func(*args, **kwargs)
                except Exception as e:
                    self.stop_monitoring()
                    raise e
                
                # Captura estado final
                end_time = time.time()
                self.stop_monitoring()
                end_memory = self.process.memory_info().rss / 1048576
                
                # Calcula estatísticas do período
                execution_time = end_time - start_time
                
                if self.metrics and len(self.metrics) > 2:
                    # Descarta a primeira medição (sempre é 0 ou imprecisa)
                    valid_metrics = self.metrics[1:]
                    
                    cpu_values = [m['cpu_percent'] for m in valid_metrics]
                    memory_values = [m['memory_mb'] for m in valid_metrics]
                    
                    stats = {
                        'component': component,
                        'function': func_name,
                        'timestamp': datetime.now().isoformat(),
                        'execution_time_seconds': round(execution_time, 3),
                        'system_info': {
                            'cpu_cores': self.cpu_count,
                            'samples_collected': len(valid_metrics)
                        },
                        'cpu': {
                            'avg_percent': round(sum(cpu_values) / len(cpu_values), 2),
                            'max_percent': round(max(cpu_values), 2),
                            'min_percent': round(min(cpu_values), 2),
                        },
                        'memory': {
                            'start_mb': round(start_memory, 2),
                            'end_mb': round(end_memory, 2),
                            'delta_mb': round(end_memory - start_memory, 2),
                            'peak_mb': round(max(memory_values), 2),
                        }
                    }
                    
                    # Salva no log
                    self._save_log(stats)
                    
                    # Log no console com informação sobre núcleos
                    cpu_cores_used = stats['cpu']['avg_percent'] / 100 * self.cpu_count
                    print(
                        f"[PERFORMANCE] {component}.{func_name}: "
                        f"{execution_time:.2f}s | "
                        f"CPU: {stats['cpu']['avg_percent']:.1f}% "
                        f"(~{cpu_cores_used:.1f} núcleos) | "
                        f"Mem: {stats['memory']['delta_mb']:+.2f}MB"
                    )
                else:
                    print(f"[WARN] Métricas insuficientes para {component}.{func_name}")
                
                self.metrics = []  # Limpa métricas
                return result
            
            return wrapper
        return decorator
    
    def _save_log(self, stats):
        """Salva estatísticas no arquivo de log"""
        logs = []
        if os.path.exists(self.log_file):
            try:
                with open(self.log_file, 'r') as f:
                    logs = json.load(f)
            except:
                logs = []
        
        logs.append(stats)
        
        with open(self.log_file, 'w') as f:
            json.dump(logs, f, indent=2)

# Instância global
monitor = PerformanceMonitor()