from django.conf import settings


def app_constants(request):
    return {
        "OJT_REQUIRED_HOURS": settings.OJT_REQUIRED_HOURS,
        "OJT_AUTO_CLOSE_TIME": settings.OJT_AUTO_CLOSE_TIME,
    }
