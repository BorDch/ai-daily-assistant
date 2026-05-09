from __future__ import annotations

import argparse
import json
import logging
import os
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from src.clients import QwenClient, QwenConfig
from src.evaluation.metrics import MetricAccumulator
from src.models import Blocker, Task
from src.parsers import DailyParser, LLMDailyParser


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _task_set(tasks: Sequence[Task]) -> set:
    normalized = set()
    for task in tasks:
        normalized.add((_normalize(task.title), (task.task_id or "").lower()))
    return normalized


def _blocker_set(blockers: Sequence[Blocker]) -> set:
    normalized = set()
    for blocker in blockers:
        normalized.add((_normalize(blocker.description), (blocker.related_task or "").lower()))
    return normalized


def _clean_title(text: str) -> str:
    text = text.lower()
    text = re.sub(r"^[—\-\s]+", "", text)
    text = re.sub(r"[.,;]+$", "", text)
    for _ in range(3):
        text = re.sub(
            r"^(вчера|сегодня|планирую|начну|начал|начинаю|буду|продолжаю|продолжу|сделал|сделаю|делаю|доделаю|завершена|закрыл|занимался|пишу|стартую|правил|added|add|finalize|working on|investigate|start|starting)\s+",
            "",
            text,
            flags=re.IGNORECASE,
        )
    return text.strip()


def _similar(a: str, b: str, threshold: float = 0.8) -> bool:
    return SequenceMatcher(None, a, b).ratio() >= threshold


