import io

from openpyxl import Workbook


def workbook_bytes():
    book = Workbook()
    book.active.title = 'Продажи'
    book.active.append(['Город', 'Выручка'])
    book.active.append(['Москва; "центр"', 42])
    second = book.create_sheet('Расходы')
    second.append(['Статья', 'Сумма'])
    second.append(['Связь', 7])
    book.create_sheet('Пустой')
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()

