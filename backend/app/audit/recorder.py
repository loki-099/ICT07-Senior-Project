import logging
from ipaddress import ip_address

from django.db import transaction

from app.core.utils import client_ip

from .models import AuditLog

logger = logging.getLogger(__name__)


def record(request, action, *, target_type="", target_id=None, details=None, actor=None):
    """FR-X2: audit failures must never interrupt the original operation."""
    try:
        if actor is None:
            actor = getattr(request, "user", None)
        address = (getattr(request, "client_ip", None) or client_ip(request)) if request else None
        try:
            address = str(ip_address(address)) if address else None
        except ValueError:
            address = None
        with transaction.atomic():
            AuditLog.objects.create(
                actor=actor if getattr(actor, "is_authenticated", False) else None,
                action=action,
                target_type=target_type,
                target_id=target_id,
                ip_address=address,
                details=details or {},
            )
    except Exception:
        logger.warning("Could not record audit action %s", action, exc_info=True)
