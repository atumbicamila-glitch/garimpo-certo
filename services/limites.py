from db.motor import conectar
import time

LIMITES = {
    "busca": 100,
    "inteligencia_artificial": 5,
    "monitoramento": 10,
    "publicacao": 10,
    "historico": 100
}


def consumir(arquivo, pessoa, operacao):
    limite = LIMITES[operacao]

    with conectar(arquivo) as db:
        db.execute("BEGIN IMMEDIATE")

        conta = db.execute("""
            SELECT c.status_acesso, c.teste_expira
            FROM contas c
            JOIN responsibles r ON r.id=c.responsavel
            WHERE c.responsavel=? AND r.is_active=1
        """, (pessoa,)).fetchone()

        if not conta:
            return False

        if conta["status_acesso"] == "aprovado":
            return True

        if conta["status_acesso"] != "experimental":
            return False

        if (conta["teste_expira"] or 0) <= int(time.time()):
            return False

        db.execute("""
            INSERT OR IGNORE INTO limites_utilizacao
            (responsavel, operacao, quantidade)
            VALUES (?, ?, 0)
        """, (pessoa, operacao))

        resultado = db.execute("""
            UPDATE limites_utilizacao
            SET quantidade = quantidade + 1
            WHERE responsavel=?
              AND operacao=?
              AND quantidade < ?
        """, (pessoa, operacao, limite))

        return resultado.rowcount == 1
