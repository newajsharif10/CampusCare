document.querySelectorAll("[data-show-password]").forEach(toggle => {
    const passwords = toggle.form.querySelectorAll("input[type=password]");
    toggle.addEventListener("change", () => {
        passwords.forEach(input => { input.type = toggle.checked ? "text" : "password"; });
    });
});
