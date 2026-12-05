create table sources(id varchar2(36) primary key,name varchar2(200 char) not null,domains clob not null,rss_url varchar2(2048),kind varchar2(40),interval_minutes number(8) not null,active number(1) not null,next_poll timestamp with local time zone default systimestamp,last_result varchar2(200));
create table domain_slots(host varchar2(253) primary key,next_fetch timestamp with local time zone);
create table articles(id varchar2(36) primary key,source_id varchar2(36) references sources(id),canonical_hash varchar2(64) not null,unique(source_id,canonical_hash));
create table revisions(id varchar2(36) primary key,article_id varchar2(36) references articles(id),text_hash varchar2(64) not null,body clob not null,collected_at timestamp with local time zone not null,unique(article_id,text_hash));
create index rev_content on revisions(text_hash);
create table exports(id varchar2(36) primary key,state varchar2(20) not null,created_at timestamp with local time zone default systimestamp,source_snapshot clob);
create table outbox(revision_id varchar2(36) primary key references revisions(id),export_id varchar2(36) references exports(id));
create index outbox_export on outbox(export_id,revision_id);
