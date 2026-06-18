import asyncio
import json
import time
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Dict
import httpx
from emulator import start_emulator, stop_emulator
from gateway import Gateway, StrategyType


@dataclass
class TestMetrics:
    strategy: str
    scenario: str
    total_time_ms: float
    successful_requests: int
    failed_requests: int
    timeouts: int
    avg_response_time_ms: float
    concurrency_changes: List[int]


class TestRunner:
    """Система тестирования шлюза"""

    def __init__(self, output_dir: str = "report"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.metrics: List[TestMetrics] = []

    async def run_scenario(self, scenario: str, repeats: int = 10):
        """Запускает тесты для одного сценария"""
        print(f"\n=== Запуск сценария {scenario} ===")

        # Запускаем 3 эмулятора на разных портах
        ports = [8001, 8002, 8003]
        emulators = []
        runners = []

        for port in ports:
            emulator, runner = await start_emulator(scenario, port)
            emulators.append(emulator)
            runners.append(runner)

        # Даем эмуляторам время запуститься
        await asyncio.sleep(0.5)

        gateway = Gateway()
        urls = [
            f"http://localhost:8001/data",
            f"http://localhost:8002/status",
            f"http://localhost:8003/info"
        ]

        # Тестируем все три стратегии
        for strategy in [StrategyType.FIXED, StrategyType.TIMEOUT_RACE, StrategyType.ADAPTIVE]:
            print(f"\nТестирование стратегии: {strategy.value}")

            for i in range(repeats):
                start = time.time()
                result = await gateway.aggregate(
                    urls=urls,
                    strategy=strategy,
                    max_concurrent=3,
                    timeout_sec=5.0
                )
                elapsed = (time.time() - start) * 1000

                # Считаем таймауты
                timeouts = sum(1 for r in result['results'] if r.get('timeout', False))

                # Считаем успешные и неудачные
                successful = result['summary']['successful']
                failed = result['summary']['failed']

                # Среднее время ответа
                avg_response = sum(r['elapsed_ms'] for r in result['results']) / len(result['results'])

                # Для adaptive стратегии отслеживаем изменения concurrency
                concurrency_changes = []
                if strategy == StrategyType.ADAPTIVE and 'adaptive_stats' in result:
                    for domain, stats in result['adaptive_stats'].items():
                        concurrency_changes.append(stats['adjusted_concurrency'])

                metrics = TestMetrics(
                    strategy=strategy.value,
                    scenario=scenario,
                    total_time_ms=elapsed,
                    successful_requests=successful,
                    failed_requests=failed,
                    timeouts=timeouts,
                    avg_response_time_ms=avg_response,
                    concurrency_changes=concurrency_changes
                )

                self.metrics.append(metrics)

                if (i + 1) % 5 == 0:
                    print(f"  Выполнено {i + 1}/{repeats} запросов")

        # Останавливаем эмуляторы
        for runner in runners:
            await stop_emulator(runner)

        print(f"\nСценарий {scenario} завершен")

    async def run_all(self, repeats: int = 10):
        """Запускает все сценарии"""
        for scenario in ['A', 'B', 'C']:
            await self.run_scenario(scenario, repeats)

        # Сохраняем результаты
        self.save_results()

    def save_results(self):
        """Сохраняет результаты в JSON и CSV"""
        # JSON
        json_file = self.output_dir / "test_results.json"
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump([asdict(m) for m in self.metrics], f, indent=2, ensure_ascii=False)
        print(f"\nРезультаты сохранены в {json_file}")

        # CSV
        csv_file = self.output_dir / "test_results.csv"
        with open(csv_file, 'w', encoding='utf-8') as f:
            f.write("strategy,scenario,total_time_ms,successful,failed,timeouts,avg_response_ms\n")
            for m in self.metrics:
                f.write(f"{m.strategy},{m.scenario},{m.total_time_ms:.2f},"
                        f"{m.successful_requests},{m.failed_requests},{m.timeouts},"
                        f"{m.avg_response_time_ms:.2f}\n")
        print(f"CSV сохранен в {csv_file}")

    def print_summary(self):
        """Выводит сводку результатов"""
        print("\n" + "=" * 60)
        print("СВОДКА РЕЗУЛЬТАТОВ")
        print("=" * 60)

        # Группируем по сценариям и стратегиям
        from collections import defaultdict
        grouped = defaultdict(list)
        for m in self.metrics:
            key = (m.scenario, m.strategy)
            grouped[key].append(m)

        for (scenario, strategy), metrics_list in sorted(grouped.items()):
            avg_time = sum(m.total_time_ms for m in metrics_list) / len(metrics_list)
            avg_success = sum(m.successful_requests for m in metrics_list) / len(metrics_list)
            avg_timeouts = sum(m.timeouts for m in metrics_list) / len(metrics_list)

            total_requests = metrics_list[0].successful_requests + metrics_list[0].failed_requests

            print(f"\nСценарий {scenario}, Стратегия {strategy}:")
            print(f"  Среднее время: {avg_time:.2f} ms")
            print(f"  Успешных запросов: {avg_success:.1f}/{total_requests}")
            print(f"  Таймаутов: {avg_timeouts:.1f}")


async def main():
    import argparse
    parser = argparse.ArgumentParser(description='Test Async Gateway')
    parser.add_argument('--scenario', default='all', choices=['A', 'B', 'C', 'all'])
    parser.add_argument('--repeats', type=int, default=10)
    parser.add_argument('--output', default='report')

    args = parser.parse_args()

    runner = TestRunner(args.output)

    if args.scenario == 'all':
        await runner.run_all(args.repeats)
    else:
        await runner.run_scenario(args.scenario, args.repeats)

    runner.print_summary()


if __name__ == '__main__':
    asyncio.run(main())