def _load_env_file(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _mask_token(token: Optional[str]) -> str:
    if not token:
        return "<empty>"
    if len(token) <= 6:
        return "<hidden>"
    return token[:3] + "***" + token[-3:]


def _ensure_logger(log_file: Optional[Path]) -> logging.Logger:
    """
    Логгер пишет только в файл, если он указан.
    Если логгер уже настроен (handlers есть) — возвращает его как есть.
    """
    logger = logging.getLogger("eval_log")
    if logger.handlers:
        return logger

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(log_file, encoding="utf-8")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


def _match_tasks(
    expected: Sequence[Task], predicted: Sequence[Task], threshold: float = 0.8
) -> Tuple[int, int, int, set, set, set, List[Tuple[str, str, float]]]:
    exp_left = list(range(len(expected)))
    matches: List[Tuple[int, int]] = []
    match_scores: List[Tuple[str, str, float]] = []

    for p_idx, pred in enumerate(predicted):
        best = None
        best_score = threshold
        p_id = (pred.task_id or "").lower()
        p_title = _clean_title(pred.title)
        for e_idx in exp_left:
            exp = expected[e_idx]
            e_id = (exp.task_id or "").lower()
            e_title = _clean_title(exp.title)
            if p_id and e_id and p_id == e_id:
                best = (p_idx, e_idx)
                best_score = 1.0
                break
            current_threshold = threshold if (p_id or e_id) else 0.75
            score = SequenceMatcher(None, p_title, e_title).ratio()
            if score >= best_score:
                best_score = score
                best = (p_idx, e_idx)
        if best:
            matches.append(best)
            exp_left.remove(best[1])
            match_scores.append((pred.title, expected[best[1]].title, best_score))

    tp = len(matches)
    fp = len(predicted) - tp
    fn = len(expected) - tp

    tp_items = set(
        [
            (
                _normalize(expected[e].title),
                (expected[e].task_id or "").lower(),
            )
            for _, e in matches
        ]
    )
    fp_items = set(
        [
            (_normalize(pred.title), (pred.task_id or "").lower())
            for idx, pred in enumerate(predicted)
            if idx not in [m[0] for m in matches]
        ]
    )
    fn_items = set(
        [
            (_normalize(expected[idx].title), (expected[idx].task_id or "").lower())
            for idx in range(len(expected))
            if idx not in [m[1] for m in matches]
        ]
    )
    return tp, fp, fn, tp_items, fp_items, fn_items, match_scores


def _match_blockers(
    expected: Sequence[Blocker], predicted: Sequence[Blocker], threshold: float = 0.8
) -> Tuple[int, int, int, set, set, set, List[Tuple[str, str, float]]]:
    exp_left = list(range(len(expected)))
    matches: List[Tuple[int, int]] = []
    match_scores: List[Tuple[str, str, float]] = []

    for p_idx, pred in enumerate(predicted):
        best = None
        best_score = threshold
        p_id = (pred.related_task or "").lower()
        p_title = _clean_title(pred.description)
        for e_idx in exp_left:
            exp = expected[e_idx]
            e_id = (exp.related_task or "").lower()
            e_title = _clean_title(exp.description)
            if p_id and e_id and p_id == e_id:
                best = (p_idx, e_idx)
                best_score = 1.0
                break
            current_threshold = threshold if (p_id or e_id) else 0.7
            score = SequenceMatcher(None, p_title, e_title).ratio()
            if score >= best_score:
                best_score = score
                best = (p_idx, e_idx)
        if best:
            matches.append(best)
            exp_left.remove(best[1])
            match_scores.append((pred.description, expected[best[1]].description, best_score))

    tp = len(matches)
    fp = len(predicted) - tp
    fn = len(expected) - tp

    tp_items = set(
        [
            (
                _normalize(expected[e].description),
                (expected[e].related_task or "").lower(),
            )
            for _, e in matches
        ]
    )
    fp_items = set(
        [
            (_normalize(pred.description), (pred.related_task or "").lower())
            for idx, pred in enumerate(predicted)
            if idx not in [m[0] for m in matches]
        ]
    )
    fn_items = set(
        [
            (_normalize(expected[idx].description), (expected[idx].related_task or "").lower())
            for idx in range(len(expected))
            if idx not in [m[1] for m in matches]
        ]
    )
    return tp, fp, fn, tp_items, fp_items, fn_items, match_scores


def evaluate_dataset(
    dataset_path: Path,
    parser: DailyParser,
    logger: Optional[logging.Logger] = None,
    parser_name: str = "local",
    error_logger: Optional[logging.Logger] = None,
) -> Dict[str, float]:
    accumulator = MetricAccumulator()
    fallback_count = 0
    network_errors = 0
    latency_sum = 0
    total = 0
    status_confusion: Dict[str, int] = {}

    data = _load_records(dataset_path)

    for idx, record in enumerate(data):
        raw_text = record.get("raw_text", "")
        expected_status = record.get("expected_status", "invalid")
        expected_parsed = record.get("expected_parsed") or {}
        total += 1

        if isinstance(parser, LLMDailyParser):
            predicted = parser.parse(raw_text, debug_logger=logger)
        else:
            predicted = parser.parse(raw_text)

        is_status_correct = predicted.parse_status == expected_status
        accumulator.add_status(is_status_correct, predicted.confidence)
        key = f"{expected_status}->{predicted.parse_status}"
        status_confusion[key] = status_confusion.get(key, 0) + 1

        # fallback stats
        if isinstance(parser, LLMDailyParser):
            if getattr(predicted, "llm_fallback", False):
                fallback_count += 1
                if getattr(predicted, "fallback_reason", "") == "network_error":
                    network_errors += 1
            latency_sum += getattr(predicted, "llm_latency_ms", 0)

        expected_tasks_list = _load_tasks(expected_parsed.get("tasks_yesterday", [])) + _load_tasks(
            expected_parsed.get("tasks_today", [])
        )
        predicted_tasks_list = predicted.tasks_yesterday + predicted.tasks_today
        (
            tp_tasks,
            fp_tasks,
            fn_tasks,
            tp_tasks_set,
            fp_tasks_set,
            fn_tasks_set,
            match_scores_tasks,
        ) = _match_tasks(expected_tasks_list, predicted_tasks_list)
        accumulator.add_tasks(tp_tasks, fp_tasks, fn_tasks)

        expected_blockers_list = _load_blockers(expected_parsed.get("blockers", []))
        predicted_blockers_list = predicted.blockers
        (
            tp_blockers,
            fp_blockers,
            fn_blockers,
            tp_blockers_set,
            fp_blockers_set,
            fn_blockers_set,
            match_scores_blockers,
        ) = _match_blockers(expected_blockers_list, predicted_blockers_list)
        accumulator.add_blockers(tp_blockers, fp_blockers, fn_blockers)

        _log_sample(
            logger=logger,
            record=record,
            index=idx,
            parser_name=parser_name,
            predicted_status=predicted.parse_status,
            predicted_confidence=predicted.confidence,
            predicted_tasks=_task_set(predicted_tasks_list),
            expected_tasks=_task_set(expected_tasks_list),
            tp_tasks=tp_tasks_set,
            fp_tasks=fp_tasks_set,
            fn_tasks=fn_tasks_set,
            predicted_blockers=_blocker_set(predicted_blockers_list),
            expected_blockers=_blocker_set(expected_blockers_list),
            tp_blockers=tp_blockers_set,
            fp_blockers=fp_blockers_set,
            fn_blockers=fn_blockers_set,
            predicted_parsed=predicted.to_dict(),
            expected_parsed=expected_parsed,
            match_scores_tasks=match_scores_tasks,
            match_scores_blockers=match_scores_blockers,
            raw_text=raw_text,
            llm_fallback=getattr(predicted, "llm_fallback", False),
            fallback_reason=getattr(predicted, "fallback_reason", None),
            llm_latency_ms=getattr(predicted, "llm_latency_ms", None),
            predicted_tasks_list=predicted_tasks_list,
            expected_tasks_list=expected_tasks_list,
        )

        if error_logger:
            if (not is_status_correct) or fp_tasks_set or fn_tasks_set or fp_blockers_set or fn_blockers_set:
                error_logger.info(
                    json.dumps(
                        {
                            "answer_id": record.get("answer_id"),
                            "error_type": "status_mismatch"
                            if not is_status_correct
                            else "tasks_blockers_mismatch",
                            "raw_text": raw_text,
                            "expected_status": expected_status,
                            "predicted_status": predicted.parse_status,
                            "tasks_fp": list(fp_tasks_set),
                            "tasks_fn": list(fn_tasks_set),
                            "blockers_fp": list(fp_blockers_set),
                            "blockers_fn": list(fn_blockers_set),
                            "predicted_parsed": predicted.to_dict(),
                            "expected_parsed": expected_parsed,
                        },
                        ensure_ascii=False,
                    )
                )

    metrics = accumulator.report()
    if logger:
        logger.info(
            json.dumps(
                {
                    "event": "summary_extended",
                    "fallback_rate": round(fallback_count / total, 3) if total else 0.0,
                    "network_error_rate": round(network_errors / total, 3) if total else 0.0,
                    "avg_llm_latency_ms": round(latency_sum / max(total, 1), 1),
                    "status_confusion_matrix": status_confusion,
                },
                ensure_ascii=False,
            )
        )
    return metrics


def _load_records(path: Path) -> List[Dict]:
    if path.suffix.lower() == ".jsonl":
        records: List[Dict] = []
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                records.append(json.loads(line))
        return records

    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _load_tasks(raw_tasks: Sequence[Dict]) -> List[Task]:
    tasks: List[Task] = []
    for item in raw_tasks:
        tasks.append(
            Task(
                title=item.get("title", ""),
                task_id=item.get("task_id"),
                status=item.get("status", ""),
            )
        )
    return tasks


def _load_blockers(raw_blockers: Sequence[Dict]) -> List[Blocker]:
    blockers: List[Blocker] = []
    for item in raw_blockers:
        blockers.append(
            Blocker(
                description=item.get("description", ""),
                related_task=item.get("related_task"),
                severity=item.get("severity", "medium"),
            )
        )
    return blockers


def _log_sample(
    logger: Optional[logging.Logger],
    record: Dict,
    index: int,
    parser_name: str,
    predicted_status: str,
    predicted_confidence: float,
    predicted_tasks: set,
    expected_tasks: set,
    tp_tasks: set,
    fp_tasks: set,
    fn_tasks: set,
    predicted_blockers: set,
    expected_blockers: set,
    tp_blockers: set,
    fp_blockers: set,
    fn_blockers: set,
    predicted_parsed: Dict,
    expected_parsed: Dict,
    match_scores_tasks: List[Tuple[str, str, float]],
    match_scores_blockers: List[Tuple[str, str, float]],
    raw_text: str,
    llm_fallback: bool,
    fallback_reason: Optional[str],
    llm_latency_ms: Optional[int],
    predicted_tasks_list: List[Task],
    expected_tasks_list: List[Task],
) -> None:
    if not logger:
        return
    payload = {
        "index": index,
        "parser": parser_name,
        "answer_id": record.get("answer_id"),
        "user": record.get("user"),
        "raw_text": record.get("raw_text"),
        "expected_status": record.get("expected_status"),
        "predicted_status": predicted_status,
        "predicted_confidence": predicted_confidence,
        "status_match": predicted_status == record.get("expected_status"),
        "tasks_expected": list(expected_tasks),
        "tasks_predicted": list(predicted_tasks),
        "tasks_tp": list(tp_tasks),
        "tasks_fp": list(fp_tasks),
        "tasks_fn": list(fn_tasks),
        "blockers_expected": list(expected_blockers),
        "blockers_predicted": list(predicted_blockers),
        "blockers_tp": list(tp_blockers),
        "blockers_fp": list(fp_blockers),
        "blockers_fn": list(fn_blockers),
        "expected_parsed": expected_parsed,
        "predicted_parsed": predicted_parsed,
        "llm_fallback": llm_fallback,
        "fallback_reason": fallback_reason,
        "match_scores_tasks": match_scores_tasks,
        "match_scores_blockers": match_scores_blockers,
        "tasks_predicted_clean": [_clean_title(t.title) for t in predicted_tasks_list],
        "tasks_expected_clean": [_clean_title(t.title) for t in expected_tasks_list],
        "input_char_count": len(raw_text),
        "input_word_count": len(raw_text.split()),
        "llm_latency_ms": llm_latency_ms,
    }
    logger.info(json.dumps(payload, ensure_ascii=False))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate the daily report parser on a JSON dataset."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("data/llm_test_dataset.json"),
        help="Path to a JSON dataset with expected parsing results.",
    )
    parser.add_argument(
        "--parser",
        choices=["local", "llm"],
        default="local",
        help="Use local heuristic parser or Qwen LLM parser.",
    )
    parser.add_argument(
        "--qwen-token",
        default=None,
        help="Qwen API token (or env QWEN_API_TOKEN).",
    )
    parser.add_argument(
        "--qwen-endpoint",
        default=os.environ.get(
            "QWEN_API_ENDPOINT",
            "https://your-qwen-endpoint/v1/chat/completions",
        ),
        help="Qwen inference endpoint.",
    )
    parser.add_argument(
        "--qwen-model",
        default=os.environ.get("QWEN_MODEL", "Qwen/Qwen2.5-32B"),
        help="Model name for OpenAI-compatible endpoint.",
    )
    parser.add_argument(
        "--qwen-max-new-tokens",
        type=int,
        default=256,
        help="Generation limit for Qwen parser.",
    )
    parser.add_argument(
        "--qwen-temperature",
        type=float,
        default=0.0,
        help="Sampling temperature for Qwen parser.",
    )
    parser.add_argument(
        "--qwen-top-p",
        type=float,
        default=None,
        help="Optional top_p for nucleus sampling.",
    )
    parser.add_argument(
        "--qwen-timeout",
        type=int,
        default=20,
        help="HTTP timeout in seconds for Qwen parser.",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=Path("reports/run_log.jsonl"),
        help="Path to write per-record logs (JSON lines). Default: reports/run_log.jsonl",
    )
    parser.add_argument(
        "--error-log",
        type=Path,
        default=None,
        help="Optional path to write only mismatches/errors (JSON lines).",
    )
    parser.add_argument(
        "--parser-name",
        default=None,
        help="Optional custom parser name to be written into logs.",
    )
    return parser.parse_args()


