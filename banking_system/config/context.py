from django.conf import settings


def demo_mode(request):
    return {"public_demo": settings.PUBLIC_DEMO}
