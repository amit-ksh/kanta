
import re
from datetime import datetime, timedelta
from unicodedata import normalize as normalize_unicode

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.config import settings
from app.db import SessionLocal
from app.enums import MatchBand
from app.models import RateContract, RateLine, Shipment
from app.pipeline.runner import StepResult
from app.pipeline.steps.extract import parse_lr
from app.schemas.core import EvidenceRef, MatchCandidate, MatchResult
from app.sie.calls import model_error
from app.sie.client import sie


def normalize_truck(value: str | None) -> str:
    return re.sub(r"[\s-]+", "", value or "").upper()


def normalize_lr(value: str | None) -> str:
    reference = re.sub(r"[\s-]+", "", value or "").upper().removeprefix("LR")
    return reference.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))


def norm(value: str) -> str:
    return re.sub(r"[\W_]+", "", value.casefold())


def exact_route_key(value: str) -> str:
    return re.sub(r"[\s_\u2010-\u2015-]+", "", normalize_unicode("NFC", value).casefold())


def rate_label(rate: RateLine) -> str:
    return f"{rate.lane_from}-{rate.lane_to} {rate.vehicle_type}"


def rate_search_text(rate: RateLine) -> str:
    return " | ".join([rate_label(rate), rate.code or "", *rate.aliases])


def candidate(obj: RateLine | Shipment, score: float) -> MatchCandidate:
    label = rate_label(obj) if isinstance(obj, RateLine) else f"LR {obj.lr_no} · {obj.truck_no or ''}"
    return MatchCandidate(id=obj.id, label=label, score=max(0.0, min(score, 1.0)))


def lexical_score(query: str, rate: RateLine, vehicle: str = "") -> float:
    search = [rate_label(rate), rate.code or ""]
    aliases = [f"{alias} {rate.vehicle_type}" for alias in rate.aliases]
    if not vehicle:
        search.extend([f"{rate.lane_from}-{rate.lane_to}", *rate.aliases])
    search.extend(aliases)
    return max(fuzz.ratio(norm(query), norm(option)) for option in search) / 100


def shipment_rate(ship: Shipment, rates: list[RateLine]) -> RateLine | None:
    if ship.rate_line_id:
        return next((rate for rate in rates if rate.id == ship.rate_line_id), None)
    options = [rate for rate in rates if
               rate.contract.transporter_id == ship.transporter_id
               and (norm(rate.lane_from), norm(rate.lane_to), norm(rate.vehicle_type))
               == tuple(norm(v or "") for v in (ship.lane_from, ship.lane_to, ship.vehicle_type))]
    return options[0] if len(options) == 1 else None


def compatible(ref: dict, line: dict) -> bool:
    for key, normalize in (("lr_no", normalize_lr), ("truck_no", normalize_truck)):
        if line.get(key) and ref.get(key) and normalize(line[key]) != normalize(ref[key]):
            return False
    return True


def in_period(shipment: Shipment, bill_date: str | None) -> bool:
    if not bill_date:
        return True
    end = datetime.fromisoformat(bill_date).date()
    return shipment.dispatched_at is not None and (
        end - timedelta(days=7) <= shipment.dispatched_at.date() <= end
    )


def rank_rates(session, scope, rates, queries, vehicle, errors):
    if not queries or not rates:
        return [], None
    def lexical():
        return [
            candidate(rate, max(lexical_score(query, rate, vehicle) for query in queries))
            for rate in rates
        ], "offline:rapidfuzz"

    if settings.offline:
        return lexical()
    query = " | ".join(dict.fromkeys(queries))
    try:
        vector = sie.embed([query], is_query=True)[0]
    except Exception as exc:
        errors["embed"] = model_error(exc)
        return lexical() if settings.match_rerank else ([], None)
    distance = RateLine.embedding.cosine_distance(vector)
    top = session.execute(
        scope.add_columns(distance).where(RateLine.embedding.is_not(None))
        .order_by(distance).limit(5)
    ).all()
    if not top:
        return lexical() if settings.match_rerank else ([], None)
    if settings.match_rerank:
        try:
            scores = sie.rerank(query, [rate_search_text(rate) for rate, _ in top])
            if not scores:
                raise ValueError("empty rerank result")
            return [candidate(top[i][0], score) for i, score in scores], "sie:rerank"
        except Exception as exc:
            errors["rerank"] = model_error(exc)
    return [candidate(rate, 1 - d) for rate, d in top], "sie:embed"


