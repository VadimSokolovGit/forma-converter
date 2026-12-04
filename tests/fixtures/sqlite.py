"""Small real SQLite database with Unicode, NULL, binary and exact integer values."""
import sqlite3


def database_file(path):
    with sqlite3.connect(path) as connection:
        connection.execute('CREATE TABLE products (id INTEGER, name TEXT, price REAL, payload BLOB)')
        connection.executemany('INSERT INTO products VALUES (?,?,?,?)', [
            (1, '=SUM(A1)', 12.5, b'\x00\xff'), (2, 'Москва', None, None),
        ])
        connection.execute('CREATE TABLE "Заказы" ("Код" INTEGER, "Название" TEXT)')
        connection.execute('INSERT INTO "Заказы" VALUES (?,?)', (2**60 + 1, 'Тест'))
        connection.execute('CREATE TABLE "Пустая" (value TEXT)')
    return path
