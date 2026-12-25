"""
The decision rules, written down so every experiment is judged the same way and in this order:
1. a broken split (SRM) invalidates everything else;
2. a guardrail that gets significantly worse blocks a launch;
3. an effect that only exists in the first week is novelty, not value;
4. otherwise ship only if the primary metric wins at the planned end date.
"""

from dataclasses import dataclass

from expkit.stats import Result

SRM_ALPHA = 0.001  # strict on purpose: a real assignment bug produces tiny p-values, noise does not


@dataclass
class Decision:
    verdict: str
    reason: str


def novelty_detected(week_results: list[Result]) -> bool:
    """Week 1 wins clearly, the last week does not, and the effect has at least halved."""
    first, last = week_results[0], week_results[-1]
    return first.significant and first.lift > 0 and not last.significant and last.rel_lift < first.rel_lift / 2


def decide(srm_p: float, primary: Result, guardrails: dict[str, Result], novelty: bool = False) -> Decision:
    if srm_p < SRM_ALPHA:
        return Decision("Invalid - rerun", f"Sample ratio mismatch (p = {srm_p:.1e}): users are missing from one arm, "
                                           "so the comparison is biased. Fix the assignment logging and rerun.")
    breached = [name for name, r in guardrails.items() if r.significant and r.lift > 0]
    if breached:
        extra = " The primary lift is also novelty: strong in week 1, gone by the final week." if novelty else ""
        return Decision("Do not ship", f"Guardrail worse: {', '.join(breached)}.{extra}")
    if novelty:
        return Decision("Do not ship", "The lift is novelty: strong in week 1, gone by the final week.")
    if primary.significant and primary.lift > 0:
        return Decision("Ship", f"Primary metric up {primary.rel_lift:+.1%} (95% CI {primary.ci_low:+.4f} to "
                                f"{primary.ci_high:+.4f}), guardrails flat.")
    if primary.significant and primary.lift < 0:
        return Decision("Do not ship", "Primary metric is significantly worse.")
    return Decision("Keep control", "No detectable effect at the planned sample size; the change adds no value.")
