"""The eval's scoring helpers (the live eval itself costs money and runs by hand)."""

from ascend.eval import miss, report, spearman


def test_miss_and_rank_correlation():
    assert miss(7.5, 7, 8) == 0 and miss(9.2, 7, 8) == 1.2 and miss(5.0, 6, 8) == 1.0
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == -1.0
    assert spearman([1, 2], [1, 2]) is None


def test_report_counts_hits_and_errors():
    rows = [{"id": "a", "category": "strong", "fit_min": 7, "fit_max": 9, "median": 8.0, "spread": 0.5,
             "must_coverage": 1.0, "grades": {"m": 8.0}, "in_range": True, "miss": 0, "cost_usd": 0.01, "seconds": 3},
            {"id": "b", "category": "poor", "fit_min": 1, "fit_max": 3, "median": 4.0, "spread": 1.0,
             "must_coverage": 0.2, "grades": {"m": 4.0}, "in_range": False, "miss": 1.0, "cost_usd": 0.01, "seconds": 3},
            {"id": "c", "error": "scrape_job: boom", "cost_usd": 0.0}]
    md = report(rows, ["m"])
    assert "**1/2**" in md and "Errors: 1" in md and "no (+1.0)" in md
