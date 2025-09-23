from django.shortcuts import get_object_or_404, render, redirect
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
            return redirect('list_users')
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

@login_required
def update_user(request, user_id):
    print("User ID to update:", user_id)
    print("Update user view called")
    print("Request data:", request.POST.dict())
    if request.method == 'POST':
        print("Updating user with ID:", user_id)
        # user = get_object_or_404(User, id=user_id)
        # email = request.POST.get('email', '').strip()
        # first_name = request.POST.get('first_name', '').strip()
        # last_name = request.POST.get('last_name', '').strip()

        # updated = False

        # if email and email != user.email:
        #     user.email = email
        #     updated = True

        # if first_name and first_name != user.first_name:
        #     user.first_name = first_name
        #     updated = True

        # if last_name and last_name != user.last_name:
        #     user.last_name = last_name
        #     updated = True

        # # If first_name or last_name changed, update username
        # if updated and (first_name != user.first_name or last_name != user.last_name):
        #     new_username = f"{first_name}.{last_name}".lower()
        #     if new_username != user.username:
        #         user.username = new_username
        #         updated = True

        # if updated:
        #     user.save()
        #     messages.success(request, 'Your profile has been updated.')
        # else:
        #     messages.info(request, 'No changes detected.')

        return redirect('list_users')

    return render(request, 'users/update_user.html')

def delete_user(request, user_id):
    user = get_object_or_404(User, id=user_id)
    if request.method == 'POST':
        if user != request.user:
            user.delete()
            messages.success(request, f"Utente '{user.username}' eliminato con successo.")
        else:
            messages.error(request, "Non puoi eliminare te stesso.")
        return redirect('list_users') 
    
def update_my_profile(request):
    if request.method == 'POST':
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()

        user = request.user
        updated = False

        if email and email != user.email:
            user.email = email
            updated = True

        if first_name and first_name != user.first_name:
            user.first_name = first_name
            updated = True

        if last_name and last_name != user.last_name:
            user.last_name = last_name
            updated = True

        # If first_name or last_name changed, update username
        if updated and (first_name != user.first_name or last_name != user.last_name):
            new_username = f"{first_name}.{last_name}".lower()
            if new_username != user.username:
                user.username = new_username
                updated = True

        if updated:
            user.save()
            messages.success(request, 'Your profile has been updated.')
        else:
            messages.info(request, 'No changes detected.')

        return redirect('profile')

    return render(request, 'users/profile.html', {'user': request.user})
