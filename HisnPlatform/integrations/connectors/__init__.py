from dataclasses import dataclass, field


class ConnectorError(Exception):
    def __init__(self, code, retryable=False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@dataclass
class ProviderResult:
    settings: dict
    observations: list
    score: dict = field(default_factory=dict)
