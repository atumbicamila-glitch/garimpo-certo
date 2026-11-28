"""Cadastro de responsáveis operado pelo administrador do VPS."""

import argparse
from pathlib import Path
from unicodedata import normalize

from db.motor import conectar


def listar(arquivo, *, incluir_inativos=False):
    with conectar(arquivo) as db:
        pessoas = db.execute("""
            SELECT id, name, level_label FROM responsibles WHERE is_active = 1 OR ?
        """, (incluir_inativos,)).fetchall()
    return sorted(map(dict, pessoas), key=lambda pessoa: normalize("NFKD", pessoa["name"].casefold()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", type=Path, default=Path.home() / "garimpo-motor.sqlite3")
    acoes = parser.add_subparsers(dest="acao", required=True)
    acoes.add_parser("listar")
    for acao in ("adicionar", "desativar"):
        acoes.add_parser(acao).add_argument("nome")
    args = parser.parse_args()

    if args.acao == "listar":
        for pessoa in listar(args.banco):
            print(pessoa["name"])
        return

    nome = " ".join(args.nome.split())
    if not 1 <= len(nome) <= 120:
        parser.error("Informe um nome de até 120 caracteres.")
    with conectar(args.banco) as db:
        if args.acao == "adicionar":
            db.execute("""
                INSERT INTO responsibles (name) VALUES (?)
                ON CONFLICT(name) DO UPDATE SET is_active = 1
            """, (nome,))
        else:
            alteracao = db.execute("""
                UPDATE responsibles SET is_active = 0 WHERE name = ? AND is_active = 1
            """, (nome,))
            if not alteracao.rowcount:
                parser.exit(1, "Responsável ativo não encontrado.\n")


if __name__ == "__main__":
    main()
