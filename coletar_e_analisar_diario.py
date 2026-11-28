import fcntl
from pathlib import Path

from db.motor import conectar
from servidor import Painel, importar_shopee

ROOT = Path(__file__).resolve().parent
import os

BANCO = Path(os.environ.get(
    "GARIMPO_BANCO",
    str(ROOT / "garimpo-teste.sqlite3")
)).resolve()

painel = Painel(BANCO)

def coletar_oportunidades(painel):
    with conectar(painel.motor) as db:
        conta = db.execute("""
            SELECT r.id FROM administradores a
            JOIN responsibles r ON r.id = a.responsavel
            WHERE a.principal = 1 AND r.is_active = 1
        """).fetchone()
        paginas = db.execute(
            "SELECT valor FROM configuracoes WHERE chave = 'paginas_coleta'"
        ).fetchone()
    if conta is None:
        raise SystemExit("Conta administradora principal não encontrada.")

    novos, aviso = importar_shopee(
        painel.credenciais, painel.catalogo, "",
        paginas=paginas[0] if paginas else 5,
        oportunidades=True, excluir_conhecidos=painel.catalogo_motor(),
    )
    if aviso:
        raise SystemExit(aviso)
    print(f"Coleta concluída. Novos produtos: {len(novos)}.", flush=True)

def monitoramento_direcionado(painel):
    with open(Path(os.getenv("GARIMPO_LOCK", str(Path.home() / "garimpo-monitoramento.lock"))), "a") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {
                "atualizados": 0,
                "falhas": 0,
                "aviso": "Ja existe uma atualizacao em andamento."
            }
        try:
            return executar_monitoramento(painel)
        finally:
            fcntl.flock(trava, fcntl.LOCK_UN)


def executar_monitoramento(painel):
    from api.motor import listar
    from servidor import consultar_preco, gravar_preco

    with conectar(painel.motor) as db:
        contas = db.execute(
            """
            SELECT r.id
            FROM responsibles r
            JOIN contas c ON c.responsavel = r.id
            WHERE r.is_active = 1
            AND (
                c.status_acesso = 'aprovado'
                OR (
                    c.status_acesso = 'experimental'
                    AND c.teste_expira > CAST(strftime('%s', 'now') AS INTEGER)
                )
            )
            """
        ).fetchall()

        publicados = db.execute("""
            SELECT v.responsavel, p.loja, p.anuncio
            FROM publicacoes p
            JOIN publicacao_responsavel v ON v.sub_id = p.sub_id
        """).fetchall()

        preferencias = {
            (r, str(l), str(a)): ativo
            for r, l, a, ativo in db.execute("""
                SELECT responsavel, loja, anuncio, ativo
                FROM monitoramento_responsavel
            """)
        }

        ocultos = {
            (str(l), str(a))
            for l, a in db.execute(
                "SELECT loja, anuncio FROM anuncios_ocultos"
            )
        }

    ativos = {conta[0] for conta in contas}

    anuncios = {
        (str(l), str(a))
        for r, l, a in publicados
        if r in ativos
        and preferencias.get((r, str(l), str(a)), 1) == 1
    }

    anuncios -= ocultos

    print(f"Anuncios para monitorar: {len(anuncios)}", flush=True)

    sucesso = 0
    falhas = 0

    for loja, anuncio in sorted(anuncios):
        try:
            produto = consultar_preco(
                painel.credenciais, loja, anuncio
            )
            gravar_preco(
                painel.banco, painel.catalogo, produto
            )
            sucesso += 1
            print(f"Atualizado: {loja}/{anuncio}", flush=True)
        except Exception as erro:
            falhas += 1
            print(
                f"Falha: {loja}/{anuncio} - {type(erro).__name__}",
                flush=True
            )

    print(f"Atualizados: {sucesso}. Falhas: {falhas}.", flush=True)

    return {"atualizados": sucesso, "falhas": falhas}




if __name__ == "__main__":
    falhou = False

    try:
        coletar_oportunidades(painel)
    except (Exception, SystemExit) as erro:
        falhou = True
        print("Falha na coleta de oportunidades:", type(erro).__name__, flush=True)

    try:
        resultado = monitoramento_direcionado(painel)

        if resultado.get("aviso"):
            print(resultado["aviso"], flush=True)
            falhou = True

        if resultado["falhas"]:
            falhou = True

    except Exception as erro:
        falhou = True
        print("Falha no monitoramento:", type(erro).__name__, flush=True)

    raise SystemExit(1 if falhou else 0)
