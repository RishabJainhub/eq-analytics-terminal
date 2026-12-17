"""Generate personal access codes for pilot users.

    python scripts/make_access_code.py mom dad rishab

Give each person their code privately. Paste the printed [access] lines into the
app's Streamlit secrets. Only hashes go into secrets; the codes are shown once.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pilot.auth import hash_code, new_code  # noqa: E402


def main() -> None:
    names = sys.argv[1:]
    if not names:
        sys.exit(__doc__)
    rows = [(n.strip().lower(), new_code()) for n in names]
    print("Codes to hand out (shown once, not stored anywhere):")
    for name, code in rows:
        print(f"  {name:12} {code}")
    print("\nAdd to Streamlit secrets:\n\n[access]")
    for name, code in rows:
        print(f'{name} = "{hash_code(code)}"')


if __name__ == "__main__":
    main()
