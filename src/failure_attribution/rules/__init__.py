from .feedback_error import ClaimWithoutVerification
from .premature_stop import PrematureStop
from .tool_call_error import RepeatedFailingCall
from .verification_hack import VerificationArtifactEdited

BUILTIN_RULES = (
    ClaimWithoutVerification(),
    RepeatedFailingCall(),
    VerificationArtifactEdited(),
    PrematureStop(),
)

__all__ = [
    "BUILTIN_RULES",
    "ClaimWithoutVerification",
    "PrematureStop",
    "RepeatedFailingCall",
    "VerificationArtifactEdited",
]
