"""Compatibility exports; canonical implementation is domain.job_status."""

from domain.job_status import ACTIVE as ACTIVE
from domain.job_status import TERMINAL as TERMINAL
from domain.job_status import TRANSITIONS as TRANSITIONS
from domain.job_status import JobStatus as JobStatus
from domain.job_status import validate_transition as validate_transition