def main() -> None:
    _load_env_file()
    args = parse_args()
    logger = _ensure_logger(args.log_file)
    error_logger = _ensure_logger(args.error_log) if args.error_log else None
    logger.info(
        json.dumps(
            {
                "event": "startup",
                "dataset": str(args.dataset),
                "parser": args.parser,
                "qwen_endpoint": args.qwen_endpoint,
                "qwen_token": _mask_token(args.qwen_token or os.environ.get("QWEN_API_TOKEN")),
                "log_file": str(args.log_file) if args.log_file else "<stdout>",
                "parser_name": args.parser_name or args.parser,
            },
            ensure_ascii=False,
        )
    )

    if args.parser == "llm":
        qwen_config = QwenConfig(
            endpoint=args.qwen_endpoint,
            token=args.qwen_token,
            model=args.qwen_model,
            max_new_tokens=args.qwen_max_new_tokens,
            temperature=args.qwen_temperature,
            top_p=args.qwen_top_p,
            timeout=args.qwen_timeout,
        )
        parser = LLMDailyParser(client=QwenClient(qwen_config))
    else:
        parser = DailyParser()

    parser_name = args.parser_name or args.parser
    if not args.dataset.exists():
        logger.error(json.dumps({"event": "error", "message": f"Dataset not found: {args.dataset}"}))
        raise FileNotFoundError(f"Dataset not found: {args.dataset}")

    metrics = evaluate_dataset(args.dataset, parser, logger, parser_name=parser_name, error_logger=error_logger)
    print(f"Dataset: {args.dataset}")
    for key, value in metrics.items():
        print(f"{key}: {value}")

    if logger:
        summary = {"summary_metrics": metrics, "parser": parser_name, "dataset": str(args.dataset)}
        logger.info(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
