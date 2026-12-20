from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class User:
    id: int
    email: str
    display_name: str
    is_active: bool
    permissions: frozenset[str]
