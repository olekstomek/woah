# Przegląd starego `script.py` (2018) i co zostało poprawione

_English version: [REVIEW.en.md](REVIEW.en.md)_

Strona promocje.woah.com już nie istnieje, więc nowego kodu nie da się sprawdzić na prawdziwej stronie.
Zamiast tego w `tests/fixtures/fake_site.html` jest atrapa strony z tymi samymi selektorami, a testy
uruchamiają na niej prawdziwego Chrome'a w trybie headless. To właśnie ta atrapa wyłapała błąd A.4.

Analogia na cały refaktor: stary skrypt to jeden wielki `@Controller`, który sam otwiera połączenie
z bazą, parsuje request, liczy logikę i pisze do logu przez `System.out.println`. Nowy kod to
podział na warstwy, jak w aplikacji Springowej:

| Plik | Odpowiednik w Springu | Co robi |
|---|---|---|
| `woah/codes.py` | serwis domenowy / walidator | czysta logika: dzielenie i walidacja kodów |
| `woah/page.py` | adapter / klient HTTP (np. `RestTemplate` + DTO) | jedyne miejsce, które zna HTML strony |
| `woah/runner.py` | serwis aplikacyjny | pętla dodawania kodów, zależy od interfejsu, nie od Selenium |
| `woah/__main__.py` | `main` + konfiguracja | argumenty CLI, logowanie, tworzenie przeglądarki |

---

## A. Błędy, które naprawdę psuły działanie

### 1. `logs.print(...)` zamiast `logs.write(...)` (linia 110)
Obiekt pliku nie ma metody `print`, więc przy zablokowanym koncie leciał `AttributeError`.
Łapał go `except Exception` na dole i wypisywał "Incorrect login or blocked account or 'TextIOWrapper' object has no attribute 'print'".
Czyli dokładnie ta ścieżka, która miała chronić konto, kończyła się wyjątkiem.

Analogia: w Kotlinie to by się nie skompilowało. Python sprawdza to dopiero w chwili wykonania tej linii,
a ta linia wykonuje się tylko w rzadkim przypadku (blokada konta), więc nikt jej nie przetestował.
Wniosek: w językach dynamicznych rzadkie ścieżki błędów trzeba pokryć testem (`test_blocked_account_stops_with_single_screenshot`).

### 2. `NameError` w obsłudze błędów i w sprzątaniu
`file` i `logs` były otwierane wewnątrz `try`, po logowaniu. Jeśli wyjątek poleciał wcześniej
(np. nie znaleziono linku logowania), to `except` robił `logs.write(...)` na zmiennej, która nie istnieje,
a potem `file.close()` też by poleciał. W efekcie `driver.quit()` się nie wykonywał i zostawał wiszący Chrome.

Analogia: to jak zamykanie `Connection` w `catch`, zanim w ogóle zostało otwarte. W Javie robimy
`try-with-resources`, w Kotlinie `.use {}`, a w Pythonie `with` albo `try/finally`. Teraz `driver.quit()` jest w `finally`,
a logowanie idzie przez moduł `logging`, który nie wymaga ręcznego otwierania pliku.

### 3. Nieobsługiwany system kończył się `NameError`
Dla systemu innego niż Windows/Linux/macOS skrypt wypisywał "System not supportet" i jechał dalej,
a linię niżej `driver.maximize_window()` wywalał się, bo `driver` nie istniał.
Teraz problem znika w całości, bo nie wybieramy sterownika ręcznie (patrz C.3).

### 4. Popup po odrzuconym kodzie nie był zamykany, więc następny kod czytał stary komunikat
Popup był zamykany tylko po sukcesie. Po błędnym kodzie zostawał na ekranie, więc przy kolejnym kodzie
`wait.until(visibility_of_element_located('o-container'))` od razu zwracał ten stary popup ze starym tekstem.
Skutek: poprawny kod po błędnym mógł zostać zalogowany jako błędny, a blokada konta mogła zostać przeoczona.
Na atrapie strony stary przepływ dał dokładnie to: `good00000002` i `BLOCK0000001` zostały uznane za "odrzucone",
a skrypt jechał dalej mimo blokady.

