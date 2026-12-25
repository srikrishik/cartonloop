from ..errors import DataError, Issue
from ..packing.models import Candidate
from .models import Plan, Run


def assigned_candidates(run: Run, plan: Plan) -> dict[str, Candidate]:
    if not plan.solution_available:
        return {}
    candidates = {
        (order.order_id, candidate.candidate_id): candidate
        for order in run.pool.orders
        for candidate in order.candidates
    }
    selected = {}
    for assignment in plan.assignments:
        if assignment.candidate_id is None:
            continue
        candidate = candidates.get((assignment.order_id, assignment.candidate_id))
        if candidate is None or not candidate.validation.valid:
            raise DataError(422, Issue(field="run_id", message="An assigned layout is missing or failed validation."))
        selected[assignment.order_id] = candidate
    return selected
