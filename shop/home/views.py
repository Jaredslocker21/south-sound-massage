from django.conf import settings
from django.shortcuts import render
from offers.models import Offers


def index(request):
    """Return the shop landing page."""

    offers = Offers.objects.first()

    context = {
        'offers': offers,
        'public_hosting': settings.PUBLIC_HOSTING,
    }

    return render(request, 'home/shop_index.html', context)


def delivery(request):
    """Return the delivery policy page."""

    context = {
        'public_hosting': settings.PUBLIC_HOSTING,
    }

    return render(request, 'home/delivery.html', context)


def privacy(request):
    """Return the privacy policy page."""

    context = {
        'public_hosting': settings.PUBLIC_HOSTING,
    }

    return render(request, 'home/privacy.html', context)


def terms(request):
    """Return the terms policy page."""

    context = {
        'public_hosting': settings.PUBLIC_HOSTING,
    }

    return render(request, 'home/terms.html', context)