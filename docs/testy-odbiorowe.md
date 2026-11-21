# Scenariusze odbioru

## Demonstracja

| Krok | Rola i ekran | Zmiana danych | Test |
|---|---|---|---|
| Inicjalizacja produktu | Proces demo, stan magazynowy | Stan 6, ruch początkowy +6 | DB-01, WEB-01 |
| Potwierdzenie 10 szt. | Handlowiec, szczegóły sprzedaży | Rezerwacja 6, brak 4, sprzedaż OCZEKUJE_NA_TOWAR | S-01, WEB-01 |
| Zamówienie brakujących 4 szt. | Zakupy, lista braków i zakup | Zakup ZAMOWIONE, w drodze 4, sugerowany zakup 0 | Z-01, WEB-01 |
| Przyjęcie 4 szt. | Magazynier, formularz przyjęcia | Stan 10, zakup PRZYJETE, rezerwacja 10, sprzedaż GOTOWE_DO_WYDANIA | Z-02, WEB-01 |
| Wydanie 10 szt. | Magazynier, szczegóły sprzedaży | Sprzedaż WYDANE, stan i aktywna rezerwacja 0, ruch wydania 10 szt. | S-04, WEB-01 |
| Weryfikacja historii | Kierownik, raporty i historia | Stan i wartość sprzedaży zgodne z dokumentami, zachowane zdarzenia | REP-01, WEB-01 |

## Macierz testów

| ID | Wymaganie | Rola i ekran lub warstwa | Dane i spodziewana asercja |
|---|---|---|---|
| DB-01 | NF-05 | Proces demo, baza | Migracja i inicjalizacja dwa razy. Brak duplikatów, brak ponownego księgowania stanu 6 i zachowanie stanu po operacjach. |
| DB-02 | F-02, F-03, NF-02 | Test bazy | PostgreSQL odrzuca zerową ilość pozycji, ujemną cenę, powtórzony SKU i numer dokumentu, błędny FK. Stan zerowy jest legalny. |
| DB-03 | NF-03 | Rola wykonawcza, baza | DDL oraz UPDATE, DELETE i TRUNCATE historii i ruchów są odrzucane. Odczyt, dopisywanie i legalne operacje działają. |
| S-01 | F-03, F-04 | Handlowiec, szczegóły sprzedaży | Pusty szkic pozostaje szkicem. Zamówienie na 10 przy stanie 6 ma rezerwację 6 i brak 4. |
| S-02 | F-04, NF-02 | Handlowcy, potwierdzenie | Dwa niezależne połączenia potwierdzają po 6 przy stanie 10. Rezerwacje 6 i 4 bez zakleszczenia. |
| S-03 | F-05 | Handlowiec, anulowanie | Dwa oczekujące zamówienia. Zwolniony zapas trafia najpierw do wcześniej potwierdzonego. Statusy i historia są zgodne. |
| S-04 | F-06 | Magazynier, wydanie | Częściowe pokrycie blokuje wydanie. Pełne wydanie jest możliwe raz, również przy równoczesnej próbie. |
| S-05 | F-03 | Handlowiec, szkic i szczegóły sprzedaży | Zmiana ceny katalogowej zachowuje cenę pozycji. Edycja potwierdzonej sprzedaży jest odrzucona. |
| S-06 | F-04, NF-02 | Handlowcy, potwierdzenie | Dwa równoczesne potwierdzenia tych samych produktów w odwrotnej kolejności kończą się bez zakleszczenia i przekroczenia zapasów. |
| Z-01 | F-07, F-08 | Zakupy, lista braków | Brak 4, otwarty zakup na 4. W drodze 4 i sugerowany zakup 0. |
| Z-02 | F-09 | Magazynier, przyjęcie | Przyjęcia 2 + 2 zmieniają zakup z częściowego na pełny, a sprzedaż na gotową do wydania. |
| Z-03 | F-09 | Magazynier, przyjęcie | Nadmiar odrzucony. Identyczne ponowienie zwraca ten sam dokument, zmieniona treść pod tym samym kluczem jest odrzucona. Jeden dokument i jeden ruch dla jednej pozycji. |
| Z-04 | F-09, NF-02 | Magazynierzy, przyjęcie | Przy pozostałości 4 równoczesne przyjęcia po 3 skutkują jednym przyjęciem i pozostałością 1. |
| TX-01 | F-06, F-09, F-11, NF-02 | Magazynier, usługi przyjęcia i wydania | Wymuszony błąd przy zapisie po zmianie stanu wycofuje stan, rezerwacje, dokumenty, ruchy, statusy i historię. |
| AUTH-01 | F-01, NF-01 | Gość i niewłaściwe role, sprzedaż | Brak dostępu dla gościa, niewłaściwej roli i obcego handlowca. Brak zmiany danych. |
| AUTH-02 | NF-01 | Uwierzytelniona rola, formularz biznesowy | POST bez tokenu przy włączonej kontroli CSRF i próba zapisu przez GET są odrzucone. |
| REP-01 | F-07, F-10, F-11 | Kierownik, raporty | Raporty odpowiadają ruchom, rezerwacjom, towarowi w drodze i wartości wydanej sprzedaży. |
| WEB-01 | F-03, F-04, F-06, F-08, F-09, NF-07 | Handlowiec, zakupy i magazynier, osobne sesje | Pełny scenariusz demonstracyjny w przeglądarce. Stan końcowy 0, rezerwacja rozliczona, historia kompletna. |

Testy współbieżności będą używać różnych połączeń PostgreSQL, barier, limitów czasu i wyników obu uczestników. Dodatkowe przypadki obejmą nieaktywne kartoteki, zerową rezerwację, wiele pozycji, stany końcowe i obce identyfikatory. Tabela opisuje przypadki planowane. Wyniki pojawią się po wykonaniu testów.
