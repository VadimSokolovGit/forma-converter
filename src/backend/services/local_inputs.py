"""Local admission policy using original-file, capacity and preparation ports."""

from pathlib import Path

from domain.errors import ConversionError

from services.job_preparation import PreparationService
from services.ports import LocalResources

MIB = 1024 * 1024
GIB = 1024 * MIB


class LocalInputsService:
    def __init__(self, resources: LocalResources, preparation: PreparationService):
        self.resources, self.preparation = resources, preparation

    def validate_originals(self, records):
        return self.resources.validate_originals(records)

    def check_admission(self, records, names, target, options, output_folder):
        self.resources.validate_originals(records)
        self.preparation.validate_formats(names, target, options, check_engines=False)
        total = 0
        for record, name in zip(records, names, strict=True):
            extension = Path(name).suffix[1:].lower()
            limit = self.resources.file_limit(extension)
            if not record["size"] or record["size"] > limit:
                raise ConversionError(
                    f"«{name}»: допустим непустой файл до {limit // MIB} МБ для этого типа.",
                    code="native_named_file_limit",
                    parameters={"name": name, "maximum": limit // MIB},
                )
            total += record["size"]
        if total > 64 * GIB:
            raise ConversionError(
                "Общий размер задания превышает 64 ГБ. Разделите файлы на группы.", code="native_total_limit"
            )
        # Originals are not copied. Allow space for temporary + final output and autosave.
        required = total * (2 if options.video_mode == "copy" else 4) + 512 * MIB
        if self.resources.free_space(output_folder) < required:
            raise ConversionError(
                "Недостаточно места для результатов. Освободите место на диске приложения.",
                code="native_result_space",
            )
