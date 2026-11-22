from uuid import uuid4

from django import forms

from apps.catalog.models import Supplier
from apps.order_lines import MAX_QUANTITY


class PurchaseDraftForm(forms.Form):
    supplier = forms.ModelChoiceField(
        label="Dostawca", queryset=Supplier.objects.filter(is_active=True).order_by("name", "pk"),
    )


class ReceiptForm(forms.Form):
    operation_key = forms.UUIDField(initial=uuid4, widget=forms.HiddenInput())

    def __init__(self, lines, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.lines = lines
        for line in lines:
            remaining = line.quantity - line.received_quantity
            field = forms.IntegerField(
                label=f"Ilość przyjęta dla {line.product.sku}",
                required=False, min_value=0, max_value=MAX_QUANTITY,
            )
            field.widget.attrs.update(max=remaining, **{"aria-label": field.label})
            self.fields[self.field_name(line)] = field

    @staticmethod
    def field_name(line):
        return f"ilosc_{line.pk}"

    def clean(self):
        data = super().clean()
        if any(key.startswith("ilosc_") and key not in self.fields for key in self.data):
            raise forms.ValidationError("Wybrane pozycje nie należą do tego zakupu.")
        if not self.errors and not self.quantities():
            raise forms.ValidationError("Podaj dodatnią ilość co najmniej jednej pozycji.")
        return data

    def rows(self):
        return [
            (line, line.quantity - line.received_quantity, self[self.field_name(line)])
            for line in self.lines
        ]

    def quantities(self):
        return {
            line.pk: self.cleaned_data[self.field_name(line)]
            for line in self.lines if self.cleaned_data.get(self.field_name(line))
        }
