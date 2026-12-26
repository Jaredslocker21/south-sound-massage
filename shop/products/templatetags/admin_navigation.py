"""Presentation-only labels and navigation. Django still decides access."""

from django import template
from django.contrib import admin

register = template.Library()

# Keep internal app/model identifiers and database tables unchanged.
LABELS = {
    ('products', 'product'): ('Product', 'Products'),
    ('products', 'category'): ('Category', 'Categories'),
    ('products', 'supplier'): ('Supplier', 'Suppliers'),
    ('products', 'supplierlisting'): ('Supplier listing', 'Supplier Catalogue'),
    ('checkout', 'order'): ('Order', 'Orders'),
    ('contact', 'contactform'): ('Customer enquiry', 'Customer Enquiries'),
    ('marketing', 'platform'): ('Platform', 'Platforms'),
    ('marketing', 'campaign'): ('Campaign', 'Campaigns'),
    ('marketing', 'content'): ('Marketing draft', 'Posts & Emails'),
    ('marketing', 'dailymetric'): ('Daily analytics report', 'Daily Reports'),
    ('offers', 'offers'): ('Promotional banner', 'Promotional Banners'),
    ('reviews', 'reviews'): ('Product review', 'Product Reviews'),
    ('auth', 'user'): ('User account', 'User Accounts'),
    ('auth', 'group'): ('Permission group', 'Permission Groups'),
    ('account', 'emailaddress'): ('Account email address', 'Account Email Addresses'),
    ('socialaccount', 'socialaccount'): ('Social login', 'Social Logins'),
    ('socialaccount', 'socialapp'): ('Social login provider', 'Social Login Providers'),
    ('socialaccount', 'socialtoken'): ('Social login token', 'Social Login Tokens'),
    ('sites', 'site'): ('Website', 'Websites'),
    ('django_summernote', 'attachment'): ('Editor attachment', 'Editor Attachments'),
}
APP_LABELS = {
    'products': 'Product Management', 'checkout': 'Sales & Orders',
    'contact': 'Customer Communications', 'offers': 'Promotional Content', 'marketing': 'Marketing',
    'reviews': 'Product Reviews', 'auth': 'User & Access Management',
    'account': 'Account Verification', 'socialaccount': 'External Authentication',
    'community': 'Therapist Community',
    'sites': 'Website Configuration', 'django_summernote': 'Editor Media',
}
# The order here is the order in both the menu and overview.
SECTIONS = (
    ('Products', ('products',)),
    ('Sales & Orders', ('checkout',)),
    ('Customers', ('contact', 'reviews', 'profiles')),
    ('Marketing', ('marketing', 'offers')),
    ('Accounts & Community', ('auth', 'account', 'socialaccount', 'community')),
    ('Settings', ('sites', 'django_summernote')),
)


def grouped_models(apps):
    """Reuse the permission-filtered list supplied by the Django admin."""
    groups = {name: [] for name, _ in SECTIONS}
    groups['Other'] = []
    sections = {app: name for name, labels in SECTIONS for app in labels}
    for app in apps:
        label = app['app_label']
        section = sections.get(label, 'Other')
        for model in app['models']:
            key = (label, model['object_name'].lower())
            singular, plural = LABELS.get(key, (model['name'], model['name']))
            groups[section].append({**model, 'label': plural, 'singular': singular})
    return [{'name': name, 'models': models} for name, models in groups.items() if models]


@register.simple_tag(takes_context=True)
def business_navigation(context):
    request = context.get('request')
    if not request or not admin.site.has_permission(request):
        return []
    apps = context.get('available_apps')
    if apps is None:
        apps = admin.site.get_app_list(request)
    sections = grouped_models(apps)
    match = request.resolver_match
    route = match.url_name if match else ''
    app_label = match.kwargs.get('app_label') if match else None
    app_sections = {label: name for name, labels in SECTIONS for label in labels}
    custom_product = route in {'manage_products', 'add_product', 'edit_product'}
    for section in sections:
        section['active'] = (
            (custom_product and section['name'] == 'Products')
            or section['name'] == app_sections.get(app_label)
        )
        for model in section['models']:
            link = model.get('admin_url') or model.get('add_url')
            model['current'] = bool(link and request.path == link)
            model['active'] = bool(link and request.path.startswith(link))
            if route == 'marketing_analytics':
                model['active'] = False
                if section['name'] == 'Marketing':
                    section['active'] = True
            if route == 'checkout_sales':
                model['active'] = False  # Sales has its own link within this section.
                if section['name'] == 'Sales & Orders':
                    section['active'] = True
            if model['active']:
                section['active'] = True
    return sections


@register.simple_tag(takes_context=True)
def business_sections(context):
    return grouped_models(context.get('app_list', []))


@register.filter
def business_app(label):
    return APP_LABELS.get(str(label), str(label).replace('_', ' ').title())


@register.filter
def business_model(opts, kind='plural'):
    if not opts:
        return ''
    labels = LABELS.get((opts.app_label, opts.model_name),
                        (str(opts.verbose_name).capitalize(),
                         str(opts.verbose_name_plural).capitalize()))
    return labels[0 if kind == 'singular' else 1]


@register.simple_tag(takes_context=True)
def business_title(context):
    title = context.get('title', '')
    opts = context.get('opts')
    if context.get('cl') and opts:
        return business_model(opts)
    if opts and context.get('add'):
        return 'Add ' + business_model(opts, 'singular').lower()
    if opts and context.get('change'):
        if (opts.app_label, opts.model_name) == ('checkout', 'order'):
            return 'Edit Order' if context.get('has_change_permission') else 'View Order'
        prefix = 'Change ' if context.get('has_change_permission') else 'View '
        return prefix + business_model(opts, 'singular').lower()
    if context.get('app_label') and not opts:
        return business_app(context['app_label'])
    return title
