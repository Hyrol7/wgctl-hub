# Єдиний вхід (SSO)

Сайт з `--sso on` відкривається лише після входу через портал SSO: Caddy перед кожним запитом питає портал (`forward_auth`), і хто не увійшов, потрапляє на сторінку входу. Один вхід діє на всі такі сайти домену. Це додатковий шар поверх доступу за ключем WireGuard: на VPN-сайт людина так само має мати ключ із доступом до нього.

wgctl налаштовує лише Caddy. Сам портал ставите окремо; інструкція нижче для [Authelia](https://www.authelia.com/): одна програма на Go, на VPS бере приблизно 30–60 МБ пам'яті, вхід паролем + TOTP або ключем доступу (passkey).

## Що робить wgctl

- `sudo wgctl site set NAS --sso on|off` вмикає або вимикає перевірку для сайту, і на VPN-шляху, і на публічному (разом з `--paths` перевірка стоїть усередині дозволених шляхів).
- Перед перевіркою Caddy видаляє з запиту заголовки `Remote-User`, `Remote-Groups`, `Remote-Email`, `Remote-Name`; після входу їх ставить лише портал. Бекенд може довіряти їм, щоб знати, хто прийшов. На сайті без SSO їх теж видалено, як і написання з `_` (`Remote_User`), які застосунки на PHP і Python не відрізняють від справжніх.
- Сесійний cookie Authelia лишається на хабі: його не отримує жоден бекенд, із SSO чи без. Хто має цей cookie, той увійшов на всі сайти як його власник.
- Пароль у заголовку `Authorization` не впускає на сайт з SSO. Сам заголовок іде до бекенда без змін, тож токени самого застосунку працюють.
- `sudo wgctl sso` показує адресу порталу і сайти з SSO; `sudo wgctl sso --backend 127.0.0.1:9091` змінює адресу. Портал має бути на самому VPS (`127.0.0.1`).
- Сайт із зовнішнім бекендом (`--external`) і сайт самого порталу під SSO не ставляться.

## Встановлення Authelia

1. Пакет:

   ```sh
   sudo curl -fsSL https://www.authelia.com/keys/authelia-security.gpg -o /usr/share/keyrings/authelia-security.gpg
   echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/authelia-security.gpg] https://apt.authelia.com stable main" \
     | sudo tee /etc/apt/sources.list.d/authelia.list
   sudo apt update && sudo apt install authelia
   ```

2. Секрети (читає лише root і група `authelia`, від якої працює служба):

   ```sh
   sudo install -d -m 0750 -o root -g authelia /etc/authelia/secrets
   sudo install -d -m 0700 -o authelia -g authelia /var/lib/authelia
   for s in session storage jwt; do openssl rand -hex 64 | sudo tee /etc/authelia/secrets/$s >/dev/null; done
   sudo sh -c 'chown root:authelia /etc/authelia/secrets/* && chmod 640 /etc/authelia/secrets/*'
   sudo mkdir -p /etc/systemd/system/authelia.service.d
   printf '[Service]\nEnvironment=AUTHELIA_SESSION_SECRET_FILE=/etc/authelia/secrets/session\nEnvironment=AUTHELIA_STORAGE_ENCRYPTION_KEY_FILE=/etc/authelia/secrets/storage\nEnvironment=AUTHELIA_IDENTITY_VALIDATION_RESET_PASSWORD_JWT_SECRET_FILE=/etc/authelia/secrets/jwt\n' \
     | sudo tee /etc/systemd/system/authelia.service.d/wgctl.conf
   ```

   Ключ `storage` шифрує базу Authelia (секрети TOTP): без нього база не читається, тож збережіть його разом з резервними копіями.

3. Налаштування: візьміть [templates/authelia-configuration.yml.example](../../templates/authelia-configuration.yml.example), замініть `example.com` на домен хаба, впишіть правило для кожного сайту з SSO і збережіть як `/etc/authelia/configuration.yml`. Політика за замовчуванням `deny`: сайт без правила не відкриється нікому.

4. Користувачі (`/etc/authelia/users.yml`, root:authelia, 0640):

   ```sh
   authelia crypto hash generate argon2     # введіть пароль, скопіюйте рядок $argon2id$...
   ```

   ```yaml
   users:
     admin:
       displayname: 'Адміністратор'
       password: '$argon2id$...'
       email: admin@example.com
       groups: ['admins']
   ```

   wgctl сам додає `/etc/authelia/wgctl.yml`: Authelia перечитує користувачів після кожної зміни, звіряється з ними на кожному запиті, а паролі змінюються лише у wgctl.

5. Запуск і перевірка: `sudo authelia validate-config --config /etc/authelia/configuration.yml`, потім `sudo systemctl enable --now authelia` і `curl -s 127.0.0.1:9091/api/health`.

## Портал і сайти

```sh
sudo wgctl site add auth http://127.0.0.1:9091 --note "SSO"
sudo wgctl grant LAPTOP auth          # кожному ключу, який входитиме на сайти з SSO
sudo wgctl site set nas --sso on
```

Якщо під SSO є публічний сайт, портал теж має бути публічним: `sudo wgctl site set auth --public on`.

Перший вхід: відкрийте сайт, увійдіть паролем, додайте TOTP або ключ доступу. Для цього Authelia просить одноразовий код. Хаб одразу надсилає його людині в Signal: на номер із профілю SSO (`sudo wgctl sso user set anna --phone +380…` або «Дані користувача» в панелі), а якщо його немає, на номер із ключа, власник якого лише ця людина. Якщо номера немає або Signal не працює, код п'ять хвилин видно в панелі на сторінці користувача. У групу адмінів, журнал і лог сам код не потрапляє.

Коди хаб бере з файлу `/var/lib/authelia/notification.txt` (`notifier.filesystem`) і лише для користувачів, яких веде wgctl. Якщо в Authelia налаштовано пошту, коди йдуть листом, а хаб їх не бачить. Перевірити службу: `systemctl status wgctl-code.path`.

## Користувачі, права й головна сторінка

Користувачів можна вести у wgctl і в панелі (сторінка «Користувачі SSO»), а не правити `users.yml` вручну:

```sh
sudo wgctl sso user import                       # один раз: перенести наявних користувачів (паролі й 2FA лишаються)
echo 'River-7-under-stones' | sudo wgctl sso user add anna --display "Анна" --role user --groups team --password-stdin
sudo wgctl sso user add guest                    # без --password-stdin: випадковий пароль, показується один раз
sudo wgctl sso user set anna --role admin --groups team
sudo wgctl sso user set anna --disabled on
sudo wgctl sso user reset-2fa anna               # TOTP і ключі доступу видалено, користувач додасть їх знову
sudo wgctl sso user rm guest
sudo wgctl sso user list
```

**Ролі й групи.** Кожен користувач має одну роль: `admin`, `user` або `viewer` (лише перегляд). Кому потрібен другий фактор, вибирають окремо для кожного, див. нижче. Роль доходить до сервісів як група з тією ж назвою в заголовку `Remote-Groups`, тож кожен сервіс зіставляє її зі своїми трьома ролями. Права «лише перегляд» забезпечує сам сервіс. Додаткові групи (`--groups`) — для доступу до окремих сайтів. У панелі це «групи за замовчуванням» у профілі, а що насправді отримує кожен сайт, видно на сторінці користувача.

**Вимоги до пароля.** Від 10 символів, літери лише латинські, хоча б одна велика літера, одна маленька й одна цифра. Зі знаків дозволено лише ``!"№#$;%:?*()-_=+&^~\|]}[{/><``, пробіли не приймаються. Поширені паролі (`Password123!`, `Qwerty12345`), власний логін із цифрами й паролі з кількох однакових символів хаб відхиляє. Правила однакові на головній сторінці, за одноразовим посиланням, у панелі й у терміналі. Паролі, задані раніше, діють далі.

Пароль передається лише через stdin, не в командному рядку. wgctl пише `users.yml` сам (PBKDF2-SHA512, який Authelia читає), Authelia підхоплює файл без перезапуску, тож сесії не злітають.

**Хто може заходити на сайт і з якою роллю.** Один користувач може мати різні ролі на різних сайтах. Сайт задає, які стандартні ролі він приймає і які в нього власні групи, а потім видає їх:

```sh
sudo wgctl site set nas --sso-roles admin,user --sso-groups sound-editors,uploaders
sudo wgctl site grant nas anna --role admin --groups sound-editors
sudo wgctl site grant nas group:team --role user      # усі з групи SSO team
sudo wgctl site grant nas '*' --role profile          # усі, хто увійшов, зі своєю роллю і групами
sudo wgctl site revoke nas '*'
```

Після входу Caddy пропускає лише тих, хто має призначення на цьому сайті; решта бачить сторінку «Немає доступу». Роль є такою ж групою: призначення може мати одну групу чи кілька, стандартні (`admin`, `user`, `viewer`) і власні групи сайту, наприклад лише `--groups sound-editors`. Для такого призначення Caddy перезаписує для бекенда `Remote-Groups` саме на ці групи (`admin,sound-editors`), тож сервіс бачить права на цьому сайті, а не глобальні. `--role profile` лишає групи, які дав портал (глобальну роль і групи користувача), і лише для ролей, які сайт приймає. Якщо підходить кілька призначень, перемагає особисте, далі група SSO, далі `*`. Заголовки особи від відвідувача, як і раніше, видаляються перед перевіркою. Сайт, якому вмикають `--sso on`, починає з `*` (усі, хто увійшов, як і раніше); `wgctl site list --json` показує `sso_roles`, `sso_groups` і `sso_grants`. Форма 1.x `--sso-allow "anna,group:team"` працює й далі і дає призначення `profile` (`none` = `*`).

**Кілька змін разом.** `wgctl access apply` бере пакет JSON зі stdin (сайти ключів і локацій, TCP-сервіси, ролі, групи й призначення сайтів, власники ключів), спершу перевіряє його весь і застосовує з одним перезавантаженням Caddy: усе або нічого, `--dry-run` лише перевіряє. Ним користується сторінка «Доступи» панелі.

```sh
echo '{"sites": {"nas": {"grant": {"bob": {"role": "user", "groups": ["uploaders"]}}, "revoke": ["carl"]}},
       "keys": {"laptop": {"grant": ["nas"], "owners_add": ["bob"]}},
       "services": {"rdp": {"add": ["laptop"]}}}' | sudo wgctl access apply
```

**Оновлення з 1.x.** Перший запуск 1.9 перетворює список доступу кожного сайту на призначення, тож ніхто не отримує і не втрачає доступу: користувач зі списку (а з порожнім списком — кожен користувач, яким керує wgctl) отримує на цьому сайті свою нинішню роль і додаткові групи, група зі списку — призначення `profile`, а якщо файл користувачів ведеться вручну, порожній список стає `*`. Стан до перенесення зберігається в `/etc/wgctl/backup/state.json.before-v4`.

**Термін дії.** Обліковому запису гостя чи підрядника можна задати останній день: поле **Діє до** в панелі або `sudo wgctl sso user set anna --expires 2027-01-31` (`none` знімає). За три дні хаб нагадає людині в Signal і групі адмінів, а після цього дня закриє вхід. Щоб поновити, задайте нову дату. Останнього адміна, який ще може ввійти, хаб так не закриває, а лише пише про це.

**Пароль знає лише людина.** Замість того, щоб придумувати пароль і передавати його, надішліть запрошення: у вікні «Новий користувач» або `sudo wgctl sso user add ira --phone +380671234567 --invite`. Хаб надсилає в Signal посилання на головну сторінку, де людина сама задає пароль. Без номера або коли Signal не працює, посилання один раз показується адміну. Воно діє добу й лише раз, нове скасовує попереднє. Забутий пароль відновлюється так само: «Надіслати посилання» на сторінці користувача або `sudo wgctl sso user invite ira`; старий пароль діє, доки не задано новий, 2FA лишається. Потрібна ввімкнена головна сторінка (`sudo wgctl sso portal on`).

**Зміна пароля.** На головній сторінці внизу є «Мій пароль»: теперішній пароль і новий двічі. Після зміни всі входи цієї людини закриваються (без Redis Authelia перезапускається, і входять знову всі). На 15 хвилин є п'ять спроб.

**Вхід заблоковано.** Після кількох неправильних паролів поспіль Authelia на деякий час не пускає людину навіть із правильним (`regulation` у `configuration.yml`). Панель показує це в переліку й на сторінці користувача, з кнопкою **Розблокувати**; те саме в терміналі: `sudo wgctl sso user unblock anna`. Якщо пароль вводила не вона, його підбирають: краще зачекати й подивитися «Останні входи».

**Другий фактор вибірково.** Спершу його питають у всіх адмінів (правила нижче). `sudo wgctl sso user set anna --2fa on|off` або кнопка в картці користувача вмикає його кожному окремо: перша зміна переписує в `configuration.yml` правило `group:admin` на службову групу `group:2fa` (копія зберігається, нинішні адміни лишаються з другим фактором, Authelia перезапускається), далі досить файлу користувачів. Новий адмін і той, кому дали групу admin, отримують другий фактор одразу; решта входить без нього, доки його не ввімкнути.

**Вигляд сторінки входу.** `sudo wgctl sso look --theme dark --logo hub` задає тему (`auto`, `light`, `dark`, `grey`, `oled`) і логотип; свій PNG: `base64 -w0 logo.png | sudo wgctl sso look --logo -`. Повернути як було: `--reset`.

Тоді в Authelia досить двох правил на весь домен: адмінам — пароль і другий фактор, решті — пароль:

```yaml
access_control:
  default_policy: deny
  rules:
    - domain: ['example.com', '*.example.com']
      subject: 'group:admin'
      policy: two_factor
    - domain: ['example.com', '*.example.com']
      policy: one_factor
```

**Ключі користувача.** Ключ може мати кількох власників, а користувач кілька ключів: `sudo wgctl set LAPTOP --owners anna,bob`, `--owner-add bob`, `--owner-rm bob` (`--owner anna` замінює всіх, як у 1.x). VPN-сайти цього ключа з'являються на головній сторінці кожного власника.

**Головна сторінка.** `sudo wgctl sso portal on` робить сам домен (`https://example.com`) публічним через Cloudflare. Після входу через SSO кожен бачить свої сайти: публічні, сайти з SSO, на які йому можна, і VPN-сайти його ключів. Щоб Authelia після входу вела сюди, у `configuration.yml` задайте `default_redirection_url: 'https://example.com'` у `session.cookies`. Сторінка входу теж має бути публічною: `sudo wgctl site set auth --public on`. Технічні сайти (API, прийом даних) прибирає з головної `sudo wgctl site set NAME --home off` або галочка в налаштуваннях сайту; сайти через VPN мають на головній зелені картки. З 24 грудня до 7 січня сторінка святкова (сніг, гірлянда, привітання); вимкнути: `sudo wgctl sso portal --festive off`.

![Головна сторінка користувача](../img/home.png)

**Запити з головної сторінки.** Під сайтами кожен бачить «Мої пристрої» (свої ключі й до якого дня вони діють) і «Мої запити». Попросити можна про три речі, і без відповіді адміністратора нічого не відкривається:

- сайт: на сторінці «Немає доступу» кожного сайту є кнопка «Попросити доступ». Закриті для людини сайти ніде не перелічуються, просити можна лише про той, адресу якого вона знає;
- довший термін свого ключа: за 14 днів до кінця й після нього. Про ключ, який вимкнув адміністратор, просити не можна;
- «Пристрій загублено»: критичне повідомлення в групу. Ключ працює, доки адміністратор його не вимкне.

Просити можуть лише користувачі SSO, не більше п'яти запитів на добу (про загублений пристрій приймається завжди) і один відкритий запит про одне й те саме; після відмови просити про те саме можна через добу. Відповіді зберігаються 30 днів, людина бачить їх на головній і отримує в Signal.

У панелі на них відповідають на сторінці «Запити»: час (1, 7, 30 днів або назавжди), групи на сайті, а для сайту через VPN ще й ключі. З термінала:

```sh
sudo wgctl request list
sudo wgctl request approve 12 --days 7 --groups viewer    # сайт; для сайту через VPN ще --keys laptop
sudo wgctl request approve 13 --days 90                   # ключ: ще 90 днів
sudo wgctl request refuse 14 --text "Зверніться до бухгалтерії"
```

Доступ на час закривається сам після останнього дня; доступ, виданий вручну на сторінці «Доступи», лишається. Після відкату на версію, старішу за 1.25, закривати його нікому: заберіть доступ вручну.

## Вхід для застосунків поза VPN (OIDC)

Authelia може бути постачальником входу OpenID Connect для сайтів і застосунків, які працюють не через цей хаб: за Cloudflare Access або з власним входом OIDC (Grafana, Portainer, ваші проєкти). Логіни, ролі й вибір, кому потрібен другий фактор, ті самі, що й для сайтів з SSO.

Що потрібно: користувачі ведуться в wgctl (`sudo wgctl sso user import`) і сторінка входу публічна (`sudo wgctl site set auth --public on`), бо застосунки й Cloudflare звертаються до неї з інтернету.

```
sudo wgctl sso oidc on              # ключі підпису створюються самі
sudo wgctl sso oidc                 # адреси для застосунків: issuer, discovery, token, jwks
```

wgctl пише розділ `identity_providers.oidc` в окремий файл `/etc/authelia/oidc.yml` і додає drop-in `authelia.service.d/wgctl-oidc.conf`, щоб Authelia читала його після `configuration.yml`. Перед кожною зміною wgctl перевіряє всю конфігурацію (`authelia validate-config`); якщо Authelia її не приймає, файл повертається як був. Authelia читає OIDC лише при старті, тому кожна зміна клієнтів її перезапускає: сесії живуть у пам'яті, усі користувачі SSO входять заново.

**Cloudflare Access.** `sudo wgctl sso oidc client add cf --cloudflare КОМАНДА` (КОМАНДА — як у `КОМАНДА.cloudflareaccess.com`). Секрет покажеться один раз. У Cloudflare: Zero Trust → Integrations → Identity providers → Add → OpenID Connect; App ID `cf`, Client secret, Auth URL `https://auth.example.com/api/oidc/authorization`, Token URL `https://auth.example.com/api/oidc/token`, Certificate URL `https://auth.example.com/jwks.json`, увімкніть PKCE, OIDC Claims `preferred_username`, `groups`. Потім у застосунку Access виберіть цей вхід і задайте правила за claim `groups` (`admin`, `user`, `viewer` або ваші групи).

**Власний застосунок.** `sudo wgctl sso oidc client add grafana --name Grafana --redirect https://grafana.example.org/login/generic_oauth`. Застосунок налаштовується за discovery-адресою `https://auth.example.com/.well-known/openid-configuration` з client_id і секретом; scopes `openid profile email groups`, PKCE S256 обов'язковий. Застосунок без сервера (SPA, мобільний): `--public`, без секрету. Секрет передається `client_secret_basic`; якщо застосунок уміє лише POST, `--auth-method client_secret_post`.

**На головній сторінці.** Застосунок стоїть поруч із сайтами в тих, хто може в нього входити. Його адреса береться з адреси повернення; іншу задайте через `sudo wgctl sso oidc client set grafana --url https://grafana.example.org/`, а `--url none` прибирає картку. Cloudflare Access не має власної сторінки, тож без `--url` не показується. У панелі все це на сторінці «Застосунки».

**Хто може входити.** `--site САЙТ` пускає тих самих, хто має доступ до цього сайту з SSO, а сторінка «Доступи» видає обидва доступи однією клітинкою. Або власний список: `--allow "anna,group:ops"` при додаванні або `sudo wgctl sso oidc client set ID --allow ...`; без списку — усі користувачі SSO. Решта отримує відмову від Authelia, застосунок про них не дізнається. Новий секрет: `client set ID --new-secret` (старий одразу перестає діяти). Те саме в панелі: «Користувачі SSO» → «Застосунки (OIDC)»; увімкнення, новий секрет і видалення потребують коду.

Застосунок отримує в ID-токені `preferred_username` (логін), `name`, `email` і `groups`. Для застосунку, прив'язаного до сайту (`--site`), це групи саме цього сайту, без прив'язки — власна роль і групи користувача. Застосунок, що суворо звіряє видані scope, побачить там `wgctl_groups` замість `groups`; якщо він через це не впускає, зніміть прив'язку (`--site none`). Групи сайту потребують Caddy 2.8 або новішого. Прив'язуйте обліковий запис у застосунку до `sub` або `preferred_username`. Не давайте логін видаленої людини комусь іншому: застосунки сприймуть нового користувача за старого.

**Як закрити доступ.** Вимкнений або видалений користувач одразу втрачає сайти з SSO і не може знову увійти в застосунок. Сесія, вже відкрита в застосунку поза хабом, належить йому самому: закрийте її там. Уже виданий токен діє до години. Новий пароль, скидання другого фактора або кнопка **Вийти скрізь** закривають старі сесії. Якщо сесії в Redis (нижче), вийде лише ця людина; без Redis Authelia перезапускається і всі входять знову.

**Сесії в Redis.** Authelia тримає сесії у своїй пам'яті, тож кожен її перезапуск виводить усіх. Щоб цього не було, встановіть Redis і перенесіть сесії туди:

```bash
sudo apt install redis-server && sudo systemctl disable --now redis-server
sudo wgctl sso sessions on
```

Стандартна служба Redis не потрібна: wgctl запускає власний екземпляр `wgctl-sessions` без мережі, із сокетом, який може відкрити лише користувач `authelia`. Сесії в ньому зашифровані секретом Authelia і переживають перезавантаження VPS. Під час переходу всі один раз увійдуть заново. Повернути як було: `sudo wgctl sso sessions off`. Якщо `configuration.yml` уже містить свій `redis`, спершу приберіть його. У резервну копію сесії не потрапляють: на новому сервері виконайте `sso sessions on` ще раз.

**Хто зараз у системі.** На сторінці «Користувачі SSO» видно, хто ввійшов і які сайти відкривав за останні 5 хвилин, а на сторінці людини ще й відкриті сесії: коли вхід, остання дія, чи був другий фактор. У терміналі: `sudo wgctl sso online`. Сесії видно, лише коли вони в Redis; сайти хаб бере з журналу Caddy, тож сайт із вимкненим журналом (`--log off`) тут не з'явиться. Для сесії, запам'ятаної на пристрої, Authelia не записує часу останньої дії.

## Що варто знати

- Не використовуйте в правилах Authelia `networks`: для публічних сайтів портал бачить адресу Cloudflare, а не відвідувача.
- Бекенди з власним входом (вебпанелі) після SSO так само попросять свій пароль; SSO їх не замінює, а додає шар перед ними.
- Якщо Authelia не працює, сайти з SSO віддають помилку, а решта сайтів працює як завжди. Швидко зняти SSO: `sudo wgctl site set NAS --sso off`.

## Після перезавантаження SSO не працює

Пакет Authelia має правило `/usr/lib/tmpfiles.d/authelia.conf`, яке під час кожного запуску сервера ставить права 0640 на все в `/etc/authelia`, зокрема на папки, і тоді в `secrets` не можна зайти. Від версії 1.26 хаб сам замінює його файлом `/etc/tmpfiles.d/authelia.conf`; якщо такий файл уже є, хаб його не чіпає.

Якщо `sudo journalctl -u authelia -b` показує `permission denied`, служба не може прочитати свої файли. До перезавантаження цього не видно: запущена Authelia прочитала їх раніше. Панель попереджає про таке в «Потребує уваги» й у Signal. Виправлення:

```sh
sudo sh -c 'chown root:authelia /etc/authelia/secrets /etc/authelia/secrets/* /etc/authelia/users.yml'
sudo sh -c 'chmod 640 /etc/authelia/secrets/* /etc/authelia/users.yml; chmod 750 /etc/authelia/secrets'
sudo chown -R authelia:authelia /var/lib/authelia
sudo systemctl reset-failed authelia; sudo systemctl restart authelia
```
