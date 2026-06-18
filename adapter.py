from dataclasses import dataclass, field
from typing import Dict, List
from config import config


@dataclass
class RequestStats:
    """Статистика для одного URL"""
    success_count: int = 0
    failure_count: int = 0
    total_time_ms: float = 0.0
    response_times: List[float] = field(default_factory=list)
    current_concurrency: int = 3

    @property
    def success_rate(self) -> float:
        total = self.success_count + self.failure_count
        return self.success_count / total if total > 0 else 1.0

    @property
    def avg_ms(self) -> float:
        if not self.response_times:
            return 0.0
        recent = self.response_times[-config.stats_window_size:]
        return sum(recent) / len(recent)

    def add_success(self, elapsed_ms: float):
        self.success_count += 1
        self.total_time_ms += elapsed_ms
        self.response_times.append(elapsed_ms)
        if len(self.response_times) > config.stats_window_size * 2:
            self.response_times = self.response_times[-config.stats_window_size:]

    def add_failure(self):
        self.failure_count += 1


class AdaptiveManager:
    """Управляет адаптивной статистикой"""

    def __init__(self):
        self.stats: Dict[str, RequestStats] = {}

    def get_stats(self, url: str) -> RequestStats:
        if url not in self.stats:
            self.stats[url] = RequestStats(current_concurrency=config.default_max_concurrent)
        return self.stats[url]

    def update_stats(self, url: str, success: bool, elapsed_ms: float):
        stats = self.get_stats(url)
        if success:
            stats.add_success(elapsed_ms)
        else:
            stats.add_failure()
        self._adjust_concurrency(stats)

    def _adjust_concurrency(self, stats: RequestStats):
        """Корректирует количество одновременных запросов"""
        if stats.success_rate < (1 - config.error_threshold):
            stats.current_concurrency = max(
                config.min_concurrency,
                stats.current_concurrency - config.concurrency_decrement
            )
        elif stats.avg_ms > config.latency_threshold_ms:
            stats.current_concurrency = max(
                config.min_concurrency,
                stats.current_concurrency - config.concurrency_decrement
            )
        elif stats.success_rate > 0.95 and stats.avg_ms < 500:
            stats.current_concurrency = min(
                config.max_concurrency,
                stats.current_concurrency + config.concurrency_increment
            )

    def get_adaptive_stats(self) -> Dict[str, Dict]:
        """Возвращает статистику для ответа API"""
        from urllib.parse import urlparse
        result = {}
        for url, stats in self.stats.items():
            domain = urlparse(url).netloc
            result[domain] = {
                "success_rate": round(stats.success_rate, 2),
                "avg_ms": round(stats.avg_ms, 2),
                "adjusted_concurrency": int(stats.current_concurrency)
            }
        return result