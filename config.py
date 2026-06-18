from dataclasses import dataclass
from typing import Dict, List


@dataclass
class GatewayConfig:
    default_max_concurrent: int = 3
    default_timeout_sec: float = 5.0
    stats_window_size: int = 20
    error_threshold: float = 0.30  # 30%
    latency_threshold_ms: float = 2000  # 2 секунды
    min_concurrency: int = 1
    max_concurrency: int = 10
    concurrency_increment: float = 0.5
    concurrency_decrement: float = 1.0


@dataclass
class EmulatorConfig:
    scenario_a_delay_ms: float = 100  # < 200ms
    scenario_b_delay_ms: float = 4000  # 3-5 секунд
    scenario_c_error_rate: float = 0.40  # 30-50%


config = GatewayConfig()
emulator_config = EmulatorConfig()