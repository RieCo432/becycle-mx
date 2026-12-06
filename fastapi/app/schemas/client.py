from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from .appointments import Appointment


class ClientBase(BaseModel):
    firstName: str
    lastName: str
    emailAddress: str
    anonymised: bool = False


class ClientCreate(ClientBase):
    pass


class ClientPreAuth(BaseModel):
    id: UUID


class ClientTemp(ClientBase):
    id: UUID
    expirationDateTime: datetime


class Client(ClientBase):
    id: UUID
    # #515 E-7: the client's opt-out toggle for the "we replied" chat nudge
    # emails (default on — they must explicitly switch it off).
    emailNotificationsEnabled: bool = True

    model_config = ConfigDict(from_attributes=True)


class ContractBrief(BaseModel):
    id: UUID


class ClientExtended(Client):
    model_config = ConfigDict(from_attributes=True)

    appointments: list[Appointment]
    contracts: list[ContractBrief]


class ClientUpdate(BaseModel):
    firstName: str
    lastName: str
    # #515 E-7: the client's own opt-out toggle for the "we replied" nudge
    # emails. Optional — None leaves the stored value untouched, so a client
    # that doesn't send the field can't accidentally reset it.
    emailNotificationsEnabled: bool | None = None


class ClientFullUpdate(BaseModel):
    # The staff-side full details edit (PATCH /clients/{client_id}).
    firstName: str
    lastName: str
    emailAddress: str
    # #515 E-7: the staff-side switch for the client's "we replied" nudge
    # opt-out. Optional — None leaves the stored value untouched.
    emailNotificationsEnabled: bool | None = None
