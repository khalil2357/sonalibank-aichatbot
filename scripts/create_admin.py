#!/usr/bin/env python
"""Create an administrator account (SEC-02: there are no default credentials).

Usage: python scripts/create_admin.py --username admin --role super_admin
The password is read from the SBL_ADMIN_PASSWORD environment variable or prompted for (not echoed).
"""
import argparse
import asyncio
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.errors import AppError  # noqa: E402
from app.db.models import Role  # noqa: E402
from app.db.session import dispose_engine, session_factory  # noqa: E402
from app.services.audit import audit  # noqa: E402
from app.services.auth_service import create_user  # noqa: E402


async def main(username: str, role: str, password: str):
    async with session_factory()() as db:
        try:
            u = await create_user(db, username, password, Role(role))
        except AppError as e:
            print(f"error: {e.message}", file=sys.stderr)
            return 1
        await audit(db, None, "user.create", "admin_user", u.id, {"username": username, "role": role, "via": "cli"},
                    None, username="cli")
        await db.commit()
        print(f"created {role} '{username}'")
    await dispose_engine()
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", required=True)
    ap.add_argument("--role", default="super_admin", choices=[r.value for r in Role])
    a = ap.parse_args()
    pw = os.environ.get("SBL_ADMIN_PASSWORD") or getpass.getpass("Password (min 12 chars, 3 classes): ")
    sys.exit(asyncio.run(main(a.username, a.role, pw)))
