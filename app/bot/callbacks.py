from aiogram.filters.callback_data import CallbackData


class LeadOpenCallback(CallbackData, prefix="lead_open"):
    lead_id: int
    section: str


class LeadActionCallback(CallbackData, prefix="lead_action"):
    action: str
    lead_id: int
    section: str


class LeadStatusCallback(CallbackData, prefix="lead_status"):
    lead_id: int
    status: str
    section: str


class LeadAssignCallback(CallbackData, prefix="lead_assign"):
    lead_id: int
    manager_id: int
    section: str


class LeadBackCallback(CallbackData, prefix="lead_back"):
    section: str


class CreateLeadConfirmCallback(CallbackData, prefix="lead_create"):
    action: str


class ManagerActionCallback(CallbackData, prefix="manager"):
    action: str
    manager_id: int
