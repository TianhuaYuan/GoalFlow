from __future__ import annotations

from sqlalchemy import Integer
from sqlalchemy.orm import Mapped, mapped_column


class WorkspaceScopedMixin:
    workspace_id: Mapped[int] = mapped_column(
        Integer,
        index=True,
        default=1,
    )
