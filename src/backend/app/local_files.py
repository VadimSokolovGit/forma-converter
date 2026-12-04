"""Legacy local-file access and application admission adapter."""

import shutil as shutil

from bootstrap import create_preparation
from infrastructure.files import local_files as resources
from infrastructure.files.local_files import GIB as GIB
from infrastructure.files.local_files import MIB as MIB
from infrastructure.files.local_files import file_limit as file_limit
from infrastructure.files.local_files import fingerprint as fingerprint
from infrastructure.files.local_files import psutil as psutil
from infrastructure.files.local_files import validate_originals as validate_originals
from services.errors import PreparationError as ServicePreparationError
from services.local_inputs import LocalInputsService

from app.errors import preparation_from_service


def check_admission(records, names, target, options, output_folder):
    try:
        return LocalInputsService(resources, create_preparation()).check_admission(
            records, names, target, options, output_folder,
        )
    except ServicePreparationError as error:
        raise preparation_from_service(error) from error
