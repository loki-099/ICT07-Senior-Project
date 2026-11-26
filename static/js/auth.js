const form = document.getElementById("registerForm");

if (form) {
  const password1 = form.querySelector('[name="password1"]');
  const password2 = form.querySelector('[name="password2"]');

  const clear = (input) => {
    input.setCustomValidity("");
    input.classList.remove("is-invalid");
  };

  [password1, password2].forEach((input) => {
    input.addEventListener("input", () => clear(input));
  });

  form.addEventListener("submit", (event) => {
    clear(password1);
    clear(password2);

    if (password1.value.length < 8) {
      event.preventDefault();
      password1.setCustomValidity("Password must be at least 8 characters.");
      password1.classList.add("is-invalid");
      password1.reportValidity();
      return;
    }
    if (password1.value !== password2.value) {
      event.preventDefault();
      password2.setCustomValidity("Passwords do not match.");
      password2.classList.add("is-invalid");
      password2.reportValidity();
    }
  });
}
