"""Coleta agendada de candidatos do Garimpo Certo."""
import fcntl
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from servidor import importar_shopee


def coletar(pasta, credenciais, hoje, importar=importar_shopee):
    estado = pasta / ".garimpo-oportunidades-ultima-coleta"
    with estado.with_suffix(".lock").open("a") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        if estado.exists() and (hoje - date.fromisoformat(estado.read_text().strip())).days < 3:
            print("Ainda não passaram três dias.")
            return 0
        produtos, aviso = importar(credenciais, pasta / "garimpo-catalogo.sqlite3",
                                    "", paginas=5, oportunidades=True)
        if aviso:
            print(aviso)
            return 1
        temporario = estado.with_suffix(".tmp")
        temporario.write_text(hoje.isoformat(), encoding="utf-8")
        temporario.replace(estado)
        print(f"Coleta concluída. {len(produtos)} candidatos elegíveis.")
        return 0


if __name__ == "__main__":
    pasta = Path.home()
    raise SystemExit(coletar(pasta, pasta / ".config/garimpo/shopee.json",
                            datetime.now(ZoneInfo("America/Sao_Paulo")).date()))
