"""Real people: an admin email gets its own admin user, and Chief Actuary alerts go to real role holders."""

from __future__ import annotations

from typing import Any

from app.auth.deps import resolve_real_user
from app.auth.entra import Identity
from app.config import Settings
from app.db.models import User
from app.db.repo import add_notifications
from app.domain.types import CHIEF_ACTUARY_ID, NotificationDraft
from tests.domain.fixtures import SEED_TODAY


class _Scalars:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows


class FakeSession:
    """Just enough of AsyncSession for the two functions under test."""

    def __init__(self, users: list[User]) -> None:
        self.users = {u.id: u for u in users}
        self.added: list[Any] = []

    async def get(self, model: Any, key: str, **_: Any) -> Any:
        if model is User:
            return self.users.get(key)
        return next((a for a in self.added if isinstance(a, model) and a.email == key), None)

    async def scalar(self, _: Any) -> None:
        return None

    async def scalars(self, _: Any) -> _Scalars:
        users = sorted(self.users.values(), key=lambda u: (u.is_seed, u.id))
        return _Scalars([u.id for u in users] if not self.added else users)

    def add(self, obj: Any) -> None:
        self.added.append(obj)
        if isinstance(obj, User):
            self.users[obj.id] = obj

    def add_all(self, objs: list[Any]) -> None:
        self.added.extend(objs)

    async def flush(self) -> None:
        return None

    async def execute(self, _: Any) -> None:
        from app.db.models import AuthIdentity

        user = next(a for a in self.added if isinstance(a, User))
        self.added.append(AuthIdentity(email=user.email, user_id=user.id))


def _user(uid: str, persona: str, role: str, *, seed: bool, status: str = "active") -> User:
    return User(
        id=uid,
        name=uid,
        email=f"{uid.lower()}@x.test",
        persona=persona,
        role=role,
        title=persona,
        status=status,
        is_seed=seed,
    )


async def test_an_admin_email_signs_in_as_its_own_admin_not_a_demo_person() -> None:
    session = FakeSession([_user("U10", "platform_admin", "admin", seed=True)])
    settings = Settings(_env_file=None, admin_emails="me@ubtiinc.com", session_secret="x")
    user = await resolve_real_user(session, Identity("me@ubtiinc.com", "Thameem", "oid"), settings)  # type: ignore[arg-type]
    assert user.id == "U11"
    assert (user.name, user.role, user.is_seed) == ("Thameem", "admin", False)


def _draft() -> NotificationDraft:
    return NotificationDraft(CHIEF_ACTUARY_ID, "R01", "orphaned", "R01 has no active owner.", SEED_TODAY, "orphan:R01")


async def test_chief_actuary_alerts_go_to_the_real_chief_actuary() -> None:
    session = FakeSession(
        [
            _user(CHIEF_ACTUARY_ID, "chief_actuary", "owner", seed=True),
            _user("U12", "chief_actuary", "owner", seed=False),
            _user("U11", "platform_admin", "admin", seed=False),
        ]
    )
    session.added.append(object())  # make scalars() return full rows
    rows = await add_notifications(session, [_draft()])  # type: ignore[arg-type]
    assert [r.user_id for r in rows] == ["U12"]


async def test_chief_actuary_alerts_fall_back_to_admins_when_nobody_holds_the_job() -> None:
    session = FakeSession([_user("U11", "platform_admin", "admin", seed=False)])
    session.added.append(object())
    rows = await add_notifications(session, [_draft()])  # type: ignore[arg-type]
    assert [r.user_id for r in rows] == ["U11"]
