create table entity_matches(id varchar2(36) primary key,entity_id varchar2(36) not null references entities(id),reference_id varchar2(36) references reference_records(id),reason varchar2(1000 char) not null,actor varchar2(120) not null,created_at timestamp with local time zone default systimestamp);
create index entity_matches_latest on entity_matches(entity_id,created_at);
create table claim_amounts(claim_id varchar2(36) primary key references claims(id),amount number(38,8) not null,currency varchar2(3),vat varchar2(10));

