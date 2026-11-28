"""Credenciais e convites do painel."""
import argparse
import hashlib
import hmac
import re
import secrets
import time
from pathlib import Path

from db.motor import conectar

COOKIE = "garimpo_sessao"
DURACAO = 8 * 3600


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def senha_hash(senha, sal):
    return hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=32768, r=8, p=1,
                          maxmem=64 * 1024 * 1024).hex()


def novo_acesso(db, pessoa, tipo, validade):
    token = secrets.token_urlsafe(32)
    agora = int(time.time())
    db.execute("DELETE FROM acessos WHERE expira <= ?", (agora,))
    db.execute("INSERT INTO acessos VALUES (?, ?, ?, ?)",
               (digest(token), pessoa, tipo, agora + validade))
    return token


def conta(db, email):
    if not isinstance(email, str):
        return None

    identificador = email.strip().lower()

    if "@" in identificador:
        campo = "c.email"
        valor = identificador
    else:
        campo = "c.cpf_digest"
        try:
            valor = proteger_cpf(identificador)
        except ValueError:
            return None

    return db.execute(f"""
        SELECT r.id, r.name, c.senha FROM contas c JOIN responsibles r ON r.id=c.responsavel
        WHERE {campo}=? AND r.is_active=1
            AND (
                c.status_acesso = 'aprovado'
                OR (
                    c.status_acesso = 'experimental'
                    AND c.teste_expira > CAST(strftime('%s', 'now') AS INTEGER)
                )
            )

    """, (valor,)).fetchone()


def entrar(arquivo, email, senha):
    if not isinstance(senha, str) or len(senha) > 128:
        return None
    with conectar(arquivo) as db:
        pessoa = conta(db, email)
        sal, esperado = pessoa["senha"].split(":") if pessoa and pessoa["senha"] else ("0" * 32, "0" * 128)
        if not hmac.compare_digest(senha_hash(senha, sal), esperado) or not pessoa:
            return None
        db.execute("BEGIN IMMEDIATE")
        atual = conta(db, email)
        if not atual or atual["senha"] != pessoa["senha"]:
            return None
        return novo_acesso(db, pessoa["id"], "sessao", DURACAO)


def sessao(arquivo, token):
    if not token or len(token) != 43:
        return None
    with conectar(arquivo) as db:
        pessoa = db.execute("""
            SELECT r.id, r.name, c.email,
                   (adm.responsavel IS NOT NULL) AS admin,
                   COALESCE(adm.principal, 0) AS principal
            FROM acessos a JOIN responsibles r ON r.id=a.responsavel
            JOIN contas c ON c.responsavel=r.id
            LEFT JOIN administradores adm ON adm.responsavel=r.id
            WHERE a.digest=? AND a.tipo='sessao' AND a.expira>? AND r.is_active=1
            AND (
                c.status_acesso = 'aprovado'
                OR (
                    c.status_acesso = 'experimental'
                    AND c.teste_expira > CAST(strftime('%s', 'now') AS INTEGER)
                )
            )

        """, (digest(token), int(time.time()))).fetchone()
    return dict(
        pessoa,
        admin=bool(pessoa["admin"]),
        principal=bool(pessoa["principal"])
    ) if pessoa else None


def validar_cpf(cpf):
    if not isinstance(cpf, str):
        raise ValueError("Informe um CPF valido.")

    cpf = re.sub(r"[.\s-]", "", cpf)

    if not re.fullmatch(r"[0-9]{11}", cpf):
        raise ValueError("CPF deve conter 11 digitos.")

    if len(set(cpf)) == 1:
        raise ValueError("CPF invalido.")

    for tamanho in (9, 10):
        soma = sum(
            int(cpf[i]) * (tamanho + 1 - i)
            for i in range(tamanho)
        )
        digito = (soma * 10) % 11

        if digito == 10:
            digito = 0

        if digito != int(cpf[tamanho]):
            raise ValueError("CPF invalido.")

    return cpf


def proteger_cpf(cpf):
    cpf = validar_cpf(cpf)

    caminho = Path(__file__).resolve().parents[1]
    chave = (caminho / ".secrets" / "cpf.key").read_bytes()

    if len(chave) != 32:
        raise RuntimeError("Chave de CPF invalida.")

    return hmac.new(
        chave,
        cpf.encode(),
        hashlib.sha256
    ).hexdigest()


def validar_email(email):
    email = email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Informe um e-mail válido.")
    return email


