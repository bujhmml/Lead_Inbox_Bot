from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.base import utcnow
from app.models import Lead, LeadNote, LeadStatus, Role, User
from app.repositories import LeadRepository, UserRepository
from app.utils.datetime import normalize_datetime
from app.utils.validation import (
    clean_optional_text,
    clean_phone,
    clean_text,
)


@dataclass(slots=True)
class LeadPayload:
    name: str
    phone: str
    contact: str | None
    source: str
    description: str


@dataclass(slots=True)
class StatsSnapshot:
    new: int
    in_progress: int
    waiting: int
    won: int
    lost: int
    overdue: int
    total_visible: int
    today_created: int
    today_won: int
    today_lost: int
    top_manager_name: str | None
    top_manager_won: int


class LeadService:
    DEMO_MANAGERS: tuple[tuple[int, str, str | None], ...] = (
        (900000001, "Анна Петрова", "anna_sales"),
        (900000002, "Игорь Смирнов", "igor_team"),
    )

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.leads = LeadRepository(session)
        self.users = UserRepository(session)

    async def create_lead(self, actor: User | None, payload: LeadPayload) -> Lead:
        lead = Lead(
            name=clean_text(payload.name, limit=80),
            phone=clean_phone(payload.phone),
            contact=clean_optional_text(payload.contact, limit=64),
            source=clean_text(payload.source, limit=80),
            description=clean_text(payload.description, limit=500),
            status=LeadStatus.NEW,
            created_by_user_id=actor.id if actor else None,
            responsible_manager_id=actor.id if actor and actor.role == Role.MANAGER else None,
            first_response_deadline=utcnow() + timedelta(minutes=self.settings.sla_minutes),
            status_changed_at=utcnow(),
            is_overdue=False,
        )
        await self.leads.save(lead)
        await self.session.commit()
        await self.session.refresh(lead)
        return await self.get_lead_or_raise(lead.id)

    async def create_lead_from_api(
        self,
        payload: LeadPayload,
        responsible_manager_telegram_id: int | None = None,
    ) -> Lead:
        responsible_manager_id: int | None = None
        if responsible_manager_telegram_id is not None:
            manager = await self.users.get_by_telegram_id(responsible_manager_telegram_id)
            if manager is None or manager.role != Role.MANAGER or not manager.is_active:
                raise ValueError("Указанный менеджер не найден.")
            responsible_manager_id = manager.id

        lead = Lead(
            name=clean_text(payload.name, limit=80),
            phone=clean_phone(payload.phone),
            contact=clean_optional_text(payload.contact, limit=64),
            source=clean_text(payload.source, limit=80),
            description=clean_text(payload.description, limit=500),
            status=LeadStatus.NEW,
            created_by_user_id=None,
            responsible_manager_id=responsible_manager_id,
            first_response_deadline=utcnow() + timedelta(minutes=self.settings.sla_minutes),
            status_changed_at=utcnow(),
            is_overdue=False,
        )
        await self.leads.save(lead)
        await self.session.commit()
        await self.session.refresh(lead)
        return await self.get_lead_or_raise(lead.id)

    async def get_lead_or_raise(self, lead_id: int) -> Lead:
        lead = await self.leads.get_by_id(lead_id, with_notes=True)
        if lead is None:
            raise ValueError("Лид не найден.")
        return lead

    def can_view_lead(self, user: User, lead: Lead) -> bool:
        if user.role == Role.ADMIN:
            return True
        if lead.responsible_manager_id == user.id:
            return True
        return lead.status == LeadStatus.NEW and lead.responsible_manager_id is None

    def can_change_status(self, user: User, lead: Lead) -> bool:
        return user.role == Role.ADMIN or lead.responsible_manager_id == user.id

    def can_assign_manager(self, user: User) -> bool:
        return user.role == Role.ADMIN

    def can_take_in_work(self, user: User, lead: Lead) -> bool:
        if user.role == Role.ADMIN:
            return True
        return lead.status == LeadStatus.NEW and lead.responsible_manager_id in {None, user.id}

    async def list_new_leads(self, user: User) -> list[Lead]:
        if user.role == Role.ADMIN:
            return await self.leads.list(Lead.status == LeadStatus.NEW, limit=30)
        return await self.leads.list(
            Lead.status == LeadStatus.NEW,
            or_(Lead.responsible_manager_id.is_(None), Lead.responsible_manager_id == user.id),
            limit=30,
        )

    async def list_my_leads(self, user: User) -> list[Lead]:
        return await self.leads.list(Lead.responsible_manager_id == user.id, limit=30)

    async def list_overdue_leads(self, user: User) -> list[Lead]:
        if user.role == Role.ADMIN:
            return await self.leads.list(Lead.is_overdue.is_(True), limit=30)
        return await self.leads.list(Lead.is_overdue.is_(True), Lead.responsible_manager_id == user.id, limit=30)

    async def list_all_leads(self, user: User) -> list[Lead]:
        if user.role != Role.ADMIN:
            raise ValueError("Раздел доступен только администратору.")
        return await self.leads.list_all(limit=50)

    async def take_in_work(self, lead: Lead, actor: User) -> Lead:
        if not self.can_take_in_work(actor, lead):
            raise ValueError("У вас нет прав, чтобы взять этот лид в работу.")

        lead.responsible_manager_id = actor.id
        lead.status = LeadStatus.IN_PROGRESS
        lead.status_changed_at = utcnow()
        lead.is_overdue = False
        await self.leads.save(lead)
        await self.session.commit()
        return await self.get_lead_or_raise(lead.id)

    async def assign_manager(self, lead: Lead, manager_id: int, actor: User) -> Lead:
        if not self.can_assign_manager(actor):
            raise ValueError("Назначать ответственного может только администратор.")

        manager = await self.users.get_by_id(manager_id)
        if manager is None or manager.role != Role.MANAGER or not manager.is_active:
            raise ValueError("Менеджер не найден.")

        lead.responsible_manager_id = manager.id
        now = utcnow()
        lead.is_overdue = lead.status == LeadStatus.NEW and normalize_datetime(lead.first_response_deadline) < now
        await self.leads.save(lead)
        await self.session.commit()
        return await self.get_lead_or_raise(lead.id)

    async def change_status(self, lead: Lead, new_status: LeadStatus, actor: User) -> Lead:
        if not self.can_change_status(actor, lead):
            raise ValueError("У вас нет прав, чтобы менять статус этого лида.")

        if lead.responsible_manager_id is None:
            lead.responsible_manager_id = actor.id

        lead.status = new_status
        now = utcnow()
        lead.status_changed_at = now
        lead.is_overdue = new_status == LeadStatus.NEW and normalize_datetime(lead.first_response_deadline) < now
        await self.leads.save(lead)
        await self.session.commit()
        return await self.get_lead_or_raise(lead.id)

    async def add_note(self, lead: Lead, actor: User, text: str) -> Lead:
        if not self.can_change_status(actor, lead):
            raise ValueError("Добавлять заметки может только ответственный менеджер или администратор.")

        note = LeadNote(
            lead_id=lead.id,
            author_id=actor.id,
            text=clean_text(text, limit=500),
        )
        await self.leads.add_note(note)
        lead.updated_at = utcnow()
        await self.leads.save(lead)
        await self.session.commit()
        return await self.get_lead_or_raise(lead.id)

    async def latest_note_text(self, lead_id: int) -> str | None:
        note = await self.leads.latest_note(lead_id)
        return note.text if note else None

    async def refresh_overdue_flags(self) -> int:
        now = utcnow()
        stmt = select(Lead).where(Lead.status == LeadStatus.NEW)
        leads = list(await self.session.scalars(stmt))
        updated = 0
        for lead in leads:
            overdue = normalize_datetime(lead.first_response_deadline) < now
            if lead.is_overdue != overdue:
                lead.is_overdue = overdue
                updated += 1
        if updated:
            await self.session.commit()
        return updated

    async def stats_for_user(self, user: User) -> StatsSnapshot:
        base_filters = []
        if user.role == Role.MANAGER:
            base_filters.append(Lead.responsible_manager_id == user.id)

        def with_filters(*extra_filters):
            return [*base_filters, *extra_filters]

        today = datetime.now(self.settings.tzinfo).date()
        day_start = normalize_datetime(datetime.combine(today, datetime.min.time(), self.settings.tzinfo))
        day_end = day_start + timedelta(days=1)

        new = await self.leads.count(*with_filters(Lead.status == LeadStatus.NEW))
        in_progress = await self.leads.count(*with_filters(Lead.status == LeadStatus.IN_PROGRESS))
        waiting = await self.leads.count(*with_filters(Lead.status == LeadStatus.WAITING))
        won = await self.leads.count(*with_filters(Lead.status == LeadStatus.WON))
        lost = await self.leads.count(*with_filters(Lead.status == LeadStatus.LOST))
        overdue = await self.leads.count(*with_filters(Lead.is_overdue.is_(True)))
        total_visible = await self.leads.count(*base_filters)

        today_created = await self.leads.count(
            *with_filters(Lead.created_at >= day_start, Lead.created_at < day_end),
        )
        today_won = await self.leads.count(
            *with_filters(
                Lead.status == LeadStatus.WON,
                Lead.status_changed_at >= day_start,
                Lead.status_changed_at < day_end,
            ),
        )
        today_lost = await self.leads.count(
            *with_filters(
                Lead.status == LeadStatus.LOST,
                Lead.status_changed_at >= day_start,
                Lead.status_changed_at < day_end,
            ),
        )

        top_manager_name: str | None = None
        top_manager_won = 0
        if user.role == Role.ADMIN:
            stmt = (
                select(User.full_name, func.count(Lead.id).label("won_count"))
                .join(Lead, Lead.responsible_manager_id == User.id)
                .where(User.role == Role.MANAGER, Lead.status == LeadStatus.WON)
                .group_by(User.id)
                .order_by(func.count(Lead.id).desc(), User.full_name.asc())
                .limit(1)
            )
            row = (await self.session.execute(stmt)).first()
            if row:
                top_manager_name = row[0]
                top_manager_won = int(row[1] or 0)

        return StatsSnapshot(
            new=new,
            in_progress=in_progress,
            waiting=waiting,
            won=won,
            lost=lost,
            overdue=overdue,
            total_visible=total_visible,
            today_created=today_created,
            today_won=today_won,
            today_lost=today_lost,
            top_manager_name=top_manager_name,
            top_manager_won=top_manager_won,
        )

    async def notification_recipients_for_new_lead(self, lead: Lead, actor: User | None) -> list[User]:
        recipients: list[User] = []
        actor_id = actor.id if actor else None
        if lead.responsible_manager_id is not None:
            manager = await self.users.get_by_id(lead.responsible_manager_id)
            if manager and manager.is_active and manager.id != actor_id:
                recipients.append(manager)
        else:
            managers = await self.users.list_managers(active_only=True)
            recipients.extend([manager for manager in managers if manager.id != actor_id])

        admins = await self.users.list_admins()
        for admin in admins:
            if admin.id != actor_id and all(existing.id != admin.id for existing in recipients):
                recipients.append(admin)
        return recipients

    async def notification_recipients_for_assignment(self, lead: Lead, actor: User) -> list[User]:
        recipients: list[User] = []
        if lead.responsible_manager_id is not None:
            manager = await self.users.get_by_id(lead.responsible_manager_id)
            if manager and manager.id != actor.id and manager.is_active:
                recipients.append(manager)

        admins = await self.users.list_admins()
        for admin in admins:
            if admin.id != actor.id and all(existing.id != admin.id for existing in recipients):
                recipients.append(admin)
        return recipients

    async def seed_demo_data(self) -> None:
        has_leads = await self.leads.count() > 0
        if has_leads:
            return

        managers: list[User] = []
        for telegram_id, full_name, username in self.DEMO_MANAGERS:
            existing = await self.users.get_by_telegram_id(telegram_id)
            if existing is None:
                existing = User(
                    telegram_id=telegram_id,
                    full_name=full_name,
                    username=username,
                    role=Role.MANAGER,
                    is_active=True,
                )
                await self.users.save(existing)
            managers.append(existing)

        await self.session.flush()

        now = utcnow()
        demo_leads = [
            Lead(
                name="Иван Коваленко",
                phone="+380671112233",
                contact="@ivan_site",
                source="Сайт",
                description="Оставил заявку на установку CRM. Нужен быстрый созвон.",
                status=LeadStatus.NEW,
                responsible_manager_id=None,
                first_response_deadline=now + timedelta(minutes=12),
                status_changed_at=now,
                is_overdue=False,
                created_at=now - timedelta(minutes=3),
                updated_at=now - timedelta(minutes=3),
            ),
            Lead(
                name="Мария Левченко",
                phone="+380931234567",
                contact="@maria_shop",
                source="Instagram",
                description="Интересуется подключением онлайн-оплаты для магазина.",
                status=LeadStatus.NEW,
                responsible_manager_id=None,
                first_response_deadline=now - timedelta(minutes=10),
                status_changed_at=now - timedelta(minutes=30),
                is_overdue=True,
                created_at=now - timedelta(minutes=25),
                updated_at=now - timedelta(minutes=25),
            ),
            Lead(
                name="Сергей Бондарь",
                phone="+380501010101",
                contact=None,
                source="Google Ads",
                description="Нужен лендинг и подключение аналитики.",
                status=LeadStatus.IN_PROGRESS,
                responsible_manager_id=managers[0].id,
                first_response_deadline=now - timedelta(minutes=40),
                status_changed_at=now - timedelta(minutes=20),
                is_overdue=False,
                created_at=now - timedelta(hours=3),
                updated_at=now - timedelta(minutes=20),
            ),
            Lead(
                name="Наталья Шевчук",
                phone="+380971231212",
                contact="@natalia_ref",
                source="Рекомендация",
                description="Ждёт коммерческое предложение по настройке рекламы.",
                status=LeadStatus.WAITING,
                responsible_manager_id=managers[1].id,
                first_response_deadline=now - timedelta(hours=2),
                status_changed_at=now - timedelta(hours=1),
                is_overdue=False,
                created_at=now - timedelta(days=1, hours=2),
                updated_at=now - timedelta(hours=1),
            ),
            Lead(
                name="Денис Пархоменко",
                phone="+380632223344",
                contact=None,
                source="Сайт",
                description="Успешно купил пакет сопровождения.",
                status=LeadStatus.WON,
                responsible_manager_id=managers[0].id,
                first_response_deadline=now - timedelta(days=1),
                status_changed_at=now - timedelta(hours=5),
                is_overdue=False,
                created_at=now - timedelta(days=2),
                updated_at=now - timedelta(hours=5),
            ),
            Lead(
                name="Оксана Клименко",
                phone="+380661119988",
                contact="@oksana_lead",
                source="Telegram",
                description="Отказалась после оценки бюджета.",
                status=LeadStatus.LOST,
                responsible_manager_id=managers[1].id,
                first_response_deadline=now - timedelta(days=2),
                status_changed_at=now - timedelta(days=1, hours=1),
                is_overdue=False,
                created_at=now - timedelta(days=3),
                updated_at=now - timedelta(days=1, hours=1),
            ),
            Lead(
                name="Алексей Мороз",
                phone="+380501212121",
                contact=None,
                source="Facebook",
                description="Просит аудит текущей воронки продаж.",
                status=LeadStatus.NEW,
                responsible_manager_id=managers[0].id,
                first_response_deadline=now + timedelta(minutes=7),
                status_changed_at=now - timedelta(minutes=4),
                is_overdue=False,
                created_at=now - timedelta(minutes=4),
                updated_at=now - timedelta(minutes=4),
            ),
            Lead(
                name="Елена Гриненко",
                phone="+380951234500",
                contact="@elena_ua",
                source="Сайт",
                description="Запрос на интеграцию Telegram-бота для заявок.",
                status=LeadStatus.IN_PROGRESS,
                responsible_manager_id=managers[1].id,
                first_response_deadline=now - timedelta(hours=4),
                status_changed_at=now - timedelta(minutes=40),
                is_overdue=False,
                created_at=now - timedelta(hours=6),
                updated_at=now - timedelta(minutes=40),
            ),
        ]

        for lead in demo_leads:
            await self.leads.save(lead)

        await self.session.flush()

        notes = [
            LeadNote(
                lead_id=demo_leads[2].id,
                author_id=managers[0].id,
                text="Созвон назначен на сегодня в 16:30.",
                created_at=now - timedelta(minutes=18),
            ),
            LeadNote(
                lead_id=demo_leads[3].id,
                author_id=managers[1].id,
                text="Клиент попросил вернуться с расчётом после 18:00.",
                created_at=now - timedelta(hours=1),
            ),
            LeadNote(
                lead_id=demo_leads[7].id,
                author_id=managers[1].id,
                text="Подготовлен список вопросов перед демо-звонком.",
                created_at=now - timedelta(minutes=35),
            ),
        ]
        for note in notes:
            await self.leads.add_note(note)

        await self.session.commit()
