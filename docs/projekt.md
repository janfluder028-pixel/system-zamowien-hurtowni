# Wymagania i procesy

System obsługuje jeden magazyn. Ilości wyraża w pełnych sztukach, a ceny w PLN. Sprzedaż kończy się kompletnym wydaniem. Zakup dopuszcza wiele przyjęć. Zakres obejmuje obsługę operacyjną od szkicu sprzedaży do wydania oraz raportowanie tego procesu.

| ID | Wymaganie funkcjonalne |
|---|---|
| F-01 | Logowanie sesyjne i dostęp według roli oraz właściciela dokumentu. |
| F-02 | Kartoteki klientów, dostawców i produktów z aktywacją i dezaktywacją. Nowe szkice korzystają z aktywnych kartotek. |
| F-03 | Szkic sprzedaży z pozycjami i zapisaną ceną jednostkową. Po potwierdzeniu pozycje są zablokowane. |
| F-04 | Potwierdzenie sprzedaży uruchamia przydział dostępnych sztuk. Braki są kolejkowane według daty potwierdzenia i ID, osobno dla każdego produktu. |
| F-05 | Anulowanie sprzedaży przed wydaniem zwalnia rezerwacje i uruchamia ponowny przydział. |
| F-06 | Jedno kompletne wydanie gotowej sprzedaży rozlicza stan, rezerwacje i ruchy. |
| F-07 | Lista braków pokazuje popyt bez rezerwacji, ilość w drodze i sugerowany zakup. |
| F-08 | Zakupy mogą utworzyć szkic z listy braków, zapisać złożenie zamówienia u dostawcy lub anulować szkic. |
| F-09 | Przyjęcie częściowe lub pełne zwiększa stan i rozdziela zapas. Ponowienie identycznej operacji zwraca zapisany rezultat. |
| F-10 | Raporty prezentują stan, braki, historię ruchów i sprzedaż według dat wydania. |
| F-11 | Historia zapisuje wykonawcę, dokument, czas, typ operacji i przejścia statusów. |
| F-12 | Administrator zarządza kontami i rolami. |

| ID | Wymaganie niefunkcjonalne |
|---|---|
| NF-01 | Zmiany przez POST, walidacja po stronie serwera, kontrola CSRF i własności. |
| NF-02 | Atomowe operacje i deterministyczna kolejność blokad w PostgreSQL. |
| NF-03 | Osobne role migracyjne i wykonawcze. Historia i ruchy dostępne dla aplikacji do odczytu i dopisywania. |
| NF-04 | Paginacja w bazie, stabilne sortowanie, indeksy dla często używanych filtrów i złączeń. |
| NF-05 | Powtarzalne środowiska demo i testów oraz automatyczne generowanie dokumentacji. |
| NF-06 | Responsywny interfejs z polskimi komunikatami, walidacją i filtrami. |
| NF-07 | Testy obejmują rzeczywiste uprawnienia PostgreSQL, niezależne połączenia i pełną ścieżkę przeglądarkową. |

## Macierz uprawnień

| Rola | Widoki | Zmiany |
|---|---|---|
| Handlowiec | Klienci, produkty, dostępność, własne zamówienia i ich historia | Tworzenie i edycja własnego szkicu, potwierdzenie, anulowanie własnego zamówienia przed wydaniem |
| Magazynier | Stany, produkty, ruchy, potwierdzona sprzedaż, wysłane zakupy | Przyjęcie dostawy i wydanie gotowego zamówienia |
| Zakupy | Dostawcy, produkty, braki, zamówienia zakupu | Tworzenie, edycja i anulowanie szkicu, rejestracja złożenia zamówienia |
| Kierownik | Wszystkie operacje, historia, raporty | Podgląd |
| Administrator | Wszystkie widoki | Kartoteki, konta, role i operacje wszystkich ról |

Serwer sprawdza również dostęp do dokumentu i wszystkich identyfikatorów wskazanych w formularzu. Ukrycie niedostępnej akcji w interfejsie uzupełnia kontrolę serwerową.

## Obieg dokumentów

| Operacja | Stan początkowy | Wynik |
|---|---|---|
| Potwierdzenie sprzedaży | SZKIC z pozycjami | GOTOWE_DO_WYDANIA przy pełnym pokryciu, w pozostałych przypadkach OCZEKUJE_NA_TOWAR |
| Uzupełnienie zapasu | OCZEKUJE_NA_TOWAR | GOTOWE_DO_WYDANIA po pełnym pokryciu wszystkich pozycji |
| Anulowanie sprzedaży | SZKIC, OCZEKUJE_NA_TOWAR lub GOTOWE_DO_WYDANIA | ANULOWANE, zwolnione sztuki trafiają do kolejki |
| Wydanie | GOTOWE_DO_WYDANIA z pełną rezerwacją | WYDANE, pojedynczy dokument wydania |
| Złożenie zakupu | SZKIC z pozycjami | ZAMOWIONE |
| Anulowanie zakupu | SZKIC | ANULOWANE |
| Przyjęcie zakupu | ZAMOWIONE lub CZESCIOWO_PRZYJETE | CZESCIOWO_PRZYJETE lub PRZYJETE po pokryciu wszystkich pozycji |

### Reguły ilościowe

- Dostępność to stan fizyczny pomniejszony o sumę aktywnych rezerwacji. Suma rezerwacji mieści się między zerem a stanem fizycznym.
- Przy potwierdzeniu, przyjęciu i zwolnieniu rezerwacji priorytet ma najwcześniejsze potwierdzone zamówienie z niepokrytą pozycją. Przy remisie decyduje ID.
- Towar w drodze to zamówiona ilość minus zaksięgowane przyjęcia w zakupach otwartych. Sugerowany zakup to maksimum z zera i różnicy między popytem bez rezerwacji a towarem w drodze.
- Wartość sprzedaży wynika z wydanych ilości i cen zapisanych w pozycjach. Raport filtruje dane według daty wydania.

[Diagram procesu](diagrams/proces.mmd) i [scenariusze odbioru](testy-odbiorowe.md) pokazują pełny obieg zamówienia.
