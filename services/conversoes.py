from collections import defaultdict


def apurar(db, responsavel=None):
    linhas = db.execute("""
        SELECT c.*, p.sub_id AS atribuido, p.loja AS loja_promovida, p.anuncio AS anuncio_promovido
        FROM conversoes c LEFT JOIN publicacoes p ON p.sub_id=c.sub_id AND p.publicado_em<=c.convertido_em
        LEFT JOIN publicacao_responsavel r ON r.sub_id=p.sub_id
        WHERE ? IS NULL OR r.responsavel=?
    """, (responsavel, responsavel))
    pedidos = defaultdict(set)
    comprados, gerados = defaultdict(set), defaultdict(set)
    totais = dict(unidades_diretas=0, unidades_cruzadas=0, comissao_direta_centavos=0,
                  comissao_cruzada_centavos=0, linhas_sem_atribuicao=0,
                  pedidos_diretos=0, pedidos_cruzados=0, pedidos_mistos=0,
                  pedidos_indeterminados=0)
    atribuicao = defaultdict(set)
    for linha in linhas:
        if linha["status"] != "confirmado":
            continue
        promovido = linha["loja_promovida"], linha["anuncio_promovido"]
        comprado = linha["loja"], linha["anuncio"]
        pedido = linha["pedido_id"]
        if not linha["atribuido"] or not all(comprado):
            totais["linhas_sem_atribuicao"] += 1
            pedidos[pedido].add("indeterminado")
            continue
        atribuicao[pedido].add(linha["atribuido"])
        direto = comprado == promovido
        sufixo = "direta" if direto else "cruzada"
        pedidos[pedido].add(sufixo)
        totais["unidades_" + sufixo + "s"] += linha["unidades"]
        totais["comissao_" + sufixo + "_centavos"] += linha["comissao_centavos"]
        if not direto:
            comprados[comprado].add(pedido)
            gerados[promovido].add(pedido)
    inconsistentes = set()
    for pedido, tipos in pedidos.items():
        if "indeterminado" in tipos or len(atribuicao[pedido]) != 1:
            chave = "pedidos_indeterminados"
            inconsistentes.add(pedido)
        elif len(tipos) == 2:
            chave = "pedidos_mistos"
        else:
            chave = "pedidos_diretos" if "direta" in tipos else "pedidos_cruzados"
        totais[chave] += 1
    for contagens in (comprados, gerados):
        for pedidos_distintos in contagens.values():
            pedidos_distintos.difference_update(inconsistentes)
    return totais, comprados, gerados


def taxa(db, sub_id, inicio, fim, cobertura_confirmada):
    cliques = db.execute("SELECT total FROM cliques WHERE sub_id=? AND inicio=? AND fim=?",
                         (sub_id, inicio, fim)).fetchone()
    if not cobertura_confirmada or not cliques or not cliques["total"]:
        return None
    pedidos = db.execute("""SELECT COUNT(DISTINCT pedido_id) FROM conversoes
        WHERE sub_id=? AND status='confirmado' AND convertido_em>=? AND convertido_em<?
        AND convertido_em >= (SELECT publicado_em FROM publicacoes WHERE sub_id=conversoes.sub_id)""",
                         (sub_id, inicio, fim)).fetchone()[0]
    return round(100 * pedidos / cliques["total"], 2)
