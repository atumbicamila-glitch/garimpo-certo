import os

# Prioriza IPv4 nas conexoes do ambiente de desenvolvimento.
import socket

_getaddrinfo_original = socket.getaddrinfo

def _getaddrinfo_ipv4(host, port, family=0, type=0, proto=0, flags=0):
    if family == socket.AF_UNSPEC:
        family = socket.AF_INET
    return _getaddrinfo_original(host, port, family, type, proto, flags)

socket.getaddrinfo = _getaddrinfo_ipv4

import argparse
import hashlib
import random
import time
import unicodedata
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import json
import re
from datetime import datetime, timezone
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent


def numero(valor, escala=1):
    try:
        resultado = float(Decimal(str(valor)) * escala)
        return resultado if 0 <= resultado < float("inf") else None
    except (InvalidOperation, ValueError, OverflowError):
        return None


class ErroTemporarioShopee(ValueError):
    pass


def buscar_shopee(credenciais, termo, pagina, anuncio=None):
    for tentativa in range(3):
        try:
            return buscar_shopee_uma_vez(
                credenciais, termo, pagina, anuncio
            )
        except ErroTemporarioShopee:
            if tentativa == 2:
                raise

            espera = (2, 5)[tentativa]

            print(
                "[RETRY SHOPEE]",
                "Pagina:", pagina,
                "Nova tentativa:", tentativa + 2,
                "Espera:", espera,
                flush=True
            )

            time.sleep(espera)


def buscar_shopee_uma_vez(credenciais, termo, pagina, anuncio=None):
    cfg = json.loads(credenciais.read_text())
    app_id, segredo = str(cfg["app_id"]), cfg["secret"]
    filtro = "keyword: " + json.dumps(termo) + ", " if termo else ""
    if anuncio is not None:
        filtro = f"itemId: {int(anuncio)}, "
    consulta = (
        f"{{ productOfferV2({filtro}page: {pagina}, limit: 20, sortType: 1) {{ " +
        "nodes { itemId shopId productName priceMin priceMax sales ratingStar "
        "commissionRate imageUrl productLink offerLink productCatIds } pageInfo { hasNextPage } } }"
    )
    payload = json.dumps({"query": consulta}, separators=(",", ":"))
    stamp = str(int(time.time()))
    assinatura = hashlib.sha256((app_id + stamp + payload + segredo).encode()).hexdigest()
    requisicao = Request("https://open-api.affiliate.shopee.com.br/graphql",
                        data=payload.encode(), headers={
        "Content-Type": "application/json",
        "Authorization": f"SHA256 Credential={app_id}, Timestamp={stamp}, Signature={assinatura}",
    })
    with urlopen(requisicao, timeout=15) as resposta:
        retorno = json.load(resposta)
    if retorno.get("errors"):
        for erro in retorno["errors"]:
            print("[SHOPEE API]",
                  "Codigo:", erro.get("extensions", {}).get("code"),
                  "Mensagem:", str(erro.get("message", ""))
                  .replace(segredo, "[OCULTO]")
                  .replace(app_id, "[OCULTO]")
                  .replace(assinatura, "[OCULTO]")[:300],
                  flush=True)
        codigos = [
            str(e.get("extensions", {}).get("code"))
            for e in retorno["errors"]
        ]

        if codigos and all(c == "10000" for c in codigos):
            raise ErroTemporarioShopee("Erro temporario 10000")

        raise ValueError("A Shopee rejeitou a busca.")
    ofertas = retorno["data"]["productOfferV2"]
    produtos = [produto for item in ofertas["nodes"] if (produto := produto_api(item))]
    return {"produtos": produtos, "mais": bool((ofertas.get("pageInfo") or {}).get("hasNextPage"))}


