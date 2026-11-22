# Model danych i architektura

- [Model konceptualny](diagrams/koncepcja.mmd)
- [ERD logiczny](diagrams/erd.mmd)
- [Architektura aplikacji](diagrams/architektura.mmd)

## Model fizyczny

| Relacja | Klucz i podstawowe ograniczenia |
|---|---|
| Customer, Supplier | ID, nazwa, dane kontaktowe, flaga aktywności, daty |
| Product | ID, unikalny SKU, nazwa, nieujemna cena katalogowa, flaga aktywności, daty |
| ProductStock | Unikalny FK produktu, nieujemny stan fizyczny |
| SalesOrder, PurchaseOrder | ID, unikalny numer, status, autor, FK kontrahenta, daty |
| SalesOrderLine, PurchaseOrderLine | ID, FK zamówienia i produktu, unikalna para zamówienie–produkt, dodatnia ilość, nieujemna cena |
| StockReservation | Unikalny FK pozycji sprzedaży, nieujemna ilość, status aktywna, zwolniona lub rozliczona |
| GoodsReceipt | ID, FK zakupu, czas, wykonawca |
| GoodsReceiptLine | ID, FK przyjęcia i pozycji zakupu, dodatnia ilość, unikalna para przyjęcie–pozycja |
| GoodsIssue | ID, unikalny FK sprzedaży, czas, wykonawca |
| GoodsIssueLine | ID, FK wydania i pozycji sprzedaży, dodatnia ilość, unikalna para wydanie–pozycja |
| StockMovement | ID, FK produktu, typ, dodatnia wielkość ruchu, czas, wykonawca i źródło operacji |
| DomainEvent | ID, typ zdarzenia, dokument, wykonawca lub proces systemowy, czas, poprzedni i nowy status, kontekst |
| ReceiptOperation | ID, FK zakupu, klucz operacji, skrót treści, FK rezultatu. Unikalna para zakup–klucz |

Identyfikatory i ilości to liczby całkowite, a ceny mają dwa miejsca dziesiętne. Numery dokumentów korzystają z bezpiecznych współbieżnie sekwencji. Klucze obce dokumentów i historii chronią powiązane rekordy przed usunięciem. Kierunek ruchu wynika z typu operacji, wielkość ruchu jest dodatnia. Zmiana stanu i ruch zapisują się razem, także przy inicjalizacji demo.

## Normalizacja

1. **1NF.** Pozycje dokumentów i przyjęć są w osobnych tabelach. Każdy wiersz pozycji dotyczy jednego produktu lub jednej pozycji źródłowej.
2. **2NF.** Ilość i cena zapisana w pozycji zależą od całej pary zamówienie–produkt. Nazwa produktu i jego cena katalogowa zależą od produktu i pozostają w kartotece.
3. **3NF.** Dane kontrahenta zależą od jego klucza i pozostają w kartotece. Pozostałość do przyjęcia i wartości zamówienia są wyliczane. Cena w pozycji opisuje warunki konkretnej transakcji. Stan fizyczny jest świadomie utrzymywaną projekcją ruchów, zapisywaną z nimi atomowo.

## Współbieżność

Usługi wykonują mutacje w transakcjach PostgreSQL. Przed blokowaniem zbierają produkty operacji i produkty zamówień, których status może się zmienić. Najpierw blokują wiersze stanu według ID, a następnie dokumenty w kolejności sprzedaż, zakup oraz według ID w ramach typu. Po zablokowaniu ponownie odczytują pozycje, statusy, rezerwacje i pozostałe ilości. Gdy zmiana szkicu lub kolejki ujawni dodatkowy wymagany wiersz, transakcja wycofuje się i ponawia z rozszerzonym zbiorem. Ponowienia całej transakcji mają limit i dotyczą rozpoznanych konfliktów współbieżności.

Każdy produkt dostaje swój wiersz stanu przy utworzeniu. Wydanie wykorzystuje unikalność dokumentu wydania i ponowną kontrolę stanu. Przy przyjmowaniu dostawy identyczna para klucz–treść zwraca zapisany dokument przed sprawdzeniem pozostałości. Zmiana treści pod tym samym kluczem jest błędem. Pozostałość pochodzi z sumy utrwalonych przyjęć.

## Indeksy i skala

Unikalne indeksy obejmują SKU, numery dokumentów oraz klucze z tabeli modelu. Planowane indeksy list obejmują pary status–data oraz autor–data i kontrahent–data. Kolejka korzysta z indeksów produktów w pozycjach, aktywnych rezerwacji i dat potwierdzenia. Ruchy korzystają z indeksów produkt–czas, typ–czas i wykonawca–czas, a klucze obce przyjęć i wydań umożliwiają przejście do dokumentu źródłowego. Indeksy czasu i ID obsługują domyślne sortowanie ruchów oraz historii. Raport sprzedaży korzysta z daty wydania. Weryfikacja indeksów na faktycznych zapytaniach nastąpi po implementacji.

Przy 10 tys. produktów, 100 tys. zamówień sprzedaży, średnio 4 pozycjach na zamówienie i 1 mln ruchów, przykładowy budżet na rekord wynosi odpowiednio 256, 240, 128 i 192 bajty. Mnożenie przez liczności daje około 270 MB na te cztery tabele. Przy orientacyjnym narzucie indeksów równym połowie uzyskujemy około 405 MB. To szacunek podzbioru schematu, bez rezerwacji, zakupów, przyjęć, wydań, historii, WAL, kopii i narzutu aktualizacji. Rozmiar całej bazy wymaga osobnej wyceny pozostałych relacji lub pomiaru po załadowaniu jawnego zbioru testowego.

## Granice odpowiedzialności

Widoki i formularze obsługują HTTP, prezentację i walidację wejścia. Usługi domenowe kontrolują rolę, własność, reguły i transakcje. ORM odpowiada za zapis, a baza egzekwuje ograniczenia rekordów i powiązań. Rola migracyjna zarządza schematem. Rola wykonawcza ma tylko potrzebne uprawnienia, z odczytem i dopisywaniem w historii oraz rejestrze ruchów.

### Inicjalizacja schematu

Migracje tworzą dwie sekwencje numerów zamówień. PostgreSQL nadaje prefiks i kolejny numer przy zapisie, a unikalność numeru wymusza indeks. Trigger tworzy wiersz stanu z ilością 0 przy zapisie kartoteki produktu. Załadowanie stanu demonstracyjnego zapisuje 6 sztuk i odpowiadający ruch w jednej transakcji.

Inicjalizacja ról i przydział uprawnień są powtarzalne. Konto wykonawcze nie jest właścicielem schematu, nie tworzy tabel i ma rejestry ruchów oraz zdarzeń w trybie odczytu i dopisywania. Konto migracyjne dostaje uprawnienie do tworzenia baz wyłącznie w izolowanym środowisku testowym.
