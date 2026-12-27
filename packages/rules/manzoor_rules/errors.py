"""Errors that carry a list of every problem found, not just the first."""


class _ProblemsError(ValueError):
    heading = "Problems"

    def __init__(self, problems: list[str]) -> None:
        self.problems: tuple[str, ...] = tuple(problems)
        super().__init__(self.heading + ":\n" + "\n".join(f"  - {p}" for p in self.problems))


class JourneyLoadError(_ProblemsError):
    """A journey's facts.yaml or rules.yaml is missing, malformed or inconsistent."""

    heading = "Cannot load journey"


class InvalidFactsError(_ProblemsError):
    """The facts passed to evaluate() do not match the journey's declared facts."""

    heading = "Invalid facts"
