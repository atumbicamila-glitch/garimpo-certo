let perfilAcesso;
function preencherTabela(id, itens, colunas, renderizar) {
  const tabela = obter(id);
  tabela.replaceChildren();
  if (!itens.length) {
    const celula = tabela.insertRow().insertCell();
    celula.colSpan = colunas;
    celula.textContent = 'Nenhum produto nesta lista.';
    return;
  }
  for (const produto of itens) renderizar(tabela.insertRow(), produto);
}

function botaoAnalise(rotulo, executar) {
  const botao = document.createElement('button');
  botao.type = 'button';
  botao.textContent = rotulo;
  botao.onclick = executar;
  return botao;
}

function abrirAnalise(titulo, imagem) {
  obter('motor-dialogo-titulo').textContent = titulo;
  obter('motor-print').hidden = !imagem;
  obter('motor-dialogo-retorno').textContent = '';
  obter('motor-dialogo').showModal();
}

async function consultarAlerta(rota, dados) {
  const resposta = await fetch('/api/alertas/' + rota, {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(dados)
  });
  const retorno = await resposta.json();
  if (!resposta.ok) throw Error(retorno.erro || 'Não foi possível concluir a análise.');
  return retorno;
}

async function solicitarSemelhantes(sufixo, campos) {
  const resposta = await fetch('/api/semelhantes' + sufixo, {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(campos)
  });
  const dados = await resposta.json();
  if (!resposta.ok) throw Error(dados.erro || 'Não foi possível concluir a análise.');
  return dados;
}

async function abrirSemelhantes(p) {
  const dialogo = document.createElement('dialog');
  const titulo = document.createElement('h2');
  titulo.textContent = 'Semelhantes · ' + p.nome;
  const status = document.createElement('p');
  status.setAttribute('role', 'status');
  status.textContent = 'Procurando no catálogo…';
  dialogo.append(botaoAnalise('Fechar', () => dialogo.close()), titulo, status);
  dialogo.style.maxWidth = 'min(720px, calc(100% - 24px))';
  dialogo.addEventListener('close', () => dialogo.remove(), {once:true});
  dialogo.addEventListener('click', evento => {
    if (evento.target !== dialogo) return;
    const area = dialogo.getBoundingClientRect();
    if (evento.clientX < area.left || evento.clientX > area.right ||
        evento.clientY < area.top || evento.clientY > area.bottom) {
      dialogo.close();
    }
  });
  document.body.append(dialogo);
  dialogo.showModal();
  const referencia = {loja:p.loja, anuncio:p.anuncio};
  try {
    const dados = await solicitarSemelhantes('', referencia);
    status.textContent = !dados.sugestoes.length ? 'Nenhum candidato encontrado no catálogo.' :
      dados.origem === 'lote' ? 'Sugestões prontas da atualização do catálogo.' :
      dados.usou_ia ? 'Compare as sugestões e registre sua decisão.' :
      'Sugestões do catálogo. Confira os detalhes antes de registrar sua decisão.';
    const grupos = {aprovado:'Serve para o mesmo vídeo', mesmo_produto:'Mesmo produto', variacao:'Variação', revisar:'Precisa revisar', diferente:'Diferente'};
    for (const candidato of dados.sugestoes) {
      const artigo = document.createElement('article');
      artigo.className = 'painel';
      const link = linkProduto({...candidato, link:candidato.link_afiliado || candidato.link});
      link.textContent = candidato.nome + ' ↗';
      const descricao = document.createElement('p');
      descricao.textContent = grupos[candidato.classificacao] +
        (candidato.comparou_fotos ? ' · Fotos comparadas' :
          candidato.serve == null && candidato.classificacao !== 'revisar' ? ' · Precisa revisar' : '') + ' · ' + candidato.motivo;
      const dadosOferta = document.createElement('p');
      dadosOferta.textContent = textoPreco(candidato) +
        (candidato.comissao == null ? '' : ' · Comissão ' + candidato.comissao + '%') +
        (candidato.vendas == null ? '' : ' · ' + candidato.vendas + ' vendas no anúncio');
      const revisao = document.createElement('p');
      revisao.setAttribute('role', 'status');
      const botoes = [true, false].map(serve => botaoAnalise(
        serve ? 'Serve para o mesmo vídeo' : 'Não serve', async () => {
          botoes.forEach(botao => { botao.disabled = true; });
          try {
            await solicitarSemelhantes('/revisao', {...referencia,
              candidato:{loja:candidato.loja, anuncio:candidato.anuncio}, serve});
            botoes.forEach((botao, i) => botao.setAttribute('aria-pressed', (i === 0) === serve));
            revisao.textContent = 'Decisão salva.';
          } catch (erro) {
            revisao.textContent = erro.message;
          } finally {
            botoes.forEach(botao => { botao.disabled = false; });
          }
        }));
      botoes.forEach((botao, i) => botao.setAttribute('aria-pressed', candidato.serve === (i === 0)));
      if (https(candidato.imagem)) artigo.append(imagem(candidato));
      artigo.append(link, descricao, dadosOferta, ...botoes, revisao);
      dialogo.append(artigo);
    }
  } catch (erro) {
    status.textContent = erro.message;
  }
}

function acoesAlerta(celula, p) {
  const preco = p.variacao_preco_pct <= -10 ? p.variacao_preco_pct : null;
  const comissao = p.variacao_comissao_pp < 0 ? p.variacao_comissao_pp : null;
  if (preco === null && comissao === null) return;
  const sinal = document.createElement('small');
  sinal.textContent = [
    preco === null ? '' : 'Preço ' + preco.toFixed(1) + '%',
    comissao === null ? '' : 'Comissão ' + comissao.toFixed(2) + ' p.p.'
  ].filter(Boolean).join(' · ');
  celula.append(sinal, botaoAnalise('Gerar alerta', async () => {
    abrirAnalise('Alerta de ' + p.nome, false);
    const saida = obter('motor-dialogo-retorno');
    saida.textContent = 'Gerando rascunho…';
    try {
      const r = await consultarAlerta('copy', {produto:{nome:p.nome}, variacao_pct:preco, comissao_pp:comissao});
      if (!obter('motor-print').hidden || obter('motor-dialogo-titulo').textContent !== 'Alerta de ' + p.nome) return;
      saida.textContent = r.texto + (r.fonte === 'fallback' ? ' (texto local)' : '');
    } catch (erro) {
      if (obter('motor-print').hidden) saida.textContent = erro.message;
    }
  }));
}

