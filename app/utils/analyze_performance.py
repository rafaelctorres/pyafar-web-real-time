"""
Analisador de Logs de Performance

IMPORTANTE - INTERPRETAÇÃO DE CPU:
- Valores são % do total de recursos do sistema (0-100%)
- Em um sistema com N núcleos:
  * 10% = ~0.1 * N núcleos sendo usados
  * 50% = ~0.5 * N núcleos sendo usados
  * 100% = todos os N núcleos sendo usados
  
- NÃO dividimos por cpu_count - os valores já estão normalizados!
"""

import json
import pandas as pd
import os
from datetime import datetime

class PerformanceAnalyzer:
    def __init__(self, log_file='performance_logs.json'):
        self.log_file = log_file
        self.cpu_count = os.cpu_count() or 1
        
    def load_logs(self):
        """Carrega logs de performance"""
        try:
            with open(self.log_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"Arquivo {self.log_file} não encontrado.")
            return []
    
    def get_summary(self):
        """Gera resumo estatístico"""
        logs = self.load_logs()
        if not logs: 
            return {}

        df = pd.DataFrame(logs)
        
        summary = {}
        for component in df['component'].unique():
            comp_data = df[df['component'] == component]
            
            # Valores de CPU diretos - já estão normalizados!
            avg_cpu = comp_data.apply(lambda x: x['cpu']['avg_percent'], axis=1).mean()
            max_cpu = comp_data.apply(lambda x: x['cpu']['max_percent'], axis=1).max()
            
            # Calcula núcleos equivalentes para referência
            avg_cores_used = avg_cpu / 100  # CPU% / 100 = núcleos
            max_cores_used = max_cpu / 100  # CPU% / 100 = núcleos
            
            summary[component] = {
                'total_calls': len(comp_data),
                'avg_execution_time': comp_data['execution_time_seconds'].mean(),
                'max_execution_time': comp_data['execution_time_seconds'].max(),
                'min_execution_time': comp_data['execution_time_seconds'].min(),
                
                # CPU em % do sistema total
                'avg_cpu_percent': avg_cpu,
                'max_cpu_percent': max_cpu,
                
                # Núcleos equivalentes (para referência)
                'avg_cores_used': avg_cores_used,
                'max_cores_used': max_cores_used,
                
                # Memória
                'avg_memory_delta_mb': comp_data.apply(lambda x: x['memory']['delta_mb'], axis=1).mean(),
                'max_memory_delta_mb': comp_data.apply(lambda x: x['memory']['delta_mb'], axis=1).max(),
                'avg_peak_memory_mb': comp_data.apply(lambda x: x['memory']['peak_mb'], axis=1).mean(),
            }
        
        return summary
    
    def export_to_csv(self, output_file='performance_analysis.csv'):
        """Exporta análise para CSV"""
        logs = self.load_logs()
        if not logs: 
            return None
        
        # Achatar estrutura JSON
        flat_logs = []
        for log in logs:
            flat_log = {
                'timestamp': log['timestamp'],
                'component': log['component'],
                'function': log['function'],
                'execution_time_s': log['execution_time_seconds'],
                
                # CPU - valores diretos (%)
                'cpu_avg_percent': log['cpu']['avg_percent'],
                'cpu_max_percent': log['cpu']['max_percent'],
                'cpu_min_percent': log['cpu']['min_percent'],
                
                # Núcleos equivalentes
                'cpu_avg_cores': log['cpu']['avg_percent'] / 100,
                'cpu_max_cores': log['cpu']['max_percent'] / 100,

                
                # Memória
                'memory_start_mb': log['memory']['start_mb'],
                'memory_end_mb': log['memory']['end_mb'],
                'memory_delta_mb': log['memory']['delta_mb'],
                'memory_peak_mb': log['memory']['peak_mb'],
                
                # Info do sistema
                'system_cpu_cores': log.get('system_info', {}).get('cpu_cores', self.cpu_count),
                'samples_collected': log.get('system_info', {}).get('samples_collected', 'N/A'),
            }
            flat_logs.append(flat_log)
        
        df = pd.DataFrame(flat_logs)
        df.to_csv(output_file, index=False)
        print(f"Análise exportada para {output_file}")
        return df
    
    def print_report(self):
        """Imprime relatório formatado"""
        summary = self.get_summary()
        
        if not summary:
            print("Nenhum dado para exibir.")
            return

        print("\n" + "="*70)
        print(f"RELATÓRIO DE PERFORMANCE")
        print(f"Sistema: {self.cpu_count} núcleos disponíveis")
        print("="*70)
        
        for component, stats in summary.items():
            print(f"\n📊 {component.upper()}")
            print("-" * 70)
            
            # Tempo
            print(f"  ⏱️  Execuções: {stats['total_calls']}")
            print(f"     Tempo médio: {stats['avg_execution_time']:.2f}s")
            print(f"     Tempo mínimo: {stats['min_execution_time']:.2f}s")
            print(f"     Tempo máximo: {stats['max_execution_time']:.2f}s")
            
            # CPU
            print(f"\n  🖥️  CPU (% do sistema total):")
            print(f"     Uso médio: {stats['avg_cpu_percent']:.1f}%  "
                  f"(~{stats['avg_cores_used']:.1f} núcleos)")
            print(f"     Uso máximo: {stats['max_cpu_percent']:.1f}%  "
                  f"(~{stats['max_cores_used']:.1f} núcleos)")
            
            # Memória
            print(f"\n  💾 Memória:")
            print(f"     Delta médio: {stats['avg_memory_delta_mb']:+.2f} MB")
            print(f"     Delta máximo: {stats['max_memory_delta_mb']:+.2f} MB")
            print(f"     Pico médio: {stats['avg_peak_memory_mb']:.2f} MB")
        
        print("\n" + "="*70)
        print("\n💡 INTERPRETAÇÃO:")
        print("  - CPU %: Porcentagem do total de recursos do sistema")
        print("  - Núcleos: Estimativa de núcleos sendo usados")
        print("  - Delta: Mudança na memória (+ = aumento, - = redução)")
        print("  - Pico: Máximo de memória usado durante a execução")
        print("="*70 + "\n")

if __name__ == '__main__':
    analyzer = PerformanceAnalyzer()
    analyzer.print_report()
    analyzer.export_to_csv()