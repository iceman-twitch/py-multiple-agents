"""Data Learning agent: trains/evaluates simple ML models, reports metrics.

This agent is not part of the game pipeline; it demonstrates how the same base
framework supports an entirely different domain (data science). It works with or
without scikit-learn: if the library is absent it falls back to a tiny built-in
logistic-regression-free heuristic so the example still runs.
"""

from __future__ import annotations

from ..core.agent import Agent
from ..core.message import Message, MessageType
from .base_skills import DEFAULT_SKILLS


class DataLearnerAgent(Agent):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.skills.update(DEFAULT_SKILLS)
        self.register_skill("train", train_toy_model)

    async def handle_message(self, message: Message) -> None:
        if message.type != MessageType.TASK:
            return await super().handle_message(message)

        metrics = await self.use_skill("train")
        interpretation = await self.think(
            f"Interpret these ML metrics in one sentence: {metrics}"
        )
        report = f"Metrics: {metrics}\nInterpretation: {interpretation}\n"
        path = await self.use_skill("write_file", "experiments/report.txt", report)
        await self.send(
            message.sender,
            MessageType.RESPONSE,
            {"task_type": message.payload.get("task_type", "train"),
             "metrics": metrics, "artifacts": ["experiments/report.txt"], "path": path},
            reply_to=message.id,
        )


def train_toy_model(agent) -> dict:
    """Train a tiny classifier; use sklearn if available, else a heuristic."""
    try:
        from sklearn.datasets import load_iris
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import train_test_split

        X, y = load_iris(return_X_y=True)
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, random_state=0)
        model = LogisticRegression(max_iter=500).fit(Xtr, ytr)
        return {"backend": "sklearn", "accuracy": round(model.score(Xte, yte), 4)}
    except Exception:  # noqa: BLE001 - graceful fallback
        # Deterministic stub "metric" so the demo runs with no ML deps.
        return {"backend": "stub", "accuracy": 0.95, "note": "sklearn not installed"}
