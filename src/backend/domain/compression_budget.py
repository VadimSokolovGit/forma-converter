"""Allocate a batch ceiling before splitting work into parallel conversion lanes."""

from domain.errors import ConversionError


def allocate(sizes, total, per_file=None):
    minimum = 1024
    if total < len(sizes) * minimum:
        raise ConversionError(
            f"Для {len(sizes)} файлов нужен суммарный лимит от {len(sizes)} КБ.",
            code="compression_total_minimum",
            parameters={"count": len(sizes)},
        )
    caps = [max(minimum, min(size, per_file or size)) for size in sizes]
    budgets = [minimum] * len(sizes)
    remaining = min(total, sum(caps)) - sum(budgets)
    while remaining > 0:
        active = [i for i in range(len(sizes)) if budgets[i] < caps[i]]
        if not active:
            break
        weight = sum(sizes[i] for i in active)
        shares = {i: min(caps[i] - budgets[i], remaining * sizes[i] // weight) for i in active}
        if not sum(shares.values()):
            shares[max(active, key=lambda i: sizes[i])] = 1
        for i, share in shares.items():
            budgets[i] += share
            remaining -= share
    return budgets