function celulaProduto(linha, p) {
  const celula = linha.insertCell();
  const bloco = document.createElement('div');
  bloco.className = 'produto';
  if (p.imagem) bloco.append(imagem(p));
  const link = linkProduto({...p, link:p.link_afiliado || p.product_link || p.link});
  link.textContent = (p.nome || "Anúncio " + p.anuncio) + " ↗";
  bloco.append(link);
  if (p.novo) {
    const selo = document.createElement('small');
    selo.textContent = 'Novo';
    selo.style.fontWeight = 'bold';
    bloco.append(selo);
  }
  celula.append(bloco);
}

function responsavelSelecionado() {
  return Number(obter('motor-responsavel').value);
}

function botaoPublicar(p) {
  const botao = botaoAnalise('Publicar vídeo', () => {
    const consulta = new URLSearchParams({loja:p.loja, anuncio:p.anuncio});
    location.assign('/acompanhamento?' + consulta);
  });
  botao.classList.add('acao', 'publicar-video');
  botao.disabled = responsavelSelecionado() !== perfilAcesso?.id;
  return botao;
}

async function acessoJson(rota, dados) {
  const resposta = await fetch('/api/acesso/' + rota, dados ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(dados)
  } : {});
  const json = await resposta.json();
  if (!resposta.ok) throw Error(json.erro || 'Não foi possível concluir a operação.');
  return json;
}

function iniciarPerfil() {
  const form = obter('editar-perfil');
  const status = obter('editar-perfil-status');
  form.elements.nome.value = perfilAcesso.name;
  form.elements.email.value = perfilAcesso.email;
  form.onsubmit = async evento => {
    evento.preventDefault();
    const botao = form.querySelector('button');
    botao.disabled = true;
    try {
      const dados = await acessoJson('perfil', Object.fromEntries(new FormData(form)));
      Object.assign(perfilAcesso, dados);
      form.elements.nome.value = dados.name;
      form.elements.email.value = dados.email;
      obter('perfil-acesso').textContent = dados.name;
      const opcao = Array.from(obter('motor-responsavel').options).find(o => Number(o.value) === perfilAcesso.id);
      if (opcao) opcao.textContent = dados.name;
      status.textContent = 'Perfil atualizado.';
    } catch (erro) {
      status.textContent = erro.message;
    } finally {
      form.elements.senha_atual.value = '';
      form.elements.nova_senha.value = '';
      botao.disabled = false;
    }
  };
}


function desenharGrafico(id, registros, campo, formatar, cor) {
  const destino = obter(id);
  const dias = Number(obter('acompanhamento-periodo').value);
  const limite = dias ? Date.now() - dias * 86400000 : -Infinity;

  const pontos = registros
    .filter(r => r[campo] != null && r[campo] !== '')
    .map(r => ({
      tempo: Date.parse(r.coletado_em),
      valor: Number(r[campo])
    }))
    .filter(p =>
      Number.isFinite(p.tempo) &&
      Number.isFinite(p.valor) &&
      p.tempo >= limite
    )
    .sort((a,b) => a.tempo - b.tempo);

  destino.replaceChildren();

  if (!pontos.length) {
    destino.textContent = 'Nenhum registro neste periodo.';
    return;
  }

  const ns = 'http://www.w3.org/2000/svg';

  function elemento(tipo, atributos, texto) {
    const el = document.createElementNS(ns, tipo);
    for (const [chave, valor] of Object.entries(atributos))
      el.setAttribute(chave, valor);
    if (texto != null) el.textContent = texto;
    return el;
  }

  const svg = elemento('svg', {
    viewBox: '0 0 800 280',
    role: 'img',
    'aria-label': id === 'grafico-preco'
      ? 'Historico de preco'
      : 'Historico de comissao'
  });

  const valores = pontos.map(p => p.valor);
  const menor = Math.min(...valores);
  const maior = Math.max(...valores);
  const margem = (maior - menor) * 0.12 ||
    Math.max(Math.abs(maior) * 0.05, 0.1);

  let minimo = Math.max(0, menor - margem);
  let maximo = maior + margem;

  if (campo === 'vendas') {
    minimo = Math.max(0, Math.floor(minimo));
    const passo = Math.max(1, Math.ceil((maximo - minimo) / 4));
    maximo = minimo + passo * 4;
  }

  if (campo === 'avaliacao') {
    minimo = Math.max(0, Math.min(4.6, menor - margem));
    maximo = Math.min(5, maior + margem);
  }

  const inicio = pontos[0].tempo;
  const fim = pontos.at(-1).tempo;

  const x = p => fim === inicio
    ? 430
    : 90 + (p.tempo - inicio) / (fim - inicio) * 670;

  const y = p => 230 -
    (p.valor - minimo) / (maximo - minimo) * 200;

  for (let i = 0; i <= 4; i++) {
    const valor = minimo + (maximo - minimo) * i / 4;
    const altura = 230 - i * 50;

    svg.append(elemento('line', {
      x1:90, x2:760, y1:altura, y2:altura,
      stroke:'#e1e9e1'
    }));

    svg.append(elemento('text', {
      x:80, y:altura+4,
      'text-anchor':'end',
      'font-size':18, fill:'#718078'
    }, formatar(valor)));
  }

  if (pontos.length > 1) {
    svg.append(elemento('polyline', {
      points:pontos.map(p => `${x(p)},${y(p)}`).join(' '),
      fill:'none',
      stroke:cor,
      'stroke-width':3,
      'stroke-linejoin':'round'
    }));
  }

  const formatoData = new Intl.DateTimeFormat('pt-BR', {
    day:'2-digit', month:'2-digit'
  });

  for (const p of pontos) {
    const ponto = elemento('circle', {
      cx:x(p), cy:y(p), r:4, fill:cor
    });

    ponto.append(elemento('title', {},
      new Date(p.tempo).toLocaleString('pt-BR') +
      ' - ' + formatar(p.valor)
    ));

    svg.append(ponto);
  }

  const mesmoDia = formatoData.format(new Date(inicio)) ===
    formatoData.format(new Date(fim)) &&
    fim - inicio < 86400000;

  const formatoEixo = new Intl.DateTimeFormat('pt-BR',
    mesmoDia ? {hour:'2-digit', minute:'2-digit'} :
    {day:'2-digit', month:'2-digit'}
  );

  let ultimaPosicao = -Infinity;

  for (const p of pontos) {
    const posicao = x(p);

    if (posicao - ultimaPosicao < 150) continue;

    if (p !== pontos.at(-1) &&
        p !== pontos[0] &&
        x(pontos.at(-1)) - posicao < 150) continue;

    svg.append(elemento('text', {
      x:posicao, y:255,
      'text-anchor':'middle',
      'font-size':18, fill:'#718078'
    }, formatoEixo.format(new Date(p.tempo))));

    ultimaPosicao = posicao;
  }

  destino.append(svg);

  const resumo = document.createElement('p');

  resumo.textContent =
    'Menor: ' + formatar(menor) +
    ' | Maior: ' + formatar(maior) +
    ' | Registros: ' + pontos.length;

  destino.append(resumo);
}

