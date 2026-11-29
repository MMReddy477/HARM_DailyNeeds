create table if not exists public.harm_documents (
  collection_name text not null,
  document_id text,
  data jsonb not null default '{}'::jsonb,
  mongo_id text,
  migrated_at timestamptz not null default timezone('utc', now()),
  primary key (collection_name, document_id),
  unique (collection_name, mongo_id)
);

create index if not exists harm_documents_collection_idx
  on public.harm_documents (collection_name);

create index if not exists harm_documents_data_gin_idx
  on public.harm_documents using gin (data jsonb_path_ops);

alter table public.harm_documents enable row level security;

revoke all on public.harm_documents from anon, authenticated;
