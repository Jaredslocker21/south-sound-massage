"""Public opt-in directory and a moderated, members-only discussion area."""
from functools import wraps
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from django_countries import countries

from .forms import PostForm, ProfileForm, ReplyForm
from .models import CommunityPost, CommunityReply, TherapistProfile, normalize_postal_code


def member_for(user):
    if user.is_authenticated:
        return TherapistProfile.objects.filter(user=user).first()
    return None


def approved_member_required(view):
    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        member = member_for(request.user)
        if not member or not member.approved:
            messages.info(request, 'Create a therapist profile and wait for approval to join discussions.')
            return redirect('community:profile')
        return view(request, member, *args, **kwargs)
    return wrapped


def public_profiles():
    return TherapistProfile.objects.filter(approved=True, directory_visible=True, user__is_active=True)


def visible_posts(member):
    return CommunityPost.objects.filter(
        Q(approved=True, author__approved=True, author__user__is_active=True) | Q(author=member)
    ).select_related('author').annotate(
        like_count=Count('likes', filter=Q(likes__approved=True, likes__user__is_active=True), distinct=True),
        reply_count=Count('replies', filter=Q(replies__approved=True, replies__author__approved=True,
                                             replies__author__user__is_active=True), distinct=True),
    ).order_by('-created_at', '-pk')


def page_of(request, queryset, size=12):
    return Paginator(queryset, size).get_page(request.GET.get('page'))


@require_safe
@never_cache
def directory(request):
    profiles = public_profiles()
    search = request.GET.get('q', '').strip()[:100]
    specialty = request.GET.get('specialty', '')
    postal = normalize_postal_code(request.GET.get('postal', '')[:20])
    country = request.GET.get('country', '')
    if search:
        profiles = profiles.filter(Q(display_name__icontains=search) | Q(city__icontains=search))
    if specialty in TherapistProfile.Specialty.values:
        profiles = profiles.filter(specialty=specialty)
    if postal:
        profiles = profiles.filter(postal_code__startswith=postal)
    if country in dict(countries):
        profiles = profiles.filter(country=country)
    return render(request, 'community/directory.html', {
        'profiles': page_of(request, profiles), 'member': member_for(request.user),
        'specialties': TherapistProfile.Specialty.choices, 'countries': countries,
        'search': search, 'specialty': specialty, 'postal': postal, 'country': country,
    })


@require_safe
@never_cache
def public_profile(request, pk):
    profile = get_object_or_404(public_profiles(), pk=pk)
    return render(request, 'community/public_profile.html', {'profile': profile, 'member': member_for(request.user)})


@login_required
@require_http_methods(['GET', 'POST'])
@never_cache
def profile(request):
    member = member_for(request.user)
    initial = {'display_name': request.user.get_full_name()} if member is None else None
    form = ProfileForm(request.POST or None, request.FILES or None, instance=member, initial=initial)
    if request.method == 'POST' and form.is_valid():
        if member and not form.has_changed():
            return redirect('community:profile')
        updated = form.save(commit=False)
        updated.user = request.user
        updated.save()
        messages.success(request, 'Profile saved. It will be reviewed before becoming active.')
        return redirect('community:profile')
    return render(request, 'community/profile.html', {'form': form, 'member': member})


@require_safe
@never_cache
def photo(request, pk):
    profile = get_object_or_404(TherapistProfile, pk=pk)
    viewer = member_for(request.user)
    public = profile.approved and profile.directory_visible and profile.user.is_active
    member_access = profile.approved and profile.user.is_active and viewer and viewer.approved
    staff_access = request.user.is_staff and (
        request.user.has_perm('community.view_therapistprofile') or
        request.user.has_perm('community.change_therapistprofile')
    )
    if not (public or member_access or staff_access or request.user.pk == profile.user_id):
        raise Http404
    types = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
    content_type = types.get(Path(profile.photo.name).suffix.lower()) if profile.photo else None
    if not content_type:
        raise Http404
    try:
        response = FileResponse(profile.photo.open('rb'), content_type=content_type)
    except OSError:
        raise Http404
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@approved_member_required
@require_http_methods(['GET', 'POST'])
@never_cache
def feed(request, member):
    form = PostForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        post = form.save(commit=False)
        post.author = member
        post.save()
        messages.success(request, 'Post submitted for moderation.')
        return redirect('community:feed')
    topic = request.GET.get('topic', '')
    posts = visible_posts(member)
    if topic in CommunityPost.Topic.values:
        posts = posts.filter(topic=topic)
    return render(request, 'community/feed.html', {
        'form': form, 'member': member, 'posts': page_of(request, posts),
        'topics': CommunityPost.Topic.choices, 'topic': topic,
        'liked_ids': set(member.liked_posts.values_list('pk', flat=True)),
    })


@approved_member_required
@require_http_methods(['GET', 'POST'])
@never_cache
def thread(request, member, pk):
    post = get_object_or_404(visible_posts(member), pk=pk)
    form = ReplyForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST':
        if not post.approved:
            raise Http404
        if form.is_valid():
            reply = form.save(commit=False)
            reply.post, reply.author = post, member
            reply.save()
            messages.success(request, 'Reply submitted for moderation.')
            return redirect('community:thread', pk=pk)
    replies = post.replies.filter(
        Q(approved=True, author__approved=True, author__user__is_active=True) | Q(author=member)
    ).select_related('author') if post.approved else CommunityReply.objects.none()
    return render(request, 'community/thread.html', {
        'post': post, 'member': member, 'form': form, 'replies': page_of(request, replies, 30),
        'liked_ids': set(member.liked_posts.values_list('pk', flat=True)),
    })


@approved_member_required
@require_POST
@never_cache
def toggle_like(request, member, pk):
    post = get_object_or_404(visible_posts(member), pk=pk, approved=True)
    if post.likes.filter(pk=member.pk).exists():
        post.likes.remove(member)
    else:
        post.likes.add(member)
    return redirect('community:thread', pk=pk) if request.POST.get('return_to') == 'thread' else redirect('community:feed')


@approved_member_required
@require_http_methods(['GET', 'POST'])
@never_cache
def edit_post(request, member, pk):
    post = get_object_or_404(CommunityPost, pk=pk, author=member)
    form = PostForm(request.POST if request.method == 'POST' else None, instance=post)
    if request.method == 'POST' and form.is_valid():
        if form.has_changed():
            edited = form.save(commit=False)
            edited.approved = False
            edited.save()
        return redirect('community:thread', pk=pk)
    return render(request, 'community/edit_post.html', {'form': form, 'member': member, 'post': post})


@approved_member_required
@require_POST
@never_cache
def delete_post(request, member, pk):
    get_object_or_404(CommunityPost, pk=pk, author=member).delete()
    messages.success(request, 'Post removed.')
    return redirect('community:feed')


@approved_member_required
@require_POST
@never_cache
def delete_reply(request, member, pk):
    reply = get_object_or_404(CommunityReply, pk=pk, author=member)
    post_id = reply.post_id
    reply.delete()
    return redirect('community:thread', pk=post_id)
