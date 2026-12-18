# Title: example – a new order gets status accepted and one notification
# ADR: ADR-000
# Since: next
# Mode: any

# What the check catches:
# - status other than accepted – the handler skipped validation;
# - zero or two notifications – the sender lost or duplicated the message.

since="$(utc_now)" || stop "database time not read."
order_id="$(create_order)" || stop "order not created – cause above."      # TODO: project helper
status="$(psql_value "SELECT status FROM app.orders WHERE id = '${order_id}'")" \
    || stop "order ${order_id} not read – cause above."
[[ "$status" == accepted ]] || stop "order ${order_id}: status ${status}, expected accepted."
sent="$(psql_value "SELECT count(*) FROM app.notifications
                     WHERE order_id = '${order_id}' AND created_at >= '${since}'")" \
    || stop "notifications not read – cause above."
[[ "$sent" == 1 ]] || stop "order ${order_id}: notifications ${sent}, expected 1."
echo "  order ${order_id}: accepted, one notification"
