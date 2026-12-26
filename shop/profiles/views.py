from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from .models import UserProfile
from .forms import UserProfileForm, CustomerNameForm
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from checkout.models import Order, orders_for_environment


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def profile(request):
    """Edit names and delivery information independently; keep login identity intact."""
    profile = UserProfile.objects.filter(user=request.user).first() or UserProfile(user=request.user)
    name_form = CustomerNameForm(instance=request.user)
    form = UserProfileForm(instance=profile)
    if request.method == 'POST':
        if request.POST.get('section') == 'name':
            name_form = CustomerNameForm(request.POST, instance=request.user)
            if name_form.is_valid():
                # Save only the two allowed name fields, never username/email/password.
                user = name_form.save(commit=False)
                user.save(update_fields=['first_name', 'last_name'])
                messages.success(request, 'Your name has been updated.')
                return redirect('profile')
        else:
            form = UserProfileForm(request.POST, instance=profile)
            if form.is_valid():
                form.save()
                messages.success(request, 'Delivery information updated.')
                return redirect('profile')
    orders = orders_for_environment(profile.orders.all()).order_by('-date')
    return render(request, 'profiles/profile.html', {
        'form': form, 'name_form': name_form, 'orders': orders, 'on_profile_page': True,
    })


@login_required
@never_cache
def order_history(request, order_number):
    order = get_object_or_404(Order, order_number=order_number, user_profile__user=request.user)

    messages.info(request, (
        f'Order record {order_number}.'
    ))

    template = 'checkout/checkout_success.html'
    context = {
        'order': order,
        'from_profile': True,
    }

    return render(request, template, context)
