from django import forms

from apps.catalog.models import Customer


class DraftForm(forms.Form):
    customer = forms.ModelChoiceField(label="Klient", queryset=Customer.objects.filter(is_active=True).order_by("name"))
