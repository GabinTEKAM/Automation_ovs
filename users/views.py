from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView, PasswordChangeDoneView
from django.contrib.auth.forms import PasswordChangeForm
from django.urls import reverse_lazy
from .forms import CustomUserCreationForm
from django.contrib.auth.models import User
from django.views.decorators.http import require_POST

@login_required
def profile(request):
    print("user",  request.user,  request.user.first_name)
    return render(request, 'users/profile.html', {
        'user': request.user
    })


# views.py
# @login_required
def register(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            username = form.cleaned_data.get('username')
            messages.success(request, f'Account created for {username}!')
            return redirect('login')
    else:
        form = CustomUserCreationForm()
    return render(request, 'users/register.html', {'form': form}) 

 
class CustomPasswordChangeView(PasswordChangeView):
    form_class = PasswordChangeForm
    success_url = reverse_lazy('password_change_done')  # URL to redirect after success
    template_name = 'users/password_change.html'  # Your template path

    def form_valid(self, form):
        messages.success(self.request, 'Your password has been successfully changed!')
        return super().form_valid(form)


class CustomPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = 'users/password_change_done.html' 

def  list_users(request):
    users = User.objects.all().values('id', 'username', 'email', 'is_staff',"last_name" , 'date_joined', 'first_name')
    return render(request, 'users/list_users.html', {'users': users})

# Delete user view


@login_required
@require_POST
def delete_user(request, user_id):
    # if request.user.is_superuser or request.user.is_staff:
    try:
        user = User.objects.get(pk=user_id)
        if user != request.user:
            user.delete()
            messages.success(request, f"Utente '{user.username}' eliminato con successo.")
        else:
            messages.error(request, "Non puoi eliminare te stesso.")
    except User.DoesNotExist:
        messages.error(request, "Utente non trovato.")
    # else:
    #     messages.error(request, "Non hai i permessi per eliminare utenti.")
    return redirect('list_users')