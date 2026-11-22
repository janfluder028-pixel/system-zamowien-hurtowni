EVENT_LABELS = {
    "initial_stock": "Stan początkowy",
    "sales_draft_created": "Utworzenie szkicu sprzedaży",
    "sales_confirmed": "Potwierdzenie sprzedaży",
    "sales_ready": "Pełna rezerwacja",
    "sales_cancelled": "Anulowanie sprzedaży",
    "sales_issued": "Wydanie",
    "purchase_draft_created": "Utworzenie szkicu zakupu",
    "purchase_ordered": "Złożenie zamówienia u dostawcy",
    "purchase_cancelled": "Anulowanie szkicu zakupu",
    "purchase_received": "Przyjęcie dostawy",
}

SALES_EVENTS = {key: label for key, label in EVENT_LABELS.items() if key.startswith("sales_")}
PURCHASE_EVENTS = {key: label for key, label in EVENT_LABELS.items() if key.startswith("purchase_")}
