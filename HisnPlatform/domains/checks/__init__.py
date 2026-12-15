from dataclasses import dataclass, field


@dataclass
class CheckResult:
    control: str
    result: str
    severity: str = "info"
    reason: str = ""
    observed: dict = field(default_factory=dict)


def passed(control, **observed):
    return CheckResult(control, "pass", "info", "", observed)


def failed(control, severity, reason="", **observed):
    return CheckResult(control, "fail", severity, reason, observed)


def unknown(control, reason, **observed):
    return CheckResult(control, "unknown", "info", reason, observed)


def not_applicable(control, reason="", **observed):
    return CheckResult(control, "not_applicable", "info", reason, observed)
