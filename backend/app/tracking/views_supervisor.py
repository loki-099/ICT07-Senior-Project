from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def supervisor_dashboard(request):
    return render(request, "supervisor/dashboard.html")
