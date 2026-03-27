from __future__ import annotations

from datetime import datetime

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Lead, LeadNote, LeadStatus
from app.utils.datetime import normalize_datetime


class LeadRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _base_stmt(self) -> Select[tuple[Lead]]:
        return select(Lead).options(selectinload(Lead.responsible_manager))

    async def get_by_id(self, lead_id: int, with_notes: bool = True) -> Lead | None:
        stmt = self._base_stmt().where(Lead.id == lead_id)
        if with_notes:
            stmt = stmt.options(selectinload(Lead.notes).selectinload(LeadNote.author))
        return await self.session.scalar(stmt)

    async def list(self, *filters, limit: int = 30) -> list[Lead]:
        stmt = self._base_stmt().where(*filters).order_by(Lead.is_overdue.desc(), Lead.created_at.desc()).limit(limit)
        return list(await self.session.scalars(stmt))

    async def list_all(self, limit: int = 50) -> list[Lead]:
        stmt = self._base_stmt().order_by(Lead.created_at.desc()).limit(limit)
        return list(await self.session.scalars(stmt))

    async def save(self, lead: Lead) -> Lead:
        self.session.add(lead)
        await self.session.flush()
        return lead

    async def add_note(self, note: LeadNote) -> LeadNote:
        self.session.add(note)
        await self.session.flush()
        return note

    async def latest_note(self, lead_id: int) -> LeadNote | None:
        stmt = (
            select(LeadNote)
            .options(selectinload(LeadNote.author))
            .where(LeadNote.lead_id == lead_id)
            .order_by(LeadNote.created_at.desc())
            .limit(1)
        )
        return await self.session.scalar(stmt)

    async def count(self, *filters) -> int:
        stmt = select(func.count()).select_from(Lead).where(*filters)
        return int(await self.session.scalar(stmt) or 0)

    async def refresh_overdue_flags(self, now: datetime) -> int:
        now = normalize_datetime(now)
        stmt = (
            update(Lead)
            .values(
                is_overdue=(Lead.status == LeadStatus.NEW) & (Lead.first_response_deadline < now),
            )
        )
        result = await self.session.execute(stmt)
        return result.rowcount or 0
