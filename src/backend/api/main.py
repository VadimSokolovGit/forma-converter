"""Application assembly, lifecycle and static frontend hosting."""

import asyncio
from contextlib import asynccontextmanager, suppress

from bootstrap import JobStore
from fastapi import FastAPI
from infrastructure import config
from infrastructure.version import __version__

from api import archives, capabilities, editors, files, jobs, presets, uploads
from api.errors import ApplicationHTTPError, application_error, preparation_error
from api.frontend import FrontendFiles
from api.middleware import install_middleware
from app.errors import PreparationError


async def cleanup_loop(store: JobStore):
    while True:
        await asyncio.sleep(300)
        await asyncio.to_thread(store.cleanup)


@asynccontextmanager
async def lifespan(application: FastAPI):
    store = application.state.store_factory(config.DATA_DIR)
    application.state.store = store
    application.state.features = store.features
    application.state.presets = store.features.presets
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


def create_app(*, store_factory=None):
    application = FastAPI(
        title="Forma API", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None
    )
    application.state.store_factory = JobStore if store_factory is None else store_factory
    install_middleware(application)
    application.add_exception_handler(PreparationError, preparation_error)
    application.add_exception_handler(ApplicationHTTPError, application_error)
    for module in (capabilities, presets, archives, editors, uploads, jobs, files):
        application.include_router(module.router)
    application.mount("/", FrontendFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
    return application


app = create_app()
