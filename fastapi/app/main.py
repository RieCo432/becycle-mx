import faulthandler
import os

# Always dump thread stacks to stderr on fatal signals (segfaults etc.),
# independent of the PYTHONFAULTHANDLER environment variable.
faulthandler.enable()

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

import app.routers as routers
from app.database.db import engine, Base, SessionLocal
from app.dependencies import get_db
import app.crud as crud
import app.scheduler as scheduler

# The recurring jobs the app runs for the whole lifetime of the process.
# As the cron jobs are migrated in-app (see app/scheduler.py), they join
# this list - one Job each, no other wiring needed.
PERIODIC_JOBS = [
    # #515: nudge clients whose latest chat reply has sat unread for the
    # configured threshold (CHAT_REPLY_EMAIL_UNREAD_THRESHOLD_MINUTES).
    scheduler.Job(name="chat-reply-nudge", interval_seconds=60, func=crud.send_unread_reply_reminders),
]


@asynccontextmanager
async def lifespan(app):
    scheduler.start(PERIODIC_JOBS)
    try:
        yield
    finally:
        await scheduler.stop()


if os.environ["PRODUCTION"] == "true":
    app = FastAPI(lifespan=lifespan, dependencies=[Depends(get_db)], docs_url=None, redoc_url=None)
else:
    app = FastAPI(lifespan=lifespan, dependencies=[Depends(get_db)])

origins = [
    os.environ['CORS_ALLOW_ORIGIN']
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if os.environ["PRODUCTION"] == "true" else "*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.include_router(routers.clients_me)
app.include_router(routers.public_clients)
app.include_router(routers.public_auth)
app.include_router(routers.users_public)
app.include_router(routers.public)
app.include_router(routers.clients)
app.include_router(routers.users)
app.include_router(routers.bikes)
app.include_router(routers.contracts)
app.include_router(routers.settings)
app.include_router(routers.appointments)
app.include_router(routers.appointments_public)
app.include_router(routers.statistics)
# app.include_router(routers.maps)
app.include_router(routers.admin)
app.include_router(routers.expenses)
app.include_router(routers.groups)
app.include_router(routers.crime_reports)
app.include_router(routers.colours)
app.include_router(routers.accounts)
app.include_router(routers.transactions)
app.include_router(routers.catalogue)
app.include_router(routers.sales)
app.include_router(routers.bug_reports)
app.include_router(routers.photos)
app.include_router(routers.dashboards)
app.include_router(routers.chats)



if os.environ["PRODUCTION"] == "true":
    db = SessionLocal()
    crud.send_expiry_emails(db=db)
    crud.send_appointment_reminders(db=db)
    crud.make_all_old_liabilities_dormant(db=db)
    crud.send_contract_grace_period_ended_emails(db=db)
    db.close()

db = SessionLocal()
all_routes = [route for route in app.routes if isinstance(route, APIRoute)]
crud.ensure_all_permissions_exist(db=db, routes=all_routes)
crud.remove_permissions_for_nonexistent_routes(db=db, routes=all_routes)
crud.fully_prune_tree(db=db)
crud.ensure_default_admin_permissions_exist(db=db)
crud.keep_admin_account_active(db=db)
crud.anonymise_old_clients(db=db)
db.close()

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=True)
