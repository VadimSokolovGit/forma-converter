"""Счётчики страниц из сообщений pdf2docx, без оценки процентов по времени."""

import logging
import re

from infrastructure.processes.execution import report


class LayoutProgress(logging.Handler):
    def __init__(self):
        super().__init__()
        self.stage = 0

    def emit(self, record):
        text = record.getMessage()
        stage = re.search(r"\[(\d)/4\]", text)
        if stage:
            self.stage = int(stage[1])
            report(
                None,
                "Разбираем структуру PDF" if self.stage < 4 else "Создаём страницы Word",
                code="progress_pdf_structure" if self.stage < 4 else "progress_word_pages",
            )
        page = re.search(r"\((\d+)/(\d+)\) Page", text)
        if page and self.stage in (3, 4):
            current, total = int(page[1]), max(1, int(page[2]))
            fraction = (0.1 + 0.5 * current / total) if self.stage == 3 else (0.65 + 0.3 * current / total)
            report(
                fraction,
                f"{'Разбор PDF' if self.stage == 3 else 'Word'} · страница {current}/{total}",
                code="progress_pdf_parse_page" if self.stage == 3 else "progress_word_page",
                parameters={"page": current, "total": total},
            )
