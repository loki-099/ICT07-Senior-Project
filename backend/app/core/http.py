import json
from functools import wraps

from django.core.paginator import Paginator
from django.http import JsonResponse


class DomainError(Exception):
    def __init__(self, code, message, http_status=422, fields=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.fields = fields


def json_ok(data=None, status=200, meta=None):
    payload = {"ok": True, "data": data if data is not None else {}}
    if meta is not None:
        payload["meta"] = meta
    return JsonResponse(payload, status=status)


def json_error(code, message, status=400, fields=None, **extra):
    error = {"code": code, "message": message}
    if fields is not None:
        error["fields"] = fields
    payload = {"ok": False, "error": error}
    payload.update(extra)
    return JsonResponse(payload, status=status)


def parse_json(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise DomainError("malformed_json", "Malformed JSON body.", 400) from exc


def paginate(items, request, default=10, max_size=50):
    try:
        page = int(request.GET.get("page", 1))
        page_size = int(request.GET.get("page_size", default))
    except (TypeError, ValueError) as exc:
        raise DomainError(
            "invalid_pagination", "Invalid pagination parameters.", 400
        ) from exc
    page = max(page, 1)
    page_size = min(max(page_size, 1), max_size)
    paginator = Paginator(items, page_size)
    page_obj = paginator.get_page(page)
    meta = {
        "page": page_obj.number,
        "page_size": page_size,
        "total": paginator.count,
        "total_pages": paginator.num_pages,
    }
    return list(page_obj.object_list), meta


def domain_error_response(exc):
    return json_error(exc.code, exc.message, exc.http_status, exc.fields)


def handle_domain_errors(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        try:
            return view_func(request, *args, **kwargs)
        except DomainError as exc:
            return domain_error_response(exc)

    return wrapper
