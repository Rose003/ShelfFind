from rest_framework.views import exception_handler as drf_handler


def exception_handler(exc, context):
    """Give every API error a single human-readable `error` string (plus field details when present)."""
    response = drf_handler(exc, context)
    if response is None:
        return None
    data = response.data
    if isinstance(data, dict) and "error" not in data:
        if "detail" in data:
            message = str(data["detail"])
        else:
            parts = []
            for field, msgs in data.items():
                msgs = msgs if isinstance(msgs, list) else [msgs]
                label = "" if field == "non_field_errors" else f"{field.replace('_', ' ').capitalize()}: "
                parts.append(label + " ".join(str(m) for m in msgs))
            message = " ".join(parts)
        response.data = {"error": message, "fields": data if "detail" not in data else None}
    return response
