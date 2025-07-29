from django.contrib.auth import views as auth_views
from django.urls import path
from  .views import *

urlpatterns = [
    path('login/', auth_views.LoginView.as_view(
        template_name='users/login.html',
        redirect_authenticated_user=True
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(
    ), name='logout'),
    path('register/', register, name='register'),
    path('profile/', profile, name='profile')   
    # path('password_change/', auth_views.PasswordChangeView.as_view(
    #     template_name='users/password_change.html',
    #     success_url='password_change_done'
    # ), name='password_change'),
    # path('password_change_done/', auth_views.PasswordChangeDoneView.as_view(
    #     template_name='users/password_change_done.html'
    # ), name='password_change_done'),
    # path('password_reset/', auth_views.PasswordResetView.as_view(
    #     template_name='users/password_reset.html',
    #     email_template_name='users/password_reset_email.html',
    #     success_url='password_reset_done'
    # ), name='password_reset'),
    # path('password_reset_done/', auth_views.PasswordResetDoneView.as_view(
    #     template_name='users/password_reset_done.html'
    # ), name='password_reset_done'),
    # path('password_reset_confirm/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
    #     template_name='users/password_reset_confirm.html',
    #     success_url='password_reset_complete'
    # ), name='password_reset_confirm'),
    # path('password_reset_complete/', auth_views.PasswordResetCompleteView.as_view(
    #     template_name='users/password_reset_complete.html'
    # ), name='password_reset_complete'),

]