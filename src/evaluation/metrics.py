from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass
class MetricAccumulator:
    status_correct: int = 0
    total: int = 0
    task_tp: int = 0
    task_fp: int = 0
    task_fn: int = 0
    blocker_tp: int = 0
    blocker_fp: int = 0
    blocker_fn: int = 0
    brier_sum: float = 0.0

    def add_status(self, is_correct: bool, confidence: float) -> None:
        self.total += 1
        self.status_correct += int(is_correct)
        self.brier_sum += (confidence - int(is_correct)) ** 2

    def add_tasks(self, tp: int, fp: int, fn: int) -> None:
        self.task_tp += tp
        self.task_fp += fp
        self.task_fn += fn

    def add_blockers(self, tp: int, fp: int, fn: int) -> None:
        self.blocker_tp += tp
        self.blocker_fp += fp
        self.blocker_fn += fn

    def precision(self, tp: int, fp: int) -> float:
        denom = tp + fp
        return tp / denom if denom else 0.0

    def recall(self, tp: int, fn: int) -> float:
        denom = tp + fn
        return tp / denom if denom else 0.0

    def f1(self, precision: float, recall: float) -> float:
        denom = precision + recall
        return 2 * precision * recall / denom if denom else 0.0

    def report(self) -> Dict[str, float]:
        status_accuracy = self.status_correct / self.total if self.total else 0.0

        task_precision = self.precision(self.task_tp, self.task_fp)
        task_recall = self.recall(self.task_tp, self.task_fn)
        task_f1 = self.f1(task_precision, task_recall)

        blocker_precision = self.precision(self.blocker_tp, self.blocker_fp)
        blocker_recall = self.recall(self.blocker_tp, self.blocker_fn)
        blocker_f1 = self.f1(blocker_precision, blocker_recall)

        brier = self.brier_sum / self.total if self.total else 0.0

        return {
            "status_accuracy": round(status_accuracy, 3),
            "precision_tasks": round(task_precision, 3),
            "recall_tasks": round(task_recall, 3),
            "f1_tasks": round(task_f1, 3),
            "precision_blockers": round(blocker_precision, 3),
            "recall_blockers": round(blocker_recall, 3),
            "f1_blockers": round(blocker_f1, 3),
            "brier": round(brier, 3),
        }
