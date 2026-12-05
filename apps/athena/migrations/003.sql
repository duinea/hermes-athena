create table document_origins(producer_id varchar2(36),article_id varchar2(36),dataset varchar2(53) not null,source_id varchar2(36) not null,canonical_hash varchar2(64) not null,primary key(producer_id,article_id));