def cadastrar(arquivo, nome, cpf, email, senha):
    if not isinstance(nome, str):
        raise ValueError("Informe seu nome.")

    nome = " ".join(nome.split())

    if not 2 <= len(nome) <= 120:
        raise ValueError("Informe um nome valido.")

    email = validar_email(email)
    cpf_digest = proteger_cpf(cpf)

    if not isinstance(senha, str) or not 8 <= len(senha) <= 128:
        raise ValueError("Use entre 8 e 128 caracteres.")

    sal = secrets.token_hex(16)
    segredo = sal + ":" + senha_hash(senha, sal)

    with conectar(arquivo) as db:
        db.execute("BEGIN IMMEDIATE")

        existente = db.execute("""
            SELECT 1 FROM contas
            WHERE email=? OR cpf_digest=?
        """, (email, cpf_digest)).fetchone()

        if existente:
            raise ValueError("Nao foi possivel realizar o cadastro.")

        if db.execute(
            "SELECT 1 FROM responsibles WHERE name=?",
            (nome,)
        ).fetchone():
            raise ValueError("Nome indisponivel.")

        cursor = db.execute("""
            INSERT INTO responsibles(name, is_active)
            VALUES (?, 0)
        """, (nome,))

        pessoa = cursor.lastrowid

        db.execute("""
            INSERT INTO contas(
                responsavel, email, senha,
                cpf_digest, status_acesso, teste_expira
            )
            VALUES (?, ?, ?, ?, 'pendente', NULL)
        """, (pessoa, email, segredo, cpf_digest))

        token = secrets.token_urlsafe(32)
        agora = int(time.time())

        db.execute("""
            INSERT INTO confirmacoes_email(
                responsavel, token_digest,
                criado_em, expira
            )
            VALUES (?, ?, ?, ?)
        """, (
            pessoa,
            digest(token),
            agora,
            agora + 24 * 3600
        ))

    return {
        "cadastro": "pendente",
        "email": email,
        "token": token
    }


DURACAO_TESTE = 12 * 3600



def reenviar_confirmacao(arquivo, email, senha):
    email = validar_email(email)

    if not isinstance(senha, str) or not 8 <= len(senha) <= 128:
        return None

    agora = int(time.time())

    with conectar(arquivo) as db:
        db.execute("BEGIN IMMEDIATE")

        conta = db.execute("""
            SELECT responsavel, senha
            FROM contas
            WHERE email=?
              AND status_acesso='pendente'
        """, (email,)).fetchone()

        sal, esperado = (
            conta["senha"].split(":")
            if conta and conta["senha"]
            else ("0" * 32, "0" * 128)
        )

        valido = hmac.compare_digest(
            senha_hash(senha, sal), esperado
        )

        if not valido or not conta:
            return None

        pessoa = conta["responsavel"]

        anterior = db.execute("""
            SELECT criado_em
            FROM confirmacoes_email
            WHERE responsavel=?
        """, (pessoa,)).fetchone()

        if anterior and agora - anterior["criado_em"] < 120:
            return None

        token = secrets.token_urlsafe(32)

        db.execute("""
            INSERT INTO confirmacoes_email(
                responsavel, token_digest,
                criado_em, expira
            )
            VALUES (?, ?, ?, ?)
            ON CONFLICT(responsavel) DO UPDATE SET
                token_digest=excluded.token_digest,
                criado_em=excluded.criado_em,
                expira=excluded.expira
        """, (
            pessoa,
            digest(token),
            agora,
            agora + 24 * 3600
        ))

    return {"email": email, "token": token}


def confirmar_email(arquivo, token):
    if not isinstance(token, str) or len(token) != 43:
        raise ValueError("Confirmacao invalida.")

    agora = int(time.time())
    expira = agora + DURACAO_TESTE

    with conectar(arquivo) as db:
        db.execute("BEGIN IMMEDIATE")

        confirmacao = db.execute("""
            SELECT responsavel
            FROM confirmacoes_email
            WHERE token_digest=? AND expira>?
        """, (digest(token), agora)).fetchone()

        if not confirmacao:
            raise ValueError("Link invalido ou expirado.")

        pessoa = confirmacao["responsavel"]

        resultado = db.execute("""
            UPDATE contas
            SET status_acesso='experimental',
                teste_expira=?
            WHERE responsavel=?
              AND status_acesso='pendente'
              AND teste_expira IS NULL
              AND cpf_digest IS NOT NULL
              AND senha IS NOT NULL
        """, (expira, pessoa))

        if resultado.rowcount != 1:
            raise ValueError("Acesso experimental indisponivel.")

        db.execute("""
            UPDATE responsibles
            SET is_active=1
            WHERE id=?
        """, (pessoa,))

        db.execute("""
            DELETE FROM confirmacoes_email
            WHERE responsavel=?
        """, (pessoa,))

    return {
        "status_acesso": "experimental",
        "teste_expira": expira
    }


