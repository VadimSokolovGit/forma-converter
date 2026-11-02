"""Keep positional file options aligned when retrying a subset of a batch."""

from domain.models import Options


def select_options(options: Options, indices: list[int]) -> Options:
    """Select file settings without mutating the original job's saved options.

    The total compression ceiling applies to the new retry batch. The scheduler
    recalculates individual byte budgets from its actual inputs, as for a new job.
    """
    selected = options.model_copy(deep=True)
    selected.input_rotations = [
        options.input_rotations[index] if index < len(options.input_rotations) else options.rotation
        for index in indices
    ]
    selected.archive_selections = [
        selected.archive_selections[index]
        if index < len(selected.archive_selections)
        else selected.archive_members
        for index in indices
    ]
    return selected
