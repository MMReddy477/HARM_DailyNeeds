-- Additive integrity/performance guards for the existing document store.
-- Apply after 001–005. Existing records are neither deleted nor rewritten.
begin;

-- Abort if legacy invoice numbers collide; resolve by an audited correction,
-- never by deleting financial records or silently renumbering this migration.
do $$
begin
  if exists (
    select data ->> 'number' from public.harm_documents
    where collection_name = 'bills' and coalesce(data ->> 'number', '') <> ''
    group by data ->> 'number' having count(*) > 1
  ) then
    raise exception 'Duplicate legacy invoice numbers require review before applying migration 006';
  end if;
end;
$$;

create unique index if not exists harm_invoice_number_unique
  on public.harm_documents ((data ->> 'number'))
  where collection_name = 'bills' and coalesce(data ->> 'number', '') <> '';
create unique index if not exists harm_invoice_idempotency_unique
  on public.harm_documents ((data ->> 'idempotency_key'))
  where collection_name = 'bills' and coalesce(data ->> 'idempotency_key', '') <> '';
create index if not exists harm_activity_date_idx
  on public.harm_documents (collection_name, (data ->> 'recorded_date'));
create index if not exists harm_expense_date_idx
  on public.harm_documents ((data ->> 'occurred_on')) where collection_name = 'expenses';
create index if not exists harm_product_activity_idx
  on public.harm_documents (collection_name, (data ->> 'product_id'), (data ->> 'recorded_date'));
create index if not exists harm_status_idx
  on public.harm_documents (collection_name, (data ->> 'status'));

-- Client access remains denied. Every financial API enforces owner access.
alter table public.harm_documents enable row level security;
revoke all on public.harm_documents from public, anon, authenticated;
grant select, insert, update, delete on public.harm_documents to service_role;
commit;