def decidir_acesso(arquivo, autor, pessoa, acao):
    if acao not in {"aprovar", "recusar", "prorrogar"}:
        raise ValueError("Acao invalida.")

    with conectar(arquivo) as db:
        db.execute("BEGIN IMMEDIATE")

        permitido = db.execute("""
            SELECT 1 FROM administradores a
            JOIN responsibles r ON r.id=a.responsavel
            JOIN contas c ON c.responsavel=r.id
            WHERE a.responsavel=?
              AND a.principal=1
              AND r.is_active=1
              AND c.status_acesso='aprovado'
        """, (autor,)).fetchone()

        if not permitido:
            raise PermissionError("Acesso restrito.")

        if autor == pessoa:
            raise ValueError("Nao altere sua propria conta.")

        conta_alvo = db.execute("""
            SELECT status_acesso, teste_expira
            FROM contas
            WHERE responsavel=?
        """, (pessoa,)).fetchone()

        if not conta_alvo:
            raise ValueError("Conta nao encontrada.")

        if db.execute("""
            SELECT 1 FROM administradores
            WHERE responsavel=? AND principal=1
        """, (pessoa,)).fetchone():
            raise ValueError("Conta principal protegida.")

        if acao == "aprovar":
            status = "aprovado"
            expira = conta_alvo["teste_expira"]
            ativo = 1

        elif acao == "recusar":
            status = "recusado"
            expira = conta_alvo["teste_expira"]
            ativo = 0

        else:
            if conta_alvo["status_acesso"] != "experimental":
                raise ValueError("Conta nao experimental.")

            status = "experimental"
            expira = max(
                int(time.time()),
                conta_alvo["teste_expira"] or 0
            ) + DURACAO_TESTE
            ativo = 1

        db.execute("""
            UPDATE contas
            SET status_acesso=?, teste_expira=?
            WHERE responsavel=?
        """, (status, expira, pessoa))

        db.execute("""
            UPDATE responsibles SET is_active=1*?
            WHERE id=?
        """, (ativo, pessoa))

        if acao == "recusar":
            db.execute("""
                DELETE FROM acessos
                WHERE responsavel=?
            """, (pessoa,))

    return {
        "status_acesso": status,
        "teste_expira": expira
    }


def convidar(arquivo, pessoa, email, *, inicial=False, autor=None):
    email = validar_email(email)
    with conectar(arquivo) as db:
        db.execute("BEGIN IMMEDIATE")
        if autor is not None and not pode_gerir(db, autor, pessoa):
            raise PermissionError
        if inicial and db.execute("""
            SELECT 1 FROM contas c JOIN administradores a ON a.responsavel=c.responsavel
            WHERE a.principal=1 AND c.senha IS NOT NULL
        """).fetchone():
            raise ValueError("A conta administradora já foi ativada.")
        if not db.execute("SELECT 1 FROM responsibles WHERE id=? AND is_active=1", (pessoa,)).fetchone():
            raise ValueError("Escolha um responsável ativo.")
        if db.execute("SELECT 1 FROM contas WHERE email=? AND responsavel<>?", (email, pessoa)).fetchone():
            raise ValueError("Esse e-mail já está em uso.")
        db.execute("""
            INSERT INTO contas(responsavel,email) VALUES (?,?)
            ON CONFLICT(responsavel) DO UPDATE SET email=excluded.email
        """, (pessoa, email))
        db.execute("DELETE FROM acessos WHERE responsavel=? AND tipo='convite'", (pessoa,))
        return novo_acesso(db, pessoa, "convite", 24 * 3600)


