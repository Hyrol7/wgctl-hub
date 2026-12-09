# Єдиний вхід (SSO)

Сайт з `--sso on` відкривається лише після входу через портал SSO: Caddy перед кожним запитом питає портал (`forward_auth`), і хто не увійшов, потрапляє на сторінку входу. Один вхід діє на всі такі сайти домену. Це додатковий шар поверх доступу за ключем WireGuard: на VPN-сайт людина так само має мати ключ із доступом до нього.

wgctl налаштовує лише Caddy. Сам портал ставите окремо; інструкція нижче для [Authelia](https://www.authelia.com/): одна програма на Go, на VPS бере приблизно 30–60 МБ пам'яті, вхід паролем + TOTP або ключем доступу (passkey).

## Що робить wgctl

- `sudo wgctl site set NAS --sso on|off` вмикає або вимикає перевірку для сайту, і на VPN-шляху, і на публічному (разом з `--paths` перевірка стоїть усередині дозволених шляхів).
- Перед перевіркою Caddy видаляє з запиту заголовки `Remote-User`, `Remote-Groups`, `Remote-Email`, `Remote-Name`; після входу їх ставить лише портал. Бекенд може довіряти їм, щоб знати, хто прийшов.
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

2. Секрети (лише root):

   ```sh
   sudo install -d -m 0700 /etc/authelia/secrets /var/lib/authelia
   for s in session storage jwt; do openssl rand -hex 64 | sudo tee /etc/authelia/secrets/$s >/dev/null; done
   sudo chmod 600 /etc/authelia/secrets/*
   sudo mkdir -p /etc/systemd/system/authelia.service.d
   printf '[Service]\nEnvironment=AUTHELIA_SESSION_SECRET_FILE=/etc/authelia/secrets/session\nEnvironment=AUTHELIA_STORAGE_ENCRYPTION_KEY_FILE=/etc/authelia/secrets/storage\nEnvironment=AUTHELIA_IDENTITY_VALIDATION_RESET_PASSWORD_JWT_SECRET_FILE=/etc/authelia/secrets/jwt\n' \
     | sudo tee /etc/systemd/system/authelia.service.d/wgctl.conf
   ```

   Ключ `storage` шифрує базу Authelia (секрети TOTP): без нього база не читається, тож збережіть його разом з резервними копіями.

3. Налаштування: візьміть [templates/authelia-configuration.yml.example](../../templates/authelia-configuration.yml.example), замініть `example.com` на домен хаба, впишіть правило для кожного сайту з SSO і збережіть як `/etc/authelia/configuration.yml`. Політика за замовчуванням `deny`: сайт без правила не відкриється нікому.

4. Користувачі (`/etc/authelia/users.yml`, 0600):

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

5. Запуск і перевірка: `sudo authelia validate-config --config /etc/authelia/configuration.yml`, потім `sudo systemctl enable --now authelia` і `curl -s 127.0.0.1:9091/api/health`.

## Портал і сайти

```sh
sudo wgctl site add auth http://127.0.0.1:9091 --note "SSO"
sudo wgctl grant LAPTOP auth          # кожному ключу, який входитиме на сайти з SSO
sudo wgctl site set nas --sso on
```

Якщо під SSO є публічний сайт, портал теж має бути публічним: `sudo wgctl site set auth --public on`.

Перший вхід: відкрийте сайт, увійдіть паролем, додайте TOTP або ключ доступу. Одноразовий код для цього Authelia пише у `/var/lib/authelia/notification.txt` (`sudo tail /var/lib/authelia/notification.txt`), поки не налаштовано пошту.

## Користувачі, права й головна сторінка

Користувачів можна вести у wgctl і в панелі (розділ «Користувачі»), а не правити `users.yml` вручну:

```sh
sudo wgctl sso user import                       # один раз: перенести наявних користувачів (паролі й 2FA лишаються)
echo 'пароль-довжиною-10+' | sudo wgctl sso user add anna --display "Анна" --role user --groups team --password-stdin
sudo wgctl sso user add guest                    # без --password-stdin: випадковий пароль, показується один раз
sudo wgctl sso user set anna --role admin --groups team
sudo wgctl sso user set anna --disabled on
sudo wgctl sso user reset-2fa anna               # TOTP і ключі доступу видалено, користувач додасть їх знову
sudo wgctl sso user rm guest
sudo wgctl sso user list
```

**Ролі.** Кожен користувач має одну роль: `admin` (вхід паролем і другим фактором), `user` (паролем) або `viewer` (лише перегляд, паролем). Роль доходить до сервісів як група з тією ж назвою в заголовку `Remote-Groups`, тож кожен сервіс зіставляє її зі своїми трьома ролями. Права «лише перегляд» забезпечує сам сервіс. Додаткові групи (`--groups`) — для доступу до окремих сайтів.

Пароль передається лише через stdin, не в командному рядку. wgctl пише `users.yml` сам (PBKDF2-SHA512, який Authelia читає), Authelia підхоплює файл без перезапуску, тож сесії не злітають.

**Хто може заходити на сайт.** `sudo wgctl site set nas --sso-allow "anna,group:team"`: після входу Caddy пропускає на сервіс лише цих користувачів і групи, решта бачить сторінку «Немає доступу». `--sso-allow none` знову пускає всіх, хто увійшов. Тоді в Authelia досить двох правил на весь домен: адмінам — пароль і другий фактор, решті — пароль:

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

**Ключі користувача.** `sudo wgctl set LAPTOP --owner anna`: VPN-сайти цього ключа з'являються на головній сторінці anna.

**Головна сторінка.** `sudo wgctl sso portal on` робить сам домен (`https://example.com`) публічним через Cloudflare. Після входу через SSO кожен бачить свої сайти: публічні, сайти з SSO, на які йому можна, і VPN-сайти його ключів. Щоб Authelia після входу вела сюди, у `configuration.yml` задайте `default_redirection_url: 'https://example.com'` у `session.cookies`. Сторінка входу теж має бути публічною: `sudo wgctl site set auth --public on`. Технічні сайти (API, прийом даних) прибирає з головної `sudo wgctl site set NAME --home off` або галочка в налаштуваннях сайту; сайти через VPN мають на головній зелені картки.

## Що варто знати

- Не використовуйте в правилах Authelia `networks`: для публічних сайтів портал бачить адресу Cloudflare, а не відвідувача.
- Бекенди з власним входом (вебпанелі) після SSO так само попросять свій пароль; SSO їх не замінює, а додає шар перед ними.
- Якщо Authelia не працює, сайти з SSO віддають помилку, а решта сайтів працює як завжди. Швидко зняти SSO: `sudo wgctl site set NAS --sso off`.
