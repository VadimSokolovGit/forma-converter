"""Legacy filename adapter preserving request rejection errors."""

from domain.errors import RuleError
from domain.filenames import safe_name as domain_safe_name

from app.errors import preparation_from_rule


def safe_name(value: str) -> str:
    try:
        return domain_safe_name(value)
    except RuleError as error:
        raise preparation_from_rule(error) from error
