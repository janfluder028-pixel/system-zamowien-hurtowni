from django import forms
from django.forms import BaseFormSet, formset_factory

from apps.catalog.models import Customer, Product


class DraftForm(forms.Form):
    customer = forms.ModelChoiceField(label="Klient", queryset=Customer.objects.filter(is_active=True).order_by("name"))


class LineForm(forms.Form):
    product = forms.ModelChoiceField(label="Produkt", queryset=Product.objects.filter(is_active=True).order_by("name", "sku"))
    quantity = forms.IntegerField(label="Ilość", min_value=1, max_value=2147483647)


class DraftLines(BaseFormSet):
    def clean(self):
        if any(self.errors):
            return
        products = set()
        for row in self.cleaned_data:
            if row and not row.get("DELETE"):
                product = row["product"]
                if product.pk in products:
                    raise forms.ValidationError("Produkt może występować w zamówieniu tylko raz.")
                products.add(product.pk)

    def quantities(self):
        return {
            row["product"].pk: row["quantity"]
            for row in self.cleaned_data if row and not row.get("DELETE")
        }


LineFormSet = formset_factory(LineForm, formset=DraftLines, extra=1, can_delete=True)
