import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, func, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.models as models
import app.schemas as schemas
from psycopg2.errors import UniqueViolation

import hashlib


def get_all_clients(db: Session) -> list[schemas.Client]:
    return [_ for _ in db.scalars(
        select(models.Client)
    )]


def get_clients(db: Session, first_name: str, last_name: str, email_address: str) -> list[models.Client]:
    clients = [_ for _ in db.scalars(
        select(models.Client)
        .where(
            (models.Client.firstName == first_name)
            | (models.Client.lastName == last_name)
            | (func.lower(models.Client.emailAddress) == email_address.lower())  # #518 E-1
        )
    )]

    if len(clients) == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"description": "No clients"})

    return clients


def get_client(db: Session, client_id: UUID) -> models.Client:
    client = db.scalar(
        select(models.Client)
        .where(models.Client.id == client_id)
    )

    return client


def post_client(db: Session, client_data: schemas.ClientCreate) -> models.Client:
    client = models.Client(
        firstName=client_data.firstName.lower(),
        lastName=client_data.lastName.lower(),
        emailAddress=client_data.emailAddress.lower()
    )
    db.add(client)
    db.commit()
    return client


def post_client_temp(db: Session, client_data: schemas.ClientCreate) -> models.ClientTemp:
    client_temp = db.scalar(
        select(models.ClientTemp)
        .where(func.lower(models.ClientTemp.emailAddress) == client_data.emailAddress.lower())  # #518 E-1
    )

    # if the temp client already exists, delete it
    if client_temp is not None:
        db.delete(client_temp)
        db.commit()

    client_temp = models.ClientTemp(
        firstName=client_data.firstName.lower(),
        lastName=client_data.lastName.lower(),
        emailAddress=client_data.emailAddress.lower()
    )

    db.add(client_temp)
    db.commit()

    return client_temp


def verify_client_temp(db: Session, client_temp_id: UUID, verification_code: str) -> models.Client:
    client_temp = db.scalar(
        select(models.ClientTemp)
        .where(
            (models.ClientTemp.id == client_temp_id)
            & (models.ClientTemp.verificationCode == verification_code)
        )
    )

    if client_temp is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"description": "This code is invalid."})

    if datetime.datetime.utcnow() > client_temp.expirationDateTime:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"description": "This action has expired."})

    client = models.Client(
        firstName=client_temp.firstName,
        lastName=client_temp.lastName,
        emailAddress=client_temp.emailAddress.lower()  # #518: keep the all-lowercase write invariant
    )
    db.add(client)
    db.delete(client_temp)
    db.commit()

    return client


def get_or_create_client_for_identity(db: Session, provider: str, provider_user_id: str,
                                      email_address: str, first_name: str, last_name: str) -> models.Client:
    """#514 O-4/O-5: map a third-party provider identity to a client.

    Matching order: the provider's own user id first (stable across email
    changes — the provider's verified email is only ever the tiebreaker),
    then the provider's verified email. A first-time login with no matching
    client registers a new one directly — the provider's verified email
    stands in for the usual ClientTemp + email-verification step (O-5).
    The provider + provider user id are recorded on the client either way
    (O-4). No email-verification-code flow is involved at all.
    """
    identity = db.scalar(
        select(models.ClientIdentity)
        .where(
            (models.ClientIdentity.provider == provider)
            & (models.ClientIdentity.providerUserId == provider_user_id)
        )
    )

    if identity is not None:
        client = get_client(db=db, client_id=identity.clientId)
        if client is not None:
            return client

    client = get_client_by_email(db=db, email_address=email_address.lower())
    if client is None:
        client = models.Client(
            firstName=first_name.lower(),
            lastName=last_name.lower(),
            emailAddress=email_address.lower()
        )
        db.add(client)
        db.commit()

    db.add(models.ClientIdentity(
        clientId=client.id,
        provider=provider,
        providerUserId=provider_user_id
    ))
    db.commit()

    return client


def get_client_by_email(db: Session, email_address: str) -> models.Client:
    # #518 E-1: normalise here, not at the call sites, and compare
    # case-insensitively — a hypothetical mixed-case stored email is still
    # found by a lowercase lookup, and callers can no longer footshoot each
    # other. The CI unique index guarantees at most one such row.
    client = db.scalar(
        select(models.Client)
        .where(func.lower(models.Client.emailAddress) == email_address.lower())
    )

    return client


def create_client_login_code(db: Session, client: models.Client) -> models.ClientLogin:
    client_login = models.ClientLogin(
        clientId=client.id
    )

    db.add(client_login)
    db.commit()

    return client_login


def authenticate_client(db: Session, client_id: UUID, login_code: str) -> models.Client:
    client_login = db.scalars(
        select(models.ClientLogin)
        .where(models.ClientLogin.clientId == client_id)
        .order_by(models.ClientLogin.expirationDateTime.desc())
    ).first()

    if client_login is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"description": "This ID does not correspond to any client, or this client has not requested a login!"})

    if login_code != client_login.code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"description": "This code is not valid."})
    if datetime.datetime.utcnow() > client_login.expirationDateTime:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail={"description": "This code has expired."})

    client = get_client(db=db, client_id=client_login.clientId)

    db.delete(client_login)
    db.commit()

    return client


