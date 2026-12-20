"""Creates the platform admin account on start-up.

The email and password come from ADMIN_EMAIL and ADMIN_PASSWORD (set in .env,
which git ignores), so no password is ever stored in the repository.
If the admin already exists it is left unchanged.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.security import hash_password

PLATFORM_ORG_NAME = "SurplusRoute platform"


def seed_admin(db: Session, email: str | None, password: str | None) -> bool:
    """Returns True if a new admin was created."""
    if not email or not password:
        return False
    email = email.lower()
    if db.scalar(select(models.User).where(models.User.email == email)):
        return False
    org = db.scalar(select(models.Organisation).where(models.Organisation.type == "platform"))
    if org is None:
        org = models.Organisation(name=PLATFORM_ORG_NAME, type="platform")
    db.add_all([org, models.User(email=email, password_hash=hash_password(password),
                                 full_name="Platform Admin", role="admin", organisation=org)])
    db.commit()
    return True
