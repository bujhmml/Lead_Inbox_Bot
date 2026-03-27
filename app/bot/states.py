from aiogram.fsm.state import State, StatesGroup


class CreateLeadStates(StatesGroup):
    waiting_name = State()
    waiting_phone = State()
    waiting_contact = State()
    waiting_source = State()
    waiting_description = State()
    waiting_confirmation = State()


class LeadNoteStates(StatesGroup):
    waiting_text = State()


class AddManagerStates(StatesGroup):
    waiting_telegram_id = State()
    waiting_name = State()
