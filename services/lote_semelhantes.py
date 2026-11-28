"""Sugestões do ranking preparadas após a atualização do catálogo."""

import hashlib
import json
import logging
import os
from threading import Lock

from api import motor
from db.motor import conectar
from services import semelhantes

log = logging.getLogger(__name__)
trava_lote = Lock()


def habilitado():
    return os.getenv("GARIMPO_LOTE_SEMELHANTES") == "1"


def consultar(banco, responsavel, catalogo, referencia, *, lote=False):
    candidatas = semelhantes.selecionar(catalogo, referencia)
    campos = ("nome", "categorias", "imagem", "link", "link_afiliado", "preco",
              "maximo", "vendas", "nota", "comissao")
    ofertas = [(chave, {campo: produto.get(campo) for campo in campos})
               for chave, produto in [(referencia, catalogo[referencia]),
                                      *((chave, produto) for _, chave, produto in candidatas)]]
    with conectar(banco) as db:
        revisoes = db.execute("""SELECT * FROM revisoes_semelhantes WHERE responsavel=?
            ORDER BY (loja=? AND anuncio=?) DESC, revisado_em DESC, loja, anuncio,
            loja_candidata, anuncio_candidato LIMIT 100""", (responsavel, *referencia)).fetchall()
        conteudo = json.dumps(["compatibilidade_v2", ofertas, [dict(r) for r in revisoes]], sort_keys=True, ensure_ascii=False)
        assinatura = hashlib.sha256(conteudo.encode()).hexdigest()
        salvo = db.execute("""SELECT resultado FROM sugestoes_semelhantes
            WHERE responsavel=? AND loja=? AND anuncio=? AND assinatura=?""",
            (responsavel, *referencia, assinatura)).fetchone()
    if salvo:
        resultado_salvo = json.loads(salvo["resultado"])
        if resultado_salvo.get("usou_ia") is True:
            return {**resultado_salvo, "origem": "lote"}

    resultado = semelhantes.sugerir(catalogo, referencia, revisoes, candidatas=candidatas)
    if lote:
        with conectar(banco) as db:
            db.execute("""INSERT INTO sugestoes_semelhantes
                (responsavel, loja, anuncio, assinatura, resultado) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(responsavel, loja, anuncio) DO UPDATE SET assinatura=excluded.assinatura,
                resultado=excluded.resultado, gerado_em=CURRENT_TIMESTAMP""",
                (responsavel, *referencia, assinatura, json.dumps(resultado, ensure_ascii=False)))
    return resultado


def executar(banco, responsavel, carregar_catalogo):
    with trava_lote:
        try:
            catalogo = carregar_catalogo()
            ranking = motor.listar(banco, catalogo, responsavel, escopo_privado=True)["ranking"]
        except Exception:
            log.exception("Falha ao carregar o ranking para o lote de semelhantes")
            return
        referencias = []
        for produto in ranking:
            referencia = (str(produto["loja"]), str(produto["anuncio"]))
            if referencia in catalogo and referencia not in referencias:
                referencias.append(referencia)
            if len(referencias) == 10:
                break
        for referencia in referencias:
            try:
                consultar(banco, responsavel, catalogo, referencia, lote=True)
            except Exception:
                log.exception("Falha ao preparar semelhantes do anúncio %s", referencia)
