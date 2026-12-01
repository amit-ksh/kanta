"""Seeded shipments, invoice scenarios and rule-derived labels."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from random import Random

from app.rules.engine import q, r_det_01, r_drp_01, r_dup_02, r_rate_01, r_veh_01
from app.schemas.audit import AuditLine, AuditMessage, AuditResult, ClassifiedDoc
from app.schemas.core import MatchCandidate, band_for

IST = timezone(timedelta(hours=5, minutes=30))
TRANSPORTERS = [
    {"code": "SRR", "name": "Shree Ram Roadlines", "gstin": "27ABCDE1234F1Z5",
     "phone": "+919800001204", "preferred_lang": "hi"},
    {"code": "VAC", "name": "Western Axis Carriers", "gstin": "24AADCW1458H1ZN",
     "phone": "+919800001205", "preferred_lang": "en"},
    {"code": "DGX", "name": "Deccan Goods Express", "gstin": "27AABCD1806K1ZV",
     "phone": "+919800001206", "preferred_lang": "hi"},
]

# City labels carry canonical codes, a short spelling and a Hindi spelling.
CITIES = {
    "Pune": ("PNQ", "Puna", "पुणे"),
    "Nashik": ("NSK", "Nsk", "नासिक"),
    "Mumbai": ("BOM", "Mum", "मुंबई"),
    "Nagpur": ("NAG", "Nagpr", "नागपुर"),
    "Surat": ("STV", "Surt", "सूरत"),
    "Vadodara": ("BDQ", "Baroda", "वडोदरा"),
    "Ahmedabad": ("AMD", "Amdavad", "अहमदाबाद"),
    "Vapi": ("VAP", "Vaapi", "वापी"),
    "Kolhapur": ("KLH", "Kolhpr", "कोल्हापुर"),
    "Jalgaon": ("JLG", "Jalgn", "जलगाँव"),
    "Chhatrapati Sambhajinagar": ("IXU", "Sambhaji Ngr", "छत्रपति संभाजीनगर"),
    "Rajkot": ("RAJ", "Rajkt", "राजकोट"),
    "Bharuch": ("BRH", "Bharuchh", "भरूच"),
}

RATE_SPECS = [
    ("SRR", "Pune", "Nashik", "32ft", 18400, 24, 3000, 1500),
    ("SRR", "Pune", "Nashik", "20ft", 13300, 24, 2300, 1100),
    ("SRR", "Pune", "Nagpur", "trailer", 43400, 24, 4200, 2300),
    ("SRR", "Mumbai", "Surat", "32ft", 23400, 24, 3200, 1600),
    ("VAC", "Surat", "Vadodara", "20ft", 11900, 12, 2200, 950),
    ("VAC", "Ahmedabad", "Rajkot", "32ft", 17800, 24, 2650, 1400),
    ("VAC", "Vapi", "Pune", "trailer", 31600, 24, 3900, 2100),
    ("VAC", "Bharuch", "Mumbai", "32ft", 24750, 24, 3350, 1650),
    ("DGX", "Pune", "Kolhapur", "20ft", 14100, 12, 2200, 1100),
    ("DGX", "Nagpur", "Jalgaon", "32ft", 26500, 24, 3400, 1600),
    ("DGX", "Nashik", "Chhatrapati Sambhajinagar", "20ft", 12800, 12, 2100, 1150),
    ("DGX", "Mumbai", "Vadodara", "trailer", 35500, 24, 4500, 2400),
]

# Counts apply to the 45 non-demo cases in the reference corpus.
MIX = {
    "clean": 22, "messy_ref": 3, "detention_within_free": 3, "detention_beyond_free": 3,
    "extra_drop": 3, "duplicate": 3, "wrong_vehicle": 2, "rate_overcharge": 2,
    "ambiguous_truck": 2, "no_match_lane": 2,
}
NOTES = {
    "clean": "The contract and supporting records agree with the invoice.",
    "messy_ref": "The freight bill and LR use an abbreviated lane and a spaced truck number.",
    "detention_within_free": "Claimed detention conflicts with the POD timestamps inside free time.",
    "detention_beyond_free": "POD timestamps support one started day beyond free time. Two days were billed.",
    "extra_drop": "The invoice claims two additional drops. The POD supports one.",
    "duplicate": "The same charge type for this LR appears in billed history.",
    "wrong_vehicle": "A 32ft rate was billed. The matched shipment used a 20ft truck.",
    "rate_overcharge": "The billed freight exceeds the exact contracted lane and vehicle rate.",
    "ambiguous_truck": "The truck has two shipments in the billing week and the return toll has no LR.",
    "no_match_lane": "This lane has no master rate or shipment candidate and the bill lacks an LR and truck.",
}
EXTRAS = {
    "detention_within_free": ("rule_hold",),
    "ambiguous_truck": ("ask",),
    "no_match_lane": ("ask",),
}
HINDI_CHAT = (
    "नमस्ते, गाड़ी का बिल और डिलीवरी की रसीद भेज दी है। देखकर बताइए।",
    "भैया, इस फेरे का बिल साथ में है। कागज़ चाहिए तो बता दीजिए।",
    "जी, आज दफ़्तर से बिल भेजा है। कोई जानकारी कम हो तो बताइएगा।",
)
MIXED_CHAT = (
    "Namaste ji, trip ka bill bhej diya. Documents dekh ke bata dijiye.",
    "Bhaiya invoice attached hai. Koi proof chahiye toh boliye.",
)
EN_CHAT = (
    "Attached is the invoice for this trip. Please confirm receipt.",
    "Hello, please find the invoice and available trip records attached.",
    "Sharing the transport bill for review. I can send any other trip records you need.",
)
DETENTION_SCRIPT = (
    "नमस्ते भैया, पुणे से नासिक वाली गाड़ी के बारे में बता रहा हूँ। "
    "माल उतरने के लिए बहुत देर इंतज़ार करना पड़ा। "
    "मेरे हिसाब से दो दिन की रुकाई बनती है। बिल में छह हज़ार रुपये जोड़े हैं, एक बार देख लेना।\n"
)
VOICE_SCRIPTS = {
    "clean": "नमस्ते भैया, माल उतर गया है और कागज़ भी भेज दिए हैं। बिल देखकर बता देना सब ठीक है या नहीं।\n",
    "detention_within_free": (
        "भैया, गाड़ी माल उतरने तक वहीं खड़ी थी। मैंने बिल में दो दिन की रुकाई लगाई है। "
        "रसीद पर आने और उतरने का समय लिखा है, एक बार देख लेना।\n"
    ),
    "extra_drop": (
        "भैया, इस फेरे में एक जगह माल उतारा, फिर बाकी माल दूसरी जगह दिया। "
        "दूसरी जगह की रसीद भी भेजी है, ज़रा बिल देख लेना।\n"
    ),
    "duplicate": "जी, पुराने फेरे का खर्च इस बिल में भी लगा दिया है। एक बार दफ़्तर में देख लीजिएगा।\n",
    "rate_overcharge": (
        "भैया, इस बार भाड़ा थोड़ा ज़्यादा लगाया है। रास्ते में खर्च बढ़ गया था। "
        "बिल भेज दिया है, देखकर बता देना।\n"
    ),
}


@dataclass
class BillLine:
    charge: str
    billed_amount: Decimal
    lr_no: str | None
    truck_no: str | None
    route: str | None
    vehicle: str | None


@dataclass
class Case:
    id: str
    scenario: str
    bill_no: str
    date: str
    transporter: dict
    rate: dict
    shipment: dict
    lines: list[BillLine]
    formats: list[str]
    lang: str
    chat: str | None = None
    voice_script: str | None = None
    alternatives: tuple[str, ...] = ()
    rate_only: bool = False


def money(value):
    return str(q(Decimal(value)))


def rate_lines():
    result = []
    for code, origin, destination, vehicle, base, free, detention, drop in RATE_SPECS:
        start_code, start_short, start_hi = CITIES[origin]
        end_code, end_short, end_hi = CITIES[destination]
        result.append({
            "code": f"RATE-{start_code}-{end_code}-{vehicle.upper()}",
            "transporter_code": code, "lane_from": origin, "lane_to": destination,
            "vehicle_type": vehicle, "base_rate": money(base), "free_hours": free,
            "detention_per_day": money(detention), "free_drops": 1,
            "extra_drop_rate": money(drop),
            "aliases": [f"{start_code}-{end_code}", f"{origin}-{end_short}",
                        f"{start_short} {end_short}", f"{start_hi}-{end_hi}"],
        })
    return result


def shipment(rate, lr_no, truck_no, dispatched, hours, drops, weight):
    gate = dispatched + timedelta(hours=10, minutes=30)
    return {
        "lr_no": lr_no, "truck_no": truck_no, "transporter_code": rate["transporter_code"],
        "rate_line_code": rate["code"], "lane_from": rate["lane_from"], "lane_to": rate["lane_to"],
        "vehicle_type": rate["vehicle_type"], "dispatched_at": dispatched.isoformat(),
        "gate_in_at": gate.isoformat(), "unloaded_at": (gate + timedelta(hours=hours)).isoformat(),
        "weight_kg": str(weight), "drops": drops,
    }


def recorded_charge(bill_no, lr_no, charge, amount):
    return {"bill_no": bill_no, "lr_no": lr_no, "charge_type": charge, "amount": money(amount)}


def bill_line(ship, charge, amount, *, route=None, vehicle=None):
    return BillLine(charge, q(Decimal(amount)), ship["lr_no"], ship["truck_no"],
                    route or f"{ship['lane_from']} -> {ship['lane_to']}",
                    vehicle or ship["vehicle_type"])


DEMO_BILL_NOS = {"01": "SRR/2611/0457", "02": "SRR/2611/0461", "03": "SRR/2611/0466",
                 "04": "SRR/2611/0470", "05": "SRR/2611/0473"}


def demo_cases(rates):
    rate = rates[0]
    truck = "MH12AB1234"
    dispatch = datetime(2026, 11, 26, 8, tzinfo=IST)
    first = shipment(rate, "458821", truck, dispatch, 18, 2, 7450)
    second = shipment(rate, "458904", truck, dispatch + timedelta(days=2), 9, 1, 6200)
    freight = bill_line(first, "freight", rate["base_rate"])
    messy = BillLine("freight", freight.billed_amount, None, None, "Pune-Nsk", None)
    toll = BillLine("toll", Decimal("1000.00"), None, "MH 12 AB 1234", None, None)
    detention = bill_line(first, "detention", 6000)
    loading = bill_line(first, "loading", 1200)
    drop = bill_line(first, "extra_drop", 1500)
    specs = [
        ("01-messy-ref", "messy_ref", [messy], ["bill_pdf", "lr_photo"], "en", None, None, ()),
        ("02-detention-hold", "detention_within_free", [detention],
         ["bill_pdf", "pod_photo", "voice_note"], "hi", None, DETENTION_SCRIPT, ()),
        ("03-ask", "ambiguous_truck", [toll], ["bill_excel", "chat_text"], "mixed",
         "Bhaiya, MH 12 AB 1234 ka return toll laga dijiye. Slip mil gayi, LR abhi paas nahi hai.\n",
         None, (first["lr_no"], second["lr_no"])),
        ("04-duplicate", "duplicate", [loading], ["bill_pdf", "bill_excel"], "en", None, None, ()),
        ("05-clean", "clean", [freight, drop], ["bill_pdf", "pod_photo", "chat_text"], "hi",
         "नमस्ते, बिल और माल की रसीद भेज दी है। दूसरा माल सिन्नर में उतारा था।\n", None, ()),
    ]
    cases = [
        Case(f"demo-{suffix}", scenario, DEMO_BILL_NOS[suffix[:2]], "2026-11-29",
             TRANSPORTERS[0], rate, first, lines, formats, lang, chat, voice, alternatives)
        for suffix, scenario, lines, formats, lang, chat, voice, alternatives in specs
    ]
    history = [recorded_charge("SRR/2611/0449", first["lr_no"], "loading", 1200)]
    return cases, [first, second], history


def make_corpus(seed, count):
    rng = Random(seed)
    rates = rate_lines()
    transporters = {item["code"]: item for item in TRANSPORTERS}
    cases, shipments, history = demo_cases(rates)
    plans = [scenario for scenario, n in MIX.items() for _ in range(n)]
    rng.shuffle(plans)
    extra_count = count - len(cases)
    hindi_positions = set(rng.sample(range(extra_count), round(extra_count * 0.40)))
    voice_scripts = VOICE_SCRIPTS.copy()

    for index in range(extra_count):
        scenario = plans[index % len(plans)]
        rate = rates[1] if scenario == "wrong_vehicle" else rng.choice(rates)
        sender = transporters[rate["transporter_code"]]
        lr_no = str(500001 + index * 2)
        truck = f"{rng.choice(('MH12', 'MH15', 'MH46', 'GJ05', 'GJ06', 'GJ27'))}FT{2100 + index:04d}"
        dispatch = datetime(2026, 10, 9, 8, tzinfo=IST) + timedelta(days=index % 25)
        hours = {"detention_within_free": rate["free_hours"] - 4,
                 "detention_beyond_free": rate["free_hours"] + 7}.get(scenario, rng.randint(4, 10))
        drops = (rate["free_drops"] + 1
                 if scenario == "extra_drop" or (scenario == "clean" and index % 6 == 0)
                 else rate["free_drops"])
        ship = shipment(rate, lr_no, truck, dispatch, hours, drops, rng.randrange(3500, 17500, 50))
        shipments.append(ship)
        date_text = (dispatch.date() + timedelta(days=4)).isoformat()
        bill_no = f"{sender['code']}/{date.fromisoformat(date_text):%y%m}/{700 + index:04d}"
        lang = ("mixed" if index % 3 == 0 else "hi") if index in hindi_positions else "en"
        chat = rng.choice({"hi": HINDI_CHAT, "mixed": MIXED_CHAT, "en": EN_CHAT}[lang]) + "\n"
        formats = ["bill_excel" if index % 5 == 0 and scenario != "messy_ref" else "bill_pdf", "chat_text"]
        freight = bill_line(ship, "freight", rate["base_rate"])
        lines = [freight]
        alternatives = ()
        if scenario == "clean":
            if index % 2 == 0:
                formats.append("pod_photo")
            if drops > rate["free_drops"]:
                lines.append(bill_line(ship, "extra_drop", rate["extra_drop_rate"]))
        elif scenario == "messy_ref":
            lines = [BillLine("freight", freight.billed_amount, None, None, rate["aliases"][1], None)]
            formats.append("lr_photo")
        elif scenario.startswith("detention_"):
            lines.append(bill_line(ship, "detention", Decimal(rate["detention_per_day"]) * 2))
            formats.append("pod_photo")
        elif scenario == "extra_drop":
            lines.append(bill_line(ship, "extra_drop", Decimal(rate["extra_drop_rate"]) * 2))
            formats.append("pod_photo")
        elif scenario == "duplicate":
            charge = rng.choice(("loading", "freight"))
            amount = Decimal(rate["base_rate"]) if charge == "freight" else Decimal(rng.choice((950, 1150, 1500)))
            history.append(recorded_charge(f"{sender['code']}/PREV/{index + 1:04d}", lr_no, charge, amount))
            lines = [bill_line(ship, charge, amount)]
        elif scenario == "wrong_vehicle":
            lines = [bill_line(ship, "freight", rates[0]["base_rate"], vehicle=rates[0]["vehicle_type"])]
        elif scenario == "rate_overcharge":
            lines = [bill_line(ship, "freight", freight.billed_amount + rng.choice((850, 1200, 1900)))]
        elif scenario == "ambiguous_truck":
            other_lr = str(int(lr_no) + 1)
            shipments.append(shipment(rate, other_lr, truck, dispatch + timedelta(days=2), 9, 1, 6500))
            alternatives = (lr_no, other_lr)
            spaced = f"{truck[:4]} {truck[4:-4]} {truck[-4:]}"
            lines = [BillLine("toll", q(Decimal(rng.choice((480, 750, 1150)))), None, spaced, None, None)]
            chat = {
                "en": f"Please add return toll for truck {spaced}. I only have the toll slip.\n",
                "hi": f"गाड़ी {spaced} का वापसी टोल जोड़ दीजिए। एलआर नंबर अभी नहीं मिला है।\n",
                "mixed": f"Bhaiya, truck {spaced} ka return toll laga dijiye. LR abhi nahi hai.\n",
            }[lang]
        elif scenario == "no_match_lane":
            route = rng.choice(("Kochi -> Madurai", "Siliguri -> Gangtok", "Imphal -> Aizawl"))
            lines = [BillLine("freight", q(Decimal(rng.choice((11750, 16350, 19600)))),
                              None, None, route, freight.vehicle)]
        voice = voice_scripts.pop(scenario, None) if lang == "hi" else None
        if voice:
            formats.append("voice_note")
        cases.append(Case(
            f"case-{index + 1:03d}-{scenario.replace('_', '-')}", scenario, bill_no, date_text, sender,
            rate, ship, lines, formats, lang, chat, voice_script=voice, alternatives=alternatives,
            rate_only=scenario == "messy_ref",
        ))

    while len(shipments) < 60:
        index = len(shipments)
        rate = rng.choice(rates)
        ship = shipment(rate, str(600000 + index), f"MH46FX{7300 + index:04d}",
                        datetime(2026, 11, index % 25 + 1, 7, tzinfo=IST),
                        rng.randrange(5, 22), rng.choice((1, 2)), rng.randrange(4500, 15000, 50))
        shipments.append(ship)
        if index % 3 == 0:
            history.append(recorded_charge(f"{rate['transporter_code']}/2611/{200 + index:04d}",
                                           ship["lr_no"], "freight", rate["base_rate"]))
    return {"transporters": TRANSPORTERS, "rate_lines": rates, "shipments": shipments,
            "billed_history": history}, cases


def expected_line(case, line, number, previous):
    charge, billed = line.charge, line.billed_amount
    ship, rate = case.shipment, case.rate
    lr_no = None if case.rate_only else ship["lr_no"]
    score = 0.91 if case.scenario == "messy_ref" else 1.0
    candidates = []
    if case.scenario in ("ambiguous_truck", "no_match_lane"):
        if case.alternatives:
            score = 0.70
            candidates = [MatchCandidate(id=lr, label=f"LR {lr}", score=score) for lr in case.alternatives]
        else:
            score = 0.0
        verdict, payable, lr_no, rate_code, rules = "ASK", None, None, None, []
    else:
        rate_code = rate["code"]
        rules = [r_dup_02(lr_no, set(), charge, previous, billed)]
        if charge == "freight":
            actual_rate = Decimal(rate["base_rate"])
            rules.extend((r_rate_01(billed, actual_rate),
                          r_veh_01(billed, line.vehicle or ship["vehicle_type"], ship["vehicle_type"],
                                   rate_contract_vehicle=actual_rate)))
        elif charge == "detention":
            rules.append(r_det_01(billed, datetime.fromisoformat(ship["gate_in_at"]),
                                  datetime.fromisoformat(ship["unloaded_at"]), rate["free_hours"],
                                  Decimal(rate["detention_per_day"])))
        elif charge == "extra_drop":
            rules.append(r_drp_01(billed, ship["drops"], rate["free_drops"], Decimal(rate["extra_drop_rate"])))
        payable = min(rule.payable_amount for rule in rules)
        failed = [rule for rule in rules if not rule.passed]
        verdict = "APPROVE"
        if failed:
            if any(rule.rule_id == "R-DUP-02" for rule in failed):
                verdict = "DISPUTE"
            else:
                verdict = "HOLD" if charge == "detention" and payable == 0 else "REDUCE"
            rules = failed
    return AuditLine(
        line_no=number, charge_type=charge, lr_no=line.lr_no, billed_amount=billed, payable_amount=payable,
        verdict=verdict, rule_ids=[rule.rule_id for rule in rules], matched_shipment_lr=lr_no,
        matched_rate_line_code=rate_code, match_score=score, match_band=band_for(score),
        match_candidates=candidates, explanation=NOTES[case.scenario],
    )


def expected_result(case, documents: list[ClassifiedDoc], previous):
    lines = [expected_line(case, line, i, previous) for i, line in enumerate(case.lines, 1)]
    payable = sum((line.payable_amount for line in lines if line.payable_amount is not None), Decimal("0.00"))
    lang = ("hi" if case.lang != "en" else "en") if case.chat or case.voice_script else case.transporter["preferred_lang"]
    questions = sum(line.verdict == "ASK" for line in lines)
    if lang == "hi":
        summary = f"बिल {case.bill_no} की जाँच हो गई है। ₹{payable:,.2f} मंज़ूरी के लिए भेजे गए हैं।"
        question = f"कृपया बिल {case.bill_no} के इस खर्च का एलआर नंबर बताइए?"
    else:
        summary = f"Bill {case.bill_no} was reviewed. INR {payable:,.2f} is pending approval."
        question = f"Which LR number supports this charge on bill {case.bill_no}?"
    if not payable:
        summary = (f"बिल {case.bill_no} की जाँच हो गई है। अभी कोई राशि मंज़ूरी के लिए नहीं भेजी गई है।"
                   if lang == "hi" else f"Bill {case.bill_no} was reviewed. No amount is ready for approval.")
    messages = [AuditMessage(lang=lang, body=summary, kind="summary", guard_passed=True)]
    messages.extend(AuditMessage(lang=lang, body=question, kind="question", guard_passed=True)
                    for _ in range(questions))
    return AuditResult(
        case_id=case.id, bill_no=case.bill_no, transporter_name=case.transporter["name"], reply_lang=lang,
        documents=documents, lines=lines, total_billed=sum(line.billed_amount for line in lines),
        total_payable=payable, open_questions=questions, needs_human_approval=bool(payable), messages=messages,
    )
