"""Legacy catalog adapter; format rules live in domain.formats."""

from domain.formats import ARCHIVES as ARCHIVES
from domain.formats import AUDIO as AUDIO
from domain.formats import BOOKS as BOOKS
from domain.formats import DATA as DATA
from domain.formats import DOCUMENTS as DOCUMENTS
from domain.formats import GROUPS as GROUPS
from domain.formats import IMAGE_TARGETS as IMAGE_TARGETS
from domain.formats import IMAGES as IMAGES
from domain.formats import MARKUP as MARKUP
from domain.formats import RAWS as RAWS
from domain.formats import SHEETS as SHEETS
from domain.formats import SLIDES as SLIDES
from domain.formats import VIDEO as VIDEO
from domain.formats import engine_for as engine_for

from app.dependencies import capabilities


def catalog() -> dict:
    from services.capabilities import CatalogService

    return CatalogService(lambda: capabilities()).catalog()
