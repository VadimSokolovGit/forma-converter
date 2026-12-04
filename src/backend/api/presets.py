"""HTTP routes: presets."""

from domain.errors import ConversionError
from domain.presets import PresetInput
from fastapi import APIRouter, Request

from api.dependencies import preset_store
from api.errors import ApplicationHTTPError, api_errors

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
