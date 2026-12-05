create or replace function public.harm_create_bill(
  p_bill jsonb,
  p_tax_percent numeric
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_bill jsonb := p_bill;
  v_item jsonb;
  v_product jsonb;
  v_entry record;
  v_lock record;
  v_lines jsonb := '[]'::jsonb;
  v_subtotal numeric := 0;
  v_cost numeric := 0;
  v_line_price numeric;
  v_line_cost numeric;
  v_line_amount numeric;
  v_tax numeric;
  v_qty integer;
  v_stock integer;
  v_index bigint;
  v_now timestamptz := now();
  v_transaction_id text;
  v_customer_phone text;
  v_customer_name text;
  v_earned_points integer := 0;
  v_customer jsonb;
begin
  if jsonb_typeof(v_bill -> 'items') is distinct from 'array'
     or jsonb_array_length(v_bill -> 'items') = 0 then
    raise exception using errcode = '22023', message = 'bill must contain at least one line';
  end if;

  for v_lock in
    select distinct entry.value ->> 'product_id' as product_id
    from jsonb_array_elements(v_bill -> 'items') as entry(value)
    where coalesce(entry.value ->> 'product_id', '') <> ''
    order by product_id
  loop
    select document.data into v_product
    from public.harm_documents as document
    where document.collection_name = 'products'
      and document.document_id = v_lock.product_id
    for update;

    if not found then
      raise exception using errcode = '22023', message = 'product not found';
    end if;
  end loop;

  for v_entry in
    select entry.value, entry.ordinality
    from jsonb_array_elements(v_bill -> 'items') with ordinality as entry(value, ordinality)
    order by entry.ordinality
  loop
    v_item := v_entry.value;
    v_qty := (v_item ->> 'qty')::integer;
    if v_qty < 1 then
      raise exception using errcode = '22023', message = 'quantity must be positive';
    end if;

    if coalesce(v_item ->> 'product_id', '') <> '' then
      select document.data into v_product
      from public.harm_documents as document
      where document.collection_name = 'products'
        and document.document_id = v_item ->> 'product_id'
      for update;

      if not found then
        raise exception using errcode = '22023', message = 'product not found';
      end if;

      v_stock := coalesce((v_product ->> 'stock')::integer, 0);
      if v_stock < v_qty then
        raise exception using
          errcode = '22023',
          message = format('insufficient stock: only %s left', v_stock);
      end if;

      v_line_price := coalesce((v_product ->> 'price')::numeric, 0);
      v_line_cost := coalesce((v_product ->> 'cost_price')::numeric, 0);
      v_item := v_item || jsonb_build_object(
        'name', coalesce(v_product ->> 'name', ''),
        'price', v_line_price,
        'cost', v_line_cost
      );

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
        and document.document_id = v_item ->> 'product_id';
    else
      v_line_price := coalesce((v_item ->> 'price')::numeric, 0);
      v_line_cost := 0;
      if coalesce(v_item ->> 'service', '') = '' or v_line_price <= 0 then
        raise exception using errcode = '22023', message = 'service lines need a service and price';
      end if;
      v_item := v_item || jsonb_build_object('cost', 0);
    end if;

    v_line_amount := round(v_line_price * v_qty, 2);
    v_subtotal := v_subtotal + v_line_amount;
    v_cost := v_cost + round(v_line_cost * v_qty, 2);
    v_lines := v_lines || jsonb_build_array(v_item);

    v_index := v_entry.ordinality;
    v_transaction_id := (v_bill ->> 'id') || '-line-' || v_index::text;
    insert into public.harm_documents (collection_name, document_id, data)
    values (
      'transactions',
      v_transaction_id,
      jsonb_build_object(
        'id', v_transaction_id,
        'type', case
          when coalesce(v_item ->> 'product_id', '') <> '' then 'sale'
          else v_item ->> 'service'
        end,
        'amount', v_line_amount,
        'quantity', v_qty,
        'description', 'Bill ' || coalesce(v_bill ->> 'number', ''),
        'product_id', coalesce(v_item ->> 'product_id', ''),
        'product_name', case
          when coalesce(v_item ->> 'product_id', '') <> '' then coalesce(v_item ->> 'name', '')
          else ''
        end,
        'category', case
          when coalesce(v_item ->> 'product_id', '') <> '' then coalesce(v_product ->> 'category', '')
          else ''
        end,
        'cost', round(v_line_cost * v_qty, 2),
        'customer_name', coalesce(v_bill ->> 'customer_name', ''),
        'transfer_amount', 0,
        'bill_id', v_bill ->> 'id',
        'recorded_date', v_bill ->> 'recorded_date',
        'created_at', v_bill -> 'created_at'
      )
    );
  end loop;

  v_tax := round(v_subtotal * coalesce(p_tax_percent, 0) / 100, 2);
  v_bill := v_bill || jsonb_build_object(
    'items', v_lines,
    'subtotal', round(v_subtotal, 2),
    'tax', v_tax,
    'total', round(v_subtotal + v_tax, 2),
    'profit', round(v_subtotal - v_cost, 2),
    'points_earned', 0,
    'points_balance', 0
  );

  v_customer_phone := regexp_replace(coalesce(v_bill ->> 'customer_phone', ''), '[^0-9]', '', 'g');
  if length(v_customer_phone) = 10 then
    v_customer_phone := '91' || v_customer_phone;
  elsif length(v_customer_phone) = 11 and left(v_customer_phone, 1) = '0' then
    v_customer_phone := '91' || right(v_customer_phone, 10);
  end if;

  if length(v_customer_phone) = 12 then
    v_customer_name := btrim(coalesce(v_bill ->> 'customer_name', ''));
    v_earned_points := floor((v_subtotal + v_tax) / 100)::integer;
    insert into public.harm_documents (collection_name, document_id, data)
    values (
      'customers',
      v_customer_phone,
      jsonb_build_object(
        'phone', v_customer_phone,
        'name', v_customer_name,
        'points', v_earned_points,
        'total_spent', round(v_subtotal + v_tax, 2),
        'visits', 1,
        'last_visit', v_now
      )
    )
    on conflict (collection_name, document_id) do update
    set data = jsonb_set(
      jsonb_set(
        jsonb_set(
          jsonb_set(
            public.harm_documents.data,
            '{points}',
            to_jsonb(coalesce((public.harm_documents.data ->> 'points')::integer, 0) + v_earned_points),
            true
          ),
          '{total_spent}',
          to_jsonb(coalesce((public.harm_documents.data ->> 'total_spent')::numeric, 0) + round(v_subtotal + v_tax, 2)),
          true
        ),
        '{visits}',
        to_jsonb(coalesce((public.harm_documents.data ->> 'visits')::integer, 0) + 1),
        true
      ),
      '{last_visit}',
      to_jsonb(v_now),
      true
    ) || case
      when v_customer_name <> '' then jsonb_build_object('name', v_customer_name)
      else '{}'::jsonb
    end,
    migrated_at = v_now
    returning data into v_customer;

    v_bill := v_bill || jsonb_build_object(
      'points_earned', v_earned_points,
      'points_balance', coalesce((v_customer ->> 'points')::integer, 0)
    );
  end if;

  insert into public.harm_documents (collection_name, document_id, data)
  values ('bills', v_bill ->> 'id', v_bill - '_id');

  return v_bill;
end;
$$;

revoke all on function public.harm_create_bill(jsonb, numeric) from public, anon, authenticated;
grant execute on function public.harm_create_bill(jsonb, numeric) to service_role;
