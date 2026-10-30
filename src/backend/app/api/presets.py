"""HTTP routes: presets."""

from fastapi import APIRouter, Request

from app.api.dependencies import preset_store
from app.api.errors import ApplicationHTTPError, api_errors
from app.errors import ConversionError
from app.presets import PresetInput

router = APIRouter()


@router.get("/api/presets")
def list_presets(request: Request):
    with api_errors(409, (ConversionError, OSError)):
        return preset_store(request).list()


@router.post("/api/presets", status_code=201)
def save_preset(request: Request, preset: PresetInput):
    with api_errors(409, (ConversionError, OSError)):
        return preset_store(request).save(preset)


@router.delete("/api/presets/{identifier}")
def delete_preset(request: Request, identifier: str):
    with api_errors(409, (ConversionError, OSError)):
        if not preset_store(request).delete(identifier):
            raise ApplicationHTTPError(404, "Профиль уже удалён.", code="preset_already_deleted")
        return {"deleted": True}
