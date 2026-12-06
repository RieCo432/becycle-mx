import os
from datetime import datetime, timezone
from random import random
from typing import List
from uuid import uuid4

from dateutil.relativedelta import relativedelta
from sqlalchemy import String, UUID, text, DateTime, ForeignKey, Boolean, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

import app.services as services
from app.database.db import Base

CLIENT_LOGIN_CODE_EXPIRE_MINUTES = int(os.environ['CLIENT_LOGIN_CODE_EXPIRE_MINUTES'])
CLIENT_EMAIL_VERIFY_EXPIRE_MINUTES = int(os.environ['CLIENT_EMAIL_VERIFY_EXPIRE_MINUTES'])


def generate_6_digit_code():
    return "{:06d}".format(int(random() * 1000000))


def generate_6_digit_code_sql():
    return text("TO_CHAR(FLOOR(RANDOM()*1000000), 'fm000000')")


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[UUID] = mapped_column("id", UUID, primary_key=True, nullable=False, default=uuid4,
                                     server_default=text("uuid_generate_v4()"), index=True, quote=False)
    firstName: Mapped[str] = mapped_column("firstname", String(40), nullable=False, index=True, quote=False)
    lastName: Mapped[str] = mapped_column("lastname", String(40), nullable=False, index=True, quote=False)
    emailAddress: Mapped[str] = mapped_column("emailaddress", String(255), nullable=False,
                                              quote=False, unique=True)
    contracts: Mapped[List["Contract"]] = relationship("Contract", back_populates="client")
    appointments: Mapped[List["Appointment"]] = relationship("Appointment", back_populates="client")

    createdOn: Mapped[DateTime] = mapped_column("createdon", DateTime, default=lambda _: datetime.now(timezone.utc), server_default=text("(current_timestamp at time zone 'utc')"), nullable=False, quote=False)
    anonymised: Mapped[bool] = mapped_column("anonymised", Boolean, default=False, nullable=False, quote=False, server_default=text("FALSE"))

    # #515 E-7: the client's opt-out toggle for the "we replied" chat nudge
    # emails. Default on — a client must explicitly switch it off to stop
    # receiving them; everything else about the client is unchanged.
    emailNotificationsEnabled: Mapped[bool] = mapped_column("emailnotificationsenabled", Boolean, nullable=False, default=True, server_default=text("TRUE"), quote=False)

    participantId: Mapped[UUID] = mapped_column("participantid", ForeignKey("participants.id"), nullable=True, quote=False)
    participant: Mapped["Participant"] = relationship("Participant", back_populates="client")

    __table_args__ = (
        # #518 E-2: one client per email, case-insensitively — the plain
        # unique constraint above only compares exact strings, so
        # Colin@x.com and colin@x.com could legally be two clients. Declared
        # here so future alembic autogeneration agrees with the migration.
        Index("uq_clients_emailaddress_lower", text("lower(emailaddress)"), unique=True),
    )

    def send_unread_reply_reminder(self, replies: List["Message"]) -> bool:
        """#515 E-1..E-4: the "we replied" chat nudge email.

        The client's currently-unread chat replies in full, with a link back
        to their chat. Attributed to the workshop using the org's configured
        name (never an individual person, never a hardcoded shop), consistent
        with the #511 AI disclosure. Mirrors the existing send_*_email
        pattern; best-effort — the email stack swallows its own failures.
        """
        email_html_content = services.email_helpers.render_template(template_name="chat_reply", client=self, replies=replies)
        # #515 decision: subject is "{org} replied to your message", where
        # {org} is the org's common name from the env config (resolves to
        # BECYCLE for this shop) — never hardcoded (multi-org rule).
        return services.email_helpers.send_email(
            destination=self.emailAddress,
            subject=f"{os.environ['COMMON_NAME']} replied to your message",
            content=email_html_content
        )

    def __eq_dict__(self, other: dict):
        return all([
            str(self.id) == str(other.get("id")),
            str(self.createdOn) == str(other.get("createdOn")),
            str(self.firstName) == str(other.get("firstName")),
            str(self.lastName) == str(other.get("lastName")),
            str(self.emailAddress) == str(other.get("emailAddress"))
        ])

    def __eq__(self, other):
        if type(other) is dict:
            return self.__eq_dict__(other)
        if not isinstance(other, Client):
            return NotImplemented
        else:
            return all([
                self.id == other.id,
                self.createdOn == other.createdOn,
                self.firstName == other.firstName,
                self.lastName == other.lastName,
                self.emailAddress == other.emailAddress
            ])


