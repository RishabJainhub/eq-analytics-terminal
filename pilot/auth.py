"""Access codes for a private pilot.

Each pilot user gets a personal access code. Only its SHA-256 hash is stored
(in Streamlit secrets), so the secrets file never contains the codes themselves:

    [access]
    rishab = "5e88489...e2c"   # sha256 of that person's code
    mom    = "a1b2c3...."

Generate codes with ``python scripts/make_access_code.py <name>``.
"""

import hashlib
import hmac
import secrets
from typing import Dict, Optional

# Unambiguous characters only (no 0/O, 1/l/I) so codes are easy to read out.
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def hash_code(code: str) -> str:
    return hashlib.sha256(code.strip().lower().encode("utf-8")).hexdigest()


def new_code(groups: int = 3, size: int = 4) -> str:
    return "-".join("".join(secrets.choice(_ALPHABET) for _ in range(size)) for _ in range(groups))


def check_code(code: str, users: Dict[str, str]) -> Optional[str]:
    """Return the user name whose hash matches ``code``, else None (constant-time compare)."""
    if not code:
        return None
    h = hash_code(code)
    match = None
    for name, stored in users.items():
        if hmac.compare_digest(h, str(stored).strip().lower()):
            match = name
    return match