def produto_api(item):
    loja, anuncio = str(item.get("shopId")), str(item.get("itemId"))
    if not (loja.isdecimal() and anuncio.isdecimal()):
        return None
    minimo, maximo = numero(item.get("priceMin"), 100), numero(item.get("priceMax"), 100)
    return dict(
        loja=loja, anuncio=anuncio, nome=item.get("productName") or "Anúncio " + anuncio,
        preco=round(minimo) if minimo is not None else None,
        maximo=round(maximo) if maximo is not None else None,
        vendas=numero(item.get("sales")), nota=numero(item.get("ratingStar")),
        comissao=numero(item.get("commissionRate"), 100),
        imagem=item.get("imageUrl"), link=item.get("productLink"), link_afiliado=item.get("offerLink"),
        categorias=item.get("productCatIds") or [],
    )

def produtos_antigos(arquivo):
    if not arquivo.exists():
        return {}
    produtos = {}
    with closing(sqlite3.connect(arquivo.as_uri() + "?mode=ro", uri=True)) as db:
        for payload, data in db.execute("SELECT payload, last_seen FROM products"):
            produto = produto_api(json.loads(payload))
            if produto:
                produto.update(preco_em=data or "", legado=True)
                produtos[(produto["loja"], produto["anuncio"])] = produto
    return produtos


def historico_antigo(arquivo, loja, anuncio):
    if not arquivo.exists():
        return []
    linhas = []
    with closing(sqlite3.connect(arquivo.as_uri() + "?mode=ro", uri=True)) as db:
        for data, payload in db.execute(
            "SELECT collected, payload FROM history WHERE key=? ORDER BY collected, id",
            (loja + ":" + anuncio,),
        ):
            item = json.loads(payload)
            minimo = numero(item.get("priceMin"), 100)
            maximo = numero(item.get("priceMax"), 100)
            if minimo and data:
                linhas.append(dict(loja=loja, anuncio=anuncio, coletado_em=data,
                                   preco_min_centavos=round(minimo),
                                   preco_max_centavos=round(maximo) if maximo else None))
    return linhas


COMISSOES_SQL = """CREATE TABLE IF NOT EXISTS historico_comissoes (
    id INTEGER PRIMARY KEY, loja TEXT NOT NULL, anuncio TEXT NOT NULL,
    percentual REAL NOT NULL, coletado_em TEXT NOT NULL
)"""


