import json
import csv
import math
from pathlib import Path
import pytest
from squeeze.report.exporter import ReportExporter

@pytest.fixture
def mock_results():
    return [
        {
            "ticker": "AAPL",
            "close": 150.0,
            "momentum": 0.05,
            "energy": 0.8,
            "squeeze_active": True
        },
        {
            "ticker": "MSFT",
            "close": 300.0,
            "momentum": -0.02,
            "energy": 0.4,
            "squeeze_active": False
        },
        {
            "ticker": "GOOGL",
            "close": 2800.0,
            "momentum": 0.01,
            "energy": 0.6,
            "squeeze_active": False
        }
    ]

@pytest.fixture
def exporter():
    return ReportExporter()

def test_export_creates_directory_structure(exporter, mock_results, tmp_path):
    output_dir = tmp_path / "exports"
    paths = exporter.export(mock_results, output_dir)
    
    # Check if the date directory was created
    from datetime import datetime, timedelta, timezone
    now_tst = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=8)))
    date_str = now_tst.strftime("%Y-%m-%d")
    expected_dir = output_dir / date_str
    
    assert expected_dir.exists()
    assert expected_dir.is_dir()
    
    # Check if files exist
    assert paths["csv"].exists()
    assert paths["json"].exists()
    assert paths["markdown"].exists()

def test_to_csv(exporter, mock_results, tmp_path):
    csv_path = tmp_path / "test.csv"
    exporter.to_csv(mock_results, csv_path)
    
    assert csv_path.exists()
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        
        assert len(rows) == 3
        assert rows[0]["ticker"] == "AAPL"
        assert float(rows[0]["close"]) == 150.0
        assert rows[0]["squeeze_active"] == "True"

def test_to_json(exporter, mock_results, tmp_path):
    json_path = tmp_path / "test.json"
    exporter.to_json(mock_results, json_path)
    
    assert json_path.exists()
    
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
        
        assert "metadata" in data
        assert data["metadata"]["count"] == 3
        assert len(data["results"]) == 3
        assert data["results"][0]["ticker"] == "AAPL"


def test_to_json_replaces_non_finite_values_with_null(exporter, tmp_path):
    json_path = tmp_path / "browser-safe.json"
    exporter.to_json(
        [{"ticker": "2330", "marketCap": math.nan, "trailingPE": math.inf}],
        json_path,
    )

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["results"] == [{"ticker": "2330", "marketCap": None, "trailingPE": None}]

def test_to_markdown(exporter, mock_results, tmp_path):
    # Add Signal to mock results to match new logic
    for r in mock_results:
        r['Signal'] = "買入 (動能增強)"
        r['is_squeezed'] = True
        
    md_path = tmp_path / "test.md"
    # Call render_summary with split results
    content = exporter.render_summary(buy_results=mock_results, sell_results=[])
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    assert md_path.exists()
    
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()
        
        assert "# Squeeze 技術指標掃描 - 每日摘要" in content
        assert "## 今日無主名單" in content
        assert "原始買入/觀察名單：3" in content

def test_export_empty_results(exporter, tmp_path):
    csv_path = tmp_path / "empty.csv"
    exporter.to_csv([], csv_path)
    
    assert csv_path.exists()
    with open(csv_path, 'r', encoding='utf-8') as f:
        assert f.read() == ""

def test_render_html_summary_groups_tracking_buys_by_ticker(exporter):
    html = exporter.render_html_summary(
        tracking_buys=[
            {
                "date": "2026-03-27",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 1000.0,
                "current_price": 1100.0,
                "return_pct": 10.0,
                "days_tracked": 2,
                "last_updated": "2026-03-27",
                "stop_loss_message": "已觸發固定停損 8.00%",
                "stop_loss_triggered": True,
            },
            {
                "date": "2026-03-25",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 900.0,
                "current_price": 1100.0,
                "return_pct": 22.22,
                "days_tracked": 4,
                "last_updated": "2026-03-27",
            },
            {
                "date": "2026-03-26",
                "ticker": "2317.TW",
                "name": "鴻海",
                "entry_price": 200.0,
                "current_price": 210.0,
                "return_pct": 5.0,
                "days_tracked": 3,
                "last_updated": "2026-03-27",
            },
        ]
    )

    assert html.count("<strong>2330.TW</strong>") == 1
    assert "2026-03-25" in html  # first entry date
    assert "15.79%" in html  # (1100-950)/950, not latest-entry 10.00%
    assert ">2<" in html
    assert "950.00" in html
    assert "<strong>2317.TW</strong>" in html
    assert "已觸發固定停損 8.00%" in html

def test_render_summary_groups_tracking_buys_by_ticker(exporter):
    content = exporter.render_summary(
        tracking_buys=[
            {
                "date": "2026-03-27",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 1000.0,
                "current_price": 1100.0,
                "return_pct": 10.0,
                "days_tracked": 2,
                "last_updated": "2026-03-27",
                "stop_loss_message": "已觸發固定停損 8.00%",
                "stop_loss_triggered": True,
            },
            {
                "date": "2026-03-25",
                "ticker": "2330.TW",
                "name": "台積電",
                "entry_price": 900.0,
                "current_price": 1100.0,
                "return_pct": 22.22,
                "days_tracked": 4,
                "last_updated": "2026-03-27",
            },
        ]
    )

    assert content.count("**2330.TW**") == 1
    assert "平均成本" in content
    assert "停損警示" in content
    assert "| 2026-03-25 | 2 | **2330.TW** | 台積電 | 950.00 | 1100.00 | 4 | **15.79%** | 已觸發固定停損 8.00% |" in content


def test_priority_excludes_watch_and_sell_signals(exporter):
    content = exporter.render_summary(
        extra_sections={"priority": [
            {"ticker": "2330.TW", "name": "台積電", "Signal": "買入 (動能增強)",
             "ranking_score": 5, "momentum": 0.05, "energy": 1.0, "Close": 1000.0},
            {"ticker": "2317.TW", "name": "鴻海", "Signal": "觀察 (跌勢收斂)",
             "ranking_score": 6, "momentum": 0.09, "energy": 1.0, "Close": 200.0},
            {"ticker": "2454.TW", "name": "聯發科", "Signal": "賣出 (動能轉弱)",
             "ranking_score": 6, "momentum": 0.09, "energy": 1.0, "Close": 1300.0},
        ]}
    )
    priority_section = content.split("優先")[1] if "優先" in content else content
    assert "2330.TW" in priority_section
    assert "2317.TW" not in priority_section
    assert "2454.TW" not in priority_section
