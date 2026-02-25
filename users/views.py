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
    """Renders the user's profile page.

    Args:
        request (HttpRequest): The HTTP request object containing user information.

    Returns:
        HttpResponse: The rendered profile page with the current user's data.
    """
    return render(request, 'users/profile.html', {
        'user': request.user
    })


# views.py
@login_required
def register(request):
    """Handle user registration if user is admin with a custom form.

    GET: Render the registration form.
    POST: Validate the submitted form and create a new User on success. Adds a success message
    and redirects to the users list page.
    Args:
       request (HttpRequest): The incoming HTTP request.
       Returns:
       HttpResponse: Rendered template response or redirect after successful registration.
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
    """Custom view for handling user password changes.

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
        """Handle a successful password change by notifying the user and
        continuing.

        Adds a success message and proceeds with the default post-change
        handling.
        """
        messages.success(self.request, 'Your password has been successfully changed!')
        return super().form_valid(form)


class CustomPasswordChangeDoneView(PasswordChangeDoneView):
    template_name = 'users/password_change_done.html' 
@login_required
def  list_users(request):
    
    """Render a listing of  users.

    Returns a template rendering containing basic user fields suitable
    for administration.
    """
    if not request.user.is_admin:
        messages.error(request, "Non hai i permessi per visualizzare la lista degli utenti.")
        return redirect('profile')
    users = User.objects.filter(is_superuser=False).values('id', 'username', 'email', 'is_staff', "last_name", 'date_joined', 'first_name')
    return render(request, 'users/list_users.html', {'users': users})

# Delete user view


@login_required
@require_POST
def delete_user(request, user_id):
    """Delete a user via POST when requested by a privileged user.

    This endpoint requires the requesting user to be authenticated and to have
    staff privileges. The view prevents deleting the currently authenticated
    user. On success or failure a message is added and a redirect to the
    users list is performed.

    Args:
        request (HttpRequest): The incoming POST request.
        user_id (int): ID of the user to delete.

    Returns:
        HttpResponseRedirect: Redirects to the users list after processing.
    """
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
    """Update a specified user's details if the requesting user has permission.

    Args:
        request (HttpRequest): The incoming request object.
        user_id (int): ID of the user to update.
    Returns:
        HttpResponse: Renders the user update form or redirects to the users list after processing.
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
    """Delete a specified user if the requesting user has permission.

    Notes:
        - The view prevents a user from deleting themself.
        - The view expects a POST request to perform the deletion; otherwise it does nothing.

    Args:
        request (HttpRequest): The incoming request object.
        user_id (int): ID of the user to delete.

    Returns:
        HttpResponseRedirect: Redirects back to the users list after processing.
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
    """Handles the update of the authenticated user's profile information.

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
