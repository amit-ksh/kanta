from app.pipeline.runner import DbStore, Runner, Step
from app.pipeline.steps import ORDER


def build_runner(store=None) -> Runner:
    return Runner([Step(n, f) for n, f in ORDER], store or DbStore())
