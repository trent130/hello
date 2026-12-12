from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """Normalize DRF error payloads to one documented envelope.

    - Permission/HTTP errors are ``{"detail": "..."}``.
    - Serializer validation errors stay field-keyed (``{"email": [...]}``) so
      clients can map them to controls; non-field errors keep
      ``non_field_errors`` or become ``detail``.
    - List/string payloads are wrapped as ``{"detail": ...}``.
    """
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    if isinstance(data, (list, str)):
        response.data = {"detail": data}
    return response
