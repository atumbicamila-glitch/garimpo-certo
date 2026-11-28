import json
import ssl
import smtplib
from pathlib import Path
from email.message import EmailMessage
from email.utils import formataddr



import socket

class SMTPIPv4(smtplib.SMTP_SSL):

    def _get_socket(self, host, port, timeout):
        enderecos = socket.getaddrinfo(
            host, port,
            socket.AF_INET,
            socket.SOCK_STREAM
        )

        ultimo_erro = None

        for familia, tipo, protocolo, _, endereco in enderecos:
            conexao = socket.socket(familia, tipo, protocolo)
            conexao.settimeout(timeout)

            try:
                conexao.connect(endereco)

                return self.context.wrap_socket(
                    conexao,
                    server_hostname=host
                )

            except OSError as erro:
                conexao.close()
                ultimo_erro = erro

        raise ultimo_erro or OSError("SMTP indisponivel.")


def enviar(destinatario, assunto, texto, html=None):
    caminho = Path(__file__).resolve().parents[1]
    caminho = caminho / ".secrets" / "smtp.json"

    with caminho.open(encoding="utf-8") as f:
        config = json.load(f)

    mensagem = EmailMessage()

    mensagem["From"] = formataddr((
        config["remetente"],
        config["usuario"]
    ))

    mensagem["To"] = destinatario
    mensagem["Subject"] = assunto
    mensagem.set_content(texto)

    if html:
        mensagem.add_alternative(html, subtype="html")

    contexto = ssl.create_default_context()

    with SMTPIPv4(
        config["host"],
        config["port"],
        context=contexto,
        timeout=20
    ) as servidor:

        servidor.login(
            config["usuario"],
            config["senha"]
        )

        servidor.send_message(mensagem)


def enviar_confirmacao(destinatario, token, origem):
    from html import escape
    from urllib.parse import quote

    link = origem.rstrip("/") + "/entrar#confirmar=" + quote(token, safe="")
    link_html = escape(link, quote=True)

    assunto = "Confirme seu cadastro | Garimpo Certo"

    texto = (
        "Bem-vindo ao Garimpo Certo!\n\n"
        "Confirme seu e-mail para iniciar suas 12 horas gratuitas.\n\n"
        + link +
        "\n\nEste link expira em 24 horas.\n"
        "Se voce nao solicitou o cadastro, ignore esta mensagem."
    )

    html = f"""
    <div style="background:#f7f8f4;padding:24px;font-family:Arial,sans-serif">
      <div style="max-width:560px;margin:auto;background:white;border-radius:16px;overflow:hidden">

        <div style="background:#063b2d;color:white;padding:30px;text-align:center">
          <h1>Garimpo <span style="color:#b8df59">Certo</span></h1>
          <p>Escolha melhor. Divulgue certo.</p>
        </div>

        <div style="padding:30px;color:#082f24">
          <h2>Bem-vindo ao Garimpo Certo!</h2>

          <p>Confirme seu e-mail e descubra novas oportunidades para suas divulgacoes.</p>

          <div style="background:#b8df59;padding:20px;border-radius:12px">
            <h2>12 horas gratuitas</h2>
            <p>Explore a plataforma sem cartao de credito.</p>
          </div>

          <p style="text-align:center;margin:32px 0">
            <a href="{link_html}" style="background:#063b2d;color:white;padding:16px 24px;border-radius:8px;text-decoration:none">
              Confirmar meu e-mail
            </a>
          </p>

          <p>Este link expira em 24 horas.</p>
          <p>Se voce nao solicitou este cadastro, ignore esta mensagem.</p>

          <hr style="border:0;border-top:1px solid #e1e9e1">

          <p style="text-align:center;color:#718078;font-size:12px">
            Garimpo Certo | Inteligencia para afiliados<br>
            contato@garimpocerto.tech
          </p>
        </div>

      </div>
    </div>
    """

    enviar(destinatario, assunto, texto, html)