class ClientIdentity(Base):
    # #514 O-4: records which third-party provider (google, apple, ...) a
    # client has signed in with, and that provider's user id for them.
    #
    # The provider's VERIFIED EMAIL is the primary match key for a login,
    # but emails can change (Google account edits, Apple's private relay
    # changing on unlink) — the provider's user id is permanent and is the
    # stable identity used to re-identify the client, and the basis for
    # future explicit account linking.
    __tablename__ = "clientidentities"

    id: Mapped[UUID] = mapped_column("id", UUID, primary_key=True, nullable=False, default=uuid4,
                                     server_default=text("uuid_generate_v4()"), index=True, quote=False)
    clientId: Mapped[UUID] = mapped_column("clientid", ForeignKey("clients.id"), nullable=False, index=True, quote=False)
    client: Mapped["Client"] = relationship("Client")
    provider: Mapped[str] = mapped_column("provider", String(32), nullable=False, quote=False)
    providerUserId: Mapped[str] = mapped_column("provideruserid", String(255), nullable=False, quote=False)
    createdOn: Mapped[DateTime] = mapped_column("createdon", DateTime, default=lambda _: datetime.now(timezone.utc),
                                                server_default=text("(current_timestamp at time zone 'utc')"), nullable=False, quote=False)

    __table_args__ = (
        # one row per (provider, provider user id) — the provider's user id
        # is unique within that provider.
        UniqueConstraint("provider", "provideruserid", name="uq_clientidentities_provider_provideruserid"),
    )


class ClientTemp(Base):
    # This table is to hold client information before email is verified.
    # ID and verificationCode need to be submitted to API via HTTP PUT before expiration datetime is reached.
    # This results in a promotion of the names and email address to a full client, and the client temp entry is deleted
    __tablename__ = "clientstemp"

    id: Mapped[UUID] = mapped_column("id", UUID, primary_key=True, nullable=False, default=uuid4,
                                     server_default=text("uuid_generate_v4()"), index=True, quote=False)
    firstName: Mapped[str] = mapped_column("firstname", String(40), nullable=False, index=True, quote=False)
    lastName: Mapped[str] = mapped_column("lastname", String(40), nullable=False, index=True, quote=False)
    emailAddress: Mapped[str] = mapped_column("emailaddress", String(255), nullable=False, quote=False, unique=True)

    verificationCode: Mapped[str] = mapped_column("verificationcode", String(6), nullable=False,
                                                       default=lambda: generate_6_digit_code(),
                                                       server_default=generate_6_digit_code_sql(), quote=False)
    expirationDateTime: Mapped[DateTime] = mapped_column("expirationdatetime", DateTime,
                                                         default=lambda: datetime.utcnow() + relativedelta(
                                                             minutes=CLIENT_EMAIL_VERIFY_EXPIRE_MINUTES),
                                                         server_default=text(
                                                             "(current_timestamp at time zone 'utc' + make_interval(mins => {:d}))".format(
                                                                 CLIENT_EMAIL_VERIFY_EXPIRE_MINUTES)), nullable=False,
                                                         quote=False)

    __table_args__ = (
        # #518 E-3: same case-insensitive email uniqueness as clients (E-2).
        Index("uq_clientstemp_emailaddress_lower", text("lower(emailaddress)"), unique=True),
    )

    def send_email_verification_link(self):
        email_html_content = services.email_helpers.render_template(template_name="verify_email", client=self, user_name = self.firstName, code=self.verificationCode)
        services.email_helpers.send_email(
            destination=self.emailAddress,
            subject="Your Email Verification Code",
            content=email_html_content)


class ClientLogin(Base):
    # this is where temporary login codes for clients get stored
    __tablename__ = "clientlogins"

    id: Mapped[UUID] = mapped_column("id", UUID, primary_key=True, nullable=False, default=uuid4,
                                     server_default=text("uuid_generate_v4()"), index=True, quote=False)

    clientId: Mapped[UUID] = mapped_column("clientid", ForeignKey("clients.id"), nullable=False, quote=False)
    client: Mapped["Client"] = relationship("Client")

    code: Mapped[str] = mapped_column("code", String(6), nullable=False,
                                           default=lambda: generate_6_digit_code(),
                                           server_default=generate_6_digit_code_sql(), quote=False)
    expirationDateTime: Mapped[DateTime] = mapped_column("expirationdatetime", DateTime,
                                                         default=lambda: datetime.utcnow() + relativedelta(
                                                             minutes=CLIENT_LOGIN_CODE_EXPIRE_MINUTES),
                                                         server_default=text(
                                                             "(current_timestamp at time zone 'utc' + make_interval(mins => {:d}))".format(
                                                                 CLIENT_LOGIN_CODE_EXPIRE_MINUTES)),
                                                         nullable=False, quote=False)

    def send_login_code(self):
        email_html_content = services.email_helpers.render_template(template_name="login_code", client=self.client, code=self.code)
        services.email_helpers.send_email(
            destination=self.client.emailAddress,
            subject="Your Login Code",
            content=email_html_content)