async function iniciarAcompanhamento() {
  const status = obter('acompanhamento-status');
  const form = obter('acompanhamento-publicacao');
  const consulta = new URLSearchParams(location.search);
  const loja = consulta.get('loja'), anuncio = consulta.get('anuncio');
  aba('acompanhamento');
  const percentual = new Intl.NumberFormat('pt-BR', {maximumFractionDigits:2});
  async function carregarAnuncio() {
    const resposta = await fetch('/api/acompanhamento?' + new URLSearchParams({loja, anuncio}));
    const dados = await resposta.json();
    if (!resposta.ok) throw Error(dados.erro);
    const {produto, precos, comissoes,
      desempenho = [], publicacoes = []} = dados;
    const atualizarGraficos = () => {
      desenharGrafico(
        'grafico-preco', precos,
        'preco_min_centavos',
        valor => reais(Math.round(valor)),
        '#087844'
      );

      desenharGrafico(
        'grafico-comissao', comissoes,
        'percentual',
        valor => percentual.format(valor) + '%',
        '#f04a16'
      );

      desenharGrafico(
        'grafico-vendas',
        desempenho.filter(r => r.vendas != null),
        'vendas',
        valor => valor.toLocaleString('pt-BR'),
        '#087844'
      );

      desenharGrafico(
        'grafico-avaliacao',
        desempenho.filter(r => r.avaliacao != null),
        'avaliacao',
        valor => percentual.format(valor),
        '#946200'
      );
    };

    obter('acompanhamento-periodo').onchange =
      atualizarGraficos;

    atualizarGraficos();

    const identificacao = obter('acompanhamento-identificacao');
    const link = linkProduto({...produto, link:produto.link_afiliado || produto.link});
    link.textContent = (produto.nome || 'Anúncio ' + anuncio) + ' ↗';
    identificacao.replaceChildren(...(produto.imagem ? [imagem(produto), link] : [link]));
    const ultimo = precos.at(-1);
    obter('acompanhamento-preco').textContent = 'Preço atual · ' +
      textoPreco(ultimo ? {preco:ultimo.preco_min_centavos, maximo:ultimo.preco_max_centavos} : produto);
    const variacao = produto.variacao_comissao_pp == null ? '' :
      ' · Variação de ' + percentual.format(produto.variacao_comissao_pp) + ' p.p.';
    obter('acompanhamento-comissao').textContent = produto.comissao == null
      ? 'Comissão indisponível' : 'Comissão atual · ' + percentual.format(produto.comissao) + '%' + variacao;
    for (const [id, linhas, formatar] of [
      ['precos', precos.slice(-200).reverse(), r => reais(r.preco_min_centavos)],
      ['comissoes', comissoes, r => percentual.format(r.percentual) + '%']
    ]) {
      obter('acompanhamento-' + id).replaceChildren(...(linhas.length ? linhas.map(r => {
        const li = document.createElement('li');
        li.textContent = data.format(new Date(r.coletado_em)) + ' · ' + formatar(r);
        return li;
      }) : ['Ainda não há registros.']));
    }
    const comparacao = obter('comparacao-publicacao');
    comparacao.replaceChildren();

    form.hidden = dados.ja_publicado === true;
    const titulo = form.parentElement.querySelector('h2');

    if (titulo) {
      titulo.textContent = dados.ja_publicado
        ? 'Produto ja publicado'
        : 'Registrar vídeo publicado';
    }

    obter('acompanhamento-publicacao-status').textContent =
      dados.ja_publicado
        ? 'Este anuncio ja esta na sua lista de publicados.'
        : '';

    const inicial = publicacoes[0];

    if (!inicial) {
      comparacao.textContent =
        'Ainda não há indicadores iniciais registrados para suas publicações.';
    } else {
      const tabela = document.createElement('table');
      const cabecalho = tabela.createTHead().insertRow();

      for (const titulo of ['Indicador', 'Inicial', 'Atual', 'Variação']) {
        const th = document.createElement('th');
        th.textContent = titulo;
        cabecalho.append(th);
      }

      const corpo = tabela.createTBody();

      const linhas = [
        ['Preço', inicial.preco_centavos, produto.preco,
          v => reais(v), '%'],
        ['Comissão', inicial.comissao, produto.comissao,
          v => percentual.format(v) + '%', ' p.p.'],
        ['Vendas do anúncio', inicial.vendas, produto.vendas,
          v => v.toLocaleString('pt-BR'), ''],
        ['Avaliação', inicial.avaliacao, produto.nota,
          v => percentual.format(v), '']
      ];

      for (const [nome, antes, atual, formatar, unidade] of linhas) {
        const linha = corpo.insertRow();
        let variacao = '—';

        if (antes != null && atual != null) {
          const delta = unidade === '%'
            ? (antes > 0 ? (atual - antes) / antes * 100 : null)
            : atual - antes;

          if (delta != null) {
            variacao = (delta > 0 ? '+' : '') +
              percentual.format(delta) + unidade;
          }
        }

        for (const valor of [
          nome,
          antes == null ? '—' : formatar(antes),
          atual == null ? '—' : formatar(atual),
          variacao
        ]) {
          linha.insertCell().textContent = valor;
        }
      }

      const legenda = document.createElement('p');
      legenda.textContent =
        'Referência: última publicação registrada em ' +
        data.format(new Date(inicial.registrado_em)) +
        '. Vendas totais informadas pela Shopee.';

      comparacao.append(legenda, tabela);
    }

    return {produto, ultimo, link:link.href};
  }
  try {
    const {produto, ultimo, link} = await carregarAnuncio();
    form.elements.link.value = link;
    const preco = ultimo?.preco_min_centavos ?? produto.preco;
    form.elements.preco.value = preco > 0 ? (preco / 100).toFixed(2) : '';
    obter('acompanhamento-produto').hidden = false;
    const atualizar = botaoAnalise('Atualizar histórico', async () => {
      try {
        await carregarAnuncio();
        status.textContent = 'Histórico atualizado.';
      } catch (erro) {
        status.textContent = erro.message;
      }
    });
    await carregar();
    const monitorar = botaoMonitorar(produto, 'acompanhamento-status', async () => {
      await carregarAnuncio();
      status.textContent = 'Preço e comissão atualizados com sucesso.';
    });
    obter('acompanhamento-controles').replaceChildren(monitorar, atualizar);
    form.onsubmit = async evento => {
      evento.preventDefault();
      const botao = form.querySelector('button');
      const campos = Object.fromEntries(new FormData(form));
      botao.disabled = true;
      const retorno = obter('acompanhamento-publicacao-status');
      try {
        await motorJson('/publicacao', {
          loja, anuncio, link:campos.link, preco_centavos:Math.round(Number(campos.preco) * 100)
        });
        await carregarAnuncio();
        retorno.textContent = 'Vídeo registrado em Publicados.';
      } catch (erro) {
        retorno.textContent = erro.message;
        botao.disabled = false;
      }
    };
  } catch (erro) {
    status.textContent = erro.message;
  }
}

