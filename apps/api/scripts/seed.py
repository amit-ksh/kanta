
"""Load the synthetic master records, or the built-in demo when no master file exists."""

import json
import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.dialects.postgresql import insert  # noqa: E402

from app.config import REPO_ROOT, settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import BilledHistory, RateContract, RateLine, Shipment, Transporter  # noqa: E402
from app.pipeline.steps.match import normalize_truck, rate_search_text  # noqa: E402
from app.sie.client import sie  # noqa: E402

LANES = [
    ("Pune", "Nashik", "32ft", "18000"),
    ("Pune", "Nashik", "20ft", "12000"),
    ("Chakan", "Aurangabad", "32ft", "21000"),
    ("Pune", "Mumbai", "20ft", "14000"),
    ("Chakan", "Nagpur", "32ft", "46000"),
    ("Pune", "Ahmedabad", "32ft", "52000"),
]


def built_in() -> dict:
    now = datetime.now(UTC)
    names = [
        ("BAL", "Shree Balaji Roadlines", "27AABCS1234A1Z5", "hi"),
        ("KPT", "Kolte Patil Transport Co", "27AAACK5678B1Z2", "en"),
        ("MFC", "Maruti Freight Carriers", "27AAEFM9012C1Z9", "hi"),
    ]
    transporters = [
        dict(code=code, name=name, gstin=gstin, phone=f"91980000000{i}", preferred_lang=lang)
        for i, (code, name, gstin, lang) in enumerate(names, 1)
    ]
    rates = [
        dict(code=f"BUILTIN-RATE-{i}", transporter_code="BAL", lane_from=f, lane_to=t,
             vehicle_type=v, base_rate=r, free_hours=24, detention_per_day="3000",
             free_drops=1, extra_drop_rate="1000", aliases=[])
        for i, (f, t, v, r) in enumerate(LANES)
    ]
    shipments = []
    for i, hours in enumerate([10, 20, 30, 52, 8, 26, 75, 12, 24, 40]):
        rate = rates[i % len(rates)]
        dispatched = now - timedelta(days=20 - i)
        gate = dispatched + timedelta(hours=6)
        shipments.append(dict(
            lr_no=f"LR{1001 + i}", truck_no=f"MH12AB{1200 + i}",
            transporter_code=names[i % 3][0], rate_line_code=rate["code"] if i % 3 == 0 else None,
            lane_from=rate["lane_from"], lane_to=rate["lane_to"], vehicle_type=rate["vehicle_type"],
            drops=1 + (i % 3 == 0) + (i % 5 == 0),
            dispatched_at=dispatched.isoformat(), gate_in_at=gate.isoformat(),
            unloaded_at=(gate + timedelta(hours=hours)).isoformat(), weight_kg=str(9000 + 500 * i),
        ))
    return dict(transporters=transporters, rate_lines=rates, shipments=shipments, billed_history=[])


def main() -> None:
    path = REPO_ROOT / "data" / "synthetic" / "master.json"
    master = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else built_in()
    with SessionLocal() as session:
        transporters = {}
        contracts = {}
        for row in master["transporters"]:
            t = session.scalar(select(Transporter).where(Transporter.code == row["code"]))
            if t is None:
                t = session.scalar(select(Transporter).where(
                    Transporter.code.is_(None), Transporter.phone == row["phone"],
                )) or Transporter()
                session.add(t)
            for key, value in row.items():
                setattr(t, key, value)
            session.flush()
            transporters[t.code] = t.id

        rates = {}
        for row in master["rate_lines"]:
            code = row["transporter_code"]
            if code not in contracts:
                name = "Synthetic master rates" if path.exists() else "FY26 Maharashtra lanes"
                contract = session.scalar(select(RateContract).where(
                    RateContract.transporter_id == transporters[code], RateContract.name == name,
                ))
                if contract is None:
                    contract = RateContract(transporter_id=transporters[code], name=name)
                    session.add(contract)
                    session.flush()
                contracts[code] = contract.id
            rate = session.scalar(select(RateLine).where(RateLine.code == row["code"]))
            if rate is None:
                rate = session.scalar(select(RateLine).where(
                    RateLine.code.is_(None), RateLine.contract_id == contracts[code],
                    RateLine.lane_from == row["lane_from"], RateLine.lane_to == row["lane_to"],
                    RateLine.vehicle_type == row["vehicle_type"],
                )) or RateLine()
                session.add(rate)
            rate.contract_id = contracts[code]
            for key, value in row.items():
                if key in {"base_rate", "detention_per_day", "extra_drop_rate"}:
                    value = Decimal(value)
                if key != "transporter_code":
                    setattr(rate, key, value)
            rates[rate.code] = rate
        session.flush()
        if not settings.offline and rates:
            embeddings = sie.embed([rate_search_text(rate) for rate in rates.values()])
            for rate, embedding in zip(rates.values(), embeddings, strict=True):
                rate.embedding = embedding

        for row in master["shipments"]:
            ship = session.scalar(select(Shipment).where(Shipment.lr_no == row["lr_no"]))
            if ship is None:
                ship = Shipment()
                session.add(ship)
            ship.transporter_id = transporters[row["transporter_code"]]
            rate = rates.get(row["rate_line_code"]) if row["rate_line_code"] else None
            ship.rate_line_id = rate.id if rate else None
            for key, value in row.items():
                if key in {"dispatched_at", "gate_in_at", "unloaded_at"} and value is not None:
                    value = datetime.fromisoformat(value)
                if key == "weight_kg" and value is not None:
                    value = Decimal(value)
                if key == "truck_no":
                    value = normalize_truck(value) or None
                if key not in {"transporter_code", "rate_line_code"}:
                    setattr(ship, key, value)
        for row in master["billed_history"]:
            statement = insert(BilledHistory).values(**{**row, "amount": Decimal(row["amount"])})
            session.execute(statement.on_conflict_do_update(
                index_elements=["bill_no", "lr_no", "charge_type"],
                set_={"amount": statement.excluded.amount},
            ))
        session.commit()
    source = str(path) if path.exists() else "built-in master"
    print(f"Seeded {source}: " + ", ".join(f"{len(rows)} {kind}" for kind, rows in master.items()))


if __name__ == "__main__":
    main()
