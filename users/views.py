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
    """
    Renders the user's profile page.

    Args:
        request (HttpRequest): The HTTP request object containing user information.

    Returns:
        HttpResponse: The rendered profile page with the current user's data.
    """
    print("user",  request.user,  request.user.first_name)
    return render(request, 'users/profile.html', {
        'user': request.user
    })


# views.py
# @login_required
def register(request):
    """
    Handles user registration via a form submission.

    If the request method is POST, validates and saves the user registration form.
    On successful registration, displays a success message and redirects to the user list page.
    If the request method is not POST, displays an empty registration form.

    Args:
        request (HttpRequest): The HTTP request object.

    Returns:
        HttpResponse: Renders the registration template with the form or redirects to the user list page upon successful registration.
    """ 
    if request.user.is_authenticated and not request.user.is_staff:
        messages.error(request, "Non hai il permesso di accedere alla pagina di registrazione.")
        return redirect('profile')
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            username = form.cleaned_data.get('username')
            is_staff = form.cleaned_data.get('is_staff')
            admin_status = "con privilegi di amministratore" if is_staff else "come utente standard"
            messages.success(request, f'Account creato con successo per {username} {admin_status}!')
            return redirect('list_users')
        else:
            messages.error(request, 'Si sono verificati degli errori nella registrazione. Controllare i campi evidenziati.')
    else:
        form = CustomUserCreationForm()
    return render(request, 'users/register.html', {'form': form}) 

 
class CustomPasswordChangeView(PasswordChangeView):
    """
    Custom view for handling user password changes.
    This view extends Django's PasswordChangeView to provide a custom form,
    template, and success message upon successful password change.
    Attributes:
        form_class (PasswordChangeForm): The form used for changing the password.
        success_url (str): URL to redirect to after a successful password change.
        template_name (str): Path to the template used for rendering the view.
    Methods:
        form_valid(form):
            Adds a success message when the password is changed and proceeds
            with the default form validation and processing.
    """
    form_class = PasswordChangeForm
    success_url = reverse_lazy('password_change_done')  # URL to redirect after success
    template_name = 'users/password_change.html'  # Your template path

    def form_valid(self, form):
        messages.success(self.request, 'Your password has been successfully changed!')
        return super().form_valid(form)


class CustomPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = 'users/password_change_done.html' 

def  list_users(request):
    users = User.objects.filter(is_superuser=False).values('id', 'username', 'email', 'is_staff', "last_name", 'date_joined', 'first_name')
    return render(request, 'users/list_users.html', {'users': users})

# Delete user view


@login_required
@require_POST
def delete_user(request, user_id):
    if not request.user.is_staff:
        messages.error(request, "Non hai i permessi per eliminare utenti.")
        return redirect('profile')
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
    """
    Handles updating a user's profile information via a POST request.
    Args:
        request (HttpRequest): The HTTP request object.
        user_id (int): The ID of the user to update.
    Process:
        - Retrieves the user by ID.
        - Updates the user's email, first name, and last name if provided and changed.
        - If first name or last name is changed, updates the username to "<first_name>.<last_name>" (lowercase).
        - Saves changes and displays a success message if any updates were made.
        - If no changes detected, displays an informational message.
        - Redirects to the 'list_users' view after processing.
        - Renders the 'users/update_user.html' template for non-POST requests.
    Returns:
        HttpResponse: Redirects to 'list_users' on POST, or renders the update form on GET.
    """
    if not request.user.is_staff:
        messages.error(request, "Non hai i permessi per modificare utenti.")
        return redirect('profile')
    if request.method == 'POST':
        
        user = get_object_or_404(User, id=user_id)
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        is_staff = request.POST.get('is_staff') == 'True'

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

        if is_staff != user.is_staff:
            user.is_staff = is_staff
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

        return redirect('list_users')

    return render(request, 'users/update_user.html')

def delete_user(request, user_id):
    """
    Deletes a user specified by user_id if the request method is POST and the user is not the current user.

    Args:
        request (HttpRequest): The HTTP request object.
        user_id (int): The ID of the user to be deleted.

    Returns:
        HttpResponseRedirect: Redirects to the 'list_users' view after attempting deletion.

    Side Effects:
        - Deletes the specified user from the database if conditions are met.
        - Adds a success or error message to the request.
    """
    user = get_object_or_404(User, id=user_id)
    if request.method == 'POST':
        if user != request.user:
            user.delete()
            messages.success(request, f"Utente '{user.username}' eliminato con successo.")
        else:
            messages.error(request, "Non puoi eliminare te stesso.")
        return redirect('list_users') 
    
def update_my_profile(request):
    """
    Handles the update of the authenticated user's profile information.
    If the request method is POST, retrieves the updated email, first name, and last name from the request.
    Updates the user's email, first name, last name, and username (constructed from first and last name)
    if any changes are detected. Saves the user object and displays a success message if changes were made,
    otherwise displays an informational message. Redirects to the profile page after processing.
    For GET requests, renders the profile page with the current user information.
    Args:
        request (HttpRequest): The HTTP request object.
    Returns:
        HttpResponse: Redirects to the profile page after processing a POST request,
                      or renders the profile page for GET requests.
    """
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
