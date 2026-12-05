create table app_users(username varchar2(120) primary key,user_role varchar2(12) not null,salt varchar2(32) not null,verifier varchar2(128) not null);
create table audit_log(id varchar2(36) primary key,actor varchar2(120) not null,action varchar2(80) not null,target varchar2(500),created_at timestamp with local time zone default systimestamp not null);
create table jobs(id varchar2(36) primary key,kind varchar2(24) not null,payload clob not null,dedupe_key varchar2(190) unique,state varchar2(12) not null,attempts number(4) not null,owner_token varchar2(36),lease_until timestamp with local time zone,available_at timestamp with local time zone default systimestamp,created_at timestamp with local time zone default systimestamp,finished_at timestamp with local time zone,error_code varchar2(100));
create index jobs_schedule on jobs(state,available_at);
create table job_attempts(id varchar2(36) primary key,job_id varchar2(36) not null references jobs(id),started_at timestamp with local time zone default systimestamp not null,ended_at timestamp with local time zone,outcome varchar2(100));
create index job_attempt_history on job_attempts(job_id,started_at);
