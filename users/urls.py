from django.contrib.auth import views as auth_views
from django.urls import path
from django.conf import settings    
from django.conf.urls.static import static
from  .views import *

urlpatterns = [
    path('login/', auth_views.LoginView.as_view(
        template_name='users/login.html',
        redirect_authenticated_user=True
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(
    ), name='logout'),
    path('register/', register, name='register'),
    path('profile/', profile, name='profile'),
    path('list_users/',  list_users, name='list_users'),
    path('edit/<int:user_id>/', update_user, name='edit_user'),
    path('update_profile/', update_my_profile, name='update_profile'),
    path('delete/<int:user_id>/', delete_user, name='delete_user'),
    path('password_change/', CustomPasswordChangeView.as_view(), name='password_change'),
    path('password_change_done/', CustomPasswordChangeDoneView.as_view(),  name='password_change_done'),
]+ static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)