def definir_senha(arquivo, token, senha):
    if not isinstance(senha, str) or not 8 <= len(senha) <= 128 or not isinstance(token, str) or len(token) != 43:
        raise ValueError("Use entre 8 e 128 caracteres e um convite válido.")
    sal = secrets.token_hex(16)
    with conectar(arquivo) as db:
        valido = db.execute("""
            SELECT a.responsavel FROM acessos a JOIN responsibles r ON r.id=a.responsavel
            WHERE a.digest=? AND a.tipo='convite' AND a.expira>? AND r.is_active=1
        """, (digest(token), int(time.time()))).fetchone()
        if not valido:
            raise ValueError("Convite inválido, expirado ou já utilizado.")
        segredo = sal + ":" + senha_hash(senha, sal)
        removido = db.execute("DELETE FROM acessos WHERE digest=? AND expira>?",
                              (digest(token), int(time.time())))
        if not removido.rowcount:
            raise ValueError("Convite inválido, expirado ou já utilizado.")
        pessoa = valido["responsavel"]
        if not db.execute("SELECT 1 FROM responsibles WHERE id=? AND is_active=1", (pessoa,)).fetchone():
            raise ValueError("Conta desativada.")
        db.execute("DELETE FROM acessos WHERE responsavel=?", (pessoa,))
        db.execute("UPDATE contas SET senha=? WHERE responsavel=?", (segredo, pessoa))


def pode_gerir(db, autor, alvo):
    papel = db.execute("""SELECT a.principal FROM administradores a
        JOIN responsibles r ON r.id=a.responsavel WHERE a.responsavel=? AND r.is_active=1""",
        (autor,)).fetchone()
    if not papel:
        return False
    principal = db.execute("SELECT principal FROM administradores WHERE responsavel=?", (alvo,)).fetchone()
    return not (principal and principal["principal"]) or autor == alvo


def editar_perfil(arquivo, pessoa, token, dados):
    nome = " ".join(dados["nome"].split())
    email = validar_email(dados["email"])
    senha_atual, nova = dados["senha_atual"], dados.get("nova_senha", "")
    if not 1 <= len(nome) <= 120:
        raise ValueError("Informe um nome de até 120 caracteres.")
    if not isinstance(nova, str) or (nova and not 8 <= len(nova) <= 128):
        raise ValueError("A nova senha deve ter entre 8 e 128 caracteres.")
    if not isinstance(senha_atual, str) or not 1 <= len(senha_atual) <= 128:
        raise ValueError("Informe sua senha atual.")
    with conectar(arquivo) as db:
        db.execute("BEGIN IMMEDIATE")
        conta_atual = db.execute("""SELECT c.senha, c.email FROM contas c
            JOIN acessos a ON a.responsavel=c.responsavel
            JOIN responsibles r ON r.id=c.responsavel AND r.is_active=1
            WHERE c.responsavel=? AND a.digest=? AND a.tipo='sessao' AND a.expira>?""",
            (pessoa, digest(token), int(time.time()))).fetchone()
        if not conta_atual or not conta_atual["senha"]:
            raise ValueError("Entre de novo para salvar o perfil.")
        sal, esperado = conta_atual["senha"].split(":")
        if not hmac.compare_digest(senha_hash(senha_atual, sal), esperado):
            raise ValueError("Senha atual incorreta.")
        if db.execute("SELECT 1 FROM responsibles WHERE name=? AND id<>?", (nome, pessoa)).fetchone():
            raise ValueError("Já existe um responsável com esse nome.")
        if db.execute("SELECT 1 FROM contas WHERE email=? AND responsavel<>?", (email, pessoa)).fetchone():
            raise ValueError("Esse e-mail já está em uso.")
        db.execute("UPDATE responsibles SET name=? WHERE id=?", (nome, pessoa))
        db.execute("UPDATE contas SET email=? WHERE responsavel=?", (email, pessoa))
        if nova:
            sal = secrets.token_hex(16)
            db.execute("UPDATE contas SET senha=? WHERE responsavel=?", (sal + ":" + senha_hash(nova, sal), pessoa))
        if nova or email != conta_atual["email"]:
            db.execute("DELETE FROM acessos WHERE responsavel=? AND digest<>?", (pessoa, digest(token)))
    return {"name": nome, "email": email}



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("--banco", type=Path, default=Path.home() / "garimpo-motor.sqlite3")
    parser.add_argument("--origem", default="https://app.garimpocerto.tech")
    args = parser.parse_args()
    with conectar(args.banco) as db:
        pessoa = db.execute("SELECT responsavel AS id FROM administradores WHERE principal=1").fetchone()
    try:
        token = convidar(args.banco, pessoa["id"], args.email, inicial=True)
    except ValueError as erro:
        parser.exit(1, str(erro) + "\n")
    print(args.origem.rstrip("/") + "/entrar#convite=" + token)


if __name__ == "__main__":
    main()
