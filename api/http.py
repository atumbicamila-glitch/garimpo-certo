from pathlib import Path
import os
"""Rotas FastAPI usadas pelo painel do Garimpo Certo."""
import json
import re
import sqlite3
import subprocess
from urllib.parse import urlsplit

from starlette.concurrency import run_in_threadpool

from fastapi import BackgroundTasks, Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from api import motor
from db.motor import conectar
from services import acesso, limites, protecao
from services.email import enviar_confirmacao
from services import lote_semelhantes, semelhantes
from services.ia_alertas import conferir_video, gerar_copy_alerta
from responsaveis import listar as listar_responsaveis
from servidor import ROOT, buscar_local, historico, historico_antigo, importar_shopee


CORPO_JSON = {"requestBody": {"required": True, "content": {
    "application/json": {"schema": {"type": "object"}}
}}}


class CadastroInvalido(ValueError):
    pass


async def corpo_json(request: Request):
    limite = 1_000_000 if request.url.path == "/api/motor/conversoes" else 8192
    if request.url.path == "/api/alertas/conferir-video":
        limite = 1_400_000
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise CadastroInvalido("Envie um cadastro válido.")
    corpo = bytearray()
    async for parte in request.stream():
        if len(corpo) + len(parte) > limite:
            raise CadastroInvalido("Envie um cadastro válido.")
        corpo.extend(parte)
    try:
        dados = json.loads(corpo)
    except (ValueError, UnicodeError, RecursionError) as erro:
        raise CadastroInvalido("Cadastro inválido.") from erro
    if not isinstance(dados, dict):
        raise CadastroInvalido("Cadastro inválido.")
    return dados


