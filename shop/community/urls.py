from django.urls import path
from . import views

app_name = 'community'
urlpatterns = [
    path('', views.directory, name='directory'),
    path('therapists/<int:pk>/', views.public_profile, name='public_profile'),
    path('my-profile/', views.profile, name='profile'),
    path('photo/<int:pk>/', views.photo, name='photo'),
    path('feed/', views.feed, name='feed'),
    path('posts/<int:pk>/', views.thread, name='thread'),
    path('posts/<int:pk>/like/', views.toggle_like, name='toggle_like'),
    path('posts/<int:pk>/edit/', views.edit_post, name='edit_post'),
    path('posts/<int:pk>/delete/', views.delete_post, name='delete_post'),
    path('replies/<int:pk>/delete/', views.delete_reply, name='delete_reply'),
]
