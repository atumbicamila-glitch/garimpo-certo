import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import uuid4

from db.motor import conectar
from services.conversoes import apurar, taxa
from services.oportunidades import pontuar

ACOES = {"conferencia", "publicacao", "conversoes", "cliques", "vendas-manual", "descartar", "restaurar"}


def identidade(dados):
    valores = dados["loja"], dados["anuncio"]
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9]{1,30}", v) for v in valores):
        raise ValueError("Informe os IDs da loja e do anúncio.")
    return valores


def inteiro(valor, minimo=0):
    if type(valor) is not int or not minimo <= valor <= 10**12:
        raise ValueError("Informe um número inteiro dentro do intervalo permitido.")
    return valor


def identificador(valor):
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 200:
        raise ValueError("Informe o identificador estável do relatório.")
    return valor.strip()


def instante(valor):
    data = datetime.fromisoformat(valor)
    if data.utcoffset() is None:
        raise ValueError("A data precisa incluir o fuso horário.")
    return data.astimezone(timezone.utc).isoformat(timespec="microseconds")


def importar(db, linhas):
    if not isinstance(linhas, list) or not 1 <= len(linhas) <= 1000:
        raise ValueError("Envie de 1 a 1000 linhas por importação.")
    vistos = set()
    for linha in linhas:
        chave = identificador(linha["linha_id"])
        if chave in vistos:
            raise ValueError("O lote contém IDs de linha repetidos.")
        vistos.add(chave)
        status = linha["status"]
        if status not in ("pendente", "confirmado", "cancelado"):
            raise ValueError("Status de conversão inválido.")
        loja, anuncio = identidade(linha) if linha.get("loja") and linha.get("anuncio") else (None, None)
        db.execute("""INSERT INTO conversoes VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(linha_id) DO UPDATE SET pedido_id=excluded.pedido_id,
            sub_id=excluded.sub_id, loja=excluded.loja, anuncio=excluded.anuncio,
            unidades=excluded.unidades, comissao_centavos=excluded.comissao_centavos,
            status=excluded.status, convertido_em=excluded.convertido_em""",
                   (chave, identificador(linha["pedido_id"]),
                    identificador(linha["sub_id"]) if linha.get("sub_id") else None,
                    loja, anuncio, inteiro(linha["unidades"], 1),
                    inteiro(linha["comissao_centavos"], -10**12), status,
                    instante(linha["convertido_em"])))
    return {"linhas_processadas": len(vistos)}


def validar_responsavel(db, valor):
    valor = inteiro(valor, 1)
    if not db.execute("SELECT 1 FROM responsibles WHERE id=? AND is_active=1", (valor,)).fetchone():
        raise ValueError("Escolha um responsável ativo.")
    return valor


