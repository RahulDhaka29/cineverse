-- CINEVERSE Studio Plus: run once in SQL Editor in a NEW, dedicated Supabase project.
-- Re-running this file preserves accounts. It DOES NOT import local profiles.
begin;
create schema if not exists cineverse_private;
revoke all on schema cineverse_private from public, anon, authenticated;
grant usage on schema cineverse_private to service_role;

create table if not exists cineverse_private.accounts(
 id bigint generated always as identity primary key,
 username text not null check(username ~ '^[a-zA-Z0-9_]{3,32}$'),
 pass_hash text not null check(pass_hash like '$argon2id$%'),
 created_at timestamptz not null default now(),
 last_sign_in timestamptz not null default now(),
 sign_ins bigint not null default 1,
 picks jsonb not null default '[]'::jsonb check(jsonb_typeof(picks)='array' and jsonb_array_length(picks)<=1100),
 picks_revision bigint not null default 0,
 extras jsonb not null default '[]'::jsonb check(jsonb_typeof(extras)='array' and jsonb_array_length(extras)<=2000),
 extras_revision bigint not null default 0
);
create unique index if not exists cv_username on cineverse_private.accounts(lower(username));
create table if not exists cineverse_private.sessions(
 digest text primary key check(digest ~ '^[0-9a-f]{64}$'),
 account_id bigint not null references cineverse_private.accounts on delete cascade,
 issued_at timestamptz not null default now(),
 expires_at timestamptz not null default (now()+interval '14 days')
);
create index if not exists cv_account_sessions on cineverse_private.sessions(account_id);
create index if not exists cv_expiry on cineverse_private.sessions(expires_at);
create table if not exists cineverse_private.throttles(
 bucket text primary key, attempts integer not null, until_at timestamptz not null
);
alter table cineverse_private.accounts enable row level security;
alter table cineverse_private.sessions enable row level security;
alter table cineverse_private.throttles enable row level security;
revoke all on all tables in schema cineverse_private from public,anon,authenticated;
grant select,insert,update,delete on all tables in schema cineverse_private to service_role;
grant usage,select on all sequences in schema cineverse_private to service_role;

-- Only the Flask server invokes this function. Never expose the private schema.
create or replace function public.cineverse_v1(op text, payload jsonb)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
 a cineverse_private.accounts%rowtype;
 h text := payload->>'digest';
 u text := payload->>'name';
 attempt_count integer;
 bucket_key text;
begin
 if op='ping' then
    perform 1 from cineverse_private.accounts limit 1;
    return jsonb_build_object('protocol',1);
 end if;
 if op='attempt' then
   delete from cineverse_private.throttles where until_at<=now();
   delete from cineverse_private.sessions where expires_at<=now();
   foreach bucket_key in array array['all', 'name:'|| (payload->>'name_key')]
   loop
     insert into cineverse_private.throttles as t(bucket,attempts,until_at)
     values (bucket_key,1,now()+interval '1 minute')
     on conflict(bucket) do update set
       attempts=case when t.until_at<=now() then 1 else t.attempts+1 end,
       until_at=case when t.until_at<=now() then now()+interval '1 minute' else t.until_at end
     returning attempts into attempt_count;
     if attempt_count > (case when bucket_key='all' then 90 else 10 end) then
         return '{"error":"slow"}';
     end if;
   end loop;
   if payload->>'action'='login' then
       select * into a from cineverse_private.accounts where lower(username)=lower(u);
       return jsonb_build_object('hash',a.pass_hash);
   end if;
   return '{}'::jsonb;
 end if;

 if op='register' or op='login' then
   if op='register' then
     insert into cineverse_private.accounts(username,pass_hash) values(u,payload->>'hash')
        on conflict do nothing returning * into a;
     if not found then return '{"error":"taken"}'; end if;
   else
     -- The password was verified by Flask against this exact stored hash.
     update cineverse_private.accounts set last_sign_in=now(),sign_ins=sign_ins+1
       where lower(username)=lower(u) and pass_hash=payload->>'hash' returning * into a;
     if not found then return '{"error":"invalid"}'; end if;
   end if;
   delete from cineverse_private.sessions where digest=payload->>'old';
   insert into cineverse_private.sessions(digest,account_id) values(h,a.id);
   delete from cineverse_private.sessions where account_id=a.id and digest in (
        select digest from cineverse_private.sessions where account_id=a.id
        order by issued_at desc,digest offset 8);
 elsif op='logout' then
   delete from cineverse_private.sessions where digest=h;
   return '{}'::jsonb;
 else
   -- The server, never the caller's username, determines whose row is used.
   select ac.* into a from cineverse_private.accounts ac join cineverse_private.sessions se
     on ac.id=se.account_id where se.digest=h and se.expires_at>now();
   if not found then return '{"error":"expired"}'; end if;
   if op='save' then
     update cineverse_private.accounts set picks=payload->'rows',picks_revision=picks_revision+1
       where id=a.id and username=u and picks_revision=(payload->>'revision')::bigint returning * into a;
     if not found then return '{"error":"conflict"}'; end if;
   elsif op='save_extras' then
     update cineverse_private.accounts set extras=payload->'rows',extras_revision=extras_revision+1
       where id=a.id and username=u and extras_revision=(payload->>'revision')::bigint returning * into a;
     if not found then return '{"error":"conflict"}'; end if;
   elsif op='remove_probe' and u ~ '^cvqa_[0-9a-f]{20}$' and a.username=u then
     delete from cineverse_private.accounts where id=a.id and username=u;
     return '{"deleted":true}';
   elsif op not in ('read','extras') then
     return '{"error":"invalid"}';
   end if;
 end if;
 if op in ('extras','save_extras') then
   return jsonb_build_object('user',a.username,'rev',a.extras_revision,'entries',a.extras);
 end if;
 return jsonb_build_object('user',a.username,'revision',a.picks_revision,'films',a.picks);
end;
$$;
revoke all on function public.cineverse_v1(text,jsonb) from public,anon,authenticated;
grant execute on function public.cineverse_v1(text,jsonb) to service_role;
notify pgrst,'reload schema';
commit;

-- This should return a single JSON object indicating protocol 1.
select public.cineverse_v1('ping','{}'::jsonb) as cineverse_ready;
