import sqlite3
from contextlib import closing


def preparar(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS monitoramento_responsavel (
            responsavel INTEGER NOT NULL,
            loja TEXT NOT NULL,
            anuncio TEXT NOT NULL,
            ativo INTEGER NOT NULL DEFAULT 1
                CHECK (ativo IN (0, 1)),
            atualizado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (responsavel, loja, anuncio),
            FOREIGN KEY (responsavel) REFERENCES responsibles(id)
        )
    """)


def alterar(arquivo, responsavel, loja, anuncio, ativo):
    if ativo not in (0, 1):
        raise ValueError("Estado invalido.")

    with closing(sqlite3.connect(arquivo)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        preparar(db)

        db.execute("""
            INSERT INTO monitoramento_responsavel
                (responsavel, loja, anuncio, ativo)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(responsavel, loja, anuncio)
            DO UPDATE SET
                ativo = excluded.ativo,
                atualizado_em = CURRENT_TIMESTAMP
        """, (responsavel, str(loja), str(anuncio), ativo))


def listar(arquivo, responsavel):
    with closing(sqlite3.connect(arquivo)) as db, db:
        preparar(db)

        return db.execute("""
            SELECT loja, anuncio, ativo
            FROM monitoramento_responsavel
            WHERE responsavel = ?
        """, (responsavel,)).fetchall()


def removidos(arquivo, responsavel):
    return [
        ("automatico", loja, anuncio)
        for loja, anuncio, ativo in listar(arquivo, responsavel)
        if ativo == 0
    ]