Analogia: to jak czytanie odpowiedzi z bufora, którego nikt nie wyczyścił po poprzednim żądaniu.
Dostajesz odpowiedź, ale nie na swoje pytanie. Teraz `dismiss_result()` zamyka popup po każdym kodzie
i czeka, aż zniknie. Zrzut ekranu robiony jest przed zamknięciem, żeby było widać komunikat błędu.

### 5. Parsowanie pliku sklejało kody z różnych linii
```python
file.read().replace('\n', '').split('...')
```
Gdy w pliku były kody w osobnych liniach bez `...` między nimi, `replace` sklejał je w jeden 24-znakowy kod,
który potem był odrzucany jako za długi. README obiecywało, że działa i nowa linia, i separator, ale działało tylko jedno naraz.
Do tego plik zapisany na Windowsie ma `\r\n`, więc `\r` zostawało na końcu kodu i kod miał 13 znaków.

Teraz `split_codes()` traktuje separator i dowolne białe znaki jako granice, więc działają wszystkie warianty.

### 6. Sprawdzenie adresu strony tylko wypisywało komunikat
`if 'https://promocje.woah.com/' in url: ... else: print('The website address is not valid.')`
i skrypt jechał dalej, logując się na stronę, która mogła być czymkolwiek innym. Taki sprawdzian, który niczego nie zatrzymuje,
jest martwym kodem. Ostatecznie (po review, patrz F.6) `open()` w ogóle nie sprawdza adresu, bo przekierowanie nie jest błędem,
a to, czy jesteśmy na właściwej stronie, i tak weryfikuje logowanie (A.7): bez przycisku dodawania kodu skrypt kończy się `LoginError`.

### 7. Nie było sprawdzenia, czy logowanie się udało
Po kliknięciu "zaloguj" skrypt od razu szukał przycisku dodawania kodu. Złe hasło kończyło się ogólnym wyjątkiem
z mylącym komunikatem. Teraz `login()` rzuca `LoginError` z jasnym opisem, a program kończy się kodem wyjścia `2`.

---

## B. Bezpieczeństwo

### 1. Dane logowania w kodzie źródłowym
`emailLogin` i `password` były na sztywno w `script.py`. Wystarczy jeden `git commit -a`, żeby hasło trafiło do historii repo na zawsze.
Analogia z bankowości: to jak trzymanie hasła do bazy w `application.yml` w repo zamiast w Vault albo zmiennej środowiskowej.
Teraz: `WOAH_EMAIL` / `WOAH_PASSWORD` ze środowiska, a jeśli hasła brak, `getpass` pyta o nie bez wyświetlania na ekranie.

