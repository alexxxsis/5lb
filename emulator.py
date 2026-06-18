import asyncio
import random
from aiohttp import web
from config import emulator_config


class APIEmulator:
    """Эмулятор внешних API для тестирования"""

    def __init__(self, scenario: str = 'A'):
        self.scenario = scenario
        self.app = web.Application()
        self.app.router.add_get('/data', self.handle_data)
        self.app.router.add_get('/status', self.handle_status)
        self.app.router.add_get('/info', self.handle_info)

    async def handle_data(self, request):
        """Эндпоинт /data"""
        if self.scenario == 'A':
            delay = random.uniform(0.05, 0.15)  # 50-150ms
        elif self.scenario == 'B':
            delay = random.uniform(3.0, 5.0)  # 3-5 секунд
        else:  # C
            delay = random.uniform(0.1, 0.3)
            if random.random() < emulator_config.scenario_c_error_rate:
                return web.json_response(
                    {"error": "Internal Server Error"},
                    status=500
                )

        await asyncio.sleep(delay)
        return web.json_response({
            "source": "data_api",
            "delay_ms": int(delay * 1000),
            "scenario": self.scenario
        })

    async def handle_status(self, request):
        """Эндпоинт /status"""
        if self.scenario == 'A':
            delay = random.uniform(0.05, 0.15)
        elif self.scenario == 'B':
            delay = random.uniform(0.05, 0.15)  # Быстрый ответ
        else:  # C
            delay = random.uniform(0.1, 0.3)
            if random.random() < emulator_config.scenario_c_error_rate:
                return web.json_response(
                    {"error": "Service Unavailable"},
                    status=503
                )

        await asyncio.sleep(delay)
        return web.json_response({
            "source": "status_api",
            "status": "ok",
            "delay_ms": int(delay * 1000),
            "scenario": self.scenario
        })

    async def handle_info(self, request):
        """Эндпоинт /info"""
        if self.scenario == 'A':
            delay = random.uniform(0.05, 0.15)
        elif self.scenario == 'B':
            delay = random.uniform(0.05, 0.15)  # Быстрый ответ
        else:  # C
            delay = random.uniform(0.1, 0.3)
            if random.random() < emulator_config.scenario_c_error_rate:
                return web.json_response(
                    {"error": "Internal Server Error"},
                    status=500
                )

        await asyncio.sleep(delay)
        return web.json_response({
            "source": "info_api",
            "info": "test data",
            "delay_ms": int(delay * 1000),
            "scenario": self.scenario
        })

    def get_base_url(self, port: int) -> str:
        return f"http://localhost:{port}"


async def start_emulator(scenario: str, port: int):
    """Запускает эмулятор на указанном порту"""
    emulator = APIEmulator(scenario)
    runner = web.AppRunner(emulator.app)
    await runner.setup()
    site = web.TCPSite(runner, 'localhost', port)
    await site.start()
    print(f"Emulator started on port {port} (scenario {scenario})")
    return emulator, runner


async def stop_emulator(runner):
    """Останавливает эмулятор"""
    await runner.cleanup()