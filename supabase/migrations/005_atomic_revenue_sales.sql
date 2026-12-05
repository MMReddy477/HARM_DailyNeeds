create or replace function public.harm_create_sale_transaction(
  p_transaction jsonb
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_transaction jsonb := p_transaction;
  v_existing jsonb;
  v_saved jsonb;
  v_product jsonb;
  v_transaction_id text;
  v_product_id text;
  v_qty integer;
  v_stock integer;
  v_cost numeric;
  v_now timestamptz := now();
begin
  v_transaction_id := coalesce(v_transaction ->> 'id', '');
  v_product_id := coalesce(v_transaction ->> 'product_id', '');
  v_qty := coalesce((v_transaction ->> 'quantity')::integer, 0);

  if v_transaction_id = '' or v_product_id = '' or v_qty < 1 then
    raise exception using errcode = '22023', message = 'sale requires an id, product, and positive quantity';
  end if;

  select document.data into v_existing
  from public.harm_documents as document
  where document.collection_name = 'transactions'
    and document.document_id = v_transaction_id;
  if found then
    return v_existing;
  end if;

  select document.data into v_product
  from public.harm_documents as document
  where document.collection_name = 'products'
    and document.document_id = v_product_id
  for update;
  if not found then
    raise exception using errcode = '22023', message = 'product not found';
  end if;

  select document.data into v_existing
  from public.harm_documents as document
  where document.collection_name = 'transactions'
    and document.document_id = v_transaction_id;
  if found then
    return v_existing;
  end if;

  v_stock := coalesce((v_product ->> 'stock')::integer, 0);
  if v_stock < v_qty then
    raise exception using
      errcode = '22023',
      message = format('insufficient stock: only %s left', v_stock);
  end if;

  v_cost := round(coalesce((v_product ->> 'cost_price')::numeric, 0) * v_qty, 2);
  v_transaction := v_transaction || jsonb_build_object(
    'type', 'sale',
    'product_name', coalesce(v_product ->> 'name', ''),
    'category', coalesce(v_product ->> 'category', ''),
    'cost', v_cost
  );

  insert into public.harm_documents (collection_name, document_id, data)
  values ('transactions', v_transaction_id, v_transaction - '_id')
  on conflict (collection_name, document_id) do nothing
  returning data into v_saved;

  if not found then
    select document.data into v_existing
    from public.harm_documents as document
    where document.collection_name = 'transactions'
      and document.document_id = v_transaction_id;
    return v_existing;
  end if;

  update public.harm_documents as document
  set data = jsonb_set(
    jsonb_set(
      document.data,
      '{stock}',
      to_jsonb(v_stock - v_qty),
      true
    ),
    '{updated_at}',
    to_jsonb(v_now),
    true
  ),
  migrated_at = v_now
  where document.collection_name = 'products'
    and document.document_id = v_product_id;

  return v_saved;
end;
$$;

revoke all on function public.harm_create_sale_transaction(jsonb) from public, anon, authenticated;
grant execute on function public.harm_create_sale_transaction(jsonb) to service_role;
