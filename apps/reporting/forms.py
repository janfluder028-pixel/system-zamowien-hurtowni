from datetime import date, datetime, time, timedelta

from django import forms
from django.utils import timezone

from apps.audit.labels import EVENT_LABELS
from apps.warehouse.models import StockMovement


class DateRangeForm(forms.Form):
    since = forms.DateField(label="Od dnia", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    until = forms.DateField(label="Do dnia", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    def clean(self):
        data = super().clean()
        since, until = data.get("since"), data.get("until")
        if since and until and since > until:
            self.add_error("until", "Data końcowa musi przypadać w dniu rozpoczęcia lub później.")
        return data

    def apply(self, records, field):
        since, until = self.cleaned_data.get("since"), self.cleaned_data.get("until")
        if since:
            records = records.filter(**{f"{field}__gte": timezone.make_aware(datetime.combine(since, time.min))})
        if until and until < date.max:
            next_day = timezone.make_aware(datetime.combine(until + timedelta(days=1), time.min))
            records = records.filter(**{f"{field}__lt": next_day})
        return records


class MovementFilter(DateRangeForm):
    product = forms.CharField(label="SKU lub produkt", max_length=200, required=False)
    document = forms.CharField(label="Numer dokumentu", max_length=32, required=False)
    kind = forms.ChoiceField(label="Rodzaj ruchu", choices=[("", "Wszystkie"), *StockMovement.Kind.choices], required=False)
    actor = forms.CharField(label="Użytkownik", max_length=150, required=False)


class EventFilter(DateRangeForm):
    document = forms.CharField(label="Numer lub SKU", max_length=64, required=False)
    kind = forms.ChoiceField(label="Rodzaj zdarzenia", choices=[("", "Wszystkie"), *EVENT_LABELS.items()], required=False)
