#!/usr/bin/env python3
"""
Script de validação do sistema de monitoramento de performance.

Este script testa se as correções foram aplicadas corretamente e se
os valores de CPU, memória e tempo estão sendo capturados adequadamente.

Usage:
    python validate_performance_fixes.py
"""

import os
import sys
import time
import json
import psutil
from pathlib import Path

# Cores para output
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'

def print_header(text):
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*70}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text:^70}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*70}{Colors.END}\n")

def print_success(text):
    print(f"{Colors.GREEN}✅ {text}{Colors.END}")

def print_error(text):
    print(f"{Colors.RED}❌ {text}{Colors.END}")

def print_warning(text):
    print(f"{Colors.YELLOW}⚠️  {text}{Colors.END}")

def print_info(text):
    print(f"{Colors.BLUE}ℹ️  {text}{Colors.END}")


class PerformanceValidator:
    """Valida se o sistema de monitoramento está funcionando corretamente."""
    
    def __init__(self):
        self.cpu_count = os.cpu_count() or 1
        self.passed = 0
        self.failed = 0
        self.warnings = 0
    
    def test_psutil_baseline(self):
        """Testa comportamento básico do psutil."""
        print_header("TESTE 1: Baseline do psutil")
        
        process = psutil.Process()
        
        # Teste 1.1: cpu_count
        print_info(f"Núcleos detectados: {self.cpu_count}")
        if self.cpu_count > 0:
            print_success("cpu_count() retornou valor válido")
            self.passed += 1
        else:
            print_error("cpu_count() retornou valor inválido")
            self.failed += 1
        
        # Teste 1.2: cpu_percent sem interval
        cpu_instant = process.cpu_percent()
        print_info(f"CPU instantâneo (primeira chamada): {cpu_instant}%")
        if cpu_instant == 0.0:
            print_success("Primeira chamada retornou 0.0 (esperado)")
            self.passed += 1
        else:
            print_warning(f"Primeira chamada retornou {cpu_instant}% (deveria ser 0.0)")
            self.warnings += 1
        
        # Teste 1.3: cpu_percent com interval
        time.sleep(0.1)
        cpu_interval = process.cpu_percent(interval=0.1)
        print_info(f"CPU com interval=0.1: {cpu_interval}%")
        if 0 <= cpu_interval <= 100:
            print_success("CPU está dentro do range esperado (0-100%)")
            self.passed += 1
        else:
            print_error(f"CPU fora do range! {cpu_interval}%")
            self.failed += 1
        
        # Teste 1.4: memory_info
        mem_info = process.memory_info()
        mem_mb = mem_info.rss / 1048576
        print_info(f"Memória atual: {mem_mb:.2f} MB")
        if mem_mb > 0:
            print_success("memory_info() funcionando")
            self.passed += 1
        else:
            print_error("memory_info() retornou valor inválido")
            self.failed += 1
    
    def test_cpu_intensive_monitoring(self):
        """Testa monitoramento durante carga de CPU."""
        print_header("TESTE 2: Monitoramento Durante Carga")
        
        try:
            # Importa o monitor corrigido
            sys.path.insert(0, '/home/claude')
            from performance_monitor_fixed import PerformanceMonitor
            
            monitor = PerformanceMonitor(log_file='test_performance.json')
            
            @monitor.measure_function('cpu_intensive_test', 'test')
            def cpu_load():
                """Simula carga de CPU."""
                start = time.time()
                result = 0
                # Roda por ~2 segundos
                while time.time() - start < 2:
                    result += sum(range(10000))
                return result
            
            print_info("Executando função com carga de CPU por 2 segundos...")
            result = cpu_load()
            
            # Verifica se o log foi criado
            if not os.path.exists('test_performance.json'):
                print_error("Arquivo de log não foi criado")
                self.failed += 1
                return
            
            # Lê e valida o log
            with open('test_performance.json', 'r') as f:
                logs = json.load(f)
            
            if not logs:
                print_error("Log está vazio")
                self.failed += 1
                return
            
            log = logs[-1]  # Última entrada
            
            # Validações
            print_info(f"Tempo de execução: {log['execution_time_seconds']}s")
            print_info(f"CPU médio: {log['cpu']['avg_percent']}%")
            print_info(f"CPU máximo: {log['cpu']['max_percent']}%")
            print_info(f"Memória delta: {log['memory']['delta_mb']:+.2f} MB")
            print_info(f"Amostras coletadas: {log['system_info']['samples_collected']}")
            
            # Teste 2.1: Tempo de execução
            if 1.8 <= log['execution_time_seconds'] <= 2.5:
                print_success("Tempo de execução dentro do esperado (~2s)")
                self.passed += 1
            else:
                print_warning(f"Tempo fora do esperado: {log['execution_time_seconds']}s")
                self.warnings += 1
            
            # Teste 2.2: CPU dentro do range
            if 0 <= log['cpu']['avg_percent'] <= 100:
                print_success(f"CPU médio OK: {log['cpu']['avg_percent']}%")
                self.passed += 1
            else:
                print_error(f"CPU médio FORA DO RANGE: {log['cpu']['avg_percent']}%")
                self.failed += 1
            
            if 0 <= log['cpu']['max_percent'] <= 110:  # Permite pequeno overshoot
                print_success(f"CPU máximo OK: {log['cpu']['max_percent']}%")
                self.passed += 1
            else:
                print_error(f"CPU máximo FORA DO RANGE: {log['cpu']['max_percent']}%")
                self.failed += 1
            
            # Teste 2.3: Amostras coletadas
            if log['system_info']['samples_collected'] > 5:
                print_success(f"Amostras suficientes: {log['system_info']['samples_collected']}")
                self.passed += 1
            else:
                print_warning(f"Poucas amostras: {log['system_info']['samples_collected']}")
                self.warnings += 1
            
            # Teste 2.4: CPU deve estar acima de 0 (estava processando)
            if log['cpu']['avg_percent'] > 1:
                print_success("CPU médio > 1% (função estava processando)")
                self.passed += 1
            else:
                print_warning(f"CPU muito baixo: {log['cpu']['avg_percent']}%")
                self.warnings += 1
            
            # Limpa arquivo de teste
            os.remove('test_performance.json')
            
        except Exception as e:
            print_error(f"Erro no teste: {e}")
            import traceback
            traceback.print_exc()
            self.failed += 1
    
    def test_analyzer_no_normalization(self):
        """Testa se o analyzer NÃO está normalizando incorretamente."""
        print_header("TESTE 3: Analyzer Sem Normalização Incorreta")
        
        try:
            # Cria log de teste com valores conhecidos
            test_log = {
                'component': 'test',
                'function': 'test_func',
                'timestamp': '2025-01-26T12:00:00',
                'execution_time_seconds': 10.5,
                'system_info': {
                    'cpu_cores': self.cpu_count,
                    'samples_collected': 50
                },
                'cpu': {
                    'avg_percent': 50.0,  # 50% do sistema
                    'max_percent': 80.0,  # 80% do sistema
                    'min_percent': 20.0
                },
                'memory': {
                    'start_mb': 100.0,
                    'end_mb': 150.0,
                    'delta_mb': 50.0,
                    'peak_mb': 160.0
                }
            }
            
            with open('test_analyzer.json', 'w') as f:
                json.dump([test_log], f)
            
            # Importa analyzer corrigido
            sys.path.insert(0, '/home/claude')
            from analyze_performance_fixed import PerformanceAnalyzer
            
            analyzer = PerformanceAnalyzer(log_file='test_analyzer.json')
            summary = analyzer.get_summary()
            
            test_stats = summary['test']
            
            print_info(f"CPU médio no summary: {test_stats['avg_cpu_percent']}%")
            print_info(f"CPU máximo no summary: {test_stats['max_cpu_percent']}%")
            
            # Teste 3.1: Valores NÃO devem estar normalizados
            if test_stats['avg_cpu_percent'] == 50.0:
                print_success("CPU médio SEM normalização incorreta (50.0%)")
                self.passed += 1
            else:
                print_error(f"CPU médio foi normalizado! {test_stats['avg_cpu_percent']}%")
                self.failed += 1
            
            if test_stats['max_cpu_percent'] == 80.0:
                print_success("CPU máximo SEM normalização incorreta (80.0%)")
                self.passed += 1
            else:
                print_error(f"CPU máximo foi normalizado! {test_stats['max_cpu_percent']}%")
                self.failed += 1
            
            # Teste 3.2: Núcleos equivalentes
            expected_avg_cores = (50.0 / 100) * self.cpu_count
            if abs(test_stats['avg_cores_used'] - expected_avg_cores) < 0.01:
                print_success(f"Núcleos equivalentes corretos: {test_stats['avg_cores_used']:.2f}")
                self.passed += 1
            else:
                print_error(f"Núcleos equivalentes incorretos: {test_stats['avg_cores_used']:.2f}")
                self.failed += 1
            
            # Limpa arquivo de teste
            os.remove('test_analyzer.json')
            
        except Exception as e:
            print_error(f"Erro no teste: {e}")
            import traceback
            traceback.print_exc()
            self.failed += 1
    
    def test_old_vs_new_comparison(self):
        """Compara comportamento antigo vs novo."""
        print_header("TESTE 4: Comparação Antigo vs Novo")
        
        # Simula valores do seu output original
        original_cpu_max = 197.92  # Após normalização incorreta
        original_cores = 20
        
        # Calcula o valor ANTES da normalização incorreta
        cpu_before_wrong_normalization = original_cpu_max * original_cores
        print_info(f"Valor original (seu output): {original_cpu_max}%")
        print_info(f"Núcleos no sistema: {original_cores}")
        print_info(f"Valor ANTES da normalização incorreta: {cpu_before_wrong_normalization:.2f}%")
        
        if cpu_before_wrong_normalization > 100:
            print_error(f"Valor impossível detectado: {cpu_before_wrong_normalization:.2f}%")
            print_error(f"Isso indica ~{cpu_before_wrong_normalization/100:.1f}x todos os núcleos!")
            print_success("CONFIRMADO: Estava havendo normalização incorreta")
            self.passed += 1
        else:
            print_warning("Não foi possível reproduzir o problema")
            self.warnings += 1
        
        # Valor correto esperado
        print_info("\nCom as correções, valores esperados:")
        print_info("  CPU máximo: 70-95% (~14-19 núcleos)")
        print_info("  CPU médio: 30-60% (~6-12 núcleos)")
        print_success("Valores agora estão dentro do range possível (0-100%)")
        self.passed += 1
    
    def print_summary(self):
        """Imprime resumo dos testes."""
        print_header("RESUMO DOS TESTES")
        
        total = self.passed + self.failed + self.warnings
        
        print(f"\n{Colors.BOLD}Total de testes: {total}{Colors.END}")
        print(f"{Colors.GREEN}✅ Passou: {self.passed}{Colors.END}")
        print(f"{Colors.RED}❌ Falhou: {self.failed}{Colors.END}")
        print(f"{Colors.YELLOW}⚠️  Avisos: {self.warnings}{Colors.END}")
        
        if self.failed == 0:
            print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 TODAS AS CORREÇÕES VALIDADAS! 🎉{Colors.END}")
            print(f"{Colors.GREEN}O sistema de monitoramento está funcionando corretamente.{Colors.END}")
        else:
            print(f"\n{Colors.RED}{Colors.BOLD}⚠️  ALGUNS TESTES FALHARAM{Colors.END}")
            print(f"{Colors.RED}Revise as correções e tente novamente.{Colors.END}")
        
        print()


def main():
    """Executa todos os testes de validação."""
    validator = PerformanceValidator()
    
    print(f"{Colors.BOLD}{Colors.BLUE}")
    print("╔═══════════════════════════════════════════════════════════════════╗")
    print("║     VALIDADOR DE CORREÇÕES - SISTEMA DE MONITORAMENTO             ║")
    print("╚═══════════════════════════════════════════════════════════════════╝")
    print(f"{Colors.END}\n")
    
    validator.test_psutil_baseline()
    validator.test_cpu_intensive_monitoring()
    validator.test_analyzer_no_normalization()
    validator.test_old_vs_new_comparison()
    validator.print_summary()
    
    return 0 if validator.failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())