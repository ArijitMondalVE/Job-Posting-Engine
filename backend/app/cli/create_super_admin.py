"""Environment-protected CLI to seed RBAC and create an initial SUPER_ADMIN user."""

import asyncio
import getpass
import os
import sys

from sqlalchemy import select

from app.core.security import hash_password, normalize_email
from app.database.session import AsyncSessionLocal
from app.models.rbac import Role, UserRole
from app.models.user import User
from app.services.rbac_seed import seed_roles_and_permissions


async def create_super_admin() -> None:
    email_raw = os.environ.get("INITIAL_ADMIN_EMAIL") or input("Admin email: ")
    full_name = os.environ.get("INITIAL_ADMIN_NAME") or input("Admin full name: ")
    password = os.environ.get("INITIAL_ADMIN_PASSWORD") or getpass.getpass("Admin password: ")

    if not email_raw.strip() or len(password) < 8:
        print("Error: valid email and password (min 8 chars) are required.", file=sys.stderr)
        sys.exit(1)

    email = normalize_email(email_raw)

    async with AsyncSessionLocal() as db:
        await seed_roles_and_permissions(db)
        existing = (
            await db.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
        if existing is not None:
            print(f"User {email} already exists; skipping creation.")
            return

        super_admin_role = (
            await db.execute(select(Role).where(Role.name == "SUPER_ADMIN"))
        ).scalar_one()

        user = User(
            email=email,
            full_name=full_name.strip() or "System Administrator",
            hashed_password=hash_password(password),
            is_active=True,
            is_verified=True,
            is_superuser=True,
        )
        db.add(user)
        await db.flush()
        db.add(UserRole(user_id=user.id, role_id=super_admin_role.id))
        await db.commit()
        print(f"Created SUPER_ADMIN user: {email}")


if __name__ == "__main__":
    asyncio.run(create_super_admin())
