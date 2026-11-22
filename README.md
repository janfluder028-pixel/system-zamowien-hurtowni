# System zamówień, zakupów i magazynu dla hurtowni

Aplikacja do realizacji zamówień klientów, uzupełniania braków u dostawców i rozliczania operacji jednego magazynu. W projekcie stosujemy pełne wydania i dopuszczamy częściowe przyjęcia od dostawców.

## Uruchomienie lokalne

Wymagania to Docker z Compose oraz Make. Projekt używa Pythona 3.13.9, Django 5.2.19 i PostgreSQL 17.7.

```sh
make demo
```

Aplikacja jest dostępna pod adresem [http://127.0.0.1:8081](http://127.0.0.1:8081). Polecenie przygotowuje bazę, wykonuje migracje, ładuje fikcyjne dane i czeka na odpowiedź punktu zdrowia. Przy pierwszym uruchomieniu generuje hasła do lokalnego pliku `.env.warehouse-demo`. Ponowne uruchomienie zachowuje konta i dane. Do zatrzymania kontenerów z zachowaniem bazy służy `make down`.

| Rola | Login demonstracyjny | Zmienna z hasłem |
|---|---|---|
| Administrator | `demo-admin` | `DEMO_PASSWORD_ADMIN` |
| Handlowiec | `demo-handel` | `DEMO_PASSWORD_SALES` |
| Magazynier | `demo-magazyn` | `DEMO_PASSWORD_WAREHOUSE` |
| Zakupy | `demo-zakupy` | `DEMO_PASSWORD_PURCHASING` |
| Kierownik | `demo-kierownik` | `DEMO_PASSWORD_MANAGER` |

Konfiguracja demo jest lokalna. Ustawienia produkcyjne Django korzystają z osobnego trybu `APP_ENV=production` i wymagają konfiguracji sekretów, hostów i HTTPS. Migracje działają jako `warehouse_migrator`, a serwer aplikacji jako `warehouse_app`.

## Dostęp z sieci lokalnej

Aby udostępnić demo na konkretnym adresie maszyny z Dockerem, dodaj do `.env.warehouse-demo`:

```dotenv
COMPOSE_FILE=compose.yaml:compose.lan.yaml
DEMO_LAN_IP=10.50.60.10
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,10.50.60.10
```

Użyj adresu przypisanego do maszyny. Ponowne `make demo` udostępni aplikację na `http://10.50.60.10:8081` oraz na localhost. Port hosta można zmienić przez `DEMO_PORT`.

## Testy i dokumentacja

- `make test` uruchamia kontrolę migracji i testy Django na oddzielnej instancji PostgreSQL. Na końcu usuwa instancję testową wraz z jej wolumenem.
- `make e2e` uruchamia Playwright z osobnymi sesjami użytkowników i własną bazą demo. Raport HTML trafia do `artifacts/e2e/report/index.html`, wyniki JSON do `artifacts/e2e/results.json`, a zrzuty ekranów do `artifacts/e2e/screenshots/`.
- [Wymagania i procesy](docs/projekt.md) opisują funkcje oraz planowane uprawnienia ról.
- [Model danych i architektura](docs/model-danych.md) opisuje relacje, blokady, indeksy oraz źródła diagramów.
- [Scenariusze odbioru](docs/testy-odbiorowe.md) obejmują docelowy proces od rezerwacji 6 sztuk i zakupu brakujących 4 po wydanie 10 sztuk.

## Stan projektu

Pulpit udostępnia kartoteki, sprzedaż i zakupy zgodnie z rolą użytkownika. Handlowiec zapisuje szkic i potwierdza zamówienie. System rezerwuje dostępne sztuki według kolejności potwierdzeń. Dział zakupów widzi brak i towar w drodze oraz może przygotować szkic z sugerowanymi ilościami. Cena w nowej pozycji jest pobierana z kartoteki produktu przy zapisie szkicu. Rejestracja zakupu zapisuje fakt złożenia zamówienia u dostawcy.

Magazynier przyjmuje dostawę jednorazowo lub w partiach. Przyjęcie uzupełnia rezerwacje, a kompletne zamówienie można wydać. Ponowienie identycznego formularza przyjęcia zwraca ten sam dokument. W demonstracji można potwierdzić zamówienie na 10 sztuk przy stanie 6, zamówić i przyjąć brakujące 4 sztuki, a następnie wydać komplet.

Kierownik ma dostęp do raportu wydanej sprzedaży, stanów, braków i historii operacji. Magazynier może przeglądać ruchy i przechodzić do dokumentów magazynowych. Administrator tworzy i dezaktywuje konta oraz przypisuje role w aplikacji.

`make test` obejmuje DB-01–DB-03, S-01–S-06, Z-01–Z-04, TX-01, AUTH-01–AUTH-02 i REP-01. `make e2e` obejmuje WEB-01 i zarządzanie kontem na małym ekranie. Generowanie DOCX i automatyzacja ostatecznego odbioru należą do kolejnych etapów.
