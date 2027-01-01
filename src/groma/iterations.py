"""
groma.iterations
==================
Iteration, Sprint, Phase, and Milestone Management Engine.
Flexible methodology support: Scrum, Waterfall, Wagile (hybrid), and Kanban.
Stores iteration schedules and milestone readiness in .groma/iterations.yaml.
"""

from __future__ import annotations
from groma.confdir import config_dir

from pathlib import Path
from typing import Any, Optional
from groma.fileio import load_yaml, save_yaml


class IterationStore:
    def __init__(self, root: Path):
        self.root = root
        self.iterations_file = config_dir(root) / "iterations.yaml"

    def load_iterations(self) -> list[dict[str, Any]]:
        if not self.iterations_file.exists():
            return []
        data = load_yaml(self.iterations_file)
        if isinstance(data, list):
            # Rows written by hand, the CLI or older versions may lack the methodology.
            return [{"methodology": "scrum", **it} if isinstance(it, dict) else it for it in data]
        return []

    def save_iterations(self, iterations: list[dict[str, Any]]) -> None:
        self.iterations_file.parent.mkdir(parents=True, exist_ok=True)
        save_yaml(self.iterations_file, iterations)

    def get_iteration(self, iteration_id: str) -> Optional[dict[str, Any]]:
        for it in self.load_iterations():
            if it.get("id") == iteration_id:
                return it
        return None

    def upsert_iteration(self, iteration_data: dict[str, Any]) -> dict[str, Any]:
        it_id = iteration_data.get("id")
        if not it_id:
            raise ValueError("Iteration 'id' parameter required")
        iterations = self.load_iterations()
        idx = next((i for i, it in enumerate(iterations) if it.get("id") == it_id), None)
        merged = {**iterations[idx], **iteration_data} if idx is not None else iteration_data
        start, end = str(merged.get("start_date") or ""), str(merged.get("end_date") or "")
        if start and end and end < start:       # ISO dates, so text order is date order
            raise ValueError(f"The iteration ends ({end}) before it starts ({start})")
        if idx is not None:
            iterations[idx] = merged
        else:
            iterations.append(iteration_data)
        self.save_iterations(iterations)
        return iteration_data

    def delete_iteration(self, iteration_id: str) -> bool:
        iterations = self.load_iterations()
        filtered = [it for it in iterations if it.get("id") != iteration_id]
        if len(filtered) < len(iterations):
            self.save_iterations(filtered)
            return True
        return False
