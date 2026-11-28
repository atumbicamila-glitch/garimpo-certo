CREATE TABLE IF NOT EXISTS conferencias (
 loja TEXT NOT NULL, anuncio TEXT NOT NULL, vendas INTEGER CHECK(vendas >= 0),
 tem_video INTEGER CHECK(tem_video IN (0,1)), conferido_em TEXT,
 PRIMARY KEY(loja, anuncio)
);
CREATE TABLE IF NOT EXISTS publicacoes (
 sub_id TEXT PRIMARY KEY, loja TEXT NOT NULL, anuncio TEXT NOT NULL,
 link TEXT NOT NULL, preco_centavos INTEGER NOT NULL CHECK(preco_centavos > 0),
 publicado_em TEXT NOT NULL, score_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversoes (
 linha_id TEXT PRIMARY KEY, pedido_id TEXT NOT NULL, sub_id TEXT,
 loja TEXT, anuncio TEXT, unidades INTEGER NOT NULL CHECK(unidades > 0),
 comissao_centavos INTEGER NOT NULL, status TEXT NOT NULL,
 convertido_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS conversoes_sub ON conversoes(sub_id, convertido_em);
CREATE TABLE IF NOT EXISTS cliques (
 sub_id TEXT NOT NULL REFERENCES publicacoes(sub_id), inicio TEXT NOT NULL,
 fim TEXT NOT NULL, total INTEGER NOT NULL CHECK(total >= 0),
 PRIMARY KEY(sub_id, inicio, fim)
);
CREATE TABLE IF NOT EXISTS vendas_publicacao_manual (
 sub_id TEXT PRIMARY KEY REFERENCES publicacoes(sub_id),
 unidades INTEGER NOT NULL CHECK(unidades >= 0)
);

CREATE TABLE IF NOT EXISTS responsibles (
 id INTEGER PRIMARY KEY,
 name TEXT NOT NULL UNIQUE COLLATE NOCASE,
 level_label TEXT,
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1))
);


CREATE TABLE IF NOT EXISTS descartes_responsavel (
 responsavel INTEGER NOT NULL REFERENCES responsibles(id), loja TEXT NOT NULL,
 anuncio TEXT NOT NULL, descartado_em TEXT NOT NULL, restaurado_em TEXT,
 PRIMARY KEY(responsavel, loja, anuncio, descartado_em)
);
CREATE UNIQUE INDEX IF NOT EXISTS descarte_ativo
 ON descartes_responsavel(responsavel, loja, anuncio) WHERE restaurado_em IS NULL;
CREATE TABLE IF NOT EXISTS publicacao_responsavel (
 sub_id TEXT PRIMARY KEY REFERENCES publicacoes(sub_id),
 responsavel INTEGER NOT NULL REFERENCES responsibles(id)
);

CREATE TABLE IF NOT EXISTS contas (
 responsavel INTEGER PRIMARY KEY REFERENCES responsibles(id),
 email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 senha TEXT
);
CREATE TABLE IF NOT EXISTS acessos (
 digest TEXT PRIMARY KEY,
 responsavel INTEGER NOT NULL REFERENCES contas(responsavel),
 tipo TEXT NOT NULL CHECK(tipo IN ('convite', 'sessao')),
 expira INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS acessos_conta ON acessos(responsavel, tipo);

CREATE TABLE IF NOT EXISTS anuncios_ocultos (
 loja TEXT NOT NULL, anuncio TEXT NOT NULL,
 ocultado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY (loja, anuncio)
);
CREATE TABLE IF NOT EXISTS configuracoes (
 chave TEXT PRIMARY KEY, valor INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS administradores (
 responsavel INTEGER PRIMARY KEY REFERENCES responsibles(id),
 principal INTEGER NOT NULL DEFAULT 0 CHECK(principal IN (0,1))
);
INSERT OR IGNORE INTO responsibles (name)
SELECT nome FROM (
 SELECT 'Camila Amaral' AS nome UNION ALL SELECT 'Juan Carlos'
 UNION ALL SELECT 'Noelly Maia' UNION ALL SELECT 'Wesley Ferraz'
) WHERE NOT EXISTS (SELECT 1 FROM administradores WHERE principal=1);
INSERT OR IGNORE INTO administradores (responsavel, principal)
SELECT id, 1 FROM responsibles WHERE name='Camila Amaral'
 AND NOT EXISTS (SELECT 1 FROM administradores WHERE principal=1);

CREATE TABLE IF NOT EXISTS revisoes_semelhantes (
 responsavel INTEGER NOT NULL REFERENCES responsibles(id),
 loja TEXT NOT NULL, anuncio TEXT NOT NULL,
 loja_candidata TEXT NOT NULL, anuncio_candidato TEXT NOT NULL,
 serve INTEGER NOT NULL CHECK(serve IN (0,1)),
 referencia TEXT NOT NULL, candidato TEXT NOT NULL,
 revisado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(responsavel, loja, anuncio, loja_candidata, anuncio_candidato)
);

CREATE TABLE IF NOT EXISTS sugestoes_semelhantes (
 responsavel INTEGER NOT NULL REFERENCES responsibles(id),
 loja TEXT NOT NULL, anuncio TEXT NOT NULL,
 assinatura TEXT NOT NULL, resultado TEXT NOT NULL,
 gerado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(responsavel, loja, anuncio)
);
