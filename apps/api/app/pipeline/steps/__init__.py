from app.pipeline.steps import act, classify, decide, extract, ingest, match, reply, rules

ORDER = [
    ("ingest", ingest.run),
    ("classify", classify.run),
    ("extract", extract.run),
    ("match", match.run),
    ("rules", rules.run),
    ("decide", decide.run),
    ("reply", reply.run),
    ("act", act.run),
]
