<p align="center">
  <img src="web/garimpo-certo.svg" width="260" alt="Garimpo Certo">
</p>

<h1 align="center">Garimpo Certo</h1>

<p align="center">
  <strong>Escolha melhor. Divulgue certo.</strong>
</p>

<p align="center">
  Plataforma de inteligência de dados, automação e
  apoio à tomada de decisão para afiliados da Shopee.
</p>

![Status](https://img.shields.io/badge/Status-Beta%20funcional-brightgreen)
![Python](https://img.shields.io/badge/Python-3.14-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![SQLite](https://img.shields.io/badge/SQLite-Database-003B57)
![GraphQL](https://img.shields.io/badge/GraphQL-API-E10098)
![Gemini](https://img.shields.io/badge/Gemini-IA%20Aplicada-8E75B2)
![Linux](https://img.shields.io/badge/Linux-Infraestrutura-FCC624)

---

## Sobre o projeto

O Garimpo Certo nasceu da observação de um problema
real enfrentado por afiliados da Shopee: identificar
oportunidades comerciais em meio a milhares de anúncios,
variações de preço, comissões e indicadores de desempenho.

A pesquisa manual exige tempo e dificulta a comparação
entre produtos e o acompanhamento de mudanças relevantes.

A plataforma transforma dados comerciais em informações
estruturadas para apoiar decisões, combinando integração
de sistemas, automação, análise de dados e inteligência
artificial.

## Problema, solução e valor de negócio

| Problema | Solução proposta |
| --- | --- |
| Pesquisa manual de produtos | Coleta e pesquisa via API |
| Dificuldade de priorização | Ranking de oportunidades |
| Oscilações de preço e comissão | Monitoramento temporal |
| Registros duplicados | Controle individual de publicações |
| Reaproveitamento de vídeos | Análise de compatibilidade com IA |
| Informações dispersas | Centralização em uma plataforma |

### Benefícios esperados

- Redução do tempo dedicado à pesquisa de produtos.
- Maior organização das decisões de divulgação.
- Identificação de mudanças nos indicadores comerciais.
- Apoio ao reaproveitamento de conteúdo.
- Decisões orientadas por dados.

Esses benefícios representam objetivos do projeto,
ainda sem mensuração formal de impacto comercial.

---

## Demonstração ao vivo

**[Acessar Garimpo Certo](https://demo.garimpocerto.tech)**

| Perfil | Usuário | Senha |
| --- | --- | --- |
| Afiliado 1 | afiliado1 | GarimpoDemo2026 |
| Afiliado 2 | afiliado2 | GarimpoDemo2026 |

> Ambiente demonstrativo separado da aplicação principal,
> com dados fictícios, imagens ilustrativas, sessões
> temporárias e respostas simuladas de inteligência artificial.

As credenciais acima são exclusivamente demonstrativas
e destinadas ao acesso público.

---

## Visão geral da interface

Capturas do ambiente demonstrativo, com dados fictícios e análises simuladas.

### Pesquisa de produtos

![Pesquisa de produtos](docs/images/pesquisa.png)

### Resultados e indicadores comerciais

![Resultados e indicadores comerciais](docs/images/resultados.png)

### Ranking de oportunidades

![Ranking de oportunidades](docs/images/ranking.png)

### Análise de compatibilidade simulada

![Análise de compatibilidade simulada](docs/images/compatibilidade.png)

### Monitoramento temporal de indicadores

![Monitoramento temporal de indicadores](docs/images/historico.png)

### Registro de publicação

![Registro de publicação](docs/images/publicacao.png)

---

## Principais funcionalidades

### Descoberta de oportunidades

- Pesquisa de produtos pela API GraphQL da Shopee.
- Filtros combinados por preço, comissão, vendas e avaliação.
- Ranking baseado em critérios comerciais.
- Organização da fila de oportunidades.
- Registro de produtos descartados e publicados.

O ranking apoia a seleção de produtos, sem representar
uma previsão comprovada de conversão.

### Monitoramento e análise de dados

- Histórico de preços e comissões.
- Acompanhamento das vendas totais dos anúncios.
- Histórico de avaliações.
- Registro de indicadores associados à publicação.
- Comparação da evolução dos produtos ao longo do tempo.
- Identificação de variações relevantes.

As vendas totais do anúncio não equivalem às vendas
atribuídas individualmente ao afiliado.

### Inteligência artificial aplicada

Integração com Google Gemini para:

- Análise de compatibilidade entre anúncios.
- Comparação de títulos e imagens disponíveis.
- Identificação de diferenças relevantes entre produtos.
- Sugestões de abordagem para divulgação.
- Geração de ideias de conteúdo.

As análises são apresentadas como classificações e
justificativas para apoiar a decisão do afiliado.

### Automação

- Coleta automatizada de oportunidades.
- Monitoramento de produtos publicados elegíveis.
- Atualização de indicadores comerciais.
- Agendamento diário às 09h, horário de Brasília.
- Tratamento de falhas nas integrações.
- Travas para evitar determinadas execuções concorrentes.

### Operação multiusuário

- Autenticação por sessão.
- Controle de acesso por perfil.
- Separação de registros individuais por afiliado.
- Prevenção de registros duplicados de publicação.
- Limites de utilização para contas experimentais.
- Painel administrativo.

---

## Arquitetura e fluxo de dados

```mermaid
flowchart TD
    UI["Interface Web - HTML, CSS e JS"]
    Caddy["Caddy - Proxy reverso"]
    API["FastAPI - Backend Python"]
    DB[("SQLite - Persistencia de dados")]
    Shopee["Shopee Affiliate API - GraphQL"]
    Gemini["Google Gemini API - REST"]
    Timer["systemd Timer - 09h Brasilia"]
    Jobs["Scripts Python - Coleta e monitoramento"]

    UI <-->|HTTPS| Caddy
    Caddy <--> API
    API <--> DB
    API <--> Shopee
    API <--> Gemini
    Timer --> Jobs
    Jobs --> Shopee
    Jobs --> DB
```

A arquitetura separa interface, rotas HTTP,
regras de negócio, persistência e integrações externas.

## Decisões de engenharia

### Banco de dados SQLite

Escolhido pela simplicidade de implantação e pela
adequação ao estágio atual do projeto.

Permite persistência local, consultas SQL,
relacionamentos e armazenamento de históricos.

### Separação entre coleta e decisão

A automação atualiza indicadores comerciais, enquanto
as regras de negócio organizam as oportunidades e
controlam os registros individuais de publicação.

### IA como ferramenta de apoio

A inteligência artificial complementa os dados
estruturados, auxiliando na comparação de anúncios.

A decisão final permanece com o afiliado, pois
informações incompletas podem gerar análises imprecisas.

### Controle de consumo das integrações

A aplicação utiliza limites de uso, armazenamento
de análises e processamento direcionado para reduzir
consultas desnecessárias aos serviços externos.

### Ambiente demonstrativo separado

A demonstração permite apresentar a experiência
de utilização sem disponibilizar os dados reais
dos afiliados ou as credenciais de produção.

---

## Stack tecnológica

| Tecnologia | Aplicação |
| --- | --- |
| Python | Backend, regras de negócio e automação |
| FastAPI | Rotas e comunicação HTTP |
| Uvicorn | Servidor da aplicação |
| SQLite | Persistência de dados |
| SQL | Consultas e manipulação de registros |
| GraphQL | Integração com a Shopee |
| REST | Integração com Google Gemini |
| HTML | Estrutura da interface |
| CSS | Estilização e responsividade |
| JavaScript | Interatividade e consumo da API |
| Linux | Ambiente de execução |
| systemd | Serviços e agendamento |
| Caddy | Proxy reverso e HTTPS |
| Git | Controle de versões |
| GitHub | Hospedagem do código e documentação |

---

## Estrutura do projeto

```text
garimpo-certo/
├── api/
│   ├── http.py
│   └── motor.py
├── db/
│   ├── motor.py
│   └── motor.sql
├── services/
│   ├── acesso.py
│   ├── conversoes.py
│   ├── email.py
│   ├── ia_alertas.py
│   ├── limites.py
│   ├── lote_semelhantes.py
│   ├── monitoramento.py
│   ├── oportunidades.py
│   ├── protecao.py
│   └── semelhantes.py
├── web/
│   ├── publico/
│   ├── acesso.html
│   ├── acesso.js
│   └── motor.js
├── coletar_oportunidades.py
├── coletar_e_analisar_diario.py
├── responsaveis.py
├── servidor.py
├── index.html
├── requirements.txt
├── .gitignore
└── README.md
```

- api: rotas HTTP e operações da aplicação.
- db: persistência e estrutura do banco de dados.
- services: regras de negócio e serviços especializados.
- web: interface, scripts e recursos visuais.
- servidor.py: ponto de entrada da aplicação.
- coletar_e_analisar_diario.py: rotina automatizada.

---

## Segurança e privacidade

O projeto incorpora medidas de proteção como:

- Hash de senhas utilizando scrypt.
- Pseudonimização de CPF utilizando HMAC-SHA256.
- Controle de acesso baseado em sessão.
- Restrições de operações administrativas.
- Separação de registros individuais.
- Limites de utilização.
- Credenciais externas ao código-fonte.
- Exclusão de bancos de dados e arquivos sensíveis
  do controle de versões.

Essas medidas não representam certificação de segurança
ou garantia de conformidade integral com a LGPD.

---

## Ambiente de execução

O projeto utiliza Python em ambiente Linux.

Versão do Python identificada na VPS: 3.14.4.

Dependências declaradas:

- FastAPI >= 0.115 e inferior a 1.
- Uvicorn >= 0.34 e inferior a 1.

### Instalação das dependências

```bash
git clone https://github.com/atumbicamila-glitch/garimpo-certo.git
cd garimpo-certo
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Configurações da aplicação

| Configuração | Finalidade |
| --- | --- |
| GARIMPO_BANCO | Banco utilizado pela rotina diária |
| GARIMPO_LOCK | Caminho da trava de automação |
| GARIMPO_CADASTRO_PUBLICO | Controle do cadastro público |
| GARIMPO_LOTE_SEMELHANTES | Controle do processamento em lote |
| GARIMPO_ORIGEM_PUBLICA | Origem pública autorizada |
| GEMINI_API_KEY | Autenticação da integração Gemini |

As credenciais da Shopee são mantidas externamente em:

```text
~/.config/garimpo/shopee.json
```

A chave utilizada na proteção de CPF também é
armazenada em arquivo externo ao versionamento.

### Inicialização do servidor

Após a configuração dos bancos e das dependências
necessárias, o ponto de entrada da aplicação é:

```bash
python3 servidor.py --porta 8080
```

O servidor utiliza o endereço local 127.0.0.1.

> A instalação independente desta versão de portfólio
> ainda não foi integralmente validada. A execução completa
> depende das configurações, bancos e integrações externas.
> O ambiente demonstrativo hospedado utiliza uma
> implementação separada.

---

## Status e próximos passos

Beta funcional em ambiente controlado.

- [x] Integração com API da Shopee
- [x] Persistência em SQLite
- [x] Ranking de oportunidades
- [x] Histórico de indicadores
- [x] Integração com inteligência artificial
- [x] Automação diária configurada
- [x] Ambiente demonstrativo
- [x] Versionamento e documentação
- [ ] Validação da instalação independente
- [ ] Ampliação dos testes automatizados
- [ ] Auditoria complementar de segurança
- [ ] Mensuração dos resultados comerciais

O cadastro público da aplicação principal permanece
desativado durante as validações adicionais.

---

## Desenvolvimento e aprendizado

O Garimpo Certo foi desenvolvido como uma experiência
prática de aprendizado em Ciência de Dados,
desenvolvimento de software e inteligência artificial.

Ferramentas de IA foram utilizadas como apoio técnico
na implementação de código, investigação de erros,
configuração de infraestrutura e documentação.

Minha participação envolve:

- Identificação do problema de negócio.
- Concepção do produto.
- Definição e evolução dos requisitos.
- Definição de regras de negócio.
- Decisões sobre funcionalidades e indicadores.
- Validação funcional.
- Investigação de problemas.
- Aprendizado progressivo dos conceitos técnicos.

O projeto representa minha evolução na aplicação
da tecnologia para resolver problemas reais.

## Autora

**Camila Amaral**

Estudante de Ciência de Dados - Unicesumar.

Áreas de interesse:

- Engenharia de Dados.
- Análise de Dados.
- Desenvolvimento Backend.
- Inteligência Artificial Aplicada.
- Automação de Processos.
- Integração de Sistemas.

---

<p align="center">
  <strong>Garimpo Certo - Dados que orientam decisões.</strong>
</p>
