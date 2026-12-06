from uuid import UUID

from pydantic import BaseModel


class Token(BaseModel):
    access_token: str
    token_type: str


# #514 O-6: an enabled third-party sign-in provider, as advertised to the
# frontend (one "Login with {name}" button per entry).
class AuthProvider(BaseModel):
    provider: str
    name: str


class UserTokenData(BaseModel):
    username: str | None = None


class ClientTokenData(BaseModel):
    client_id: UUID | None = None
