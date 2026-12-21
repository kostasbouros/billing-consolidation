from dataclasses import dataclass
from typing import Literal

from app.auth.permissions import ADMINISTRATOR


@dataclass(frozen=True, slots=True)
class User:
    id: int
    email: str
    display_name: str
    is_active: bool
    permissions: frozenset[str]
    roles: frozenset[str] = frozenset()
    totp_enrolled: bool = False
    # False only for a session whose second sign-in step is still to do.
    mfa_verified: bool = True

    @property
    def mfa_state(self) -> Literal["ok", "code_required", "enrolment_required"]:
        """ok, or what an administrator still has to do before the session works."""
        if ADMINISTRATOR not in self.roles or self.mfa_verified:
            return "ok"
        return "code_required" if self.totp_enrolled else "enrolment_required"
