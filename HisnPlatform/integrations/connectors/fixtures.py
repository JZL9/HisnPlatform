from . import ProviderResult
from .cloudflare import evaluate
from .microsoft import build_result

CLOUDFLARE_STATES = {
    "initial": {"zone_name": "daralnakheel.example", "zone_status": "active", "ssl": "full",
                "always_use_https": "off", "min_tls_version": "1.0"},
    "corrected": {"zone_name": "daralnakheel.example", "zone_status": "active", "ssl": "full",
                  "always_use_https": "on", "min_tls_version": "1.0"},
}

MICROSOFT_SCORE = {
    "currentScore": 41.0,
    "maxScore": 78.0,
    "createdDateTime": "2026-12-13T00:00:00Z",
    "controlScores": [
        {"controlName": "MFARegistrationV2", "controlCategory": "Identity", "score": 0},
        {"controlName": "BlockLegacyAuthentication", "controlCategory": "Identity", "score": 8},
        {"controlName": "SelfServicePasswordReset", "controlCategory": "Identity", "score": 1},
    ],
}

MICROSOFT_PROFILES = [
    {"id": "MFARegistrationV2", "title": "Ensure all users can complete multifactor authentication",
     "maxScore": 9, "actionUrl": "https://entra.microsoft.com/"},
    {"id": "BlockLegacyAuthentication", "title": "Block legacy authentication", "maxScore": 8,
     "actionUrl": "https://entra.microsoft.com/"},
    {"id": "SelfServicePasswordReset", "title": "Enable self-service password reset", "maxScore": 1,
     "actionUrl": "https://entra.microsoft.com/"},
]


class FixtureConnector:
    def __init__(self, provider, state):
        self.provider = provider
        self.state = state or "initial"

    def verify(self):
        return {"sample": True}

    def fetch(self):
        if self.provider == "cloudflare":
            values = dict(CLOUDFLARE_STATES.get(self.state, CLOUDFLARE_STATES["initial"]))
            return ProviderResult(settings=values, observations=evaluate(values))
        score = dict(MICROSOFT_SCORE)
        if self.state == "corrected":
            score["controlScores"] = [dict(c, score=9) if c["controlName"] == "MFARegistrationV2" else c
                                      for c in MICROSOFT_SCORE["controlScores"]]
            score["currentScore"] = 50.0
        return build_result(score, MICROSOFT_PROFILES)
