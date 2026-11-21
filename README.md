# System zamówień, zakupów i magazynu dla hurtowni

Aplikacja do realizacji zamówień klientów, uzupełniania braków u dostawców i rozliczania operacji jednego magazynu. W projekcie stosujemy pełne wydania i dopuszczamy częściowe przyjęcia od dostawców.

## Uruchomienie lokalne

Wymagania to Docker z Compose oraz Make. Projekt używa Pythona 3.13.9, Django 5.2.19 i PostgreSQL 17.7.

```sh
make demo
```

Aplikacja jest dostępna pod adresem [http://127.0.0.1:8000](http://127.0.0.1:8000). Polecenie przygotowuje bazę, wykonuje migracje, ładuje fikcyjne dane i czeka na odpowiedź punktu zdrowia. Przy pierwszym uruchomieniu generuje hasła do lokalnego pliku `.env.warehouse-demo`. Ponowne uruchomienie zachowuje konta i dane. Do zatrzymania kontenerów z zachowaniem bazy służy `make down`.

| Rola | Login demonstracyjny | Zmienna z hasłem |
|---|---|---|
| Administrator | `demo-admin` | `DEMO_PASSWORD_ADMIN` |
| Handlowiec | `demo-handel` | `DEMO_PASSWORD_SALES` |
| Magazynier | `demo-magazyn` | `DEMO_PASSWORD_WAREHOUSE` |
| Zakupy | `demo-zakupy` | `DEMO_PASSWORD_PURCHASING` |
| Kierownik | `demo-kierownik` | `DEMO_PASSWORD_MANAGER` |

Konfiguracja demo jest lokalna. Ustawienia produkcyjne Django korzystają z osobnego trybu `APP_ENV=production` i wymagają konfiguracji sekretów, hostów i HTTPS. Migracje działają jako `warehouse_migrator`, a serwer aplikacji jako `warehouse_app`.

## Testy i dokumentacja

- `make test` uruchamia kontrolę migracji i testy Django na oddzielnej instancji PostgreSQL. Na końcu usuwa instancję testową wraz z jej wolumenem.
- [Wymagania i procesy](docs/projekt.md) opisują funkcje oraz planowane uprawnienia ról.
- [Model danych i architektura](docs/model-danych.md) opisuje relacje, blokady, indeksy oraz źródła diagramów.
- [Scenariusze odbioru](docs/testy-odbiorowe.md) obejmują docelowy proces od rezerwacji 6 sztuk i zakupu brakujących 4 po wydanie 10 sztuk.

## Stan projektu

Działają logowanie, pulpit z rolą, migracje PostgreSQL i dane demonstracyjne ze stanem początkowym 6 sztuk. Testy obejmują powtórne ładowanie danych, ograniczenia i uprawnienia bazy oraz podstawowe widoki sesji. Procesy sprzedaży i zakupów, raporty, test przeglądarkowy oraz generowanie DOCX są częścią kolejnych etapów.
