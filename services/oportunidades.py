from datetime import datetime, timedelta, timezone


def limitar(valor):
    return min(1, max(0, valor))


def pontuar(produto, conferencia=None, agora=None):
    conferencia = conferencia or {}
    agora = agora or datetime.now(timezone.utc)
    vendas = conferencia.get("vendas")
    nota = produto.get("nota")
    comissao = produto.get("comissao")
    data = conferencia.get("conferido_em")
    video = conferencia.get("tem_video")
    vigente = data and timedelta(0) <= agora - datetime.fromisoformat(data) < timedelta(days=7)
    video = video if vigente else None
    pontos_vendas = None
    if vendas is not None:
        pontos_vendas = [0, 6, 8, 10, 12][vendas] if vendas < 5 else 20 * limitar((150 - vendas) / 145)
    partes = dict(video=None if video is None else 35 * (video == 0),
                  nota=None if nota is None else 30 * limitar((nota - 4.7) / 0.3),
                  vendas=pontos_vendas,
                  comissao=None if comissao is None else 15 * limitar((comissao - 5) / 20))
    partes = {k: round(v, 2) if v is not None else None for k, v in partes.items()}
    return dict(score_base=round(sum(v for v in partes.values() if v is not None), 2),
                parcial=None in partes.values(), componentes=partes,
                video_status=("sem_video" if video == 0 else "com_video") if video is not None else
                ("expirado" if data else "pendente"))
