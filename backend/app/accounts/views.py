from django.contrib import messages
from django.contrib.auth import login, logout
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from .forms import LoginForm, StudentRegistrationForm
from .models import User
from .services import register_student


def role_home_url(user):
    if user.role == User.Role.STUDENT:
        return reverse("student_dashboard")
    if user.role == User.Role.SUPERVISOR:
        return reverse("supervisor_dashboard")
    return reverse("admin:index")


def home(request):
    if not request.user.is_authenticated:
        return redirect("login")
    return redirect(role_home_url(request.user))


@require_http_methods(["GET", "POST"])
def login_view(request):
    if request.user.is_authenticated:
        return redirect(role_home_url(request.user))

    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if request.method == "POST":
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect(role_home_url(user))
    else:
        form = LoginForm(request)
    return render(request, "accounts/login.html", {"form": form, "next": next_url})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("login")


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect(role_home_url(request.user))

    if request.method == "POST":
        form = StudentRegistrationForm(request.POST)
        if form.is_valid():
            user, _ = register_student(
                username=form.cleaned_data["username"],
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
                email=form.cleaned_data["email"],
                student_number=form.cleaned_data["student_number"],
                program=form.cleaned_data["program"],
                host_company=form.cleaned_data["host_company"],
                supervisor=form.cleaned_data["supervisor"],
                password=form.cleaned_data["password1"],
            )
            login(
                request,
                user,
                backend="django.contrib.auth.backends.ModelBackend",
            )
            messages.success(
                request,
                "Registration successful. Waiting for supervisor approval.",
            )
            return redirect("student_pending")
        for name in form.errors:
            if name in form.fields:
                widget = form.fields[name].widget
                css = widget.attrs.get("class", "")
                widget.attrs["class"] = f"{css} is-invalid".strip()
    else:
        form = StudentRegistrationForm()
    return render(request, "accounts/register.html", {"form": form})
