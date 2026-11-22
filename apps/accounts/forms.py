from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import Group

from apps.accounts.roles import Role

User = get_user_model()


class AccountForm(forms.ModelForm):
    roles = forms.ModelMultipleChoiceField(
        label="Role", queryset=Group.objects.filter(name__in=Role.values).order_by("name"),
        widget=forms.CheckboxSelectMultiple(),
    )
    password = forms.CharField(label="Hasło", required=False, strip=False, widget=forms.PasswordInput())

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "is_active")
        labels = {"username": "Login", "first_name": "Imię", "last_name": "Nazwisko", "email": "E-mail", "is_active": "Konto aktywne"}

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        if self.instance.pk:
            self.initial["roles"] = self.instance.groups.filter(name__in=Role.values)
            self.fields["password"].help_text = "Puste pole zachowuje dotychczasowe hasło."
        else:
            self.fields["password"].required = True

    def _post_clean(self):
        super()._post_clean()
        if password := self.cleaned_data.get("password"):
            try:
                password_validation.validate_password(password, self.instance)
            except forms.ValidationError as error:
                self.add_error("password", error)

    def clean(self):
        data = super().clean()
        if self.instance.pk == self.actor.pk and not self.actor.is_superuser:
            if not data.get("is_active"):
                self.add_error("is_active", "Nie można dezaktywować własnego konta.")
            roles = data.get("roles")
            if roles is not None and not any(role.name == Role.ADMIN for role in roles):
                self.add_error("roles", "Własne konto musi zachować rolę administratora.")
        return data

    def save(self):
        account = super().save(commit=False)
        if password := self.cleaned_data.get("password"):
            account.set_password(password)
        account.save()
        selected = set(self.cleaned_data["roles"])
        existing = set(account.groups.filter(name__in=Role.values))
        if removed := existing - selected:
            account.groups.remove(*removed)
        if added := selected - existing:
            account.groups.add(*added)
        return account
