"""Generate the three synthetic sample datasets.

Seeded, so every run produces the same rows. Each dataset has a story built in, so the
dashboard and the summary have something real to find:

- retail_sales.xlsx: 24 months x 5 regions x 3 channels x 6 categories. Seasonal peak in
  November/December, Online grows steadily, and in March 2025 the North region halves, pulling
  total sales down for the month.
- website_traffic.csv: one row per day and traffic source for six months. Weekends are quieter,
  a paid campaign runs for two weeks in September, and Email fades over the period.
  Bounce rate is written as text like "42.1%", the way many exports do.
- support_tickets.csv: one row per ticket. Billing tickets surge in October after a price change,
  Urgent tickets resolve fastest, and open tickets have no resolution time yet.

Usage:  uv run python scripts/make_samples.py [output_dir]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20251127
OUT = Path(__file__).resolve().parents[1] / "samples"


def retail_sales(rng: np.random.Generator) -> pd.DataFrame:
    months = pd.date_range("2024-01-01", "2025-12-01", freq="MS")
    regions = {"North": 1.00, "South": 1.25, "East": 0.80, "West": 0.95, "Central": 0.60}
    channels = {"Store": (0.58, -0.006), "Online": (0.30, 0.022), "Wholesale": (0.12, 0.0)}
    categories = {"Clothing": (1.00, 38.0), "Home": (0.85, 54.0), "Electronics": (0.70, 189.0),
                  "Beauty": (0.45, 22.0), "Toys": (0.35, 27.0), "Sports": (0.40, 46.0)}
    season = [0.84, 0.86, 0.87, 0.96, 1.00, 0.98, 0.95, 0.99, 1.03, 1.06, 1.18, 1.27]
    rows = []
    for i, month in enumerate(months):
        for region, r_w in regions.items():
            for channel, (c_share, c_trend) in channels.items():
                for category, (k_w, price) in categories.items():
                    sales = 9000 * r_w * c_share * k_w * season[month.month - 1] * (1 + c_trend) ** i
                    sales *= 1.0 + 0.04 * (month.year - 2024)          # modest year-on-year growth
                    if category == "Toys" and month.month in (11, 12):
                        sales *= 1.45                                   # toys peak before the holidays
                    if region == "North" and month == pd.Timestamp("2025-03-01"):
                        sales *= 0.50                                   # the story: a March dip in the North
                    sales *= rng.normal(1.0, 0.06)
                    unit_price = price * rng.normal(1.0, 0.03)
                    units = max(1, round(sales / unit_price))
                    rows.append({
                        "Month": month,
                        "Region": region,
                        "Channel": channel,
                        "Category": category,
                        "Units": units,
                        "Sales": round(units * unit_price, 2),
                    })
    return pd.DataFrame(rows)


def website_traffic(rng: np.random.Generator) -> pd.DataFrame:
    days = pd.date_range("2025-06-01", "2025-11-30", freq="D")
    sources = {"Organic search": (1800, 0.012, 0.41), "Paid search": (650, 0.020, 0.47),
               "Social": (900, 0.006, 0.58), "Email": (420, 0.035, 0.33), "Referral": (300, 0.015, 0.44)}
    rows = []
    for d_i, day in enumerate(days):
        weekend = day.day_of_week >= 5
        for source, (base, conv_rate, bounce) in sources.items():
            sessions = base * (0.68 if weekend else 1.0) * (1 + 0.0012 * d_i)
            if source == "Email":
                sessions *= 1 - 0.0025 * d_i                            # email list slowly fading
            if source == "Paid search" and pd.Timestamp("2025-09-08") <= day <= pd.Timestamp("2025-09-21"):
                sessions *= 2.6                                         # two-week paid campaign
                conv_rate *= 0.8
            sessions = max(0, round(sessions * rng.normal(1.0, 0.08)))
            users = round(sessions * rng.uniform(0.74, 0.86))
            pageviews = round(sessions * rng.normal(2.6 if source != "Social" else 1.7, 0.15))
            conversions = int(rng.binomial(sessions, conv_rate))
            bounce_rate = min(0.95, max(0.05, rng.normal(bounce, 0.025)))
            rows.append({
                "date": day.strftime("%Y-%m-%d"),
                "source": source,
                "sessions": sessions,
                "users": users,
                "pageviews": pageviews,
                "conversions": conversions,
                "bounce_rate": f"{bounce_rate * 100:.1f}%",
                "avg_session_seconds": round(max(10, rng.normal(150 if source != "Social" else 70, 18))),
            })
    return pd.DataFrame(rows)


def support_tickets(rng: np.random.Generator) -> pd.DataFrame:
    start, end = pd.Timestamp("2025-05-01"), pd.Timestamp("2025-11-30 23:59")
    categories = {"Billing": 0.22, "Login and access": 0.18, "Bug report": 0.20,
                  "Feature request": 0.10, "Shipping": 0.17, "Refund": 0.13}
    priorities = {"Low": (0.30, 40.0), "Medium": (0.42, 22.0), "High": (0.21, 10.0), "Urgent": (0.07, 3.5)}
    teams = {"Billing": "Billing team", "Refund": "Billing team", "Bug report": "Tier 2",
             "Login and access": "Tier 1", "Shipping": "Tier 1", "Feature request": "Product"}
    channels = ["Email", "Chat", "Phone"]
    rows = []
    ticket_no = 10000
    for day in pd.date_range(start.normalize(), end.normalize(), freq="D"):
        daily = 11 * (0.55 if day.day_of_week >= 5 else 1.0)
        weights = dict(categories)
        if day.month == 10:
            weights["Billing"] *= 2.4                                   # the story: price change in October
        n = int(rng.poisson(daily * (1.35 if day.month == 10 else 1.0)))
        cat_names, cat_w = list(weights), np.array(list(weights.values()))
        for _ in range(n):
            ticket_no += 1
            category = rng.choice(cat_names, p=cat_w / cat_w.sum())
            priority = rng.choice(list(priorities), p=[v[0] for v in priorities.values()])
            created = day + pd.Timedelta(minutes=int(rng.integers(7 * 60, 21 * 60)))
            age_days = (end - created).days
            if age_days < 3:
                status = rng.choice(["Open", "In progress"], p=[0.6, 0.4])
            elif age_days < 10:
                status = rng.choice(["Open", "In progress", "Resolved", "Closed"], p=[0.08, 0.17, 0.45, 0.30])
            else:
                status = rng.choice(["In progress", "Resolved", "Closed"], p=[0.02, 0.38, 0.60])
            resolved = status in ("Resolved", "Closed")
            hours = round(float(rng.gamma(2.0, priorities[priority][1] / 2.0)), 1) if resolved else None
            if hours is not None and category == "Bug report":
                hours = round(hours * 1.6, 1)
            csat = None
            if resolved and rng.random() < 0.55:
                base = 4.4 - (0.012 * hours if hours else 0) - (0.5 if category == "Billing" and day.month == 10 else 0)
                csat = int(min(5, max(1, round(rng.normal(base, 0.8)))))
            rows.append({
                "ticket_id": ticket_no,
                "created_at": created.strftime("%Y-%m-%d %H:%M"),
                "category": category,
                "priority": priority,
                "status": status,
                "channel": rng.choice(channels, p=[0.45, 0.4, 0.15]),
                "team": teams[category],
                "resolution_hours": hours,
                "csat_score": csat,
            })
    df = pd.DataFrame(rows)
    df["csat_score"] = df["csat_score"].astype("Int64")  # whole scores, blank when unrated
    return df


def build(out: Path = OUT) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    paths = {
        "retail_sales": out / "retail_sales.xlsx",
        "website_traffic": out / "website_traffic.csv",
        "support_tickets": out / "support_tickets.csv",
    }
    retail_sales(rng).to_excel(paths["retail_sales"], index=False, sheet_name="Sales")
    website_traffic(rng).to_csv(paths["website_traffic"], index=False)
    support_tickets(rng).to_csv(paths["support_tickets"], index=False)
    return paths


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else OUT
    for name, path in build(target).items():
        print(f"{name}: {path} ({path.stat().st_size / 1024:.0f} KB)")
