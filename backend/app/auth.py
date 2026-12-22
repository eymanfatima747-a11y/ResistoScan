"""Accounts and login sessions. Passwords are stored only as bcrypt hashes."""
import hashlib
import re
import secrets
from datetime import timedelta

import bcrypt
from sqlalchemy import delete, select

from . import config
from .database import LoginSession, SessionLocal, User, now


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register(email: str, password: str, role: str = "user") -> User:
    email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Please enter a valid email address.")
    if not 8 <= len(password.encode()) <= 72:                  # bcrypt limit is 72 bytes
        raise ValueError("Password must be 8 to 72 characters long.")
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == email)):
            raise ValueError("This email is already registered.")
        user = User(email=email, password_hash=hashed, role=role)
        db.add(user)
        db.commit()
        return user


def login(email: str, password: str) -> tuple[str, User]:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        correct = user is not None and bcrypt.checkpw(password.encode()[:72],
                                                      user.password_hash.encode())
        if not correct:
            raise ValueError("Wrong email or password.")
        if not user.active:
            raise ValueError("This account has been disabled.")
        token = secrets.token_urlsafe(32)
        db.add(LoginSession(token_hash=_hash_token(token), user_id=user.id,
                            expires_at=now() + timedelta(days=config.SESSION_DAYS)))
        db.execute(delete(LoginSession).where(LoginSession.expires_at < now()))
        db.commit()
        return token, user


def logout(token: str):
    with SessionLocal() as db:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == _hash_token(token)))
        db.commit()


def user_for_token(token: str | None) -> User | None:
    if not token:
        return None
    with SessionLocal() as db:
        session = db.get(LoginSession, _hash_token(token))
        if session is None or session.expires_at < now():
            return None
        user = db.get(User, session.user_id)
        return user if user and user.active else None


def disable_user(user_id: int):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None:
            raise ValueError("No such user.")
        user.active = False
        db.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
        db.commit()