def get_similar_email_addresses(db: Session, email_address: str) -> list[str]:
    similar_email_addresses = [_ for _ in db.scalars(
        select(models.Client.emailAddress)
        .where(models.Client.emailAddress.startswith(email_address))
    )]

    return similar_email_addresses


def get_potential_client_matches(db: Session, first_name: str | None, last_name: str | None, email_address: str | None, max_distance: int = 10) -> list[models.Client]:
    query_filter = []
    if first_name is not None and first_name != "":
        hashed_first_name = hashlib.md5(first_name.encode("utf-8")).hexdigest()
        query_filter.append(models.Client.firstName.contains(first_name) | (func.levenshtein(models.Client.firstName, first_name) <= max_distance) | (models.Client.firstName == hashed_first_name))
    if last_name is not None and last_name != "":
        hashed_last_name = hashlib.md5(last_name.encode("utf-8")).hexdigest()
        query_filter.append(models.Client.lastName.contains(last_name) | (func.levenshtein(models.Client.lastName, last_name) <= max_distance) | (models.Client.lastName == hashed_last_name))
    if email_address is not None and email_address != "":
        split_email = email_address.split("@")
        if len(split_email) == 2:
            hashed_email = hashlib.md5(split_email[0].encode("utf-8")).hexdigest() + "@" + hashlib.md5(split_email[1].encode("utf-8")).hexdigest()
            query_filter.append(models.Client.emailAddress.contains(email_address) | (func.levenshtein(models.Client.emailAddress, email_address) <= max_distance) | (models.Client.emailAddress == hashed_email))
        else:
            query_filter.append(models.Client.emailAddress.contains(email_address) | (func.levenshtein(models.Client.emailAddress, email_address) <= max_distance))

    potential_matches = [_ for _ in db.scalars(
            select(models.Client)
            .where(and_(*query_filter))
        )]

    return potential_matches


def update_client(db: Session, client_id: UUID, new_first_name: str, new_last_name: str, new_email_address: str | None = None, new_email_notifications_enabled: bool | None = None):
    client = get_client(db=db, client_id=client_id)
    client.firstName = new_first_name.lower()
    client.lastName = new_last_name.lower()

    # #515 E-7: the client's own opt-out for the "we replied" chat nudge
    # emails. None = leave the stored value untouched.
    if new_email_notifications_enabled is not None:
        client.emailNotificationsEnabled = new_email_notifications_enabled

    if new_email_address is not None:
        if db.scalar(
                select(models.Client)
                .where(func.lower(models.Client.emailAddress) == new_email_address.lower())  # #518 E-1
                .where(models.Client.id != client_id)
        ) is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail={"description": "This email address is already in use."})
        
        client.emailAddress = new_email_address.lower()

    # check if the firstname, lastname, and emailaddress strings are not md5 hash values then set anonymised to false
    client_info = [client.firstName, client.lastName, *(client.emailAddress.split("@"))]
    if not any([len(part.__str__()) == 32 and part.__str__().isalnum() for part in client_info]):
        client.anonymised = False

    db.commit()


    return client


def get_client_logins(db: Session, client_id: UUID) -> list[models.ClientLogin]:
    return [_ for _ in db.scalars(
        select(models.ClientLogin)
        .where(models.ClientLogin.clientId == client_id)
    )]

def anonymise_client(db: Session, client_id: UUID) -> models.Client:
    client = get_client(db=db, client_id=client_id)
    
    if client.anonymised:
        return client
    
    client.firstName = hashlib.md5(client.firstName.encode("utf-8")).hexdigest()
    client.lastName = hashlib.md5(client.lastName.encode("utf-8")).hexdigest()

    splitEmail = client.emailAddress.split("@")
    client.emailAddress = hashlib.md5(splitEmail[0].encode("utf-8")).hexdigest() + "@" + hashlib.md5(splitEmail[1].encode("utf-8")).hexdigest()

    client.anonymised = True

    db.commit()

    return client

def anonymise_old_clients(db: Session) -> None:
    clients = db.scalars(
        select(models.Client)
        .where(models.Client.anonymised == False)
        .where(models.Client.createdOn < datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2*365))
    )

    for client in clients:
        recent_appointments = [_ for _ in db.scalars(
            select(models.Appointment)
            .where(models.Appointment.clientId == client.id)
            .where(models.Appointment.startDateTime > datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2*365))
        )]

        recent_contracts = [_ for _ in db.scalars(
            select(models.Contract)
            .where(models.Contract.clientId == client.id)
            .where(
                    (models.Contract.returnedDate == None) |
                    (models.Contract.returnedDate > datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2*365))
            )
            .where(models.Contract.endDate > datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=2*365))
        )]

        if len(recent_appointments) == 0 and len(recent_contracts) == 0:
            anonymise_client(db=db, client_id=client.id)
            
            
def anonymise_all_clients(db: Session) -> None:
    for client in db.scalars(
        select(models.Client)
        .where(models.Client.anonymised == False)
    ):
        anonymise_client(db=db, client_id=client.id)
