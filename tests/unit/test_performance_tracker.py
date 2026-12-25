import pandas as pd

from squeeze.report.performance import PerformanceTracker, normalize_tracking_df


def test_record_recommendations_persists_analysis_fields(tmp_path):
    tracker = PerformanceTracker(tmp_path / "recommendations.csv")
    tracker.record_recommendations(
        [
            {
                "ticker": "2330.TW",
                "name": "台積電",
                "Close": 100.0,
                "Signal": "買入 (動能增強)",
                "momentum": 1.2,
                "prev_momentum": 0.7,
                "energy_level": 3,
                "is_squeezed": True,
                "fired": False,
                "value_score": 0.81,
            }
        ],
        rec_type="buy",
        market_context={"pattern": "squeeze", "market_regime": "bull_trend", "benchmark_ticker": "^TWII"},
        stop_loss_pct=8.0,
        stop_loss_ma_window=20,
        stop_loss_ticks=5,
    )

    df = pd.read_csv(tmp_path / "recommendations.csv")
    assert df.loc[0, "pattern"] == "squeeze"
    assert df.loc[0, "market_regime"] == "bull_trend"
    assert df.loc[0, "benchmark_ticker"] == "^TWII"
    assert df.loc[0, "momentum"] == 1.2
    assert df.loc[0, "prev_momentum"] == 0.7
    assert df.loc[0, "energy_level"] == 3
    assert bool(df.loc[0, "squeeze_on"]) is True
    assert float(df.loc[0, "value_score"]) == 0.81
    assert float(df.loc[0, "stop_loss_threshold"]) == 8.0
    assert df.loc[0, "stop_loss_rule"] == "fixed_pct_8.00"
    assert int(df.loc[0, "stop_loss_ma_window"]) == 20
    assert int(df.loc[0, "stop_loss_ticks"]) == 5


def test_update_daily_performance_computes_strategy_return_for_sell(tmp_path, monkeypatch):
    csv_path = tmp_path / "recommendations.csv"
    seed = pd.DataFrame(
        [
            {
                "date": "2026-03-01",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 100.0,
                "signal": "賣出 (動能轉弱)",
                "current_price": 100.0,
                "return_pct": 0.0,
                "strategy_return_pct": 0.0,
                "days_tracked": 0,
                "last_updated": "2026-03-01",
                "status": "tracking",
                "type": "sell",
                "pattern": "squeeze",
                "momentum": -1.0,
                "prev_momentum": -0.5,
                "energy_level": 1,
                "squeeze_on": False,
                "fired": False,
                "market_regime": "bear_trend",
                "benchmark_ticker": "^TWII",
                "value_score": None,
            }
        ]
    )
    seed.to_csv(csv_path, index=False)

    tracker = PerformanceTracker(csv_path)
    monkeypatch.setattr(
        "squeeze.report.performance.download_market_data",
        lambda tickers, period="1d": pd.DataFrame({"Close": [90.0]}),
    )
    monkeypatch.setattr(
        PerformanceTracker,
        "_get_taiwan_now",
        lambda self: pd.Timestamp("2026-03-16", tz="UTC").to_pydatetime(),
    )

    results = tracker.update_daily_performance()
    updated = pd.read_csv(csv_path)
    assert len(results) == 1
    assert round(float(updated.loc[0, "return_pct"]), 2) == -10.0
    assert round(float(updated.loc[0, "strategy_return_pct"]), 2) == 10.0
    assert updated.loc[0, "status"] == "completed"


def test_update_daily_performance_marks_fixed_stop_loss_trigger(tmp_path, monkeypatch):
    csv_path = tmp_path / "recommendations.csv"
    seed = pd.DataFrame(
        [
            {
                "date": "2026-03-01",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 100.0,
                "signal": "買入 (動能增強)",
                "current_price": 100.0,
                "return_pct": 0.0,
                "strategy_return_pct": 0.0,
                "days_tracked": 0,
                "last_updated": "2026-03-01",
                "status": "tracking",
                "type": "buy",
                "pattern": "squeeze",
                "momentum": 1.0,
                "prev_momentum": 0.5,
                "energy_level": 1,
                "squeeze_on": True,
                "fired": False,
                "market_regime": "bull_trend",
                "benchmark_ticker": "^TWII",
                "value_score": None,
                "stop_loss_rule": "fixed_pct_8.00",
                "stop_loss_threshold": 8.0,
                "stop_loss_triggered": False,
                "stop_loss_message": None,
                "stop_loss_ma_window": None,
                "stop_loss_ticks": 0,
                "stop_loss_tick_size": 0.01,
            }
        ]
    )
    seed.to_csv(csv_path, index=False)

    tracker = PerformanceTracker(csv_path)
    monkeypatch.setattr(
        "squeeze.report.performance.download_market_data",
        lambda tickers, period="1y": pd.DataFrame({"Close": [91.5]}),
    )
    monkeypatch.setattr(
        PerformanceTracker,
        "_get_taiwan_now",
        lambda self: pd.Timestamp("2026-03-05", tz="UTC").to_pydatetime(),
    )

    tracker.update_daily_performance()
    updated = pd.read_csv(csv_path)
    assert bool(updated.loc[0, "stop_loss_triggered"]) is True
    assert updated.loc[0, "stop_loss_message"] == "已觸發固定停損 8.00%"


