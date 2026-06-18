import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
import aiohttp
from config import config


class StrategyType(str, Enum):
    FIXED = "fixed"
    TIMEOUT_RACE = "timeout_race"
    ADAPTIVE = "adaptive"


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
        # Скользящее среднее за последние N запросов
        recent = self.response_times[-config.stats_window_size:]
        return sum(recent) / len(recent)

    def add_success(self, elapsed_ms: float):
        self.success_count += 1
        self.total_time_ms += elapsed_ms
        self.response_times.append(elapsed_ms)
        # Ограничиваем размер списка
        if len(self.response_times) > config.stats_window_size * 2:
            self.response_times = self.response_times[-config.stats_window_size:]

    def add_failure(self):
        self.failure_count += 1


@dataclass
class RequestResult:
    url: str
    status: Optional[int] = None
    data: Optional[Any] = None
    error: Optional[str] = None
    timeout: bool = False
    elapsed_ms: float = 0.0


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

        # Адаптивная корректировка concurrency
        self._adjust_concurrency(stats)

    def _adjust_concurrency(self, stats: RequestStats):
        """Корректирует количество одновременных запросов"""
        if stats.success_rate < (1 - config.error_threshold):
            # Высокий процент ошибок - уменьшаем concurrency
            stats.current_concurrency = max(
                config.min_concurrency,
                stats.current_concurrency - config.concurrency_decrement
            )
        elif stats.avg_ms > config.latency_threshold_ms:
            # Высокая задержка - уменьшаем concurrency
            stats.current_concurrency = max(
                config.min_concurrency,
                stats.current_concurrency - config.concurrency_decrement
            )
        elif stats.success_rate > 0.95 and stats.avg_ms < 500:
            # Стабильно быстрые и успешные ответы - увеличиваем
            stats.current_concurrency = min(
                config.max_concurrency,
                stats.current_concurrency + config.concurrency_increment
            )

    def get_adaptive_stats(self) -> Dict[str, Dict]:
        """Возвращает статистику для ответа API"""
        result = {}
        for url, stats in self.stats.items():
            # Извлекаем домен из URL
            from urllib.parse import urlparse
            parsed = urlparse(url)
            domain = parsed.netloc

            result[domain] = {
                "success_rate": round(stats.success_rate, 2),
                "avg_ms": round(stats.avg_ms, 2),
                "adjusted_concurrency": int(stats.current_concurrency)
            }
        return result


class Gateway:
    """Асинхронный шлюз агрегации данных"""

    def __init__(self):
        self.adaptive_manager = AdaptiveManager()

    async def fetch_url(self, session: aiohttp.ClientSession,
                        url: str, timeout_sec: float) -> RequestResult:
        """Выполняет запрос к одному URL"""
        start_time = time.time()
        try:
            async with session.get(url, timeout=timeout_sec) as response:
                elapsed_ms = (time.time() - start_time) * 1000
                data = await response.json()
                return RequestResult(
                    url=url,
                    status=response.status,
                    data=data,
                    elapsed_ms=elapsed_ms
                )
        except asyncio.TimeoutError:
            elapsed_ms = (time.time() - start_time) * 1000
            return RequestResult(
                url=url,
                timeout=True,
                elapsed_ms=elapsed_ms
            )
        except Exception as e:
            elapsed_ms = (time.time() - start_time) * 1000
            return RequestResult(
                url=url,
                status=500,
                error=str(e),
                elapsed_ms=elapsed_ms
            )

    async def execute_fixed_strategy(self, urls: List[str],
                                     max_concurrent: int,
                                     timeout_sec: float) -> List[RequestResult]:
        """Стратегия с фиксированным количеством одновременных запросов"""
        async with aiohttp.ClientSession() as session:
            semaphore = asyncio.Semaphore(max_concurrent)

            async def bounded_fetch(url):
                async with semaphore:
                    return await self.fetch_url(session, url, timeout_sec)

            tasks = [bounded_fetch(url) for url in urls]
            return await asyncio.gather(*tasks)

    async def execute_timeout_race_strategy(self, urls: List[str],
                                            timeout_sec: float) -> List[RequestResult]:
        """Стратегия гонки с таймаутом - все запросы одновременно"""
        async with aiohttp.ClientSession() as session:
            async def fetch_with_timeout(url):
                try:
                    return await asyncio.wait_for(
                        self.fetch_url(session, url, timeout_sec),
                        timeout=timeout_sec
                    )
                except asyncio.TimeoutError:
                    return RequestResult(url=url, timeout=True, elapsed_ms=timeout_sec * 1000)

            tasks = [fetch_with_timeout(url) for url in urls]
            return await asyncio.gather(*tasks)

    async def execute_adaptive_strategy(self, urls: List[str],
                                        max_concurrent: int,
                                        timeout_sec: float) -> List[RequestResult]:
        """Адаптивная стратегия с динамической балансировкой"""
        # Группируем URL по доменам
        from urllib.parse import urlparse
        domain_urls: Dict[str, List[str]] = {}
        for url in urls:
            domain = urlparse(url).netloc
            if domain not in domain_urls:
                domain_urls[domain] = []
            domain_urls[domain].append(url)

        results = []

        # Для каждого домена используем свою concurrency
        for domain, domain_url_list in domain_urls.items():
            stats = self.adaptive_manager.get_stats(domain)
            concurrency = int(stats.current_concurrency)

            # Выполняем запросы к домену с ограниченной конкуренцией
            async with aiohttp.ClientSession() as session:
                semaphore = asyncio.Semaphore(concurrency)

                async def bounded_fetch(url):
                    async with semaphore:
                        result = await self.fetch_url(session, url, timeout_sec)
                        # Обновляем статистику
                        success = result.status == 200 and not result.timeout
                        self.adaptive_manager.update_stats(
                            domain, success, result.elapsed_ms
                        )
                        return result

                tasks = [bounded_fetch(url) for url in domain_url_list]
                domain_results = await asyncio.gather(*tasks)
                results.extend(domain_results)

        return results

    async def aggregate(self, urls: List[str], strategy: StrategyType,
                        max_concurrent: int, timeout_sec: float) -> Dict:
        """Основной метод агрегации"""
        request_id = str(uuid.uuid4())
        start_time = time.time()

        # Выполняем запросы в зависимости от стратегии
        if strategy == StrategyType.FIXED:
            results = await self.execute_fixed_strategy(urls, max_concurrent, timeout_sec)
        elif strategy == StrategyType.TIMEOUT_RACE:
            results = await self.execute_timeout_race_strategy(urls, timeout_sec)
        else:  # ADAPTIVE
            results = await self.execute_adaptive_strategy(urls, max_concurrent, timeout_sec)

        total_time_ms = (time.time() - start_time) * 1000

        # Подсчитываем статистику
        successful = sum(1 for r in results if r.status == 200 and not r.timeout)
        failed = len(results) - successful

        # Формируем ответ
        response = {
            "request_id": request_id,
            "results": [
                {
                    "url": r.url,
                    "status": r.status,
                    "data": r.data,
                    "error": r.error,
                    "timeout": r.timeout,
                    "elapsed_ms": round(r.elapsed_ms, 2)
                }
                for r in results
            ],
            "summary": {
                "total": len(results),
                "successful": successful,
                "failed": failed,
                "total_time_ms": round(total_time_ms, 2),
                "strategy_used": strategy.value,
                "concurrent_used": max_concurrent
            }
        }

        # Добавляем адаптивную статистику если использовалась adaptive стратегия
        if strategy == StrategyType.ADAPTIVE:
            response["adaptive_stats"] = self.adaptive_manager.get_adaptive_stats()

        return response