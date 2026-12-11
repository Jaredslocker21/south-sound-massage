from products.models import Product
from pathlib import Path
from django.conf import settings
from django.http import FileResponse, HttpResponseNotFound
from offers.models import Offers


class PublicLandingMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.PUBLIC_HOSTING:
            path = request.path_info

            if path.startswith('/media/'):
                if request.method not in ('GET', 'HEAD'):
                    return HttpResponseNotFound()
                response = self.serve_product_image(path)
                if response is not None:
                    return response
                return self.serve_carousel_image(path)

        return self.get_response(request)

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

    def serve_product_image(self, path):
        # Only database-referenced product images and the fixed no-image placeholder.
        # Do not expose arbitrary files from MEDIA_ROOT.
        name = path.removeprefix('/media/')
        types = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
        content_type = types.get(Path(name).suffix.lower())
        if not content_type or not name or '\\' in name:
            return None
        root = Path(settings.MEDIA_ROOT).resolve()
        try:
            target = (root / name).resolve()
            if not target.is_relative_to(root) or name != target.relative_to(root).as_posix():
                return None
            if name != 'noimage.png' and not Product.objects.filter(image=name).exists():
                return None
            if not target.is_file():
                return None
            response = FileResponse(target.open('rb'), content_type=content_type)
            response['X-Content-Type-Options'] = 'nosniff'
            return response
        except (OSError, ValueError, RuntimeError):
            return None