function botaoDecisao(p, acao, status, aoConcluir) {
  const botao = document.createElement('button');
  botao.textContent = acao === 'descartar' ? 'Descartar' : 'Restaurar';
  botao.disabled = responsavelSelecionado() !== perfilAcesso?.id;
  botao.onclick = async () => {
    botao.disabled = true;
    try {
      await motorJson('/' + acao, {responsavel:responsavelSelecionado(), loja:p.loja, anuncio:p.anuncio});
      await carregarMotor();
      if (aoConcluir) aoConcluir();
    } catch (erro) {
      obter(status).textContent = erro.message;
      botao.disabled = false;
    }
  };
  return botao;
}

async function motorJson(sufixo = '', dados) {
  const opcoes = dados ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(dados)
  } : {};
  const resposta = await fetch('/api/motor' + sufixo, opcoes);
  const json = await resposta.json();
  if (!resposta.ok) throw Error(json.erro || 'Falha na operação.');
  return json;
}

let paginaOportunidades = 1;



function atualizarRadar(dados) {
  const produtos = [...new Map(
    [...dados.publicacoes, ...dados.ranking].map(
      p => [p.loja + '/' + p.anuncio, p]
    )
  ).values()];

  const quedasPreco = produtos.filter(
    p => p.variacao_preco_pct <= -10
  );

  const quedasComissao = produtos.filter(
    p => p.variacao_comissao_pp < 0
  );

  const novos = dados.ranking.filter(p => p.novo === true);

  obter('dash-queda-preco').textContent = quedasPreco.length;
  obter('dash-queda-comissao').textContent = quedasComissao.length;
  obter('dash-novos').textContent = novos.length;

  function listarProdutos(id, itens, descricao, vazio) {
    const lista = obter(id);
    lista.replaceChildren();

    if (!itens.length) {
      lista.textContent = vazio;
      return;
    }

    for (const p of itens.slice(0, 5)) {
      const item = document.createElement('div');
      item.className = 'dashboard-item';

      if (p.imagem) item.append(imagem(p));

      const texto = document.createElement('div');
      const nome = document.createElement('strong');
      const detalhe = document.createElement('small');

      nome.textContent = p.nome;
      detalhe.textContent = descricao(p);

      texto.append(nome, detalhe);
      item.append(texto);
      lista.append(item);
    }
  }

  const alertas = produtos.filter(p =>
    p.variacao_preco_pct <= -10 ||
    p.variacao_comissao_pp < 0
  );

  listarProdutos('dash-lista-alertas', alertas, p => [
    p.variacao_preco_pct <= -10
      ? 'Preço: ' + p.variacao_preco_pct.toFixed(1) + '%' : '',
    p.variacao_comissao_pp < 0
      ? 'Comissão: ' + p.variacao_comissao_pp.toFixed(2) + ' p.p.' : ''
  ].filter(Boolean).join(' | '),
  'Nenhuma variação relevante registrada.');

  listarProdutos('dash-lista-ranking', dados.ranking,
    p => 'Pontuação: ' + p.score_ranking,
    'Nenhuma oportunidade confirmada no momento.');
}

function atualizarDashboard(dados) {
  atualizarRadar(dados);
  const indicadores = {
    'dash-ranking': dados.ranking.length,
    'dash-fila': dados.fila.length,
    'dash-publicacoes': dados.publicacoes.length,
    'dash-descartados': dados.descartados.length,
    'dash-diretos': dados.totais.pedidos_diretos,
    'dash-cruzados': dados.totais.pedidos_cruzados,
    'dash-unidades-diretas': dados.totais.unidades_diretas,
    'dash-unidades-cruzadas': dados.totais.unidades_cruzadas
  };

  for (const [id, valor] of Object.entries(indicadores)) {
    obter(id).textContent = valor == null
      ? '—'
      : Number(valor).toLocaleString('pt-BR');
  }

  obter('dashboard-status').textContent =
    'Dados atualizados às ' + new Date().toLocaleTimeString('pt-BR');
}

