from django.shortcuts import render, redirect, reverse, get_object_or_404
from django.contrib import admin, messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Count, Sum, Prefetch
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django import forms
from django.db.models.deletion import ProtectedError
from django.views.decorators.http import require_POST
from django.db.models.functions import Lower

from reviews.models import Reviews

from .models import Product, Category, SupplierListing
from .forms import ProductForm

# Create your views here.


def all_products(request):
    """ A view to show all products, including sorting and search queries """

    products = Product.objects.all()
    query = None
    categories = None
    sort = None
    direction = None

    if request.GET:
        if request.GET.get('sort') in {'name', 'price', 'rating', 'category'}:
            sortkey = request.GET['sort']
            sort = sortkey
            if sortkey == 'name':
                sortkey = 'lower_name'
                products = products.annotate(lower_name=Lower('name'))
            if sortkey == 'category':
                sortkey = 'category__name'
            if 'direction' in request.GET:
                direction = request.GET['direction']
                if direction == 'desc':
                    sortkey = f'-{sortkey}'
            products = products.order_by(sortkey)

        if 'category' in request.GET:
            categories = request.GET['category'].split(',')
            products = products.filter(category__name__in=categories)
            categories = Category.objects.filter(name__in=categories)

        if 'q' in request.GET:
            query = request.GET['q']
            if not query:
                messages.error(request, "You didn't \
                enter any search criteria!")
                return redirect(reverse('products'))

            queries = Q(name__icontains=query) | Q(
                    description__icontains=query)
            products = products.filter(queries)

    current_sorting = f'{sort}_{direction}'

    context = {
        'products': products,
        'search_term': query,
        'current_categories': categories,
        'current_sorting': current_sorting,
    }

    return render(request, 'products/products.html', context)


def product_detail(request, product_id):
    """ A view to show individual product details """

    product = get_object_or_404(Product, pk=product_id)
    reviews = Reviews.objects.all().filter(product=product)

    context = {
        'product': product,
        'reviews': reviews,
    }

    return render(request, 'products/product_detail.html', context)


def _can_manage_products(user):
    return user.is_staff and any(
        user.has_perm('products.' + permission)
        for permission in ('view_product', 'add_product', 'change_product', 'delete_product')
    )


@login_required
def manage_products(request):
    if not _can_manage_products(request.user):
        raise PermissionDenied
    can_view_supplier = (request.user.has_perm('products.view_supplierlisting') or
                         request.user.has_perm('products.change_supplierlisting'))
    catalogue = Product.objects.select_related('category').order_by(Lower('name'), 'pk')
    if can_view_supplier:
        catalogue = catalogue.prefetch_related(Prefetch('supplier_listings', queryset=SupplierListing.objects.select_related('supplier')))
    counts = catalogue.aggregate(
        total=Count('pk'),
        available=Count('pk', filter=Q(inventory__gt=0, price__gt=0)),
        unavailable=Count('pk', filter=Q(inventory=0) | Q(price__lte=0)),
        units=Sum('inventory'),
    )
    query = request.GET.get('q', '').strip()[:200]
    category = request.GET.get('category', '')
    stock = request.GET.get('stock', '')
    results = catalogue
    if query:
        results = results.filter(Q(name__icontains=query) | Q(sku__icontains=query))
    if category.isdigit() and len(category) <= 10:
        results = results.filter(category_id=int(category))
    elif category == 'none':
        results = results.filter(category__isnull=True)
    if stock == 'available':
        results = results.filter(inventory__gt=0, price__gt=0)
    elif stock == 'unavailable':
        results = results.filter(Q(inventory=0) | Q(price__lte=0))
    elif stock == 'low':
        results = results.filter(inventory__gt=0, inventory__lte=5)
    page = Paginator(results, 25).get_page(request.GET.get('page'))
    filters = request.GET.copy()
    filters.pop('page', None)
    return render(request, 'products/manage_products.html', {
        **admin.site.each_context(request),
        'title': 'Product Management',
        'counts': counts, 'page': page, 'query': query,
        'categories': Category.objects.order_by('friendly_name', 'name'),
        'selected_category': category, 'selected_stock': stock, 'can_view_supplier': can_view_supplier,
        'filters': filters.urlencode(),
    })


class StockForm(forms.Form):
    inventory = forms.IntegerField(min_value=0, max_value=32767)
    previous_inventory = forms.IntegerField(min_value=0, max_value=32767)


@login_required
@require_POST
def update_stock(request, product_id):
    if not (request.user.is_staff and request.user.has_perm('products.change_product')):
        raise PermissionDenied
    product = get_object_or_404(Product, pk=product_id)
    form = StockForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Enter a whole stock quantity between 0 and 32767.')
    else:
        new_stock = form.cleaned_data['inventory']
        previous = form.cleaned_data['previous_inventory']
        candidates = Product.objects.filter(pk=product.pk, inventory=previous)
        if new_stock > 0:
            candidates = candidates.filter(price__gt=0)
        if candidates.update(inventory=new_stock):
            messages.success(request, f'{product.name}: stock updated to {new_stock}.')
        else:
            messages.error(request, 'Stock was changed elsewhere or a valid price is missing. Review the current values before trying again.')
    from urllib.parse import urlencode
    filters = {key: request.POST[key] for key in ('q', 'category', 'stock', 'page')
               if key in request.POST}
    return redirect(reverse('manage_products') + ('?' + urlencode(filters) if filters else ''))


@login_required
def add_product(request):
    """ Add a product to the store """
    if not (request.user.is_staff and request.user.has_perm('products.add_product')):
        messages.error(request, 'Sorry, only store owners can do that.')
        return redirect(reverse('home'))

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save()
            messages.success(request, 'Successfully added product!')
            return redirect('manage_products')
        else:
            messages.error(request, 'Failed to add product. \
            Please ensure the form is valid.')
    else:
        form = ProductForm()

    template = 'products/add_product.html'
    context = {**admin.site.each_context(request), 'title': 'Add product', 'form': form}

    return render(request, template, context)


@login_required
def edit_product(request, product_id):
    """ Edit a product in the store """
    if not (request.user.is_staff and request.user.has_perm('products.change_product')):
        messages.error(request, 'Sorry, only store owners can do that.')
        return redirect(reverse('home'))

    product = get_object_or_404(Product, pk=product_id)
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, 'Successfully updated product!')
            return redirect('manage_products')
        else:
            messages.error(request, 'Failed to update product.\
            Please ensure the form is valid.')
    else:
        form = ProductForm(instance=product)
        messages.info(request, f'You are editing {product.name}')

    template = 'products/edit_product.html'
    context = {
        **admin.site.each_context(request),
        'title': 'Edit product',
        'form': form,
        'product': product,
    }

    return render(request, template, context)


@login_required
@require_POST
def delete_product(request, product_id):
    """ Delete a product from the store """
    if not (request.user.is_staff and request.user.has_perm('products.delete_product')):
        messages.error(request, 'Sorry, only store owners can do that.')
        return redirect(reverse('home'))

    product = get_object_or_404(Product, pk=product_id)
    from checkout.models import OrderLineItem
    if OrderLineItem.objects.filter(product=product).exists():
        messages.error(request, 'This product has order history and cannot be deleted. Set inventory to zero instead.')
        return redirect('product_detail', product_id=product.pk)
    try:
        product.delete()
    except ProtectedError:
        messages.error(request, 'This product has order history and cannot be deleted.')
        return redirect('product_detail', product_id=product.pk)
    messages.success(request, 'Product deleted!')
    return redirect(reverse('products'))
