import time
from collections import deque
from threading import Lock

JANELA = 900
LIMITE_IP = 10
LIMITE_GLOBAL = 100

tentativas = {}
globais = deque()
trava = Lock()


def permitir(ip):
    agora = time.monotonic()
    corte = agora - JANELA

    with trava:
        while globais and globais[0] <= corte:
            globais.popleft()

        for chave in list(tentativas):
            registros = tentativas[chave]

            while registros and registros[0] <= corte:
                registros.popleft()

            if not registros:
                del tentativas[chave]

        if len(globais) >= LIMITE_GLOBAL:
            return False

        registros = tentativas.setdefault(ip, deque())

        if len(registros) >= LIMITE_IP:
            return False

        registros.append(agora)
        globais.append(agora)

        return True
