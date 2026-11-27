from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import AuditLog
from .recorder import record


@receiver(user_logged_in)
def login_success(sender, request, user, **kwargs):
    record(request, AuditLog.Action.LOGIN_SUCCESS, actor=user, target_type="user", target_id=user.pk)


@receiver(user_logged_out)
def logout(sender, request, user, **kwargs):
    if user is not None:
        record(request, AuditLog.Action.LOGOUT, actor=user, target_type="user", target_id=user.pk)


@receiver(user_login_failed)
def login_failed(sender, credentials, request, **kwargs):
    record(request, AuditLog.Action.LOGIN_FAILED, details={"username": credentials.get("username", "")})