### 2. `--ignore-certificate-errors` na stronie z logowaniem
Ta flaga wyłącza weryfikację TLS, czyli dokładnie tę ochronę, która mówi "to na pewno jest serwer woah, a nie ktoś po drodze".
Analogia: `TrustAllCertificates` w `SSLContext`, które w systemie płatności nie przeszłoby żadnego code review.
Przy wpisywaniu hasła to otwarte drzwi dla ataku man-in-the-middle (np. w publicznym Wi-Fi).
(W starym kodzie opcje i tak nie były przekazywane do Chrome'a, patrz C.2, więc akurat ta flaga nic nie robiła. Usunięta.)

### 3. Zrzuty ekranu i logi z prawdziwymi kodami w repo
`logs.txt` i katalog `screenshots/` były w repozytorium. Zrzuty mogą pokazywać dane konta, a logi zawierały prawdziwe kody.
Teraz są w `.gitignore` i usunięte z repo. Prawdziwy `promotion_codes.txt` też jest ignorowany, w repo zostaje tylko `promotion_codes.example.txt`.

---

## C. Selenium i niezawodność

### 1. Stare API Selenium 3
`find_element_by_id`, `find_element_by_xpath` itd. zostały usunięte w Selenium 4.3, a `webdriver.Chrome("ścieżka")` w Selenium 4.10.
Na aktualnej wersji stary skrypt nie wystartowałby w ogóle. Teraz: `find_element(By.ID, ...)` i lokatory jako stałe.

### 2. `options` tworzone, ale nigdy nieprzekazane
`ChromeOptions` było konfigurowane (w tym `binary_location = "/usr/bin/chromium"`), ale `webdriver.Chrome(...)` dostawał tylko ścieżkę do sterownika.
Cała konfiguracja była martwym kodem. Gdyby była przekazana, `/usr/bin/chromium` zepsułby uruchomienie na Windowsie i macOS.

### 3. Binarki chromedriver w repo
Trzy pliki wykonywalne pod trzy systemy, każdy działa tylko z jedną wersją Chrome'a. Po aktualizacji przeglądarki
(czyli po kilku tygodniach) skrypt przestawał działać. Selenium Manager (od 4.11) sam dobiera i pobiera właściwy sterownik.
Analogia: zamiast commitować JAR-y do repo, deklarujesz zależność w `build.gradle.kts`.

### 4. Mieszanie `implicitly_wait(15)` z jawnymi `WebDriverWait`
Dokumentacja Selenium wprost odradza mieszanie obu: czasy oczekiwania potrafią się sumować w nieprzewidywalny sposób.
Teraz są tylko jawne oczekiwania na konkretne warunki.

### 5. `time.sleep(2)`, `time.sleep(2.5)` jako "czekanie na stronę"
Sztywny sleep jest albo za krótki (wolny internet, test się sypie), albo za długi (marnowany czas).
Zamienione na `wait.until(...)` dla konkretnego elementu. Zostaje tylko celowa, losowa przerwa między kodami,
żeby nie wyglądać jak bot. Jest wstrzykiwana do runnera (`sleep=`), więc testy nie czekają naprawdę.

### 6. Kruche selektory
`body > div.optanon-alert-box-wrapper > div.optanon-alert-box-bottom-top > div > a` psuje się, gdy ktoś doda jeden `div`.
Skrócone tam, gdzie się dało bez znajomości aktualnego HTML. Wszystkie selektory są teraz w jednym miejscu (`page.py`).

### 7. Brak baneru cookies kończył skrypt
Jeśli baner się nie pokazał (bo zgoda już zapisana), `wait.until(...)` rzucał `TimeoutException` poza `try`
i skrypt padał bez sprzątania. Teraz brak baneru jest ignorowany.

---

## D. Logika walidacji

### 1. `str.isalnum()` przepuszczało nie tylko ASCII
`"ążźćęółśńxyz".isalnum()` zwraca `True`, podobnie `"²"`. Teraz regex `[A-Za-z0-9]{12}`.
Analogia: `Character.isLetterOrDigit()` w Javie też przyjmuje Unicode. Do walidacji formatu lepszy jest jawny wzorzec.

### 2. Duplikaty były wysyłane
W `promotion_codes.txt` ten sam kod mógł być kilka razy. Każdy powtórzony kod to odrzucenie po stronie serwera,
a odrzucenia przybliżają blokadę konta, której skrypt właśnie chciał uniknąć. Teraz duplikaty są pomijane przed wysłaniem.

### 3. Licznik "kod 5 z 9" liczył też pominięte kody
Teraz walidacja dzieje się przed pętlą, więc numeracja dotyczy tylko kodów faktycznie wysyłanych.

---

## E. Struktura i styl

1. **Wszystko na poziomie modułu, bez funkcji i bez `if __name__ == "__main__"`.** Samo `import script` otwierało przeglądarkę.
   Niczego nie dało się przetestować. Teraz logika jest w funkcjach i klasach, a runner zależy od `Protocol`
   (odpowiednik interfejsu w Kotlinie), więc w testach podstawiamy `FakeSite`, tak jak mock repozytorium w teście serwisu.
2. **Każdy komunikat pisany dwa razy:** `print(...)` i `logs.write(...)` z tym samym tekstem. Moduł `logging` z dwoma handlerami
   (konsola i plik) robi to raz. To jak SLF4J z dwoma appenderami w Logbacku.
3. **Ogólne `except Exception` z mylącym komunikatem.** "Incorrect login or blocked account or ..." sugerowało przyczynę, która często nie była prawdziwa.
   Teraz osobno `LoginError`, osobno blokada konta, a nieoczekiwane błędy są logowane z pełnym stack trace (`log.exception`).
4. **Kody wyjścia.** Stary skrypt zawsze kończył się kodem 0. Teraz `0/1/2/3/4` mówi, co się stało, co przydaje się np. w cronie.
5. **camelCase zamiast snake_case.** `emailLogin`, `numberOfCodes` to nawyk z Javy/Kotlina. W Pythonie konwencja (PEP 8) to `email_login`.
6. **Literówki w komunikatach:** `supportet`, `ommited`, `numer`, `adressPage`, `poup`.
7. **Brak `requirements.txt`**, więc nie było wiadomo, z którą wersją Selenium skrypt działał. Teraz `selenium>=4.11,<5`.
8. **Konfiguracja na sztywno** (plik, separator, przerwy). Teraz argumenty CLI (`python -m woah --help`) plus `--dry-run`,
   który tylko sprawdza plik z kodami bez uruchamiania przeglądarki.

---

## F. Poprawki po code review refaktoru

Te punkty nie były błędami starego skryptu, tylko słabościami pierwszej wersji refaktoru.

1. **Zbyt ogólne selektory.** `o-container` (BEM) i `form-control` (Bootstrap) to klasy, które na prawdziwej
   stronie mogły oznaczać też layout albo ukryte pola logowania. Popup jest teraz szukany jako
   `#popupbox .o-container`, a pole kodu to pierwsze *widoczne* `.form-control`. Atrapa strony ma pułapki
   na oba przypadki: ze starymi selektorami test przeglądarkowy nie przechodzi.
2. **Częściowy wynik przy błędzie.** Wyjątek w środku pętli nie gubi już podsumowania: `add_codes` zwraca
   `RunSummary` z polem `aborted`, a `main` loguje, ile kodów dodano, odrzucono i ile zostało nieprzetworzonych.
   Analogia: commit częściowy w batchu zamiast rollbacku całego raportu.
3. **Circuit breaker.** Po 3 odrzuceniach z rzędu skrypt się zatrzymuje (`--max-rejections-in-row`).
   Nie znamy wszystkich komunikatów strony, więc np. wygasła sesja wyglądałaby jak "kod odrzucony",
   a skrypt wysyłałby dalej i mógł zablokować konto. Osobny status "nieznany komunikat" by tu nie pomógł,
   bo nie znamy też dokładnego tekstu odrzucenia.
4. **Logowanie.** Konfigurowany jest logger `woah`, nie root, a handlery są zamykane na końcu `main()`.
   Wcześniej każde wywołanie dokładało handlery (zdublowane linie, niezamknięty `woah.log`).
5. **Brak pliku z kodami** daje czytelny komunikat i kod wyjścia `4` zamiast tracebacku.
6. **`open()`** nie sprawdza już adresu po przekierowaniu, bo `driver.get()` i tak czeka na stronę.
7. **Duplikaty bez rozróżniania wielkości liter**, na wypadek gdyby serwis traktował `ABC…` i `abc…` jako ten sam kod.
8. **CI nie pomija po cichu testów w Chrome.** Z `WOAH_REQUIRE_BROWSER=1` brak przeglądarki to błąd, a nie skip.

---

## Testy

- `tests/test_codes.py`: dzielenie pliku, walidacja, duplikaty (także różniące się wielkością liter), bez przeglądarki.
- `tests/test_runner.py`: pętla dodawania na atrapie `FakeSite`, w tym blokada konta, kolejność "zrzut, potem zamknięcie popupu",
  limit odrzuceń z rzędu i częściowe podsumowanie po błędzie.
- `tests/test_cli.py`: `--dry-run`, brak pliku z kodami, brak wycieku handlerów logowania.
- `tests/test_page_browser.py`: Page Object w prawdziwym Chrome (headless) na `fake_site.html`. Lokalnie pomijany, jeśli nie ma Chrome'a;
  w CI (`WOAH_REQUIRE_BROWSER=1`) wtedy nie przechodzi.
- GitHub Actions uruchamia wszystko przy każdym pushu.

Czego nie da się sprawdzić: czy selektory i teksty komunikatów zgadzały się z prawdziwą stroną. Są przeniesione ze starego skryptu, z zawężeniami opisanymi w F.1.