async function carregarMotor() {
  try {
    const responsavel = responsavelSelecionado();
    const dados = await motorJson(responsavel ? '?responsavel=' + responsavel : '');
    if (responsavel !== responsavelSelecionado()) return;
    atualizarDashboard(dados);
    obter('publicacao').querySelector('button[type=submit], button').disabled = responsavel !== perfilAcesso?.id;
    obter('motor-status').textContent = responsavel ? '' : 'Selecione um responsável para decidir.';
    preencherTabela('motor-descartados', dados.descartados, 3, (linha, p) => {
      celulaProduto(linha, p);
      linha.insertCell().textContent = data.format(new Date(p.descartado_em));
      linha.insertCell().append(botaoDecisao(p, 'restaurar', 'descartados-status'));
    });
    const porPagina = 30;
    const total = dados.ranking.length + dados.fila.length;
    const paginas = Math.max(1, Math.ceil(total / porPagina));
    paginaOportunidades = Math.min(paginaOportunidades, paginas);
    const inicio = (paginaOportunidades - 1) * porPagina;
    const fim = inicio + porPagina;
    const itens = {
      ranking: dados.ranking.slice(inicio, fim),
      fila: dados.fila.slice(Math.max(0, inicio - dados.ranking.length),
                            Math.max(0, fim - dados.ranking.length))
    };
    obter('oportunidades-paginacao').hidden = paginas === 1;
    obter('oportunidades-pagina').textContent = 'Página ' + paginaOportunidades + ' de ' + paginas;
    for (const [id, passo] of [['anterior', -1], ['proxima', 1]]) {
      const botao = obter('oportunidades-' + id);
      botao.disabled = paginaOportunidades + passo < 1 || paginaOportunidades + passo > paginas;
      botao.onclick = () => {
        paginaOportunidades += passo;
        obter('oportunidades-anterior').disabled = true;
        obter('oportunidades-proxima').disabled = true;
        carregarMotor();
      };
    }
    for (const grupo of ['ranking', 'fila']) {
      const tabela = obter('motor-' + grupo).closest('table');
      tabela.hidden = total > 0 && itens[grupo].length === 0;
      tabela.previousElementSibling.hidden = tabela.hidden;
      preencherTabela('motor-' + grupo, itens[grupo], 7, (linha, p) => {
        celulaProduto(linha, p);
        for (const valor of [textoPreco(p), p.comissao == null ? '—' : p.comissao + '%',
          p.vendas?.toLocaleString('pt-BR') ?? 'Indisponível', p.nota?.toLocaleString('pt-BR') ?? '—',
          p.score_ranking + (p.parcial ? ' (parcial)' : '')]) linha.insertCell().textContent = valor;
        const acoes = linha.insertCell();
        acoes.append(botaoPublicar(p), botaoDecisao(p, 'descartar', 'motor-status'));
        acoes.append(botaoAnalise('Analisar semelhantes', () => abrirSemelhantes(p)));
        acoes.append(botaoMonitorar(p, 'motor-status', async () => {
          await carregarMotor();
        }));
        acoesAlerta(acoes, p);
      });
    }
    preencherTabela('motor-publicacoes', dados.publicacoes, 6, (linha, p) => {
      celulaProduto(linha, {...p, link:null});
      linha.insertCell().textContent = data.format(new Date(p.publicado_em));
      linha.insertCell().textContent = reais(p.preco_centavos);
      const preco = linha.insertCell();
      preco.textContent = textoPreco(p);
      if (p.preco_em && Number.isFinite(Date.parse(p.preco_em))) {
        const horario = document.createElement('small');
        horario.textContent = data.format(new Date(p.preco_em));
        preco.append(horario);
      }
      linha.insertCell().textContent = p.vendas?.toLocaleString('pt-BR') ?? 'Indisponível';
      const acoes = linha.insertCell();
      const link = linkProduto(p);
      link.textContent = 'Link divulgado ↗';

      const historico = document.createElement('button');
      historico.textContent = 'Acompanhar preço e comissão';
      historico.onclick = () => {
        const consulta = new URLSearchParams({
          loja:p.loja,
          anuncio:p.anuncio
        });
        location.assign('/acompanhamento?' + consulta);
      };
      acoes.append(link, historico, botaoMonitorar(p, 'publicados-status'));
      acoesAlerta(acoes, p);
    });
    document.querySelectorAll("#oportunidades tbody tr, #publicados tbody tr, #descartados tbody tr").forEach(rotularCelulas);
    const metricas = {
      pedidos_diretos:'Pedidos diretos', pedidos_cruzados:'Pedidos cruzados', pedidos_mistos:'Pedidos mistos',
      pedidos_indeterminados:'Pedidos indeterminados', unidades_diretas:'Unidades diretas',
      unidades_cruzadas:'Unidades cruzadas', linhas_sem_atribuicao:'Linhas sem atribuição'
    };
    obter('motor-totais').replaceChildren(...Object.entries(metricas).flatMap(([chave, rotulo]) => {
      const dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = rotulo;
      dd.textContent = chave.endsWith('_centavos') ? reais(dados.totais[chave]) : dados.totais[chave];
      return [dt, dd];
    }));
  } catch (erro) {
    obter('motor-status').textContent = erro.message;
    obter('publicados-status').textContent = erro.message;
  }
}

document.getElementById('atualizar-oportunidades').onclick = async evento => {
  const botao = evento.currentTarget;
  const status = obter('status-atualizar-oportunidades');
  botao.disabled = true;
  status.textContent = 'Consultando a Shopee…';
  try {
    const resposta = await fetch('/api/oportunidades/atualizar', {method:'POST'});
    const dados = await resposta.json();
    if (!resposta.ok) throw Error(dados.erro || 'Não foi possível atualizar as oportunidades.');
    await carregarMotor();
    status.textContent = (dados.novos === 0 ? 'Nenhuma oportunidade nova nas páginas consultadas.' :
      dados.novos === 1 ? '1 nova oportunidade no catálogo.' :
      dados.novos + ' novas oportunidades no catálogo.') + (dados.aviso ? ' ' + dados.aviso : '');
  } catch (erro) {
    status.textContent = erro.message;
  } finally {
    botao.disabled = false;
  }
};


document.getElementById('atualizar-monitoramento').onclick = async evento => {
  const botao = evento.currentTarget;
  const status = obter('status-atualizar-monitoramento');
  botao.disabled = true;
  status.textContent = 'Atualizando preços e comissões na Shopee…';

  try {
    const resposta = await fetch('/api/monitoramento/atualizar', {
      method: 'POST'
    });

    const dados = await resposta.json();

    if (!resposta.ok) {
      throw Error(dados.erro || 'Não foi possível atualizar.');
    }

    await carregarMotor();

    status.textContent = dados.aviso ||
      (dados.atualizados + ' produtos atualizados. ' +
      dados.falhas + ' falhas.');
  } catch (erro) {
    status.textContent = erro.message;
  } finally {
    botao.disabled = false;
  }
};


