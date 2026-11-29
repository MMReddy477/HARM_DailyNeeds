create table if not exists public.harm_documents (
  collection_name text not null,
  document_id text not null,
  data jsonb not null default '{}'::jsonb,
  migrated_at timestamptz not null default timezone('utc', now()),
  primary key (collection_name, document_id)
);

create index if not exists harm_documents_collection_idx
  on public.harm_documents (collection_name);

create index if not exists harm_documents_data_gin_idx
  on public.harm_documents using gin (data jsonb_path_ops);

create unique index if not exists harm_documents_customer_phone_idx
  on public.harm_documents ((data ->> 'phone'))
  where collection_name = 'customers';

create unique index if not exists harm_documents_milk_day_idx
  on public.harm_documents ((data ->> 'date'), (data ->> 'subscription_id'))
  where collection_name = 'milk_days';

alter table public.harm_documents enable row level security;
revoke all on public.harm_documents from anon, authenticated;
grant all on public.harm_documents to service_role;

create or replace function public.harm_update_document(
  p_collection_name text,
  p_document_id text,
  p_update jsonb
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_data jsonb;
  v_entry record;
  v_item jsonb;
  v_array jsonb;
  v_value jsonb;
begin
  select d.data into v_data
  from public.harm_documents as d
  where d.collection_name = p_collection_name
    and d.document_id = p_document_id
  for update;

  if not found then
    return null;
  end if;

  for v_entry in
    select key, value from jsonb_each(coalesce(p_update -> '$set', '{}'::jsonb))
  loop
    v_data := jsonb_set(v_data, string_to_array(v_entry.key, '.'), v_entry.value, true);
  end loop;

  for v_entry in
    select key, value from jsonb_each(coalesce(p_update -> '$inc', '{}'::jsonb))
  loop
    v_value := coalesce(v_data #> string_to_array(v_entry.key, '.'), '0'::jsonb);
    v_data := jsonb_set(
      v_data,
      string_to_array(v_entry.key, '.'),
      to_jsonb(coalesce(nullif(v_value #>> '{}', '')::numeric, 0) + (v_entry.value #>> '{}')::numeric),
      true
    );
  end loop;

  for v_entry in
    select key, value from jsonb_each(coalesce(p_update -> '$addToSet', '{}'::jsonb))
  loop
    v_array := v_data #> string_to_array(v_entry.key, '.');
    if jsonb_typeof(v_array) is distinct from 'array' then
      v_array := '[]'::jsonb;
    end if;
    if jsonb_typeof(v_entry.value) = 'object' and v_entry.value ? '$each' then
      for v_item in select value from jsonb_array_elements(v_entry.value -> '$each')
      loop
        if not (v_array @> jsonb_build_array(v_item)) then
          v_array := v_array || jsonb_build_array(v_item);
        end if;
      end loop;
    elsif not (v_array @> jsonb_build_array(v_entry.value)) then
      v_array := v_array || jsonb_build_array(v_entry.value);
    end if;
    v_data := jsonb_set(v_data, string_to_array(v_entry.key, '.'), v_array, true);
  end loop;

  for v_entry in
    select key, value from jsonb_each(coalesce(p_update -> '$pull', '{}'::jsonb))
  loop
    v_array := v_data #> string_to_array(v_entry.key, '.');
    if jsonb_typeof(v_array) = 'array' then
      select coalesce(jsonb_agg(value), '[]'::jsonb) into v_array
      from jsonb_array_elements(v_array) as element(value)
      where value <> v_entry.value;
      v_data := jsonb_set(v_data, string_to_array(v_entry.key, '.'), v_array, true);
    end if;
  end loop;

  update public.harm_documents
  set data = v_data,
      migrated_at = timezone('utc', now())
  where collection_name = p_collection_name
    and document_id = p_document_id;
  return v_data;
end;
$$;

revoke all on function public.harm_update_document(text, text, jsonb) from public, anon, authenticated;
grant execute on function public.harm_update_document(text, text, jsonb) to service_role;

create table if not exists public.profiles (
  user_id uuid primary key references auth.users (id) on delete cascade,
  email text not null,
  role text not null default 'customer'
    check (role in ('customer', 'staff', 'owner')),
  created_at timestamptz not null default timezone('utc', now()),
  updated_at timestamptz not null default timezone('utc', now())
);

alter table public.profiles enable row level security;
revoke all on public.profiles from anon;
grant select on public.profiles to authenticated;
grant all on public.profiles to service_role;

create policy "Users can read their own profile"
  on public.profiles for select to authenticated
  using (user_id = (select auth.uid()));

create policy "Owners can read all profiles"
  on public.profiles for select to authenticated
  using ((auth.jwt() -> 'app_metadata' ->> 'role') = 'owner');

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (user_id, email, role)
  values (
    new.id,
    coalesce(new.email, ''),
    coalesce(new.raw_app_meta_data ->> 'role', 'customer')
  )
  on conflict (user_id) do update
  set email = excluded.email,
      role = excluded.role,
      updated_at = timezone('utc', now());
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert or update of email, raw_app_meta_data on auth.users
  for each row execute function public.handle_new_auth_user();

insert into storage.buckets (id, name, public)
values ('harm-daily-needs', 'harm-daily-needs', false)
on conflict (id) do update set public = false;
