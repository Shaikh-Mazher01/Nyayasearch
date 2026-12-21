from types import SimpleNamespace

import pytest

from eval.run_ragas import (DailyLimitReached, expected_metrics, is_daily_limit, missing_metrics, score_missing)

TPD = ("Error code: 429 - Rate limit reached for model `m` in organization `o` service tier `on_demand` "
       "on tokens per day (TPD): Limit 200000, Used 198971, Requested 4000")


class FakeMetric:
    def __init__(self, value=None, error=None):
        self.value, self.error, self.calls = value, error, 0

    async def ascore(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return SimpleNamespace(value=self.value)


def record():
    return {"id": "q1", "question": "q", "answer": "a [BNS-318]", "contexts": ["c"]}


def test_daily_limit_detection():
    assert is_daily_limit(RuntimeError(TPD))
    assert not is_daily_limit(RuntimeError("Error code: 429 - requests per minute (RPM)"))
    assert not is_daily_limit(RuntimeError("connection reset"))


def test_expected_and_missing_metrics():
    assert expected_metrics("q1", {}) == ["faithfulness", "answer_relevancy", "context_precision"]
    assert expected_metrics("q1", {"q1": "ref"})[-1] == "context_recall"
    assert missing_metrics({"faithfulness": 0.8, "answer_relevancy": None}, expected_metrics("q1", {})) == \
        ["answer_relevancy", "context_precision"]


async def test_only_missing_metrics_are_computed():
    metrics = {n: FakeMetric(0.5) for n in ("faithfulness", "answer_relevancy", "context_precision", "context_recall")}
    rec = record() | {"faithfulness": 0.9}                              # already scored earlier
    out = await score_missing(rec, metrics, {})
    assert metrics["faithfulness"].calls == 0 and out["faithfulness"] == 0.9
    assert out["answer_relevancy"] == 0.5 and out["context_precision"] == 0.5 and "context_recall" not in out
    assert "errors" not in out


async def test_errors_are_recorded_never_scored_as_zero():
    metrics = {"faithfulness": FakeMetric(0.7), "answer_relevancy": FakeMetric(error=ValueError("bad json")),
               "context_precision": FakeMetric(0.4)}
    out = await score_missing(record(), metrics, {})
    assert "answer_relevancy" not in out and "answer_relevancy" in out["errors"]
    assert out["faithfulness"] == 0.7 and out["context_precision"] == 0.4


async def test_daily_limit_stops_the_run_and_keeps_finished_metrics():
    metrics = {"faithfulness": FakeMetric(0.7), "answer_relevancy": FakeMetric(0.6),
               "context_precision": FakeMetric(error=RuntimeError(TPD))}
    rec = record()
    with pytest.raises(DailyLimitReached):
        await score_missing(rec, metrics, {})
    assert rec["faithfulness"] == 0.7 and rec["answer_relevancy"] == 0.6 and "context_precision" not in rec
