from pathlib import Path
from django.conf import settings
from django.http import FileResponse, HttpResponseNotFound
from offers.models import Offers


class PublicLandingMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        if not settings.PUBLIC_HOSTING:
            return self.get_response(request)

        path = request.path_info

        if request.method not in ('GET', 'HEAD'):
            return HttpResponseNotFound()

        if path == '/':
            return self.get_response(request)

        if path.startswith('/static/'):
            return self.get_response(request)

        if path.startswith('/media/'):
            return self.serve_carousel_image(path)

        return HttpResponseNotFound()

    def serve_carousel_image(self, path):

        offers = Offers.objects.first()

        if not offers:
            return HttpResponseNotFound()

        image_types = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.webp': 'image/webp',
        }

        for image in (
            offers.slider_img1,
            offers.slider_img2,
            offers.slider_img3,
        ):

            if not image:
                continue

            if path != f'/media/{image.name}':
                continue

            content_type = image_types.get(
                Path(image.name).suffix.lower()
            )

            if not content_type:
                return HttpResponseNotFound()

            try:
                return FileResponse(
                    image.open('rb'),
                    content_type=content_type,
                )
            except OSError:
                return HttpResponseNotFound()

        return HttpResponseNotFound()