async function iniciarSolicitacoes() {
  const painel = obter('admin-solicitacoes');
  const lista = obter('lista-solicitacoes');
  const status = obter('solicitacoes-status');
  const atualizarBotao = obter('atualizar-solicitacoes');

  painel.hidden = false;

  async function requisitar(caminho, dados) {
    const resposta = await fetch('/api/acesso/solicitacoes' + caminho, dados ? {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify(dados)
    } : undefined);

    const resultado = await resposta.json();

    if (!resposta.ok) {
      throw Error(resultado.erro || 'Não foi possível concluir a operação.');
    }

    return resultado;
  }

  function tempoRestante(expira) {
    const segundos = Number(expira) - Math.floor(Date.now() / 1000);

    if (segundos <= 0) return 'Expirado';

    const horas = Math.floor(segundos / 3600);
    const minutos = Math.floor((segundos % 3600) / 60);

    return `${horas}h ${minutos}min restantes`;
  }

  function criarBotao(texto, acao, classe) {
    const botao = document.createElement('button');
    botao.type = 'button';
    botao.textContent = texto;
    if (classe) botao.className = classe;

    botao.onclick = async () => {
      if (acao === 'recusar' &&
          !confirm('Deseja realmente recusar este acesso?')) return;

      if (acao === 'aprovar' &&
          !confirm('Deseja aprovar permanentemente esta conta?')) return;

      if (acao === 'prorrogar' &&
          !confirm('Deseja acrescentar mais 12 horas de teste?')) return;

      botao.disabled = true;
      status.textContent = 'Processando operação...';

      try {
        await requisitar('/' + acao, {id:Number(botao.dataset.id)});
        status.textContent = 'Operação concluída com sucesso.';
        await carregar();
      } catch (erro) {
        status.textContent = erro.message;
        botao.disabled = false;
      }
    };

    return botao;
  }

  async function carregar() {
    status.textContent = 'Carregando solicitações...';
    atualizarBotao.disabled = true;

    try {
      const contas = await requisitar('', null);
      const agora = Math.floor(Date.now() / 1000);

      const experimentais = contas.filter(p =>
        p.status_acesso === 'experimental' &&
        Number(p.teste_expira) > agora &&
        Number(p.is_active) === 1
      );

      const pendentes = contas.filter(p =>
        p.status_acesso === 'pendente'
      );

      const expirados = contas.filter(p =>
        p.status_acesso === 'experimental' &&
        Number(p.teste_expira) <= agora
      );

      const recusados = contas.filter(p =>
        p.status_acesso === 'recusado'
      );

      obter('total-experimentais').textContent = experimentais.length;
      obter('total-pendentes').textContent = pendentes.length;
      obter('total-expirados').textContent = expirados.length;
      obter('total-recusados').textContent = recusados.length;

      lista.replaceChildren();

      for (const pessoa of contas) {
        const cartao = document.createElement('article');
        cartao.className = 'solicitacao-card';

        const titulo = document.createElement('h3');
        titulo.textContent = pessoa.name;

        const email = document.createElement('p');
        email.textContent = pessoa.email;

        const situacao = document.createElement('span');
        situacao.className = 'solicitacao-situacao';

        const experimental = pessoa.status_acesso === 'experimental';
        const pendente = pessoa.status_acesso === 'pendente';
        const recusado = pessoa.status_acesso === 'recusado';

        situacao.textContent = pendente ? 'Aguardando confirmação' :
          recusado ? 'Recusado' :
          experimental && Number(pessoa.teste_expira) <= agora ?
          'Teste expirado' :
          experimental ? 'Experimental ativo' : pessoa.status_acesso;

        const validade = document.createElement('p');

        if (experimental) {
          validade.textContent = tempoRestante(pessoa.teste_expira);
        } else if (pendente) {
          validade.textContent = 'Aguardando confirmação do e-mail.';
        } else {
          validade.textContent = 'Sem período experimental ativo.';
        }

        cartao.append(titulo, email, situacao, validade);

        const acoes = document.createElement('div');
        acoes.className = 'solicitacao-acoes';

        function adicionarBotao(texto, acao) {
          const botao = criarBotao(texto, acao);
          botao.dataset.id = pessoa.id;
          acoes.append(botao);
        }

        if (experimental) {
          adicionarBotao('Aprovar acesso', 'aprovar');
          adicionarBotao('Prorrogar +12h', 'prorrogar');
          adicionarBotao('Recusar', 'recusar');
        } else if (pendente) {
          adicionarBotao('Recusar', 'recusar');
        }

        if (acoes.childElementCount) cartao.append(acoes);

        lista.append(cartao);
      }

      status.textContent = contas.length ?
        'Solicitações atualizadas.' :
        'Nenhuma solicitação encontrada.';

    } catch (erro) {
      status.textContent = erro.message;
    } finally {
      atualizarBotao.disabled = false;
    }
  }

  atualizarBotao.onclick = carregar;

  document.querySelector('[data-aba="administracao"]')
    .addEventListener('click', carregar);

  await carregar();
}

