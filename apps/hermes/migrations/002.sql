create table producer_settings(singleton number(1) primary key check(singleton=1),producer_id varchar2(36) not null,dataset varchar2(53) not null);
create table export_identity(export_id varchar2(36) primary key references exports(id),producer_id varchar2(36) not null,dataset varchar2(53) not null,key_id varchar2(63) not null);

