"""Interactive local account provisioning inside the application namespace."""

import argparse
import getpass
import hashlib
import hmac
import os

from .db import audit, tx


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)


def matches(password, salt, hashed):
    return hmac.compare_digest(derive(password, bytes.fromhex(salt)).hex(), hashed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("username")
    parser.add_argument("role", choices=["admin", "analist", "cititor"])
    args = parser.parse_args()
    if (
        not 1 <= len(args.username.encode()) <= 120
        or ":" in args.username
        or not args.username.isprintable()
    ):
        parser.error("Nume de utilizator invalid")
    password = getpass.getpass("Parola locală (minimum 12 caractere): ")
    if len(password) < 12:
        parser.error("Parolă prea scurtă")
    salt = os.urandom(16)
    with tx() as cur:
        cur.execute(
            """merge into app_users u using (select :usr username from dual) s
          on (u.username=s.username) when matched then update set salt=:salt, verifier=:v, user_role=:r
          when not matched then insert(username,salt,verifier,user_role) values(:usr,:salt,:v,:r)""",
            usr=args.username,
            salt=salt.hex(),
            v=derive(password, salt).hex(),
            r=args.role,
        )
        audit(cur, args.username, "account.provision", args.role)


if __name__ == "__main__":
    main()
