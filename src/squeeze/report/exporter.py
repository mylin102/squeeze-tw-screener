import csv
import json
import math
import numbers
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional
from jinja2 import Environment, PackageLoader, FileSystemLoader

from squeeze.engine.ranker import is_priority_eligible, priority_sort_key


class ReportExporter:
    """
    Orchestrates the export of scan results into multiple formats (CSV, JSON, Markdown).
    """

    def __init__(self, templates_dir: Optional[Path] = None):
        if templates_dir is None:
            # Use PackageLoader for robust template discovery in installed packages
            self.jinja_env = Environment(
                loader=PackageLoader("squeeze.report", "templates"),
                autoescape=True
            )
        else:
            self.jinja_env = Environment(
                loader=FileSystemLoader(str(templates_dir)),
                autoescape=True
            )

    def _get_taiwan_now(self) -> datetime:
        """Returns the current time in Taiwan (UTC+8)."""
        return datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=8)))

    def _get_app_version(self) -> str:
        pyproject_path = Path(__file__).resolve().parents[3] / "pyproject.toml"
        try:
            with open(pyproject_path, "rb") as f:
                return tomllib.load(f)["project"]["version"]
        except Exception:
            return "unknown"

    def export(self, results: List[Dict[str, Any]], output_base_dir: Path, extra_sections: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> Dict[str, Path]:
        """
        Exports the results to CSV, JSON, and Markdown files in a date-stamped subdirectory.
        """
        # Create date-stamped subdirectory
        now = self._get_taiwan_now()
        date_str = now.strftime("%Y-%m-%d")
        export_dir = output_base_dir / date_str
        export_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = now.strftime("%H%M%S")
        
        # Define file paths
        csv_path = export_dir / f"scan_results_{timestamp}.csv"
        json_path = export_dir / f"scan_results_{timestamp}.json"
        md_path = export_dir / f"scan_summary_{timestamp}.md"
        
        # Execute exports
        self.to_csv(results, csv_path)
        self.to_json(results, json_path)
        self.to_markdown(results, md_path, extra_sections=extra_sections)
        
        return {
            "csv": csv_path,
            "json": json_path,
            "markdown": md_path
        }

    def to_csv(self, results: List[Dict[str, Any]], path: Path) -> None:
        """Saves results to a flat CSV file."""
        if not results:
            with open(path, 'w', newline='', encoding='utf-8') as f:
                f.write("")
            return

        headers = list(results[0].keys())
        
        with open(path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(results)

    def to_json(self, results: List[Dict[str, Any]], path: Path) -> None:
        """Saves results to JSON with metadata (timestamp, patterns)."""
        data = {
            "metadata": {
                "timestamp": self._get_taiwan_now().isoformat(),
                "count": len(results),
            },
            "results": results
        }
        
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(self._json_safe(data), f, indent=2, ensure_ascii=False, allow_nan=False)

    @classmethod
    def _json_safe(cls, value: Any) -> Any:
        """Convert non-finite and NumPy numeric values into browser-safe JSON."""
        if isinstance(value, dict):
            return {key: cls._json_safe(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [cls._json_safe(item) for item in value]
        if isinstance(value, bool) or value is None or isinstance(value, str):
            return value
        if isinstance(value, numbers.Integral):
            return int(value)
        if isinstance(value, numbers.Real):
            normalized = float(value)
            return normalized if math.isfinite(normalized) else None
        if hasattr(value, "item"):
            return cls._json_safe(value.item())
        return value

    def to_markdown(self, results: List[Dict[str, Any]], path: Path, extra_sections: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> None:
        """Renders the Markdown summary using Jinja2."""
        # For backward compatibility, we split the results into buy/sell sections
        buy_signals = ["強烈買入 (爆發)", "買入 (動能增強)", "觀察 (跌勢收斂)"]
        sell_signals = ["強烈賣出 (跌破)", "賣出 (動能轉弱)"]

        buy_results = [r for r in results if r.get('Signal') in buy_signals]
        sell_results = [r for r in results if r.get('Signal') in sell_signals]

        content = self.render_summary(buy_results, sell_results, extra_sections=extra_sections)

        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)

    def render_summary(self, 
                       buy_results: List[Dict[str, Any]] = None, 
                       sell_results: List[Dict[str, Any]] = None,
                       tracking_buys: Optional[List[Dict[str, Any]]] = None,
                       tracking_sells: Optional[List[Dict[str, Any]]] = None,
                       extra_sections: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> str:
        """Renders the summary content with Buy/Sell sections and tracking."""
        template = self.jinja_env.get_template("summary.md.j2")

        buy_results = buy_results or []
        sell_results = sell_results or []

        # Take Top 10 for display in report
        top_buys = sorted(buy_results, key=lambda x: float(x.get('momentum') or 0), reverse=True)[:10]
        top_sells = sorted(sell_results, key=lambda x: float(x.get('momentum') or 0), reverse=False)[:10]
        extra_sections = extra_sections or {}
        eligible_priority = [r for r in extra_sections.get("priority", []) if is_priority_eligible(r)]
        top_priority = sorted(eligible_priority, key=priority_sort_key, reverse=True)[:10]
        top_houyi = sorted(extra_sections.get("houyi", []), key=lambda x: float(x.get('rally_pct') or 0), reverse=True)[:10]
        top_whale = sorted(extra_sections.get("whale", []), key=lambda x: float(x.get('weekly_momentum') or 0), reverse=True)[:10]
        render_data = {
            "date": self._get_taiwan_now().strftime("%Y-%m-%d %H:%M:%S") + " (TST)",
            "app_version": self._get_app_version(),
            "buy_results": [self._format_result(r) for r in top_buys],
            "buy_count": len(buy_results),
            "sell_results": [self._format_result(r) for r in top_sells],
            "sell_count": len(sell_results),
            "tracking_buys": self._summarize_tracking_positions(tracking_buys or []),
            "tracking_sells": self._summarize_tracking_positions(tracking_sells or []),
            "priority_results": [self._format_result(r) for r in top_priority],
            "priority_count": len(eligible_priority),
            "houyi_results": [self._format_result(r) for r in top_houyi],
            "houyi_count": len(extra_sections.get("houyi", [])),
            "whale_results": [self._format_result(r) for r in top_whale],
            "whale_count": len(extra_sections.get("whale", [])),
        }

        return template.render(**render_data)

    def render_html_summary(self, 
                            buy_results: List[Dict[str, Any]] = None, 
                            sell_results: List[Dict[str, Any]] = None,
                            tracking_buys: Optional[List[Dict[str, Any]]] = None,
                            tracking_sells: Optional[List[Dict[str, Any]]] = None,
                            extra_sections: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> str:
        """Renders the HTML summary content for high-quality emails."""
        template = self.jinja_env.get_template("summary.html.j2")

        buy_results = buy_results or []
        sell_results = sell_results or []

        # Take Top 10 for display (P0: float() guard against str/float TypeError)
        top_buys = sorted(buy_results, key=lambda x: float(x.get('momentum') or 0), reverse=True)[:10]
        top_sells = sorted(sell_results, key=lambda x: float(x.get('momentum') or 0), reverse=False)[:10]
        
        extra_sections = extra_sections or {}
        eligible_priority = [r for r in extra_sections.get("priority", []) if is_priority_eligible(r)]
        top_priority = sorted(eligible_priority, key=priority_sort_key, reverse=True)[:10]
        top_houyi = sorted(extra_sections.get("houyi", []), key=lambda x: float(x.get('rally_pct') or 0), reverse=True)[:10]
        top_whale = sorted(extra_sections.get("whale", []), key=lambda x: float(x.get('weekly_momentum') or 0), reverse=True)[:10]
        render_data = {
            "date": self._get_taiwan_now().strftime("%Y-%m-%d %H:%M:%S") + " (TST)",
            "app_version": self._get_app_version(),
            "buy_results": [self._format_result(r) for r in top_buys],
            "buy_count": len(buy_results),
            "sell_results": [self._format_result(r) for r in top_sells],
            "sell_count": len(sell_results),
            "tracking_buys": self._summarize_tracking_positions(tracking_buys or []),
            "tracking_sells": self._summarize_tracking_positions(tracking_sells or []),
            "priority_results": [self._format_result(r) for r in top_priority],
            "priority_count": len(eligible_priority),
            "houyi_results": [self._format_result(r) for r in top_houyi],
            "houyi_count": len(extra_sections.get("houyi", [])),
            "whale_results": [self._format_result(r) for r in top_whale],
            "whale_count": len(extra_sections.get("whale", [])),
        }

        return template.render(**render_data)

    def _summarize_tracking_positions(self, tracking_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for row in tracking_rows:
            ticker = row.get("ticker")
            if not ticker:
                continue
            grouped.setdefault(ticker, []).append(row)

        summaries = []
        for ticker, rows in grouped.items():
            ordered_rows = sorted(
                rows,
                key=lambda item: (item.get("date") or "", item.get("last_updated") or ""),
                reverse=True,
            )
            latest = dict(ordered_rows[0])
            entry_prices = [float(item["entry_price"]) for item in ordered_rows if item.get("entry_price") is not None]
            latest["entries"] = len(ordered_rows)
            avg_entry = (sum(entry_prices) / len(entry_prices)) if entry_prices else latest.get("entry_price")
            latest["avg_entry_price"] = avg_entry
            latest["latest_entry_date"] = latest.get("date")
            latest["first_entry_date"] = ordered_rows[-1].get("date")
            latest["days_tracked"] = max(
                (int(item.get("days_tracked") or 0) for item in ordered_rows), default=0
            )
            # Return must be computed from the displayed average cost.
            # Reusing the latest row's return_pct (based on the latest entry
            # price only) made count>=2 rows fail to recalculate.
            current_price = latest.get("current_price")
            if avg_entry and current_price:
                return_pct = (float(current_price) - float(avg_entry)) / float(avg_entry) * 100
                latest["return_pct"] = return_pct
                latest["strategy_return_pct"] = -return_pct if latest.get("type") == "sell" else return_pct
            stop_loss_messages = [str(item.get("stop_loss_message")) for item in ordered_rows if item.get("stop_loss_message")]
            latest["stop_loss_triggered"] = bool(stop_loss_messages)
            latest["stop_loss_message"] = stop_loss_messages[0] if stop_loss_messages else ""
            summaries.append(latest)

        summaries = sorted(
            summaries,
            key=lambda item: (item.get("latest_entry_date") or "", item.get("ticker") or ""),
            reverse=True,
        )
        # Cap displayed tickers after grouping so every shown ticker keeps
        # all of its entries (and therefore its true average cost).
        return summaries[:25]

    def _format_result(self, r: Dict[str, Any]) -> Dict[str, Any]:
        """Ensures common keys exist for the template."""
        return {
            "ticker": r.get('ticker'),
            "name": r.get('name', '未知'),
            "close": f"{r.get('Close', 0):.2f}",
            "momentum": r.get('momentum') or r.get('daily_momentum') or 0,
            "energy": r.get('energy_level', 0),
            "squeeze_active": r.get('is_squeezed') or r.get('is_houyi') or r.get('is_whale'),
            "signal": r.get('Signal', '觀望'),
            "has_houyi": r.get('has_houyi', False),
            "has_whale": r.get('has_whale', False),
            "composite_score": r.get('ranking_score', r.get('composite_score', 0)),
            "composite_score_v2": r.get("experimental_score", r.get("composite_score_v2", 0)),
            "rs_component_score": r.get("rs_component_score", 0),
            "score_version": r.get("ranking_score_version", r.get("score_version", "v1")),
            "rs_signal": r.get("rs_signal", ""),
            "rs_above_ema20": r.get("rs_above_ema20", False),
            "rs_new_high_60": r.get("rs_new_high_60", False),
        }
