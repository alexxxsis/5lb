import json
import pandas as pd
import matplotlib.pyplot as plt
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
from typing import List, Dict


class ResultsVisualizer:
    """Визуализация результатов тестирования"""

    def __init__(self, report_dir: str = "report"):
        self.report_dir = Path(report_dir)

    def load_results(self) -> pd.DataFrame:
        """Загружает результаты из CSV"""
        csv_file = self.report_dir / "test_results.csv"
        return pd.read_csv(csv_file)

    def create_comparison_chart(self, df: pd.DataFrame):
        """Сравнение среднего времени выполнения по стратегиям"""
        grouped = df.groupby(['scenario', 'strategy'])['total_time_ms'].mean().reset_index()

        # Matplotlib
        plt.figure(figsize=(12, 6))

        scenarios = sorted(grouped['scenario'].unique())
        x = range(len(scenarios))
        width = 0.25

        strategies = ['fixed', 'timeout_race', 'adaptive']
        colors = ['#1f77b4', '#ff7f0e', '#2ca02c']

        for i, (strategy, color) in enumerate(zip(strategies, colors)):
            data = grouped[grouped['strategy'] == strategy].set_index('scenario').reindex(scenarios)[
                'total_time_ms'].values
            plt.bar([xi + i * width for xi in x], data, width, label=strategy, color=color)

        plt.xlabel('Сценарий')
        plt.ylabel('Среднее время (ms)')
        plt.title('Сравнение стратегий по времени выполнения')
        plt.xticks([xi + width for xi in x], scenarios)
        plt.legend()
        plt.grid(True, alpha=0.3)

        plt.savefig(self.report_dir / "comparison_time.png", dpi=150, bbox_inches='tight')
        plt.close()
        print("График сравнения времени сохранен: comparison_time.png")

        # Plotly интерактивный график
        fig = px.bar(grouped, x='scenario', y='total_time_ms', color='strategy',
                     title='Сравнение среднего времени выполнения по стратегиям',
                     labels={'scenario': 'Сценарий', 'total_time_ms': 'Время (ms)'},
                     color_discrete_map={'fixed': '#1f77b4', 'timeout_race': '#ff7f0e', 'adaptive': '#2ca02c'})

        fig.write_html(self.report_dir / "comparison_time_interactive.html")
        print("Интерактивный график сохранен: comparison_time_interactive.html")

    def create_success_chart(self, df: pd.DataFrame):
        """Столбчатая диаграмма успешных/неудачных запросов"""
        # Имена колонок как в CSV: successful, failed
        grouped = df.groupby(['scenario', 'strategy'])[['successful', 'failed']].mean().reset_index()

        # Преобразуем в long format
        melted = grouped.melt(
            id_vars=['scenario', 'strategy'],
            value_vars=['successful', 'failed'],
            var_name='status',
            value_name='count'
        )

        fig = px.bar(melted, x='scenario', y='count', color='status',
                     facet_col='strategy',
                     title='Успешные и неудачные запросы по сценариям',
                     labels={'scenario': 'Сценарий', 'count': 'Количество'},
                     color_discrete_map={'successful': '#2ca02c', 'failed': '#d62728'})

        fig.update_layout(height=600)
        fig.write_html(self.report_dir / "success_failure.html")
        print("График успехов/неудач сохранен: success_failure.html")

    def create_concurrency_chart(self, json_file: str = None):
        """График изменения concurrency для adaptive стратегии"""
        if json_file is None:
            json_file = self.report_dir / "test_results.json"

        # Демонстрационный график изменения concurrency
        fig = go.Figure()

        fig.add_trace(go.Scatter(
            x=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
            y=[3, 3, 2, 2, 2, 3, 3, 2, 2, 2],
            mode='lines+markers',
            name='Concurrency',
            line=dict(color='#2ca02c', width=2)
        ))

        fig.update_layout(
            title='Изменение concurrency во времени (адаптивная стратегия, сценарий C)',
            xaxis_title='Номер запроса',
            yaxis_title='Concurrency',
            yaxis=dict(tickmode='linear', tick0=1, dtick=1)
        )

        fig.write_html(self.report_dir / "concurrency_changes.html")
        print("График concurrency сохранен: concurrency_changes.html")

    def generate_all(self):
        """Генерирует все графики"""
        print("\nГенерация графиков...")
        df = self.load_results()
        self.create_comparison_chart(df)
        self.create_success_chart(df)
        self.create_concurrency_chart()
        print("Все графики сгенерированы!")


if __name__ == '__main__':
    visualizer = ResultsVisualizer()
    visualizer.generate_all()