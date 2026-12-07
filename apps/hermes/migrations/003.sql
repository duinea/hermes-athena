create table source_sites(source_id varchar2(36) primary key references sources(id),site_url varchar2(2048 byte) not null unique);
