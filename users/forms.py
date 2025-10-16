# forms.py
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

class CustomUserCreationForm(UserCreationForm):
    first_name = forms.CharField(max_length=30, required=True)
    surname = forms.CharField(max_length=30, required=True)
    email = forms.EmailField(required=True)
    is_staff = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.RadioSelect(choices=[(True, 'Si'), (False, 'No')]),
        label='Admin'
    )

    class Meta:
        model = User
        fields = ('first_name', 'surname', 'email', 'is_staff', 'password1', 'password2')

    def clean(self):
        """Validate form data and generate a deterministic username.

        The username is generated as "{surname}.{first_name}" (lowercased). If the generated
        username already exists in the system a ValidationError is raised.

        Returns:
            dict: cleaned_data with an injected 'username' value.
        """
        cleaned_data = super().clean()
        first_name = cleaned_data.get('first_name')
        surname = cleaned_data.get('surname')

        # Generate username
        cleaned_data['username'] = f"{surname.lower()}.{first_name.lower()}"

        # Check if username already exists
        if User.objects.filter(username=cleaned_data['username']).exists():
            raise forms.ValidationError("This username already exists. Please try a different name combination.")

        return cleaned_data

    def save(self, commit=True):
        """Create and return a User instance from the validated form data.

        Sets username, first_name, last_name, email and staff flag on the created User.

        Args:
            commit (bool): Whether to persist the user to the database.

        Returns:
            User: The created User instance.
        """
        user = super().save(commit=False)
        user.username = self.cleaned_data['username']
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['surname']  # Using last_name for surname
        user.email = self.cleaned_data['email']
        user.is_staff = self.cleaned_data['is_staff']

        if commit:
            user.save()
        return user