document.addEventListener('DOMContentLoaded', async () => {
  const seletor = obter('motor-responsavel');
  const rota = location.pathname;
  seletor.addEventListener('change', () => {
    paginaOportunidades = 1;
    obter('publicacao').reset();
    carregarMotor();
  });
  try {
    const perfil = await fetch('/api/acesso/perfil');
    if (!perfil.ok) return location.replace('/entrar');
    perfilAcesso = await perfil.json();
    obter('atualizar-monitoramento').hidden = !perfilAcesso.admin;
    obter('perfil-acesso').textContent = perfilAcesso.name;
    seletor.parentElement.hidden = !perfilAcesso.admin;
    obter('motor-importar').hidden = !perfilAcesso.admin;
    obter('menu-manual-admin').hidden =
      !(perfilAcesso.admin && perfilAcesso.principal);

    obter('sair-acesso').onclick = async () => {
      const resposta = await fetch('/api/acesso/sair', {
        method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'
      });
      if (resposta.ok || resposta.status === 401) location.replace('/entrar');
    };
    const resposta = await fetch('/api/responsaveis');
    if (!resposta.ok) throw Error('Lista de responsáveis indisponível.');
    for (const pessoa of await resposta.json()) seletor.add(new Option(pessoa.name, pessoa.id));
    seletor.value = perfilAcesso.id;
    carregarMotor();
    iniciarPerfil();
    const abaPerfil = document.querySelector('[data-aba="perfil"]');
    abaPerfil.hidden = perfilAcesso.admin;
    if (perfilAcesso.admin) {
      const analises = document.querySelector('[data-aba="configuracoes"]');
      const administracao = document.querySelector('[data-aba="administracao"]');
      analises.hidden = false;
      administracao.hidden = false;
      iniciarContas();
      if (perfilAcesso.principal) iniciarSolicitacoes();
      iniciarAdministracao(analises);
      if (['/analises', '/configuracao', '/configuracao.html'].includes(rota)) analises.click();
      if (rota === '/administracao') administracao.click();
    }
    if (rota === '/meu-perfil') abaPerfil.click();
    if (rota === '/acompanhamento') iniciarAcompanhamento();
  } catch (erro) {
    obter('motor-status').textContent = erro.message;
  }
  for (const aba of ['dashboard', 'oportunidades', 'publicados', 'descartados']) {
    document.querySelector('[data-aba="' + aba + '"]').addEventListener('click', carregarMotor);
  }
  for (const id of ['publicacao', 'motor-importar']) {
    obter(id).addEventListener('submit', async evento => {
      evento.preventDefault();
      const campos = Object.fromEntries(new FormData(evento.currentTarget));
      const status = obter('publicados-status');
      try {
        let mensagem;
        if (id === 'publicacao') {
          const publicacao = await motorJson('/publicacao', {
            responsavel:responsavelSelecionado(), loja:campos.loja, anuncio:campos.anuncio, link:campos.link,
            preco_centavos:Math.round(Number(campos.preco) * 100)
          });
          mensagem = 'Publicação registrada. subId ' + publicacao.sub_id;
        } else {
          const linhas = JSON.parse(await campos.arquivo.text());
          const resultado = await motorJson('/conversoes', {linhas});
          mensagem = resultado.linhas_processadas + ' linhas processadas.';
        }
        status.textContent = mensagem;
        await carregarMotor();
      } catch (erro) {
        status.textContent = erro.message;
      }
    });
  }
});


document.getElementById('motor-print').addEventListener('submit', async evento => {
  evento.preventDefault();
  const form = evento.currentTarget;
  const arquivo = form.elements.imagem.files[0];
  const saida = obter('motor-dialogo-retorno');
  if (!arquivo || arquivo.size > 1000000) {
    saida.textContent = 'Escolha um print de até 1 MB.';
    return;
  }
  const botao = form.querySelector('button');
  const titulo = obter('motor-dialogo-titulo').textContent;
  const maxVideos = form.elements.videos.valueAsNumber;
  const maxViews = form.elements.views.valueAsNumber;
  botao.disabled = true;
  saida.textContent = 'Analisando print…';
  try {
    const imagem = await new Promise((resolve, reject) => {
      const leitor = new FileReader();
      leitor.onload = () => resolve(leitor.result.split(',')[1]);
      leitor.onerror = reject;
      leitor.readAsDataURL(arquivo);
    });
    const r = await consultarAlerta('conferir-video', {imagem, mime:arquivo.type});
    if (form.hidden || obter('motor-dialogo-titulo').textContent !== titulo) return;
    const videos = r.videos_visiveis == null ? 'Não foi possível contar os vídeos' :
      r.videos_visiveis + ' vídeos visíveis' + (r.videos_visiveis <= maxVideos ? ' (até o limite informado)' : '');
    const views = r.views_primeiro == null ? 'Views do primeiro indisponíveis' :
      r.views_primeiro + ' views no primeiro exibido' + (r.views_primeiro <= maxViews ? ' (até o limite informado)' : '');
    const autoria = r.autoria_afiliado_primeiro === true ? 'Indicação de afiliado visível' :
      r.autoria_afiliado_primeiro === false ? 'Outra autoria indicada' : 'Autoria não confirmada';
    saida.textContent = [videos, views, autoria].join(' · ') + '. Confira o resultado com o print.';
  } catch (erro) {
    if (!form.hidden && obter('motor-dialogo-titulo').textContent === titulo) {
      saida.textContent = erro.message || 'Não foi possível ler o arquivo.';
    }
  } finally {
    botao.disabled = false;
  }
});