def criar_app(painel):
    app = FastAPI(title="Garimpo Certo", docs_url=None, redoc_url=None, openapi_url=None)

    cotas = {
        ("GET", "/api/busca"): "busca",
        ("POST", "/api/coletar"): "busca",
        ("GET", "/api/historico"): "historico",
        ("GET", "/api/acompanhamento"): "historico",
        ("POST", "/api/semelhantes"): "inteligencia_artificial",
        ("POST", "/api/alertas/copy"): "inteligencia_artificial",
        ("POST", "/api/alertas/conferir-video"): "inteligencia_artificial",
        ("POST", "/api/monitorar"): "monitoramento",
        ("POST", "/api/motor/publicacao"): "publicacao"
    }

    restritas = {
        ("POST", "/api/oportunidades/atualizar"),
        ("POST", "/api/manual"),
        ("POST", "/api/monitoramento/atualizar"),
        ("POST", "/api/remover-monitoramento")
    }

    @app.middleware("http")
    async def impedir_cache(request, call_next):
        caminho = request.url.path
        publicas = {"/", "/publico/styles.css", "/publico/script.js", "/entrar", "/acesso.js", "/garimpo-certo.svg", "/garimpo-logo.jpg",
                    "/api/acesso/entrar",
                    "/api/acesso/senha",
                    "/api/acesso/cadastrar",
                    "/api/acesso/confirmar", "/api/acesso/reenviar"}
        origem = request.headers.get("origin")
        if request.method == "POST" and (
            (origem and urlsplit(origem).netloc != request.headers.get("host"))
            or request.headers.get("sec-fetch-site") == "cross-site"
        ):
            resposta = JSONResponse({"erro": "Origem inválida."}, status_code=403)
        elif caminho in publicas:
            protegidas = {
                "/api/acesso/entrar",
                "/api/acesso/senha",
                "/api/acesso/cadastrar",
                "/api/acesso/confirmar",
                "/api/acesso/reenviar"
            }

            if request.method == "POST" and caminho in protegidas:
                ip = request.client.host if request.client else "desconhecido"

                if not protecao.permitir(ip):
                    resposta = JSONResponse(
                        {"erro": "Muitas tentativas. Tente novamente mais tarde."},
                        status_code=429,
                        headers={"Retry-After": "900"}
                    )
                else:
                    resposta = await call_next(request)
            else:
                resposta = await call_next(request)
        else:
            try:
                request.state.pessoa = await run_in_threadpool(
                    acesso.sessao, painel.motor, request.cookies.get(acesso.COOKIE)
                )
            except sqlite3.Error:
                return JSONResponse({"erro": "Acesso temporariamente indisponível."}, status_code=503)
            if request.state.pessoa:
                pessoa = request.state.pessoa
                chave = (request.method, caminho)

                if chave in restritas and not admin_principal(pessoa):
                    resposta = negado()

                elif chave in cotas:
                    try:
                        permitido = await run_in_threadpool(
                            limites.consumir,
                            painel.motor,
                            pessoa["id"],
                            cotas[chave]
                        )
                    except sqlite3.Error:
                        resposta = JSONResponse(
                            {"erro": "Controle de acesso indisponivel."},
                            status_code=503
                        )
                    else:
                        if permitido:
                            resposta = await call_next(request)
                        else:
                            resposta = JSONResponse(
                                {"erro": "Limite de utilizacao atingido ou acesso expirado."},
                                status_code=429
                            )
                else:
                    resposta = await call_next(request)
            elif caminho in {"/painel", "/configuracao", "/configuracao.html", "/analises",
                             "/administracao", "/meu-perfil", "/acompanhamento"}:
                resposta = RedirectResponse("/entrar", status_code=303)
            else:
                resposta = JSONResponse({"erro": "Entre para continuar."}, status_code=401)
        resposta.headers["Cache-Control"] = "no-store"
        return resposta

    @app.exception_handler(CadastroInvalido)
    @app.exception_handler(ValueError)
    @app.exception_handler(KeyError)
    @app.exception_handler(TypeError)
    @app.exception_handler(AttributeError)
    async def entrada_invalida(request, erro):
        mensagem = str(erro) if isinstance(erro, ValueError) else "Cadastro inválido."
        return JSONResponse({"erro": mensagem}, status_code=400)

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    @app.exception_handler(subprocess.SubprocessError)
    async def operacao_indisponivel(request, erro):
        return JSONResponse({"erro": "Não foi possível concluir a operação."}, status_code=503)


    @app.get("/", include_in_schema=False)
    def pagina_publica():
        return FileResponse(ROOT / "web/publico/index.html", media_type="text/html")

    @app.get("/publico/styles.css", include_in_schema=False)
    def estilo_publico():
        return FileResponse(ROOT / "web/publico/styles.css", media_type="text/css")

    @app.get("/publico/script.js", include_in_schema=False)
    def script_publico():
        return FileResponse(ROOT / "web/publico/script.js", media_type="text/javascript")

    @app.get("/meu-perfil", include_in_schema=False)
    @app.get("/acompanhamento", include_in_schema=False)
    @app.get("/painel", include_in_schema=False)
    def pagina_inicial():
        return FileResponse(ROOT / "index.html", media_type="text/html")

    @app.get("/analises", include_in_schema=False)
    @app.get("/administracao", include_in_schema=False)
    @app.get("/configuracao.html", include_in_schema=False)
    @app.get("/configuracao", include_in_schema=False)
    def pagina_configuracao(request: Request):
        if not admin_principal(request.state.pessoa):
            return negado()
        return pagina_inicial()

    @app.get("/garimpo-certo.svg", include_in_schema=False)
    def marca():
        return FileResponse(ROOT / "web/garimpo-certo.svg", media_type="image/svg+xml")

    @app.get("/garimpo-logo.jpg", include_in_schema=False)
    def logotipo():
        return FileResponse(ROOT / "web/garimpo-logo.jpg", media_type="image/jpeg")

    @app.get("/motor.js", include_in_schema=False)
    def javascript_motor():
        return FileResponse(ROOT / "web/motor.js", media_type="text/javascript")

    @app.get("/entrar", include_in_schema=False)
    def tela_acesso():
        return FileResponse(ROOT / "web/acesso.html")

    @app.get("/acesso.js", include_in_schema=False)
    def javascript_acesso():
        return FileResponse(ROOT / "web/acesso.js", media_type="text/javascript")

    @app.post("/api/acesso/cadastrar")
    def cadastrar(dados: dict = Depends(corpo_json)):
        import os

        if os.getenv("GARIMPO_CADASTRO_PUBLICO") != "1":
            return JSONResponse(
                {"erro": "Cadastro temporariamente indisponivel."},
                status_code=503
            )

        if dados["senha"] != dados["confirmar_senha"]:
            raise ValueError("As senhas nao coincidem.")

        resultado = acesso.cadastrar(
            painel.motor,
            dados["nome"],
            dados["cpf"],
            dados["email"],
            dados["senha"]
        )

        origem = os.environ["GARIMPO_ORIGEM_PUBLICA"]

        try:
            enviar_confirmacao(
                resultado["email"],
                resultado["token"],
                origem
            )
        except (OSError, ValueError):
            return JSONResponse(
                {"erro": "Cadastro registrado, mas o envio do email falhou. Entre em contato com o suporte."},
                status_code=503
            )

        return {
            "cadastro": "pendente",
            "mensagem": "Confira seu email para ativar seu acesso."
        }

    @app.post("/api/acesso/reenviar")
    def reenviar_cadastro(dados: dict = Depends(corpo_json)):
        import os

        origem = os.getenv("GARIMPO_ORIGEM_PUBLICA")

        if os.getenv("GARIMPO_CADASTRO_PUBLICO") != "1" or not origem:
            return JSONResponse(
                {"erro": "Servico temporariamente indisponivel."},
                status_code=503
            )

        resultado = acesso.reenviar_confirmacao(
            painel.motor,
            dados["email"],
            dados["senha"]
        )

        if resultado:
            try:
                enviar_confirmacao(
                    resultado["email"],
                    resultado["token"],
                    origem
                )
            except (OSError, ValueError):
                pass

        return {
            "mensagem": "Se os dados estiverem corretos e o reenvio disponivel, confira seu email."
        }

    @app.post("/api/acesso/confirmar")
    def confirmar_cadastro(dados: dict = Depends(corpo_json)):
        return acesso.confirmar_email(
            painel.motor,
            dados["token"]
        )

    @app.post("/api/acesso/entrar")
    def entrar(dados: dict = Depends(corpo_json)):
        token = acesso.entrar(painel.motor, dados.get("identificador", dados.get("email", "")), dados["senha"])
        if not token:
            return JSONResponse({"erro": "CPF, e-mail ou senha inválidos."}, status_code=401)
        resposta = JSONResponse({})
        resposta.set_cookie(acesso.COOKIE, token, max_age=acesso.DURACAO,
                            httponly=True, secure=True, samesite="strict")
        return resposta

    @app.post("/api/acesso/senha")
    def definir_senha(dados: dict = Depends(corpo_json)):
        acesso.definir_senha(painel.motor, dados["convite"], dados["senha"])
        return {}

    @app.post("/api/acesso/sair")
    def sair(request: Request, dados: dict = Depends(corpo_json)):
        with conectar(painel.motor) as db:
            db.execute("DELETE FROM acessos WHERE digest=?",
                       (acesso.digest(request.cookies[acesso.COOKIE]),))
        resposta = JSONResponse({})
        resposta.delete_cookie(acesso.COOKIE, httponly=True, secure=True, samesite="strict")
        return resposta

    @app.get("/api/acesso/solicitacoes")
    def solicitacoes(request: Request):
        if not admin_principal(request.state.pessoa):
            return negado()

        with conectar(painel.motor) as db:
            return [dict(r) for r in db.execute("""
                SELECT r.id, r.name, c.email,
                       c.status_acesso, c.teste_expira,
                       r.is_active
                FROM contas c
                JOIN responsibles r ON r.id=c.responsavel
                WHERE c.status_acesso <> 'aprovado'
                ORDER BY r.id DESC
            """)]

    @app.post("/api/acesso/solicitacoes/{acao}")
    def decidir_solicitacao(
        acao: str,
        request: Request,
        dados: dict = Depends(corpo_json)
    ):
        if not admin_principal(request.state.pessoa):
            return negado()

        try:
            return acesso.decidir_acesso(
                painel.motor,
                request.state.pessoa["id"],
                motor.inteiro(dados["id"], 1),
                acao
            )
        except PermissionError:
            return negado()

    @app.get("/api/acesso/perfil")
    def perfil(request: Request):
        return request.state.pessoa

    @app.post("/api/acesso/perfil")
    def salvar_perfil(request: Request, dados: dict = Depends(corpo_json)):
        return acesso.editar_perfil(painel.motor, request.state.pessoa["id"],
                                    request.cookies[acesso.COOKIE], dados)

    @app.get("/api/acesso/contas")
    def contas(request: Request):
        if not admin_principal(request.state.pessoa):
            return negado()
        with conectar(painel.motor) as db:
            return [dict(p) for p in db.execute("""
                SELECT r.id, r.name, r.is_active, c.email, (c.senha IS NOT NULL) AS ativada,
                       (a.responsavel IS NOT NULL) AS admin, COALESCE(a.principal, 0) AS principal
                FROM responsibles r LEFT JOIN contas c ON c.responsavel=r.id
                LEFT JOIN administradores a ON a.responsavel=r.id ORDER BY r.name
            """)]

    @app.post("/api/acesso/contas/{acao}")
    def gerir_conta(acao: str, request: Request, dados: dict = Depends(corpo_json)):
        if not admin_principal(request.state.pessoa):
            return negado()
        if acao == "adicionar":
            nome = " ".join(dados["nome"].split())
            if not 1 <= len(nome) <= 120:
                raise ValueError("Informe um nome de até 120 caracteres.")
            with conectar(painel.motor) as db:
                db.execute("BEGIN IMMEDIATE")
                autor = request.state.pessoa["id"]
                if not acesso.pode_gerir(db, autor, autor):
                    return negado()
                cursor = db.execute("INSERT OR IGNORE INTO responsibles(name) VALUES (?)", (nome,))
                if not cursor.rowcount:
                    raise ValueError("Já existe um responsável com esse nome.")
            return {}
        if acao not in {"reativar", "convidar", "desativar", "papel"}:
            return JSONResponse({}, status_code=404)
        autor, pessoa = request.state.pessoa["id"], motor.inteiro(dados["id"], 1)
        if acao == "convidar":
            try:
                token = acesso.convidar(painel.motor, pessoa, dados["email"], autor=autor)
            except PermissionError:
                return negado()
            return {"convite": "/entrar#convite=" + token}
        with conectar(painel.motor) as db:
            db.execute("BEGIN IMMEDIATE")
            if not acesso.pode_gerir(db, autor, pessoa):
                return negado()
            if not db.execute("SELECT 1 FROM responsibles WHERE id=?", (pessoa,)).fetchone():
                raise ValueError("Responsável não encontrado.")
            if acao == "reativar":
                db.execute("UPDATE responsibles SET is_active=1 WHERE id=?", (pessoa,))
            elif acao == "desativar":
                if pessoa == autor:
                    raise ValueError("Você está usando esta conta.")
                db.execute("UPDATE responsibles SET is_active=0 WHERE id=?", (pessoa,))
                db.execute("DELETE FROM acessos WHERE responsavel=?", (pessoa,))
            else:
                if pessoa == autor:
                    raise ValueError("Você está usando esta conta.")
                admin = dados["admin"]
                if type(admin) is not bool:
                    raise ValueError("Escolha um nível de acesso.")
                if admin:
                    if not db.execute("""SELECT 1 FROM contas c JOIN responsibles r ON r.id=c.responsavel
                        WHERE c.responsavel=? AND c.senha IS NOT NULL AND r.is_active=1""", (pessoa,)).fetchone():
                        raise ValueError("O responsável precisa ativar a conta antes de receber acesso administrativo.")
                    db.execute("INSERT OR IGNORE INTO administradores(responsavel) VALUES (?)", (pessoa,))
                else:
                    db.execute("DELETE FROM administradores WHERE responsavel=?", (pessoa,))
        return {}

    def admin_principal(pessoa):
        return pessoa.get("admin") is True and pessoa.get("principal") is True

    def negado():
        return JSONResponse({"erro": "Ação reservada à administração."}, status_code=403)

    def ocultos():
        with conectar(painel.motor) as db:
            return {tuple(r) for r in db.execute("SELECT loja, anuncio FROM anuncios_ocultos")}

    def filtrar(linhas, bloqueados):
        return [r for r in linhas if (str(r["loja"]), str(r["anuncio"])) not in bloqueados]

    def paginas_coleta():
        with conectar(painel.motor) as db:
            linha = db.execute("SELECT valor FROM configuracoes WHERE chave='paginas_coleta'").fetchone()
        return linha[0] if linha else 5

    @app.get("/api/admin/configuracoes")
    def configuracoes(request: Request):
        return {"paginas_coleta": paginas_coleta()} if admin_principal(request.state.pessoa) else negado()

    @app.post("/api/admin/configuracoes")
    def salvar_configuracoes(request: Request, dados: dict = Depends(corpo_json)):
        if not admin_principal(request.state.pessoa):
            return negado()
        paginas = motor.inteiro(dados["paginas_coleta"], 1)
        if paginas > 10:
            raise ValueError("Escolha de 1 a 10 páginas.")
        with conectar(painel.motor) as db:
            db.execute("""INSERT INTO configuracoes VALUES ('paginas_coleta',?)
                ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor""", (paginas,))
        return {"paginas_coleta": paginas}

    @app.get("/api/admin/anuncios")
    def administrar_anuncios(request: Request, q: str = "", retirados: bool = False, pagina: int = 1, responsavel: int | None = None):
        if not admin_principal(request.state.pessoa):
            return negado()
        if pagina < 1 or len(q) > 120:
            raise ValueError("Busca inválida.")
        catalogo = painel.catalogo_motor()
        produtos = dict(catalogo)
        with conectar(painel.manual_db) as db:
            linhas = list(db.execute(
                "SELECT DISTINCT loja, anuncio FROM manual"
            ))
        if painel.banco.exists():
            linhas.extend(historico(painel.banco))
        with conectar(painel.motor) as db:
            for tabela in ("publicacoes", "descartes_responsavel", "conferencias"):
                linhas.extend(db.execute(f"SELECT DISTINCT loja, anuncio FROM {tabela}"))
        bloqueados = ocultos()
        for r in linhas:
            loja, anuncio = str(r["loja"]), str(r["anuncio"])
            nome = dict(r).get("nome") if hasattr(r, "keys") else None
            produtos.setdefault((loja, anuncio), {"nome": nome or f"Anúncio {anuncio}"})
        for loja, anuncio in bloqueados:
            produtos.setdefault((loja, anuncio), {"nome": f"Anúncio {anuncio}"})
        termo = q.strip().casefold()
        encontrados = [
            {"loja": loja, "anuncio": anuncio, "link": produto.get("link") or produto.get("product_link"), "nome": produto.get("nome") or f"Anúncio {anuncio}", "imagem": produto.get("imagem")}
            for (loja, anuncio), produto in produtos.items()
            if ((loja, anuncio) in bloqueados) == retirados
            and termo in f"{produto.get('nome') or ''} {loja} {anuncio}".casefold()
        ]
        encontrados.sort(key=lambda r: (r["nome"].casefold(), r["loja"], r["anuncio"]))
        if not retirados:
            alvo = responsavel or request.state.pessoa["id"]
            oportunidades = motor.listar(painel.motor, catalogo, alvo,
                                         escopo_privado=True, incluir_inativos=True)
            ordem = {}
            for grupo in ("ranking", "fila"):
                for item in oportunidades[grupo]:
                    chave = (str(item["loja"]), str(item["anuncio"]))
                    ordem.setdefault(chave, len(ordem))
            encontrados.sort(key=lambda item: ordem.get((item["loja"], item["anuncio"]), len(ordem)))
        inicio = (pagina - 1) * 30
        return {"anuncios": encontrados[inicio:inicio+30], "mais": len(encontrados) > inicio+30}

    @app.post("/api/admin/anuncios/{acao}")
    def visibilidade_anuncio(acao: str, request: Request, dados: dict = Depends(corpo_json)):
        if not admin_principal(request.state.pessoa):
            return negado()
        loja, anuncio = motor.identidade(dados)
        with conectar(painel.motor) as db:
            if acao == "retirar":
                db.execute("INSERT OR IGNORE INTO anuncios_ocultos(loja,anuncio) VALUES (?,?)", (loja, anuncio))
            elif acao == "restaurar":
                db.execute("DELETE FROM anuncios_ocultos WHERE loja=? AND anuncio=?", (loja, anuncio))
            else:
                return JSONResponse({}, status_code=404)
        return {}

    @app.get("/api/responsaveis")
    def responsaveis(request: Request):
        pessoa = request.state.pessoa
        return listar_responsaveis(painel.motor, incluir_inativos=True) if admin_principal(pessoa) else [pessoa]

    @app.get("/api/motor")
    def estado_motor(request: Request, responsavel: str | None = None):
        pessoa = request.state.pessoa
        alvo = motor.inteiro(int(responsavel), 1) if responsavel else pessoa["id"]
        if alvo != pessoa["id"] and not admin_principal(pessoa):
            return negado()
        resultado = motor.listar(painel.motor, painel.catalogo_motor(), alvo,
                                 escopo_privado=True, incluir_inativos=admin_principal(pessoa))
        bloqueados = ocultos()
        for grupo in ("ranking", "fila", "publicacoes", "descartados"):
            resultado[grupo] = filtrar(resultado[grupo], bloqueados)
        return resultado

    @app.post("/api/motor/{acao}", openapi_extra=CORPO_JSON)
    def operar_motor(acao: str, request: Request, dados: dict = Depends(corpo_json)):
        if acao not in motor.ACOES:
            return JSONResponse({}, status_code=404)
        pessoa = request.state.pessoa
        if acao in {"publicacao", "descartar", "restaurar", "conferencia"} and motor.identidade(dados) in ocultos():
            raise ValueError("Este anúncio foi retirado das listas pela administração.")
        if acao in {"conversoes", "conferencia"} and not admin_principal(pessoa):
            return negado()
        if dados.get("responsavel", pessoa["id"]) != pessoa["id"]:
            return negado()
        if acao in {"publicacao", "descartar", "restaurar"}:
            dados["responsavel"] = pessoa["id"]
        if acao in {"vendas-manual", "cliques"}:
            with conectar(painel.motor) as db:
                dono = db.execute("SELECT responsavel FROM publicacao_responsavel WHERE sub_id=?",
                                  (dados["sub_id"],)).fetchone()
            if not dono or dono["responsavel"] != pessoa["id"]:
                return negado()
        return motor.operar(painel.motor, acao, dados, painel.catalogo_motor())

    @app.get("/api/busca")
    def busca(q: str = "", pagina: str = "1"):
        termo = q.strip()
        if not 0 < len(termo) <= 120 or not re.fullmatch(r"[1-9][0-9]{0,3}", pagina):
            raise CadastroInvalido("Digite um termo de busca válido.")
        return buscar_local(painel.catalogo, painel.banco, termo, int(pagina), painel.legado, ocultos())

    @app.post("/api/oportunidades/atualizar")
    def atualizar_oportunidades(request: Request, tarefas: BackgroundTasks):
        produtos, aviso = importar_shopee(
            painel.credenciais, painel.catalogo, "", paginas=paginas_coleta(), oportunidades=True,
            excluir_conhecidos=painel.catalogo_motor(),
        )
        if aviso and not produtos:
            return JSONResponse({"erro": aviso}, status_code=502)
        if not aviso and lote_semelhantes.habilitado():
            tarefas.add_task(lote_semelhantes.executar, painel.motor,
                             request.state.pessoa["id"], catalogo_visivel)
        return {"novos": len(produtos), "aviso": aviso}

    @app.post("/api/coletar", openapi_extra=CORPO_JSON)
    def coletar(dados: dict = Depends(corpo_json)):
        termo = dados["q"].strip()
        if len(termo) > 120:
            raise CadastroInvalido("Digite um termo de até 120 caracteres.")
        produtos, aviso = importar_shopee(painel.credenciais, painel.catalogo, termo, paginas=paginas_coleta())
        if aviso and not produtos:
            return JSONResponse({"erro": aviso}, status_code=502)
        return {"produtos": filtrar(produtos, ocultos()), "mais": False, "aviso": aviso}

    @app.post("/api/monitoramento/atualizar")
    def atualizar_monitoramento(request: Request):
        if not admin_principal(request.state.pessoa):
            return negado()

        from coletar_e_analisar_diario import monitoramento_direcionado

        return monitoramento_direcionado(painel)

    @app.get("/api/monitoramento/individual")
    def listar_monitoramento(request: Request):
        from services import monitoramento
        return monitoramento.listar(
            painel.motor, request.state.pessoa["id"]
        )

    @app.post("/api/monitoramento/reativar")
    def reativar_monitoramento(request: Request, dados: dict = Depends(corpo_json)):
        from services import monitoramento

        responsavel = request.state.pessoa["id"]
        loja, anuncio = motor.identidade(dados)

        if (loja, anuncio) in ocultos():
            return negado()

        registros = monitoramento.listar(
            painel.motor, responsavel
        )

        if not any(
            str(l) == str(loja) and
            str(a) == str(anuncio) and ativo == 0
            for l, a, ativo in registros
        ):
            return negado()

        monitoramento.alterar(
            painel.motor, responsavel, loja, anuncio, 1
        )

        return {"reativado": True}

    @app.get("/api/removidos")
    def removidos(request: Request):
        from services import monitoramento
        return monitoramento.removidos(
            painel.motor, request.state.pessoa["id"]
        )

    @app.post("/api/monitoramento/remover")
    def remover_individual(request: Request, dados: dict = Depends(corpo_json)):
        from services import monitoramento

        pessoa = request.state.pessoa
        loja, anuncio = motor.identidade(dados)

        registros = monitoramento.listar(
            painel.motor, pessoa["id"]
        )

        if not any(
            str(l) == str(loja) and
            str(a) == str(anuncio) and ativo == 1
            for l, a, ativo in registros
        ):
            return negado()

        monitoramento.alterar(
            painel.motor, pessoa["id"], loja, anuncio, 0
        )

        return {"removido": True}

    @app.post("/api/remover-monitoramento", status_code=201, openapi_extra=CORPO_JSON)
    def remover_monitoramento(request: Request, dados: dict = Depends(corpo_json)):
        if not admin_principal(request.state.pessoa):
            return negado()
        painel.removidos(dados)
        return {}

    @app.post("/api/monitorar", status_code=201, openapi_extra=CORPO_JSON)
    def monitorar(request: Request, dados: dict = Depends(corpo_json)):
        pessoa = request.state.pessoa
        chave = motor.identidade(dados)

        if not admin_principal(pessoa):
            estado = motor.listar(
                painel.motor,
                painel.catalogo_motor(),
                pessoa["id"],
                escopo_privado=True,
                incluir_inativos=False
            )

            autorizados = {
                motor.identidade(produto)
                for grupo in ("ranking", "fila", "publicacoes")
                for produto in estado.get(grupo, [])
            }

            if chave not in autorizados:
                return negado()

        if motor.identidade(dados) in ocultos():
            raise ValueError("Este anúncio foi retirado das listas pela administração.")
        import fcntl
        from servidor import consultar_preco, gravar_preco

        loja, anuncio = motor.identidade(dados)

        with open(os.getenv("GARIMPO_LOCK", str(Path.home() / "garimpo-monitoramento.lock")), "a") as trava:
            try:
                fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return JSONResponse(
                    {"erro": "Ja existe uma atualizacao em andamento."},
                    status_code=409,
                )

            try:
                produto = consultar_preco(painel.credenciais, loja, anuncio)
                gravar_preco(painel.banco, painel.catalogo, produto)
            finally:
                fcntl.flock(trava, fcntl.LOCK_UN)

        from services import monitoramento

        monitoramento.alterar(
            painel.motor, pessoa["id"], loja, anuncio, 1
        )

        return {"atualizado": True}

    @app.get("/api/manual")
    def listar_manuais(request: Request):
        return filtrar(painel.manual(responsavel=request.state.pessoa["id"]), ocultos())

    @app.post("/api/manual", status_code=201, openapi_extra=CORPO_JSON)
    def cadastrar_manual(request: Request, dados: dict = Depends(corpo_json)):
        painel.manual(dados, responsavel=request.state.pessoa["id"])
        return {}

    @app.get("/api/historico")
    def listar_historico(loja: str = "", anuncio: str = ""):
        dados = historico(painel.banco) if painel.banco.exists() else []
        if loja and anuncio:
            dados = [r for r in dados if str(r["loja"]) == loja and str(r["anuncio"]) == anuncio]
            dados.extend(historico_antigo(painel.legado, loja, anuncio))
            dados.sort(key=lambda r: r["coletado_em"])
        return filtrar(dados, ocultos())

    @app.get("/api/acompanhamento")
    def acompanhamento(request: Request, loja: str, anuncio: str):
        chave = motor.identidade({"loja": loja, "anuncio": anuncio})
        if chave in ocultos():
            return JSONResponse({"erro": "Anúncio indisponível."}, status_code=404)
        produto = painel.catalogo_motor().get(chave, {})
        precos = listar_historico(loja, anuncio)
        if not produto and not precos:
            with conectar(painel.motor) as db:
                conhecido = db.execute("""SELECT 1 FROM conferencias WHERE loja=? AND anuncio=?
                    UNION ALL SELECT 1 FROM conversoes WHERE loja=? AND anuncio=? LIMIT 1""",
                    (*chave, *chave)).fetchone()
            if not conhecido:
                return JSONResponse({"erro": "Anúncio não encontrado."}, status_code=404)
        desempenho = []
        publicacoes = []

        with conectar(painel.banco) as db:
            colunas = {r[1] for r in db.execute("PRAGMA table_info(coletas)")}
            if {"vendas", "comissao", "avaliacao"} <= colunas:
                desempenho = [dict(r) for r in db.execute("""
                    SELECT coletado_em, vendas, comissao, avaliacao
                    FROM coletas WHERE loja=? AND anuncio=?
                    ORDER BY coletado_em
                """, chave)]

        with conectar(painel.motor) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='desempenho_publicacao' AND type='table'").fetchone():
                publicacoes = [dict(r) for r in db.execute("""
                    SELECT d.*, p.publicado_em
                    FROM desempenho_publicacao d
                    JOIN publicacoes p ON p.sub_id=d.sub_id
                    JOIN publicacao_responsavel r ON r.sub_id=p.sub_id
                    WHERE p.loja=? AND p.anuncio=? AND r.responsavel=?
                    ORDER BY d.registrado_em DESC
                """, (*chave, request.state.pessoa["id"]))]

        with conectar(painel.motor) as db:
            ja_publicado = db.execute("""
                SELECT 1 FROM publicacoes p
                JOIN publicacao_responsavel r
                    ON r.sub_id = p.sub_id
                WHERE p.loja = ?
                  AND p.anuncio = ?
                  AND r.responsavel = ?
                LIMIT 1
            """, (*chave, request.state.pessoa["id"])).fetchone() is not None

        return {
            "ja_publicado": ja_publicado,
            "desempenho": desempenho,
            "publicacoes": publicacoes,
            "produto": {**produto, "loja": loja, "anuncio": anuncio},
            "precos": precos,
            "comissoes": painel.historico_comissoes(loja, anuncio),
        }

    def catalogo_visivel():
        bloqueados = ocultos()
        return {chave: produto for chave, produto in painel.catalogo_motor().items()
                if chave not in bloqueados}

    @app.post("/api/semelhantes")
    def analisar_semelhantes(request: Request, dados: dict = Depends(corpo_json)):
        referencia = motor.identidade(dados)
        catalogo = catalogo_visivel()
        if referencia not in catalogo:
            raise ValueError("Anúncio de referência indisponível no catálogo.")
        return lote_semelhantes.consultar(painel.motor, request.state.pessoa["id"],
                                         catalogo, referencia, lote=True)

    @app.post("/api/semelhantes/revisao")
    def revisar_semelhante(request: Request, dados: dict = Depends(corpo_json)):
        referencia = motor.identidade(dados)
        candidato = motor.identidade(dados["candidato"])
        catalogo = catalogo_visivel()
        serve = dados["serve"]
        if candidato == referencia or candidato not in catalogo or referencia not in catalogo or type(serve) is not bool:
            raise ValueError("Revisão inválida.")
        with conectar(painel.motor) as db:
            db.execute("""INSERT INTO revisoes_semelhantes
                (responsavel, loja, anuncio, loja_candidata, anuncio_candidato, serve, referencia, candidato)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO UPDATE SET serve=excluded.serve, referencia=excluded.referencia,
                candidato=excluded.candidato, revisado_em=CURRENT_TIMESTAMP""",
                (request.state.pessoa["id"], *referencia, *candidato, serve,
                 semelhantes.ficha(catalogo[referencia])["nome"], semelhantes.ficha(catalogo[candidato])["nome"]))
        return {"serve": serve}

    @app.post("/api/alertas/copy", openapi_extra=CORPO_JSON)
    def copy_alerta(dados: dict = Depends(corpo_json)):
        produto = dados.get("produto")
        if not isinstance(produto, dict) or not any(
            isinstance(produto.get(campo), str) and produto[campo].strip()
            for campo in ("nome", "anuncio")
        ):
            raise CadastroInvalido("Informe o nome ou o identificador do anúncio no campo produto.")
        variacao = dados.get("variacao_pct")
        if variacao is not None and (
            type(variacao) not in (int, float) or not -10**9 <= variacao <= 10**9
        ):
            raise CadastroInvalido("Informe uma variação percentual válida.")
        comissao = dados.get("comissao_pp")
        if comissao is not None and (type(comissao) not in (int, float) or not -100 <= comissao <= 100):
            raise CadastroInvalido("Informe uma variação de comissão válida.")
        return gerar_copy_alerta(produto, variacao, comissao)

    @app.post("/api/alertas/conferir-video", openapi_extra=CORPO_JSON)
    def analisar_print(dados: dict = Depends(corpo_json)):
        resultado = conferir_video(dados.get("imagem"), dados.get("mime"))
        if resultado is None:
            return JSONResponse({"erro": "Gemini indisponível para conferir o print."}, status_code=503)
        return resultado

    return app