def salvar_catalogo(arquivo, produtos, *, coleta_oportunidades=False, conhecidos=(), informar_insercao=False):
    salvos = []
    with closing(sqlite3.connect(arquivo)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS catalogo (
            loja TEXT, anuncio TEXT, dados TEXT, PRIMARY KEY (loja, anuncio)
        )""")
        db.execute(COMISSOES_SQL)
        db.execute("""CREATE INDEX IF NOT EXISTS historico_comissoes_anuncio
            ON historico_comissoes(loja, anuncio, id)""")
        db.execute("BEGIN IMMEDIATE")
        momento = datetime.now(timezone.utc).isoformat()
        if coleta_oportunidades:
            db.execute("""CREATE TABLE IF NOT EXISTS ultima_coleta_oportunidades (
                id INTEGER PRIMARY KEY CHECK(id=1), lote TEXT NOT NULL
            )""")
            db.execute("""INSERT INTO ultima_coleta_oportunidades VALUES (1, ?)
                ON CONFLICT(id) DO UPDATE SET lote=excluded.lote""", (momento,))
        for produto in produtos:
            chave = produto["loja"], produto["anuncio"]
            anterior = db.execute("SELECT dados FROM catalogo WHERE loja=? AND anuncio=?", chave).fetchone()
            ultimo = json.loads(anterior[0]) if anterior else {}
            atual = dict(produto)
            atual["link_afiliado"] = atual.get("link_afiliado") or ultimo.get("link_afiliado")
            if "lote_descoberta" in ultimo:
                atual["lote_descoberta"] = ultimo["lote_descoberta"]
            if coleta_oportunidades and not anterior and chave not in conhecidos:
                atual["lote_descoberta"] = momento
            ultimo_registro = db.execute("""SELECT percentual FROM historico_comissoes
                WHERE loja=? AND anuncio=? ORDER BY id DESC LIMIT 1""", chave).fetchone()
            comissao = atual.get("comissao")
            if comissao is not None and (not ultimo_registro or comissao != ultimo_registro[0]):
                db.execute("""INSERT INTO historico_comissoes(loja, anuncio, percentual, coletado_em)
                    VALUES (?, ?, ?, ?)""", (*chave, comissao, momento))
            for campo, delta in (("preco", "variacao_preco_pct"), ("comissao", "variacao_comissao_pp")):
                valor, base = atual.get(campo), ultimo.get(campo)
                if valor is None:
                    atual[campo] = base
                    atual[delta] = ultimo.get(delta)
                    if campo == "preco" and ultimo.get("preco_em"):
                        atual["preco_em"] = ultimo["preco_em"]
                elif base is not None and valor != base:
                    atual[delta] = ((valor - base) * 100 / base if campo == "preco" and base > 0
                                    else valor - base if campo == "comissao" else None)
                elif valor == base:
                    atual[delta] = ultimo.get(delta)
            db.execute("""INSERT INTO catalogo VALUES (?, ?, ?)
                ON CONFLICT(loja, anuncio) DO UPDATE SET dados=excluded.dados""",
                (*chave, json.dumps(atual)))
            if informar_insercao and not anterior and chave not in conhecidos:
                salvos.append({**atual, "_inserido_na_coleta": True})
            else:
                salvos.append(atual)
    return salvos


def historico(banco):
    with closing(sqlite3.connect(banco.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(linha) for linha in db.execute("""
            SELECT loja, anuncio, preco_min_centavos, preco_max_centavos, coletado_em
            FROM coletas WHERE preco_min_centavos > 0 ORDER BY coletado_em, rowid
        """)]


def normalizar(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto.casefold())
                   if not unicodedata.combining(c))


def buscar_local(arquivo, banco, termo, pagina, legado, ocultos=()):
    produtos = produtos_antigos(legado)
    if arquivo.exists():
        with closing(sqlite3.connect(arquivo.as_uri() + "?mode=ro", uri=True)) as db:
            for loja, anuncio, dados in db.execute("SELECT * FROM catalogo ORDER BY rowid"):
                atual = json.loads(dados)
                produtos.setdefault((loja, anuncio), {}).update(atual)
    if banco.exists():
        for r in historico(banco):
            loja, anuncio = str(r["loja"]), str(r["anuncio"])
            if not (loja.isdecimal() and anuncio.isdecimal()):
                continue
            produto = produtos.setdefault((loja, anuncio), dict(
                loja=loja, anuncio=anuncio, categorias=[],
                nome=("Kit 4 Peças Protetor de Porta de Carro" if anuncio == "23299788651"
                      else "Anúncio " + anuncio)))
            if r["coletado_em"] >= produto.get("preco_em", ""):
                produto.update(preco=r["preco_min_centavos"], maximo=r["preco_max_centavos"],
                               preco_em=r["coletado_em"])
    palavras = normalizar(termo).split()
    encontrados = [
        p for p in produtos.values()
        if (str(p["loja"]), str(p["anuncio"])) not in ocultos
        and all(t in normalizar(p["nome"] + " " + p["anuncio"]) for t in palavras)
    ]
    tamanho = 100
    inicio = (pagina - 1) * tamanho
    fim = inicio + tamanho
    return {"produtos": encontrados[inicio:fim], "mais": len(encontrados) > fim}


def importar_shopee(*args, **kwargs):
    import fcntl

    with open(os.getenv("GARIMPO_LOCK", str(Path.home() / "garimpo-monitoramento.lock")), "a") as trava:
        try:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return [], "Ja existe uma atualizacao em andamento."

        try:
            return importar_shopee_sem_trava(*args, **kwargs)
        finally:
            fcntl.flock(trava, fcntl.LOCK_UN)


def importar_shopee_sem_trava(credenciais, catalogo, termo, paginas=1, *, oportunidades=False, excluir_conhecidos=None):
    produtos = {}
    aviso = ""
    for pagina in range(1, paginas + 1):
        try:
            resultado = buscar_shopee(credenciais, termo, pagina)
        except FileNotFoundError:
            motivo = "arquivo de configuração da Shopee ausente"
        except HTTPError as erro:
            motivo = f"a Shopee respondeu com HTTP {erro.code}"
        except (URLError, TimeoutError, OSError) as erro:
            causa = getattr(erro, "reason", erro)
            print(
                "[DIAGNOSTICO SHOPEE]",
                "Erro:", type(erro).__name__,
                "Causa:", type(causa).__name__,
                "Codigo:", getattr(causa, "errno", None),
                flush=True
            )
            motivo = "falha de conexão ou de leitura da configuração"
        except (ValueError, KeyError, TypeError, AttributeError) as erro:
            print("[DIAGNOSTICO SHOPEE]",
                  "Pagina:", pagina,
                  "Erro:", type(erro).__name__,
                  flush=True)
            motivo = "a Shopee rejeitou a consulta ou retornou dados inesperados"
        else:
            momento = datetime.now(timezone.utc).isoformat()
            for produto in resultado["produtos"]:
                if produto["preco"] is not None:
                    produto["preco_em"] = momento
                produtos[(produto["loja"], produto["anuncio"])] = produto
            if not resultado["mais"]:
                break
            continue
        aviso = f"Coleta interrompida: {motivo}."
        break
    selecionados = list(produtos.values())
    if oportunidades:
        selecionados = [p for p in selecionados if (p["nota"] or 0) >= 4.7
                        and 5 <= (p["vendas"] or 0) <= 150]
    elif not termo:
        elegiveis = [p for p in selecionados if p["vendas"] is not None and p["vendas"] < 30]
        selecionados = random.sample(elegiveis, min(30, len(elegiveis)))
    if oportunidades:
        conhecidos = (excluir_conhecidos if excluir_conhecidos is not None else
                      produtos_antigos(catalogo.with_name("radar.sqlite3")))
        salvos = salvar_catalogo(catalogo, selecionados, conhecidos=conhecidos,
                                coleta_oportunidades=not aviso,
                                informar_insercao=excluir_conhecidos is not None)
        if excluir_conhecidos is not None:
            # Cada inserção é reconhecida na transação que grava o catálogo.
            return [produto for produto in salvos if produto.pop("_inserido_na_coleta", False)], aviso
        return salvos, aviso
    if selecionados:
        salvar_catalogo(catalogo, selecionados)
    return selecionados, aviso


def identidade(dados):
    loja, anuncio = dados["loja"], dados["anuncio"]
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9]{1,18}", v) for v in (loja, anuncio)):
        raise ValueError("Anúncio inválido.")
    return loja, anuncio


def unidade_anuncio(loja, anuncio):
    return f"garimpo-preco-{loja}-{anuncio}"


def consultar_preco(credenciais, loja, anuncio):
    resposta = buscar_shopee(credenciais, "", 1, anuncio=anuncio)
    for produto in resposta["produtos"]:
        if (produto["loja"], produto["anuncio"]) == (loja, anuncio) and produto["preco"]:
            return produto
    raise ValueError("A Shopee não retornou um preço válido para este anúncio. Você pode acompanhar manualmente.")


def gravar_preco(banco, catalogo, produto):
    momento = datetime.now(timezone.utc).isoformat()
    with closing(sqlite3.connect(banco)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS coletas (
            loja TEXT, anuncio TEXT, preco_min_centavos INTEGER,
            preco_max_centavos INTEGER, coletado_em TEXT
        )""")
        colunas = {r[1] for r in db.execute("PRAGMA table_info(coletas)")}
        for nome, tipo in [("vendas", "INTEGER"), ("comissao", "REAL"), ("avaliacao", "REAL")]:
            if nome not in colunas:
                db.execute(f"ALTER TABLE coletas ADD COLUMN {nome} {tipo}")

        db.execute("""INSERT INTO coletas
            (loja, anuncio, preco_min_centavos, preco_max_centavos,
             coletado_em, vendas, comissao, avaliacao)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (produto["loja"], produto["anuncio"],
             produto["preco"], produto["maximo"], momento,
             produto.get("vendas"), produto.get("comissao"),
             produto.get("nota")))
    salvar_catalogo(catalogo, [dict(produto, preco_em=momento)])


def parar_coleta(unidade):
    nomes = [unidade + ".timer", unidade + ".service"]
    for nome in nomes:
        estado = subprocess.run(
            ["systemctl", "show", "-p", "LoadState", "--value", nome],
            check=True, capture_output=True, text=True, timeout=10,
        ).stdout.strip()
        if estado != "not-found":
            subprocess.run(["systemctl", "stop", nome], check=True, capture_output=True, timeout=10)


class Painel:
    def __init__(self, banco):
        self.banco = banco
        self.catalogo = banco.with_name("garimpo-catalogo.sqlite3")
        self.legado = banco.with_name("radar.sqlite3")
        self.motor = banco.with_name("garimpo-motor.sqlite3")
        self.manual_db = banco.with_name("garimpo-manual.sqlite3")
        self.credenciais = Path.home() / ".config/garimpo/shopee.json"
        if banco in (self.catalogo, self.motor, self.manual_db, self.legado):
            raise ValueError("Escolha um arquivo de histórico diferente dos demais bancos do Garimpo Certo.")

    def manual(self, dados=None, *, responsavel):
        with closing(sqlite3.connect(self.manual_db)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS manual (
                loja TEXT, anuncio TEXT, nome TEXT, preco_min_centavos INTEGER,
                coletado_em TEXT, responsavel INTEGER
            )""")
            if dados is not None:
                link = urlsplit(dados["link"])
                match = re.fullmatch(r"/product/([0-9]+)/([0-9]+)/?", link.path)
                if not match:
                    match = re.search(r"-i\.([0-9]+)\.([0-9]+)/?$", link.path)
                nome, preco = dados["nome"].strip(), dados["centavos"]
                if link.scheme != "https" or link.netloc not in {"shopee.com.br", "www.shopee.com.br"} or not match:
                    raise ValueError("Cole o link completo do anúncio da Shopee.")
                if not 0 < len(nome) <= 200 or type(preco) is not int or not 0 < preco <= 1000000000:
                    raise ValueError("Informe um nome e um preço válido.")
                db.execute("INSERT INTO manual (loja, anuncio, nome, preco_min_centavos, coletado_em, responsavel) VALUES (?,?,?,?,?,?)",
                           (*match.groups(), nome, preco, datetime.now(timezone.utc).isoformat(), responsavel))
            return [dict(row) for row in db.execute("SELECT * FROM manual WHERE responsavel=? ORDER BY coletado_em", (responsavel,))]

    def monitorar(self, dados):
        loja, anuncio = identidade(dados)
        try:
            produto = consultar_preco(self.credenciais, loja, anuncio)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise ValueError("Não foi possível consultar o anúncio na Shopee.") from None

        gravar_preco(self.banco, self.catalogo, produto)

    def removidos(self, dados=None):
        with closing(sqlite3.connect(self.manual_db)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS removidos (
                modo TEXT, loja TEXT, anuncio TEXT, PRIMARY KEY (modo, loja, anuncio)
            )""")
            if dados is not None:
                modo, loja, anuncio = (dados[c] for c in ("modo", "loja", "anuncio"))
                if not all(isinstance(v, str) and re.fullmatch(r"[0-9]{1,30}", v) for v in (loja, anuncio)):
                    raise ValueError("Anúncio inválido.")
                if modo == "automatico":
                    parar_coleta(unidade_anuncio(loja, anuncio))
                    if anuncio == "23299788651":
                        parar_coleta("garimpo-piloto-3h")
                elif modo != "manual":
                    raise ValueError("Tipo de acompanhamento inválido.")
                db.execute("INSERT OR IGNORE INTO removidos VALUES (?, ?, ?)", (modo, loja, anuncio))
            return db.execute("SELECT modo, loja, anuncio FROM removidos").fetchall()

    def historico_comissoes(self, loja, anuncio):
        if not self.catalogo.exists():
            return []
        with closing(sqlite3.connect(self.catalogo.as_uri() + "?mode=ro", uri=True)) as db:
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='historico_comissoes'").fetchone():
                return []
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute("""SELECT percentual, coletado_em
                FROM historico_comissoes WHERE loja=? AND anuncio=? ORDER BY id DESC LIMIT 200""",
                (loja, anuncio))]

    def catalogo_motor(self):
        produtos = produtos_antigos(self.legado)
        if self.catalogo.exists():
            with closing(sqlite3.connect(self.catalogo.as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("BEGIN")
                tabela = db.execute("""SELECT 1 FROM sqlite_master
                    WHERE type='table' AND name='ultima_coleta_oportunidades'""").fetchone()
                lote = db.execute("SELECT lote FROM ultima_coleta_oportunidades WHERE id=1").fetchone() if tabela else None
                for loja, anuncio, dados in db.execute("SELECT * FROM catalogo"):
                    produto = json.loads(dados)
                    produto["novo"] = bool(lote and produto.get("lote_descoberta") == lote[0])
                    produtos.setdefault((loja, anuncio), {}).update(produto)
        return produtos

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--banco", type=Path, default=Path.home() / "garimpo-teste.sqlite3")
    parser.add_argument("--porta", type=int, default=8080)
    parser.add_argument("--importar", metavar="TERMO")
    parser.add_argument("--paginas", type=int, choices=range(1, 11), default=1)
    parser.add_argument("--coletar-item", nargs=2, metavar=("LOJA", "ANUNCIO"))
    args = parser.parse_args()
    banco = args.banco.resolve()
    catalogo = banco.with_name("garimpo-catalogo.sqlite3")
    if banco == catalogo:
        parser.error("Escolha um arquivo de histórico diferente do catálogo.")
    if args.coletar_item:
        try:
            loja, anuncio = identidade(dict(zip(("loja", "anuncio"), args.coletar_item)))
            produto = consultar_preco(Path.home() / ".config/garimpo/shopee.json", loja, anuncio)
            gravar_preco(banco, catalogo, produto)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
            parser.exit(1, "Não foi possível registrar o preço deste anúncio.\n")
        raise SystemExit(0)
    if args.importar is not None:
        termo = args.importar.strip()
        if len(termo) > 120:
            parser.error("Informe um termo de até 120 caracteres.")
        credenciais = Path.home() / ".config/garimpo/shopee.json"
        produtos = []
        try:
            produtos, aviso = importar_shopee(credenciais, catalogo, termo, args.paginas)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
            parser.exit(1, "Importação falhou. Confira a configuração da Shopee e tente novamente.\n")
        if aviso:
            print(aviso)
        print(f"{len({(p['loja'], p['anuncio']) for p in produtos})} anúncios importados para o catálogo.")
        raise SystemExit(1 if aviso else 0)
    import uvicorn

    from api.http import criar_app

    try:
        app = criar_app(Painel(banco))
    except ValueError as erro:
        parser.error(str(erro))
    print(f"Painel em http://127.0.0.1:{args.porta}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.porta)