async function iniciarContas() {
  const form = obter('admin-convite');
  const status = obter('admin-contas-status');
  const link = obter('admin-link');
  obter('admin-contas').hidden = false;
  async function requisitar(caminho, dados) {
    const resposta = await fetch('/api/acesso/contas' + caminho, dados && {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(dados)
    });
    const resultado = await resposta.json();
    if (!resposta.ok) throw Error(resultado.erro);
    return resultado;
  }
  async function atualizar() {
    const contas = await requisitar('');
    form.elements.id.replaceChildren(...contas.map(pessoa => {
      const opcao = new Option(pessoa.name + (pessoa.is_active ? '' : ' (desativada)'), pessoa.id);
      opcao.dataset.email = pessoa.email || '';
      opcao.dataset.ativo = String(pessoa.is_active);
      opcao.dataset.admin = String(pessoa.admin);
      opcao.dataset.principal = String(pessoa.principal);
      return opcao;
    }));
    form.elements.id.onchange();
  }
  form.elements.id.onchange = () => {
    const opcao = form.elements.id.selectedOptions[0];
    form.elements.email.value = opcao?.dataset.email || '';
    const proprio = Number(opcao?.value) === perfilAcesso.id;
    const protegido = opcao?.dataset.principal === '1' && !proprio;
    const ativo = opcao?.dataset.ativo === '1';
    obter('admin-desativar').disabled = proprio || protegido || !ativo;
    obter('admin-reativar').hidden = protegido || opcao?.dataset.ativo !== '0';
    obter('admin-gerar-link').disabled = protegido || !ativo;
    obter('admin-papel').value = opcao?.dataset.admin === '1' ? 'admin' : 'comum';
    obter('admin-papel').disabled = proprio || protegido || (!ativo && opcao?.dataset.admin !== '1');
    obter('admin-salvar-papel').disabled = obter('admin-papel').disabled;
    link.hidden = true;
  };
  obter('admin-adicionar').onsubmit = async evento => {
    evento.preventDefault();
    const cadastro = evento.currentTarget;
    try {
      await requisitar('/adicionar', {nome:cadastro.elements.nome.value});
      cadastro.reset();
      await atualizar();
      status.textContent = 'Responsável cadastrado. Selecione o nome para gerar o convite.';
    } catch (erro) {
      status.textContent = erro.message;
    }
  };
  obter('admin-reativar').onclick = async () => {
    try {
      await requisitar('/reativar', {id:Number(form.elements.id.value)});
      await atualizar();
      status.textContent = 'Conta reativada.';
    } catch (erro) {
      status.textContent = erro.message;
    }
  };
  form.onsubmit = async evento => {
    evento.preventDefault();
    link.hidden = true;
    try {
      const dados = await requisitar('/convidar', {id:Number(form.elements.id.value), email:form.elements.email.value});
      link.value = new URL(dados.convite, location.origin).href;
      link.hidden = false;
      link.select();
      status.textContent = 'Copie e envie o link em particular. Válido por 24 horas e para um único uso.';
    } catch (erro) {
      status.textContent = erro.message;
    }
  };
  obter('admin-salvar-papel').onclick = async () => {
    const id = form.elements.id.value;
    try {
      await requisitar('/papel', {id:Number(id), admin:obter('admin-papel').value === 'admin'});
      await atualizar();
      form.elements.id.value = id;
      form.elements.id.onchange();
      status.textContent = 'Acesso atualizado.';
    } catch (erro) {
      status.textContent = erro.message;
    }
  };
  obter('admin-desativar').onclick = async () => {
    if (!confirm('Desativar esta conta e encerrar as sessões dela?')) return;
    try {
      await requisitar('/desativar', {id:Number(form.elements.id.value)});
      await atualizar();
      status.textContent = 'Conta desativada.';
    } catch (erro) {
      status.textContent = erro.message;
    }
  };
  document.querySelector('[data-aba="administracao"]').addEventListener('click', async () => {
    try {
      await atualizar();
    } catch (erro) {
      status.textContent = erro.message;
    }
  });
}

function iniciarAdministracao(abaConfig) {
  const busca = obter('admin-busca-anuncios');
  const coleta = obter('admin-coleta');
  const status = obter('admin-anuncios-status');
  const statusColeta = obter('admin-coleta-status');
  let pagina = 1;
  let consulta = '';
  let retirados = false;
  let versaoBusca = 0;
  async function api(caminho, dados) {
    const resposta = await fetch('/api/admin/' + caminho, dados ? {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(dados)
    } : undefined);
    const resultado = await resposta.json();
    if (!resposta.ok) throw Error(resultado.erro || 'Não foi possível concluir a operação.');
    return resultado;
  }
  async function listar() {
    const versao = ++versaoBusca;
    const parametros = new URLSearchParams({q:consulta, retirados, pagina, responsavel:responsavelSelecionado()});
    status.textContent = 'Carregando anúncios…';
    obter('admin-anuncios').replaceChildren();
    obter('admin-anuncios-anterior').hidden = true;
    obter('admin-anuncios-proxima').hidden = true;
    try {
      const dados = await api('anuncios?' + parametros);
      if (versao !== versaoBusca) return;
      if (!dados.anuncios.length && pagina > 1) {
        pagina--;
        return listar();
      }
      preencherTabela('admin-anuncios', dados.anuncios, 3, (linha, p) => {
        const produto = document.createElement('div');
        produto.className = 'produto';
        if (https(p.imagem)) produto.append(imagem(p));
        const link = linkProduto(p);
        link.textContent = p.nome + ' ↗';
        produto.append(link);
        linha.insertCell().append(produto);
        linha.insertCell().textContent = p.loja + ' / ' + p.anuncio;
        const botao = document.createElement('button');
        const acao = retirados ? 'restaurar' : 'retirar';
        botao.textContent = retirados ? 'Restaurar' : 'Retirar de todas as listas';
        botao.onclick = async () => {
          if (acao === 'retirar' && !confirm('Retirar este anúncio das listas de todos os responsáveis?')) return;
          botao.disabled = true;
          try {
            await api('anuncios/' + acao, {loja:p.loja, anuncio:p.anuncio});
            await listar();
            resultados = [];
            limparPaginacaoBusca();
            aberto = null;
            renderBusca();
            await carregar();
          } catch (erro) {
            status.textContent = erro.message;
            botao.disabled = false;
          }
        };
        linha.insertCell().append(botao);
        rotularCelulas(linha);
      });
      status.textContent = dados.anuncios.length ? '' : 'Nenhum anúncio encontrado.';
      obter('admin-anuncios-anterior').hidden = pagina <= 1;
      obter('admin-anuncios-proxima').hidden = !dados.mais;
    } catch (erro) {
      if (versao === versaoBusca) status.textContent = erro.message;
    }
  }
  busca.onsubmit = evento => {
    evento.preventDefault();
    consulta = busca.elements.q.value;
    retirados = busca.elements.lista.value === 'retirados';
    pagina = 1;
    listar();
  };
  busca.elements.lista.onchange = () => busca.requestSubmit();
  obter('admin-anuncios-anterior').onclick = () => { pagina--; listar(); };
  obter('admin-anuncios-proxima').onclick = () => { pagina++; listar(); };
  coleta.onsubmit = async evento => {
    evento.preventDefault();
    try {
      await api('configuracoes', {paginas_coleta:Number(coleta.elements.paginas.value)});
      statusColeta.textContent = 'Configuração salva.';
    } catch (erro) {
      statusColeta.textContent = erro.message;
    }
  };
  obter('motor-responsavel').addEventListener('change', () => {
    if (!obter('configuracoes').hidden) {
      pagina = 1;
      listar();
    }
  });
  abaConfig.addEventListener('click', async () => {
    listar();
    try {
      coleta.elements.paginas.value = (await api('configuracoes')).paginas_coleta;
    } catch (erro) {
      statusColeta.textContent = erro.message;
    }
  });
}
