"""Application assembly, lifecycle and static frontend hosting."""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import config
from app.api import archives, capabilities, editors, files, jobs, presets, uploads
from app.api.errors import ApplicationHTTPError, application_error, preparation_error
from app.api.middleware import install_middleware
from app.errors import PreparationError
from app.jobs import JobStore
from app.presets import PresetStore
from app.version import __version__


async def cleanup_loop(store: JobStore):
    while True:
        await asyncio.sleep(300)
        await asyncio.to_thread(store.cleanup)


@asynccontextmanager
async def lifespan(application: FastAPI):
    store = JobStore(config.DATA_DIR)
    application.state.store = store
    application.state.presets = PresetStore(config.STORAGE_DIR)
    cleaner = asyncio.create_task(cleanup_loop(store))
    try:
        yield
    finally:
        cleaner.cancel()
        try:
            with suppress(asyncio.CancelledError):
                await cleaner
        finally:
            await asyncio.to_thread(store.close)


def create_app():
    application = FastAPI(
        title="Forma API", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    install_middleware(application)
    application.add_exception_handler(PreparationError, preparation_error)
    application.add_exception_handler(ApplicationHTTPError, application_error)
    for module in (capabilities, presets, archives, editors, uploads, jobs, files):
        application.include_router(module.router)
    application.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
    return application


app = create_app()
