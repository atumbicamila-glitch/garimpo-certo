'use strict';

const $ = seletor => document.querySelector(seletor);

const login = $('#acesso');
const cadastro = $('#cadastro');
const reenvio = $('#reenvio');
const confirmacao = $('#confirmacao');

const parametros = new URLSearchParams(location.hash.slice(1));
const convite = parametros.get('convite');
const token = parametros.get('confirmar');

if (convite || token) {
    history.replaceState(null, '', location.pathname);
}

function mostrar(tela) {
    [login, cadastro, reenvio, confirmacao].forEach(item => {
        item.hidden = item !== tela;
    });

    $('#aba-entrar').classList.toggle('ativa', tela === login);
    $('#aba-cadastrar').classList.toggle('ativa', tela === cadastro);
}

async function requisicao(acao, dados) {
    const resposta = await fetch('/api/acesso/' + acao, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(dados),
        cache: 'no-store'
    });

    const resultado = await resposta.json();

    if (!resposta.ok) {
        throw new Error(resultado.erro || 'Não foi possível concluir a solicitação.');
    }

    return resultado;
}

async function executar(botao, status, tarefa) {
    botao.disabled = true;
    status.textContent = 'Aguarde...';

    try {
        await tarefa();
    } catch (erro) {
        status.textContent = erro.message;
    } finally {
        botao.disabled = false;
    }
}

$('#aba-entrar').onclick = () => mostrar(login);
$('#aba-cadastrar').onclick = () => mostrar(cadastro);
$('#abrir-cadastro').onclick = () => mostrar(cadastro);
$('#abrir-reenvio').onclick = () => mostrar(reenvio);
$('#voltar-login').onclick = () => mostrar(login);

document.querySelectorAll('[data-senha]').forEach(botao => {
    botao.addEventListener('click', () => {
        const campo = botao.parentElement.querySelector('input');
        const visivel = campo.type === 'password';

        campo.type = visivel ? 'text' : 'password';
        botao.textContent = visivel ? 'Ocultar' : 'Mostrar';
        botao.setAttribute('aria-pressed', String(visivel));
    });
});

if (convite) {
    mostrar(login);

    $('#abas').hidden = true;
    $('#titulo').textContent = 'Defina sua senha';
    $('#subtitulo').textContent = 'Ative sua conta para acessar a plataforma.';
    $('#campo-email').hidden = true;
    $('#abrir-reenvio').hidden = true;
    $('#rodape-login').hidden = true;

    login.elements.email.disabled = true;
    login.elements.senha.minLength = 8;
    login.elements.senha.autocomplete = 'new-password';

    $('#botao-entrar').textContent = 'Salvar senha';
}

login.addEventListener('submit', evento => {
    evento.preventDefault();

    executar($('#botao-entrar'), $('#status'), async () => {
        const senha = login.elements.senha.value;

        if (convite) {
            await requisicao('senha', {convite, senha});
            location.replace('/entrar?senha=salva');
        } else {
            await requisicao('entrar', {
                identificador: login.elements.email.value.trim(),
                senha
            });

            location.replace('/painel');
        }
    });
});

cadastro.addEventListener('submit', evento => {
    evento.preventDefault();

    executar(
        cadastro.querySelector('[type="submit"]'),
        $('#status-cadastro'),
        async () => {
            const dados = Object.fromEntries(new FormData(cadastro));

            if (dados.senha !== dados.confirmar_senha) {
                throw new Error('As senhas não coincidem.');
            }

            await requisicao('cadastrar', dados);

            cadastro.reset();

            $('#status-cadastro').textContent =
                'Cadastro realizado! Confira seu e-mail para ativar seu acesso.';
        }
    );
});

reenvio.addEventListener('submit', evento => {
    evento.preventDefault();

    executar(
        reenvio.querySelector('[type="submit"]'),
        $('#status-reenvio'),
        async () => {
            const dados = Object.fromEntries(new FormData(reenvio));

            const resultado = await requisicao('reenviar', dados);

            reenvio.reset();
            $('#status-reenvio').textContent = resultado.mensagem;
        }
    );
});

if (token && !convite) {
    mostrar(confirmacao);
    $('#abas').hidden = true;

    $('#confirmar-email').onclick = () => {
        executar(
            $('#confirmar-email'),
            $('#status-confirmacao'),
            async () => {
                await requisicao('confirmar', {token});

                location.replace('/entrar?confirmacao=sucesso');
            }
        );
    };
}

const consulta = new URLSearchParams(location.search);

if (consulta.get('senha') === 'salva') {
    $('#status').textContent = 'Senha salva. Entre com seu e-mail.';
}

if (consulta.get('confirmacao') === 'sucesso') {
    $('#status').textContent =
        'E-mail confirmado! Suas 12 horas gratuitas começaram.';
}
