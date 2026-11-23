"""Mint a LOCAL DEVELOPMENT access token (HS256) for exercising the backend without Supabase.

    python scripts/dev_token.py --secret "$SUPABASE_JWT_SECRET" --supabase-url https://dev.supabase.local

Prints a new user id, the SQL to create that user in your local Postgres, and a token the backend will accept
when it runs with the same SUPABASE_JWT_SECRET and SUPABASE_URL. NEVER use this against a real project.
"""

import argparse
import time
import uuid

import jwt


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument(
        "--secret", required=True, help="must equal the backend's SUPABASE_JWT_SECRET (32+ chars)"
    )
    p.add_argument("--supabase-url", required=True, help="must equal the backend's SUPABASE_URL")
    p.add_argument("--hours", type=int, default=8)
    a = p.parse_args()
    if len(a.secret) < 32:
        raise SystemExit("use a secret of at least 32 characters")
    uid = uuid.uuid4()
    claims = {
        "sub": str(uid),
        "aud": "authenticated",
        "iss": f"{a.supabase_url.rstrip('/')}/auth/v1",
        "exp": int(time.time()) + a.hours * 3600,
        "role": "authenticated",
    }
    print(f"user id : {uid}")
    # S608: uid is a freshly generated UUID printed for copy/paste, never user input
    print(f"SQL     : insert into auth.users (id, email) values ('{uid}', 'dev@example.test');")  # noqa: S608  # nosec B608
    print(f"token   : {jwt.encode(claims, a.secret, algorithm='HS256')}")


if __name__ == "__main__":
    main()