def score_line(session, scope, rates, shipments, line, ctx, errors):
    refs = [r for r in ctx["refs"] if compatible(r, line)]
    pods = [p for p in ctx["pods"] if compatible(p, line)]
    evidence = [r["evidence"] for r in refs + pods if r.get("evidence")]
    explicit_lr = line.get("lr_no")
    lr_refs = {normalize_lr(r["lr_no"]) for r in refs + pods if r.get("lr_no")}
    lr = normalize_lr(explicit_lr) or (next(iter(lr_refs)) if len(lr_refs) == 1 else "")
    truck_refs = {normalize_truck(r["truck_no"]) for r in refs + pods if r.get("truck_no")}
    truck = normalize_truck(line.get("truck_no")) or (
        next(iter(truck_refs)) if len(truck_refs) == 1 else ""
    )
    trips = [s for s in shipments if truck and normalize_truck(s.truck_no) == truck
             and in_period(s, ctx["bill_date"])]
    if (reply := ctx.get("latest_chat_lr")) and line["line_id"] in ctx.get("ask_line_ids", ()):
        if not explicit_lr and len(trips) > 1:
            reply_lr = normalize_lr(reply)
            exact_reply = [s for s in trips if normalize_lr(s.lr_no) == reply_lr]
            if len(exact_reply) == 1:
                ship = exact_reply[0]
                return [candidate(ship, 1)], ship, shipment_rate(ship, rates), evidence, "code", None
            return [candidate(s, 0.75) for s in trips], None, None, evidence, "code", None
    if lr:
        exact = [s for s in shipments if normalize_lr(s.lr_no) == lr]
        if len(exact) == 1 and (not truck or normalize_truck(exact[0].truck_no) == truck):
            ship = exact[0]
            return [candidate(ship, 1)], ship, shipment_rate(ship, rates), evidence, "code", None
        if exact or explicit_lr:
            return [candidate(s, 0.70) for s in exact], None, None, evidence, "code", None
    if len(trips) > 1:
        return [candidate(s, 0.75) for s in trips], None, None, evidence, "code", None
    if trips:
        ship = trips[0]
        return [candidate(ship, 0.98)], ship, shipment_rate(ship, rates), evidence, "code", None

    queries = []
    routes_with_vehicle = []
    route_query = None
    printed = [parse_lr(ref["text"]).model_dump() for ref in refs if ref.get("text")]
    for hint in [line, *refs, *printed]:
        origin = hint.get("lane_from") or hint.get("origin")
        dest = hint.get("lane_to") or hint.get("destination")
        vehicle = hint.get("vehicle_type") or line.get("vehicle_type")
        if origin and dest:
            route = f"{origin}-{dest} {vehicle or ''}".strip()
            queries.append(route)
            route_query = route_query or route
            if vehicle and hint in printed:
                routes_with_vehicle.append(route)
        if description := hint.get("text") or hint.get("description"):
            queries.append(description[:400])
    vehicle = line.get("vehicle_type") or next(
        (r["vehicle_type"] for r in refs if r.get("vehicle_type")), "",
    )
    exact_rates = {}
    for rate in rates:
        aliases = {exact_route_key(value) for value in [
            rate_label(rate), *(f"{alias} {rate.vehicle_type}" for alias in rate.aliases),
        ]}
        for route in routes_with_vehicle:
            if exact_route_key(route) in aliases:
                exact_rates[rate.id] = (rate, route)
                break
    if len(exact_rates) == 1:
        rate, route = next(iter(exact_rates.values()))
        return [candidate(rate, 1)], None, rate, evidence, "code", route
    candidates, engine = rank_rates(session, scope, rates, queries, vehicle, errors)
    candidates = sorted(candidates, key=lambda c: c.score, reverse=True)[:5]
    if len(candidates) > 1 and candidates[0].score - candidates[1].score < 0.03:
        for item in candidates:
            item.score = min(item.score, 0.80)
    best = MatchResult.from_candidates(candidates)
    rate = next((r for r in rates if r.id == best.chosen_id), None)
    return candidates, None, rate, evidence, engine or "code", route_query


def run(ctx: dict) -> StepResult:
    matches = {}
    engines = set()
    match_errors = {}
    with SessionLocal() as session:
        scope = select(RateLine).options(selectinload(RateLine.contract))
        shipments = select(Shipment)
        if transporter_id := ctx["transporter_id"]:
            scope = scope.join(RateContract).where(RateContract.transporter_id == transporter_id)
            shipments = shipments.where(Shipment.transporter_id == transporter_id)
        rates = list(session.scalars(scope.order_by(RateLine.code, RateLine.id)))
        shipments = list(session.scalars(shipments.order_by(Shipment.lr_no)))
        for line in ctx["lines"]:
            errors = {}
            candidates, ship, rate, refs, engine, query = score_line(
                session, scope, rates, shipments, line, ctx, errors,
            )
            if errors:
                match_errors[line["line_id"]] = errors
            engines.add(engine)
            match = MatchResult.from_candidates(candidates)
            if match.band != MatchBand.HIGH:
                match.chosen_id = None
                ship = rate = None
            matches[line["line_id"]] = {
                **match.model_dump(mode="json"),
                "shipment_id": ship.id if ship else None,
                "lr_no": ship.lr_no if ship else None,
                "rate_id": rate.id if rate else None,
                "rate_code": rate.code if rate else None,
                "engine": engine,
                "query": query,
                "transporter_id": (
                    ship.transporter_id if ship else rate.contract.transporter_id if rate else None
                ),
                "evidence": [EvidenceRef.model_validate(r).model_dump(mode="json") for r in refs],
            }
    engine = next((e for e in ("sie:rerank", "sie:embed", "offline:rapidfuzz") if e in engines), "code")
    model = {"sie:rerank": settings.sie_rerank_model, "sie:embed": settings.sie_embed_model}.get(engine)
    return StepResult({
        "matches": matches, "match_engines": sorted(engines), "match_errors": match_errors,
    }, engine, model)