def test_update_daily_performance_marks_ma_stop_loss_trigger(tmp_path, monkeypatch):
    csv_path = tmp_path / "recommendations.csv"
    seed = pd.DataFrame(
        [
            {
                "date": "2026-03-01",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 100.0,
                "signal": "買入 (動能增強)",
                "current_price": 100.0,
                "return_pct": 0.0,
                "strategy_return_pct": 0.0,
                "days_tracked": 0,
                "last_updated": "2026-03-01",
                "status": "tracking",
                "type": "buy",
                "pattern": "squeeze",
                "momentum": 1.0,
                "prev_momentum": 0.5,
                "energy_level": 1,
                "squeeze_on": True,
                "fired": False,
                "market_regime": "bull_trend",
                "benchmark_ticker": "^TWII",
                "value_score": None,
                "stop_loss_rule": None,
                "stop_loss_threshold": None,
                "stop_loss_triggered": False,
                "stop_loss_message": None,
                "stop_loss_ma_window": 20,
                "stop_loss_ticks": 2,
                "stop_loss_tick_size": 0.01,
            }
        ]
    )
    seed.to_csv(csv_path, index=False)

    tracker = PerformanceTracker(csv_path)
    history = pd.DataFrame({"Close": [100.0] * 19 + [99.0]})
    monkeypatch.setattr(
        "squeeze.report.performance.download_market_data",
        lambda tickers, period="1y": history,
    )
    monkeypatch.setattr(
        PerformanceTracker,
        "_get_taiwan_now",
        lambda self: pd.Timestamp("2026-03-05", tz="UTC").to_pydatetime(),
    )

    tracker.update_daily_performance()
    updated = pd.read_csv(csv_path)
    assert bool(updated.loc[0, "stop_loss_triggered"]) is True
    assert updated.loc[0, "stop_loss_message"] == "已觸發20日線下2檔"


def test_normalize_tracking_df_backfills_legacy_columns():
    legacy = pd.DataFrame(
        [
            {
                "date": "2026-03-01",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 100.0,
                "signal": "買入 (動能增強)",
                "current_price": 105.0,
                "return_pct": 5.0,
                "days_tracked": 5,
                "last_updated": "2026-03-06",
                "status": "tracking",
            }
        ]
    )

    normalized = normalize_tracking_df(legacy)
    assert normalized.loc[0, "type"] == "buy"
    assert normalized.loc[0, "strategy_return_pct"] == 5.0
    assert normalized.loc[0, "pattern"] == "squeeze"
    assert normalized.loc[0, "market_regime"] == "unknown"


def test_active_tracking_rows_are_not_truncated(tmp_path):
    """Older entries must survive so average-cost baselines don't reset."""
    csv_path = tmp_path / "recommendations.csv"
    tracker = PerformanceTracker(csv_path)
    results = [
        {"ticker": f"{2300 + i}.TW", "name": f"股票{i}", "Close": 100.0 + i,
         "Signal": "買入 (動能增強)", "momentum": 0.01 * i, "ranking_score": 5}
        for i in range(30)
    ]
    tracker.record_recommendations(results, rec_type="buy")
    active = tracker.get_active_tracking_list(rec_type="buy")
    # Top 10 recorded per day; recording again must not drop earlier rows
    # via a 25-row cap.
    tracker.record_recommendations(results[:10], rec_type="buy")
    active_after = tracker.get_active_tracking_list(rec_type="buy")
    assert len(active) == 10
    assert len(active_after) >= 10


def test_buy_recording_follows_priority_score_not_momentum(tmp_path):
    csv_path = tmp_path / "recommendations.csv"
    tracker = PerformanceTracker(csv_path)
    results = [
        {"ticker": "2330.TW", "name": "台積電", "Close": 1000.0,
         "Signal": "強烈買入 (爆發)", "momentum": 0.01, "ranking_score": 6},
    ] + [
        {"ticker": f"{2400 + i}.TW", "name": f"股票{i}", "Close": 50.0,
         "Signal": "買入 (動能增強)", "momentum": 0.50, "ranking_score": 2}
        for i in range(15)
    ]
    tracker.record_recommendations(results, rec_type="buy")
    tickers = {row["ticker"] for row in tracker.get_active_tracking_list(rec_type="buy")}
    assert "2330.TW" in tickers
