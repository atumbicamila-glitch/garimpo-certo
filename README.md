# Garimpo Certo

> Escolha melhor. Divulgue certo.

Plataforma de inteligência de dados e apoio à tomada
de decisão para afiliados da Shopee.

## Sobre o projeto

O Garimpo Certo nasceu da observação de uma dificuldade
real enfrentada por afiliados: identificar produtos com
potencial de divulgação em meio a uma grande quantidade
de anúncios, preços, avaliações e comissões.

A proposta é transformar dados comerciais em informações
estratégicas, reduzindo o trabalho manual de pesquisa
e auxiliando na escolha dos produtos a serem divulgados.

## Demonstração

https://demo.garimpocerto.tech

Contas demonstrativas:

- Usuário: afiliado1
- Usuário: afiliado2
- Senha: GarimpoDemo2026

O ambiente demonstrativo utiliza dados fictícios,
sessões temporárias e respostas simuladas de IA,
sem acesso aos dados reais da produção.

## Funcionalidades

- Pesquisa de produtos pela API da Shopee.
- Filtros por preço, comissão, vendas e avaliação.
- Ranking de oportunidades.
- Organização da fila de produtos.
- Registro de produtos publicados.
- Prevenção de publicações duplicadas por afiliado.
- Histórico de preços e comissões.
- Acompanhamento de vendas totais e avaliações dos anúncios.
- Comparação de indicadores ao longo do tempo.
- Análise de compatibilidade entre anúncios com IA.
- Geração de sugestões de conteúdo com IA.
- Coleta e monitoramento automatizados.
- Autenticação e controle de acesso.
- Separação de registros individuais por afiliado.
- Painel administrativo.

## Tecnologias utilizadas

| Tecnologia | Aplicação |
| --- | --- |
| Python | Backend e automações |
| FastAPI | API HTTP da aplicação |
| SQLite | Persistência e consulta de dados |
| SQL | Consultas, filtros e relacionamentos |
| GraphQL | Integração com a Shopee |
| REST | Comunicação HTTP e integração com Gemini |
| Google Gemini | Análise de anúncios e sugestões de conteúdo |
| HTML, CSS e JavaScript | Interface web |
| Linux | Ambiente de execução |
| systemd | Agendamento e gerenciamento de serviços |
| Caddy | Proxy reverso e HTTPS |
| Git e GitHub | Versionamento de código |

## Arquitetura

    Interface Web
          |
       FastAPI
          |
    Regras de Negócio
      /     |      \
    SQLite Shopee Gemini

A aplicação utiliza uma arquitetura modular,
separando interface, rotas, regras de negócio
e persistência de dados.

## Estrutura do projeto

    garimpo-certo/
    ├── api/
    ├── db/
    ├── services/
    ├── web/
    ├── servidor.py
    ├── index.html
    ├── coletar_oportunidades.py
    ├── coletar_e_analisar_diario.py
    ├── responsaveis.py
    ├── requirements.txt
    └── README.md

## Inteligência artificial

A integração com Gemini auxilia na análise de
compatibilidade entre anúncios, considerando informações
como título, imagens disponíveis e características
identificáveis dos produtos.

O objetivo é ajudar o afiliado a identificar anúncios
que possam ser divulgados utilizando o mesmo conteúdo.

As respostas da IA são tratadas como recomendações,
não como garantias de equivalência entre produtos.

## Automação

A aplicação possui uma rotina de coleta diária,
configurada no ambiente de produção para as 09h,
no horário de Brasília.

O monitoramento acompanha indicadores dos produtos
publicados elegíveis, permitindo identificar mudanças
de preço, comissão, vendas totais e avaliação.

## Segurança e privacidade

O projeto incorpora medidas como:

- Autenticação por sessão.
- Controle de acesso por perfil.
- Separação de registros por afiliado.
- Proteção de senhas com scrypt.
- Proteção de identificadores CPF com HMAC-SHA256.
- Restrição de operações administrativas.
- Gerenciamento externo de credenciais.
- Controle de utilização para contas experimentais.
- Travas para operações concorrentes.
- Exclusão de arquivos sensíveis do versionamento.

Essas medidas não substituem uma auditoria completa
de segurança.

## Ambiente de execução

O projeto foi desenvolvido para Python em Linux.

A instalação das dependências utiliza:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

A execução completa depende da configuração dos bancos,
das credenciais externas, das variáveis de ambiente
e dos serviços de infraestrutura.

A instalação independente desta versão de portfólio
ainda não foi integralmente validada.

## Status do projeto

Beta funcional em ambiente controlado.

A aplicação possui um ambiente de produção e um
ambiente demonstrativo independente.

O cadastro público permanece desativado enquanto
são realizadas validações adicionais de segurança.

## Desenvolvimento e aprendizado

Este projeto foi desenvolvido como uma experiência
prática de aprendizado em Ciência de Dados,
desenvolvimento de software e inteligência artificial.

Durante o desenvolvimento, utilizei ferramentas de IA
como apoio à programação, investigação de erros,
implementação de funcionalidades e documentação.

Minha atuação envolve a identificação do problema,
definição dos requisitos, regras de negócio,
validação das funcionalidades, decisões de produto
e aprendizado progressivo dos conceitos técnicos.

## Autora

Camila Amaral

Estudante de Ciência de Dados — Unicesumar.

Interesses profissionais:

- Análise de dados.
- Engenharia de dados.
- Desenvolvimento de software.
- Inteligência artificial.
- Automação de processos.
- Integração de sistemas.

