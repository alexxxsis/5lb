import asyncio
import click
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional
from gateway import Gateway, StrategyType

# FastAPI приложение
app = FastAPI(
    title="Async Data Aggregation Gateway",
    description="Асинхронный шлюз агрегации данных с динамической балансировкой",
    version="1.0.0"
)

gateway = Gateway()


class AggregateRequest(BaseModel):
    urls: List[str] = Field(..., description="Список URL для запроса")
    strategy: str = Field(default="fixed", description="Стратегия: fixed, timeout_race, adaptive")
    max_concurrent: int = Field(default=3, ge=1, le=10, description="Макс. одновременных запросов")
    timeout_sec: float = Field(default=5.0, gt=0, description="Таймаут в секундах")


@app.post("/aggregate", response_model=dict)
async def aggregate_endpoint(request: AggregateRequest):
    """Агрегирует данные из нескольких внешних API"""
    try:
        strategy = StrategyType(request.strategy.lower())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid strategy: {request.strategy}")

    result = await gateway.aggregate(
        urls=request.urls,
        strategy=strategy,
        max_concurrent=request.max_concurrent,
        timeout_sec=request.timeout_sec
    )

    return result


@app.get("/health")
async def health_check():
    """Проверка работоспособности сервиса"""
    return {"status": "ok", "version": "1.0.0"}


@app.get("/")
async def root():
    """Корневой эндпоинт"""
    return {
        "message": "Async Data Aggregation Gateway",
        "docs": "/docs",
        "health": "/health"
    }


# CLI команды
@click.group()
def cli():
    """CLI для управления шлюзом"""
    pass


@cli.command()
@click.option('--host', default='0.0.0.0', help='Host to bind')
@click.option('--port', default=8000, help='Port to bind')
@click.option('--reload', is_flag=True, help='Enable auto-reload')
def serve(host, port, reload):
    """Запускает сервер"""
    # ЛЕНИВЫЙ ИМПОРТ — uvicorn импортируется только здесь!
    import uvicorn
    uvicorn.run("main:app", host=host, port=port, reload=reload)


@cli.command()
@click.option('--scenario', default='all', type=click.Choice(['A', 'B', 'C', 'all']))
@click.option('--repeats', default=10, help='Number of repeats per test')
@click.option('--output', default='report', help='Output directory')
def test(scenario, repeats, output):
    """Запускает тесты"""
    from tester import TestRunner

    async def run_tests():
        runner = TestRunner(output)
        if scenario == 'all':
            await runner.run_all(repeats)
        else:
            await runner.run_scenario(scenario, repeats)
        runner.print_summary()

        from visualizer import ResultsVisualizer
        viz = ResultsVisualizer(output)
        viz.generate_all()

    asyncio.run(run_tests())


if __name__ == '__main__':
    cli()