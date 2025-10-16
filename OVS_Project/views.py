from django.shortcuts import render 
from django.contrib.auth.decorators import login_required

@login_required
def  index(request):
    """Render the main dashboard page for authenticated users.

    Args:
        request (HttpRequest): The incoming request.

    Returns:
        HttpResponse: Rendered dashboard template.
    """
    return render(request,  'index2.html')