def operar(arquivo, acao, dados, catalogo):
    with conectar(arquivo) as db:
        if acao == "conversoes":
            return importar(db, dados["linhas"])
        if acao == "vendas-manual":
            sub_id = identificador(dados["sub_id"])
            unidades = inteiro(dados["unidades"])
            if not db.execute("SELECT 1 FROM publicacoes WHERE sub_id=?", (sub_id,)).fetchone():
                raise ValueError("Publicação não encontrada.")
            db.execute("""INSERT INTO vendas_publicacao_manual VALUES (?,?)
                       ON CONFLICT(sub_id) DO UPDATE SET unidades=excluded.unidades""", (sub_id, unidades))
            return {"unidades": unidades}
        if acao == "cliques":
            sub_id = identificador(dados["sub_id"])
            inicio, fim = instante(dados["inicio"]), instante(dados["fim"])
            if inicio >= fim or not db.execute("SELECT 1 FROM publicacoes WHERE sub_id=?", (sub_id,)).fetchone():
                raise ValueError("Informe uma publicação existente e um período válido.")
            db.execute("""INSERT INTO cliques VALUES (?,?,?,?)
                ON CONFLICT(sub_id,inicio,fim) DO UPDATE SET total=excluded.total""",
                       (sub_id, inicio, fim, inteiro(dados["total"])))
            return {"taxa_conversao_pct": taxa(db, sub_id, inicio, fim, dados.get("cobertura_confirmada") is True)}
        loja, anuncio = identidade(dados)
        if acao in ("descartar", "restaurar"):
            db.execute("BEGIN IMMEDIATE")
            responsavel = validar_responsavel(db, dados.get("responsavel"))
            agora = datetime.now(timezone.utc)
            if acao == "descartar":
                if (loja, anuncio) not in catalogo:
                    raise ValueError("Anúncio não encontrado no catálogo.")
                if db.execute("""SELECT 1 FROM publicacoes p JOIN publicacao_responsavel r USING(sub_id)
                    WHERE r.responsavel=? AND p.loja=? AND p.anuncio=?""", (responsavel, loja, anuncio)).fetchone():
                    raise ValueError("Este anúncio já tem publicação para o responsável.")
                db.execute("INSERT OR IGNORE INTO descartes_responsavel VALUES (?,?,?,?,NULL)",
                           (responsavel, loja, anuncio, agora.isoformat()))
            elif not db.execute("""UPDATE descartes_responsavel SET restaurado_em=?
                WHERE responsavel=? AND loja=? AND anuncio=? AND restaurado_em IS NULL AND descartado_em>?""",
                (agora.isoformat(), responsavel, loja, anuncio, (agora-timedelta(hours=24)).isoformat())).rowcount:
                raise ValueError("O prazo de restauração terminou ou o anúncio já foi restaurado.")
            return {}
        if acao == "conferencia":
            vendas = dados.get("vendas")
            video = dados.get("tem_video")
            if video is not None and type(video) is not bool:
                raise ValueError("Escolha com vídeo, sem vídeo ou pendente.")
            anterior = db.execute("SELECT * FROM conferencias WHERE loja=? AND anuncio=?", (loja, anuncio)).fetchone()
            conferencia = dict(anterior or {})
            if "vendas" in dados:
                conferencia["vendas"] = inteiro(vendas) if vendas is not None else None
            if "tem_video" in dados:
                conferencia.update(tem_video=video, conferido_em=datetime.now(timezone.utc).isoformat() if video is not None else None)
            db.execute("INSERT OR REPLACE INTO conferencias VALUES (?,?,?,?,?)",
                       (loja, anuncio, conferencia.get("vendas"), conferencia.get("tem_video"), conferencia.get("conferido_em")))
            return pontuar(catalogo.get((loja, anuncio), {}), conferencia)
        db.execute("BEGIN IMMEDIATE")

        responsavel = validar_responsavel(
            db, dados.get("responsavel")
        )

        if db.execute("""
            SELECT 1
            FROM publicacoes p
            JOIN publicacao_responsavel r USING(sub_id)
            WHERE r.responsavel = ?
              AND p.loja = ?
              AND p.anuncio = ?
        """, (responsavel, loja, anuncio)).fetchone():
            raise ValueError(
                "Este anuncio ja esta na sua lista de publicados."
            )

        link = dados["link"]
        partes = urlsplit(link)
        if partes.scheme != "https" or not partes.hostname or partes.username or partes.password:
            raise ValueError("Informe um link HTTPS válido.")
        preco = inteiro(dados["preco_centavos"], 1)
        publicado = instante(dados.get("publicado_em", datetime.now(timezone.utc).isoformat()))
        conf = db.execute("SELECT * FROM conferencias WHERE loja=? AND anuncio=?", (loja, anuncio)).fetchone()
        score = pontuar(catalogo.get((loja, anuncio), {}), dict(conf or {}))
        sub_id = uuid4().hex
        db.execute("INSERT INTO publicacoes VALUES (?,?,?,?,?,?,?)",
                   (sub_id, loja, anuncio, link, preco, publicado, json.dumps(score)))
        if "responsavel" in dados:
            responsavel = validar_responsavel(db, dados["responsavel"])
            if db.execute("""SELECT 1 FROM descartes_responsavel WHERE responsavel=? AND loja=?
                    AND anuncio=? AND restaurado_em IS NULL""", (responsavel, loja, anuncio)).fetchone():
                raise ValueError("Restaure o anúncio antes de publicar.")
            db.execute("INSERT INTO publicacao_responsavel VALUES (?,?)", (sub_id, responsavel))
            from services.monitoramento import preparar
            preparar(db)
            db.execute("""
                INSERT INTO monitoramento_responsavel
                    (responsavel, loja, anuncio, ativo)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(responsavel, loja, anuncio)
                DO UPDATE SET ativo=1,
                    atualizado_em=CURRENT_TIMESTAMP
            """, (responsavel, loja, anuncio))

        produto = catalogo.get((loja, anuncio), {})

        db.execute("""CREATE TABLE IF NOT EXISTS desempenho_publicacao (
            sub_id TEXT PRIMARY KEY,
            preco_centavos INTEGER,
            comissao REAL,
            vendas INTEGER,
            avaliacao REAL,
            registrado_em TEXT
        )""")

        db.execute("""INSERT INTO desempenho_publicacao
            (sub_id, preco_centavos, comissao, vendas,
             avaliacao, registrado_em)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (sub_id, preco, produto.get("comissao"),
             produto.get("vendas"), produto.get("nota"),
             datetime.now(timezone.utc).isoformat()))

        return {"sub_id": sub_id, **score}


def listar(arquivo, catalogo, responsavel=None, *, escopo_privado=False, incluir_inativos=False):
    with conectar(arquivo) as db:
        if responsavel is not None and not incluir_inativos:
            validar_responsavel(db, responsavel)
        descartes = { (r["loja"], r["anuncio"]): r["descartado_em"] for r in db.execute(
            "SELECT * FROM descartes_responsavel WHERE responsavel=? AND restaurado_em IS NULL", (responsavel,)) }
        limite = (datetime.now(timezone.utc)-timedelta(hours=24)).isoformat()
        totais, comprados, gerados = apurar(db, responsavel if escopo_privado else None)
        conferencias = {(r["loja"], r["anuncio"]): dict(r) for r in db.execute("SELECT * FROM conferencias")}
        publicacoes = [dict(r) for r in db.execute("""
            SELECT p.*, pr.responsavel, v.unidades AS vendas_manuais, SUM(c.unidades) AS vendas_importadas
            FROM publicacoes p
            LEFT JOIN publicacao_responsavel pr ON pr.sub_id=p.sub_id
            LEFT JOIN vendas_publicacao_manual v ON v.sub_id=p.sub_id
            LEFT JOIN conversoes c ON c.sub_id=p.sub_id AND c.status='confirmado'
                AND c.convertido_em>=p.publicado_em AND c.loja=p.loja AND c.anuncio=p.anuncio
            WHERE pr.responsavel IS ?
            GROUP BY p.sub_id ORDER BY p.publicado_em DESC
        """, (responsavel,))]
        publicados = {(p["loja"], p["anuncio"]) for p in publicacoes}
        for publicacao in publicacoes:
            produto = catalogo.get((publicacao["loja"], publicacao["anuncio"]), {})
            for campo in ("nome", "imagem", "preco", "maximo", "preco_em", "vendas", "comissao", "variacao_preco_pct", "variacao_comissao_pp"):
                publicacao[campo] = produto.get(campo)
            publicacao["nome"] = publicacao["nome"] or f"Anúncio {publicacao['anuncio']}"
        ranking = []
        for loja, anuncio in catalogo.keys() | conferencias.keys() | comprados.keys():
            chave = loja, anuncio
            if chave in publicados or chave in descartes:
                continue
            produto = catalogo.get(chave, {})
            score = pontuar(produto, conferencias.get(chave))
            comprado, gerado = len(comprados[chave]), len(gerados[chave])
            bonus = min(20, 3 * comprado + 2 * gerado)
            ranking.append(dict(loja=loja, anuncio=anuncio, nome=produto.get("nome") or f"Anúncio {anuncio}",
                                **{c: produto.get(c) for c in ("imagem", "link", "link_afiliado", "preco", "maximo", "nota", "comissao", "vendas", "variacao_preco_pct", "variacao_comissao_pp")},
                                novo=produto.get("novo") is True,
                                vendas_conferidas=conferencias.get(chave, {}).get("vendas"),
                                **score, bonus=bonus, score_ranking=round(score["score_base"] + bonus, 2),
                                pedidos_comprado_cruzado=comprado, pedidos_gerou_cruzada=gerado))
        ranking.sort(key=lambda r: (not r["novo"], -r["score_ranking"], -r["score_base"], r["loja"], r["anuncio"]))
        fila = sorted((r for r in ranking if r["video_status"] in ("pendente", "expirado")
                       and (r["pedidos_comprado_cruzado"] or (catalogo.get((r["loja"], r["anuncio"]), {}).get("nota") or 0) >= 4.7
                            and 5 <= (catalogo.get((r["loja"], r["anuncio"]), {}).get("vendas") or 0) <= 150)),
                      key=lambda r: (not r["novo"],
                                     -r["score_ranking"] if r["novo"] else -r["pedidos_comprado_cruzado"],
                                     -r["score_base"]))
        return dict(ranking=[r for r in ranking if r["video_status"] == "sem_video"],
                    fila=fila, publicacoes=publicacoes, totais=totais,
                    descartados=[dict(catalogo.get(chave, {}), loja=chave[0], anuncio=chave[1],
                                      descartado_em=quando)
                                 for chave, quando in descartes.items() if quando > limite])
