from __future__ import annotations

import secrets
from datetime import datetime
from typing import Annotated

from aiogram import Bot
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.models import Lead
from app.services.leads import LeadPayload, LeadService
from app.services.notifications import NotificationService
from app.utils.datetime import normalize_datetime
from app.utils.validation import clean_optional_text, clean_phone, clean_text, parse_telegram_id


class ApiLeadCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=80)
    phone: str = Field(..., min_length=5, max_length=32)
    contact: str | None = Field(default=None, max_length=64)
    source: str = Field(..., min_length=1, max_length=80)
    description: str = Field(..., min_length=1, max_length=500)
    responsible_manager_telegram_id: int | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return clean_text(value, limit=80)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        return clean_phone(value)

    @field_validator("contact")
    @classmethod
    def validate_contact(cls, value: str | None) -> str | None:
        return clean_optional_text(value, limit=64)

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        return clean_text(value, limit=80)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return clean_text(value, limit=500)

    @field_validator("responsible_manager_telegram_id")
    @classmethod
    def validate_manager_id(cls, value: int | None) -> int | None:
        if value is None:
            return None
        return parse_telegram_id(str(value))


class ApiLeadCreateResponse(BaseModel):
    id: int
    status: str
    responsible_manager_id: int | None
    is_overdue: bool
    created_at: datetime

    @classmethod
    def from_lead(cls, lead: Lead) -> "ApiLeadCreateResponse":
        return cls(
            id=lead.id,
            status=lead.status.value,
            responsible_manager_id=lead.responsible_manager_id,
            is_overdue=lead.is_overdue,
            created_at=normalize_datetime(lead.created_at),
        )


def create_api_app(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    bot: Bot,
) -> FastAPI:
    app = FastAPI(
        title=settings.project_name,
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url=None,
    )

    async def _authorized(
        authorization: Annotated[str | None, Header()] = None,
        x_api_key: Annotated[str | None, Header()] = None,
    ) -> None:
        token = x_api_key
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization.split(" ", 1)[1].strip()

        if not token or not secrets.compare_digest(token, settings.api_token):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Неверный API token.",
            )

    @app.get("/health")
    async def healthcheck() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/api/leads",
        response_model=ApiLeadCreateResponse,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(_authorized)],
    )
    async def create_lead(payload: ApiLeadCreateRequest) -> ApiLeadCreateResponse:
        async with session_factory() as session:
            service = LeadService(session, settings)
            try:
                lead = await service.create_lead_from_api(
                    LeadPayload(
                        name=payload.name,
                        phone=payload.phone,
                        contact=payload.contact,
                        source=payload.source,
                        description=payload.description,
                    ),
                    responsible_manager_telegram_id=payload.responsible_manager_telegram_id,
                )
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

            recipients = await service.notification_recipients_for_new_lead(lead, actor=None)
            await NotificationService(bot, settings).send_new_lead_notifications(recipients, lead)
            return ApiLeadCreateResponse.from_lead(lead)

    return app
