create table if not exists public.users (
  user_id uuid primary key references auth.users (id) on delete cascade,
  email text not null unique,
  role text not null default 'customer'
);

alter table public.users enable row level security;
revoke all on table public.users from public, anon, authenticated;
grant select, insert, update on table public.users to service_role;

drop policy if exists "Service role can read user roles" on public.users;
create policy "Service role can read user roles"
  on public.users for select to service_role
  using (true);
