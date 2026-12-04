"""Available-format catalog composed from pure rules and a discovery port."""

from domain.formats import GROUPS, engine_for

from services.ports import CapabilityProvider


class CatalogService:
    def __init__(self, capabilities: CapabilityProvider):
        self.capabilities = capabilities

    def catalog(self) -> dict:
        engines = self.capabilities()
        extensions = sorted({ext for _, exts in GROUPS.values() for ext in exts})
        conversions = {}
        for source in extensions:
            conversions[source] = []
            for target in extensions:
                engine = engine_for(source, target)
                if engine and (source != target or source == "pdf"):
                    conversions[source].append(
                        {
                            "extension": target,
                            "engine": engine,
                            "available": engines[engine]["available"],
                        }
                    )
        return {
            "groups": [{"id": key, "name": name, "extensions": exts} for key, (name, exts) in GROUPS.items()],
            "conversions": conversions,
            "engines": engines,
            "features": {
                "scan_editor": True,
                "archive_selection": True,
                "compression_target_size": True,
                "compression_total_size": True,
            },
            "limits": {"files": 20, "file_mb": 100, "total_mb": 500, "retention_minutes": 60},
        }
