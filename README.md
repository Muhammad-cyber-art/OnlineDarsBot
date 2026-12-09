# Online Dars MVP

Django/DRF + Aiogram 3 + React Telegram Mini App + PostgreSQL + Redis + LiveKit SFU.
Faqat jonli dars, maxfiy kirish, rollar, lokal yozuv va Telegram orqali fayl ulashish mavjud. Analitika, davomat, quiz, baholash, MinIO va Egress yo‘q.

## Tuzilma

```text
backend/
  config/             # environment sozlamalari, URL
  users/              # Telegram identity, imzolangan session, desktop login
  classrooms/
    models.py         # LessonRoom, RoomMembership, RoomInvite
    permissions.py
    serializers.py
    views.py
    webhooks.py       # LiveKit participant_joined reconciliation
    services/         # LiveKit, Telegram, admin rollari
    migrations/
    tests.py          # avtomatlashtirilgan xavfsizlik tekshiruvlari
bot/main.py           # Aiogram webhook, FSM (Redis), inline sharing
frontend/src/
  main.jsx            # React Mini App va a’zolar paneli
  recording.js        # MediaRecorder, audio mixing, IndexedDB
deploy/               # Nginx, LiveKit, frontend Docker build
docker-compose.yml
.env.example
```

## Windows kompyuterda lokal ishga tushirish

Lokal muhit tayyorlangan. Loyiha papkasidagi quyidagi fayllarni ikki marta bosing:

- `start-local.cmd` - Django, LiveKit va React ni fon rejimida yoqadi va teacher kirish havolasini brauzerda ochadi.
- `teacher-login.cmd` - ishlayotgan server uchun yangi teacher kirish havolasini ochadi.
- `student-login.cmd` - student uchun 90 soniyalik havolani chiqaradi. Uni Incognito oynada yoki boshqa brauzerda oching.
- `stop-local.cmd` - faqat shu launcher ishga tushirgan, PID va boshlanish vaqti mos keladigan servislarni to'xtatadi.

Frontend: http://127.0.0.1:5173 . Teacher hisobida `Lokal sinov darsi` xonasi yaratilgan.

Yagona sozlamalar fayli loyiha ildizidagi `.env`. Lokal launcher, Django va bot shu fayldan foydalanadi. SQLite baza `.local/development.sqlite3`, loglar `.local/*.log` da turadi. `.local/` Git va Docker build kontekstlaridan chiqarilgan. Production `.env` va PostgreSQL o'zgartirilmaydi. Lokal sozlamalar faqat launcher jarayonlari uchun beriladi; Windows tizim sozlamalariga yozilmaydi.

LiveKit v1.13.11 rasmiy Windows amd64 arxividan yuklandi va rasmiy SHA256 checksum bilan tekshirildi. Uni `.local/tools/livekit-server.exe` dan topasiz. Windows LiveKit CPU monitoring qo'llanmasligi haqida log yozishi mumkin; signal serveri va room API ishlashi alohida tekshirildi.

Teacher va student test hisoblari haqiqiy Telegram hisoblari emas; ularning ID qiymatlari manfiy va faqat LOCAL_DEV=1, LOCAL_DEMO_ENABLED=1 holatida ishlatiladi. Bu hisoblar orqali haqiqiy Telegram xabari/fayli yuborish bloklangan. Hozir lokal ovoz, ekran, yozuvni yuklab olish, kalit va rollarni sinash mumkin. Telegram bot va fayl yuborish uchun haqiqiy bot tokeni, user ID va bot webhook uchun HTTPS manzil kerak. Bot tokensiz yozuvni yakunlash/darsni tugatishdagi Telegram upload xato qaytaradi; lokal yozuvlar saqlanadi. Faqat lokal yozuvni tekshirishda brauzerning Stop sharing tugmasidan foydalaning va tayyor yozuvni Yuklab olish tugmasi bilan saqlang.

Real lokal integratsiya tekshiruvi:

```powershell
.\.venv\Scripts\python.exe scripts/smoke-local.py
```

Bu tekshiruv lokal demo xonadagi taklifni yangilaydi, student bilan kalitni tekshiradi va ruxsatlarni vaqtincha o'zgartirib qaytaradi. Brauzer mikrofoni/ekranini avtomatik yozmaydi.


### Yagona .env sozlamalari

`.env` lokal loyiha uchun yagona konfiguratsiya manbasi. `.local/environment.json` endi ishlatilmaydi. `BOT_TOKEN` mavjud qiymati saqlangan; uni chat yoki Git orqali ulashmang. `verify-bot.cmd` Telegram `getMe` so'rovi bilan tokenni tekshiradi va haqiqiy `BOT_USERNAME` ni `.env` ga saqlaydi. Bu buyruq xabar yubormaydi va webhookni o'zgartirmaydi.

- `LOCAL_DEV=1`: lokal SQLite va lokal kesh. Testlar `SQLITE_TEST=1` bo'lsa alohida test bazasini ishlatadi.
- `LOCAL_DEMO_ENABLED=1`: faqat lokal teacher/student kirish tugmalari uchun. HTTPS tunnel orqali haqiqiy hisoblar bilan sinashda uni `0` qiling.
- `TEACHER_IDS=`: haqiqiy teacher Telegram user ID'lari. User ID hozir noma'lum bo'lsa bo'sh qoldiriladi. Bot Telegram'ga ulangach shaxsiy chatda `/id` yuborib, chiqqan ID ni shu yerga yozing; keyin backend'ni qayta ishga tushiring va botda `/start` qiling.
- `.env` ni o'zgartirgandan keyin `stop-local.cmd`, keyin `start-local.cmd` ni bosing. Python servislarida tashqaridan berilgan environment qiymatlari `.env` dan ustun turadi; launcher qiymatlarni `.env` dan oladi.
- Bot kodi ham `.env` ni o'qiydi. `APP_URL` lokal HTTP bo'lsa faqat lokal servislar ishlatiladi; Telegram uchun `start-tunnel.cmd` orqali HTTPS rejimini yoqing.
- Docker Compose production konteynerlarida `LOCAL_DEV`, `LOCAL_DEMO_ENABLED`, `SQLITE_TEST`, `DEBUG` majburan `0`; backend va LiveKit ichki manzillari konteyner nomlariga moslanadi. Deploydan oldin `.env` dagi `APP_URL`, `LIVEKIT_PUBLIC_URL`, `ALLOWED_HOSTS` va boshqa public qiymatlarni haqiqiy domenlarga almashtirish zarur.

Konfiguratsiya tekshiruvlari:

```powershell
.\.venv\Scripts\python.exe scripts/env_config.py check
.\.venv\Scripts\python.exe scripts/env_config.py verify
.\.venv\Scripts\python.exe -m unittest discover -s scripts/tests -v
```

## Telegram uchun vaqtinchalik HTTPS tunnel

`start-tunnel.cmd` ni ikki marta bosing. Cloudflare Quick Tunnel ishga tushadi, yangi HTTPS manzil `.env` dagi `APP_URL` ga yoziladi, botning webhook'i va Darslar menyusi avtomatik yangilanadi. `start-local.cmd` ham `TUNNEL_ENABLED=1` bo'lsa shu rejimga o'tadi. Jarayon Windows tizim xizmatiga o'rnatilmaydi; kompyuter va internet yoqilgan bo'lishi kerak.

- `stop-tunnel.cmd` yoki `stop-local.cmd` barcha shu loyiha servislarini to'xtatadi. Faqat mos PID va ishga tushgan vaqtga ega jarayonlar to'xtatiladi. Shu tunnelga tegishli Telegram webhook olib tashlanadi; pending update'lar tashlab yuborilmaydi.
- Tunnel qayta yoqilganda manzil o'zgaradi. Eski bot xabaridagi tugma ishlamasa `/start` ni qayta yuboring. Yangi Darslar menyusi ham yangi manzilni oladi.
- `.local/tools/cloudflared.exe` rasmiy Cloudflare Windows executable; yuklangan asset rasmiy SHA256 digest bilan tekshirildi.
- Kirish servisi faqat `127.0.0.1:8090` da ishlaydi. Tunnel aynan shu servisga ulangan. React'ning `frontend/dist` build'i beriladi; Vite development serveri internetga uzatilmaydi.
- `/api/internal/identity`, `/api/livekit/webhook`, `.env`, frontend manba fayllari va boshqa ichki yo'llar ommaviy servisda ochilmaydi. Tashqaridan kelgan `X-Bot-Secret` va `X-Telegram-ID` sarlavhalari olib tashlanadi. `/telegram/webhook` da Telegram secret token tekshiriladi.
- Tunnel rejimida `DEBUG=0` va `LOCAL_DEMO_ENABLED=0`. Eski demo bearer sessiyalari va demo desktop kirish kodlari ham rad etiladi. Haqiqiy kirish botning `/start` tugmalari yoki Darslar menyusi orqali amalga oshadi.
- Haqiqiy Telegram ID olish uchun botga `/id` yuboring. Shu sonli ID `.env` dagi `TEACHER_IDS` ga operator tomonidan yoziladi. ID avtomatik ravishda birinchi kirgan odamga berilmaydi.
- HTTPS tunnel bot, Mini App, rollar va fayl yuborishni sinash uchun. LiveKit hozir ham lokal tarmoq manzilida. Ommaviy HTTPS orqali xona media tokeni so'ralganda tushunarli xabar beriladi; internetdagi jonli ovoz/ekran ishlashi hali da'vo qilinmaydi. WebRTC media ulanishini alohida sozlash kerak.

Joriy manzil `.env` dagi `APP_URL` da. Tunnel ulanish logi `.local/cloudflared.err.log`, bot loglari `.local/bot.*.log` da.

Tekshirish:

```powershell
.\.venv\Scripts\python.exe scripts/check_tunnel.py
.\.venv\Scripts\python.exe scripts/env_config.py webhook-status
```

`check_tunnel.py` ommaviy HTTPS, yopiq yo'llar va webhook imzosini tekshiradi. U foydalanuvchiga Telegram xabari yubormaydi; xabarsiz bo'sh update bilan yetkazishni tekshiradi.

## Media ulanmagan paytdagi xona oqimi

Xona ochish, yaratish yoki unga qo'shilish media tokenini avtomatik so'ramaydi. Xona boshqaruvi LiveKit ulanishidan alohida ishlaydi. `GET /api/rooms/UUID` javobidagi `media.available` maydoni jonli ulanish tugmasi holatini belgilaydi. Jonli ulanish mavjud bo'lmasa ham teacher/admin taklif yaratishi, a'zolarni boshqarishi, administrator tayinlashi, Telegram guruhini bog'lashi va material yuborishi mumkin. Studentga boshqaruv amallari ko'rsatilmaydi; backend huquqlarni ham tekshiradi.

- Jonli media mavjud bo'lganda foydalanuvchi alohida Jonli darsga ulanish tugmasini bosadi.
- Telegram HTTPS tunnelida lokal `ws://127.0.0.1` manzili bilan jonli ulanish taklif etilmaydi. Token endpointining kutilgan `503` javobi va `media_not_configured` kodi gateway orqali saqlanadi; u umumiy `502` xatosiga aylantirilmaydi. Ichki `500` traceback javoblari esa ommaviy tomonga chiqarilmaydi.
- Darsni tugatish xona yopilishini yozuv yuborishdan oldin bajaradi. Telegram xatosi darsni ochiq qoldirmaydi; yuborilmagan yozuvlar brauzerda qoladi.
- Tugagan xonani qayta ochib yozuv/materiallarni ulashish mumkin. Yangi taklif va a'zolar ruxsatini o'zgartirish yopiladi.
- Favicon `/assets/favicon.svg` da, eski `/favicon.ico` so'rovi ham shu ikonka bilan javoblanadi.
- Backend va gateway kodini tunnel manzilini almashtirmasdan yangilash: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/local.ps1 -Action reload-app -NoBrowser`. Frontend o'zgarsa bundan oldin `frontend` papkasida `npm.cmd run build` bajaring.

## ID yozmasdan admin va guruh tanlash

Mini App'da guruh/user ID yoziladigan asosiy maydonlar olib tashlangan.

- Administrator: xona a'zosini ismi bilan qidiring va Admin qilish tugmasini bosing. Boshqa foydalanuvchi uchun Telegram'dan foydalanuvchi tanlash tugmasi botning shaxsiy chatini ochadi; botdagi Administrator tanlash tugmasi Telegram native user picker'ini chiqaradi. Tanlovdan keyin Xonaga qaytish tugmasi yangilangan Mini App'ni ochadi.
- Guruh: Telegram'dan guruh tanlash tugmasi botga olib boradi. Botdagi Guruh tanlash Telegram native group picker'ini ochadi. Telegram kerak bo'lsa botni qo'shish va administrator huquqini berishni so'raydi. Server foydalanuvchi va botning administratorligini mustaqil tekshiradi. Xonada guruhning nomi ko'rinadi.
- Mini App'ga qaytishda xona ma'lumotlari focus/visibility hodisasi orqali yangilanadi; davriy polling yo'q.
- Tanlovlar 10 daqiqalik, bir martalik, tanlovni boshlagan foydalanuvchi va xonaga bog'langan. Eski keyboard request_id'si, boshqa actor, huquqi qaytarib olingan actor yoki takroriy complete so'rovi qabul qilinmaydi.
- Native tanlangan yangi foydalanuvchi botga hali /start yubormagan bo'lsa ham room admin sifatida saqlanishi mumkin. U botga o'zi kirgach xonani ko'radi; bot boshlanmaguncha unga shaxsiy xabar/fayl yuborish imkoniyati kafolatlanmaydi.
- `POST /api/rooms/UUID/selection` {kind:admin/group} tanlov havolasini yaratadi. `GET /api/rooms/UUID/selection/TOKEN` holatni qaytaradi. `/api/internal/selections/TOKEN` faqat ichki bot credential bilan ishlaydi va public gateway/Nginx'da yopiq.
- Botning `/cancel` yoki Bekor qilish tugmasi tanlovni bekor qiladi. Qaytadan tanlash eski shu-xona tanlovini bekor qiladi. Lokal backend qayta yoqilsa uning xotira keshi tozalanadi, shunda tanlashni yangidan boshlang. Production Redis keshini ishlatadi.
- Eski raqamli admin/bind API va bot buyruqlari moslik uchun saqlangan; Mini App'ning asosiy oqimida ulardan qo'lda foydalanish talab qilinmaydi.

## Kalitni qayta yozmasdan darsga kirish

Asosiy ulashish usuli - tayyor taklif havolasi. Teacher/admin xona ichidagi Darsga taklif bo'limidan Telegram'da taklif yuborish yoki Taklifni nusxalash ni bosadi. Qabul qiluvchi bot havolasini ochadi va Darsni ochish tugmasidan foydalanadi; AccessKey yozishi shart emas. Telegram birinchi kirishda Start tasdig'ini so'rashi mumkin.

- Havola `join_1_TOKEN_PROOF` formatidagi start payload ishlatadi. Proof server HMAC imzosi bo'lib, xona, token va AccessKey hashiga bog'langan. AccessKey'ning o'zi URL ichiga yozilmaydi. Payload Telegram'ning 64 belgi chegarasidan oshmaydi.
- Tayyor havola o'zi kirish ruxsati hisoblanadi. Uni olgan yangi foydalanuvchi faqat student bo'lib qo'shiladi; mic/screen/admin huquqi berilmaydi. Faqat kerakli qatnashchilarga ulashing. Bu alohida ikki faktorli autentifikatsiya emas.
- Yangi odam uchun taklif faol, muddati tugamagan va dars ochiq bo'lishi shart. Linkni yangilash oldingi taklif bilan yangi odamlar kirishini to'xtatadi. Kicked a'zo to'g'ri havola bilan ham qayta kira olmaydi.
- Oldin qo'shilgan, chiqarilmagan a'zo qayta kirishda kalit yozmaydi. Taklif yangilanishi uning mavjud a'zoligini bekor qilmaydi. Tugagan darsdagi o'z a'zoligi orqali arxiv/materiallarni ochishi mumkin.
- Joriy taklif xona ochilganda avtomatik ko'rsatiladi. Uni qayta ulashish uchun yangi kalit yaratish va eski taklifni bekor qilish shart emas. `GET /api/rooms/UUID/invite` joriy tayyor taklifni qaytaradi; faqat managerlar uchun. AccessKey plaintext qayta tiklanmaydi.
- Botdagi `/invite ROOM_ID` ham joriy taklifni qayta ishlatadi. Inline ulashish Darsga kirish URL tugmasini beradi va AccessKey'ni alohida yubormaydi.
- Eski link + AccessKey xabarini butunligicha botga yuborish yoki Mini App'ga joylash mumkin. Link va kalit avtomatik ajratiladi. Kalit alohida xabarda bo'lsa uni ham botga yuborish mumkin. Eski `join_TOKEN` va qo'lda key kiritish zaxira usul sifatida saqlangan.
- Qo'lda kirish tafsilotlari UI'da alohida ochiladigan bo'limga ko'chirilgan. Yangi AccessKey faqat yaratilgan javobda ko'rinadi; DB'da faqat hash saqlanadi.
- `.env` dagi Django secret o'zgartirilsa tayyor havola proof'lari ham o'zgaradi. Oddiy bot/backend restart esa secret saqlangan holda havolani buzmaydi.

Tekshirish:

```powershell
.\.venv\Scripts\python.exe backend/manage.py test classrooms users
.\.venv\Scripts\python.exe -m unittest discover -s scripts/tests -v
cd frontend
npm.cmd test
npm.cmd run build
```

## Faylni hammaga ulashish va qulay boshqaruv

Xonadagi Fayl va yozuvlarni ulashish bo'limida qabul qiluvchi tanlanadi: o'zim, barcha ruxsatli a'zolar, bog'langan guruh yoki alohida a'zo. Fayl tanlashning o'zi uni yubormaydi; foydalanuvchi izohni tekshirib, yuborish tugmasini bosadi. Barcha a'zolar rejimi faqat shu xonaning faol, chiqarilmagan a'zolarini oladi. Demo hisoblari va o'chirilgan hisoblar kiritilmaydi.

- Upload progress brauzer yuborgan haqiqiy baytlar bo'yicha ko'rsatiladi. Keyingi Telegram yetkazish bosqichi alohida yozuv bilan bildiriladi.
- Fayl birinchi muvaffaqiyatli qabul qiluvchiga yuklanadi; qolganlar uchun shu botga tegishli Telegram file_id qayta ishlatiladi. Serverda encoding, alohida worker yoki doimiy binary arxiv yo'q.
- Har bir qabul qiluvchi uchun yetkazildi, yuborilmadi, kutilmoqda, ruxsat o'zgargan yoki natija noma'lum holati beriladi. Bir qabul qiluvchi xatosi qolganlarni to'xtatmaydi. Telegram /start qilinmagan yoki bloklangan bo'lsa yetkazish muvaffaqiyatsiz bo'lishi mumkin.
- Qayta yuborish faqat oldin yetkazilmagan/kutilayotgan odamlarga bajariladi. Har bir yuborish oldidan jo'natuvchi va qabul qiluvchining xona ruxsati qayta tekshiriladi. Keyin chiqarilgan odamga qayta yuborilmaydi.
- Tarmoq uzilib Telegram natijasi noma'lum bo'lsa, avtomatik takror yuborilmaydi. Avval Telegram chatini tekshirish kerak. Tashqi Telegram API bilan exactly-once yetkazish kafolati berilmaydi.
- Har bir faylga upload_id beriladi. Takror so'rov avvalgi saqlangan natijani qaytaradi; shu ID bilan qabul qiluvchini/izohni o'zgartirib boshqa fayl yuborish qabul qilinmaydi.
- Yuborish bir HTTP so'rovda cheklangan vaqt davomida bajariladi. Ulgurilmagan qabul qiluvchilar keyingi explicit retry uchun qoladi. Platformada bir vaqtda bitta fayl tarqatiladi.
- So'nggi 10 yuborishning metadata va Telegram file_id'si 24 soat keshda saqlanadi. Bu doimiy materiallar arxivi emas. Lokal xotira keshi backend restartida yo'qoladi; production Redis ishlatadi. Binary fayllar keshga yoki DB'ga yozilmaydi. Vaqtinchalik upload har qanday natijada tozalanadi.
- Lokal video yozuv barcha maqsadli qabul qiluvchilar bo'yicha yakunlanmaguncha brauzerda qoladi. Qisman yetkazilgan yozuvni hisobotdagi retry orqali davom ettirish mumkin.

A'zolarni boshqarish: ism bo'yicha qidirish, rol filtrlari, talabalarning mikrofon ruxsatini birga olish, chiqarilganlar ro'yxati va qayta kirishga ruxsat berish qo'shilgan. Student qaytarilganda mikrofon/ekran ruxsati avtomatik berilmaydi. Teacher roli himoyalangan, admin tayinlash/olish faqat teacher vakolatida qoladi.

Taklif uchun 1 soat, 24 soat yoki 7 kun preset bor. Taklifni yopish eski havola bilan yangi odamlar kirishini to'xtatadi; mavjud a'zolikni o'chirmaydi.

Qo'shimcha API:

- `POST /api/rooms/UUID/upload`: file, target=all/group/self/USER_ID, upload_id, note.
- `GET /api/rooms/UUID/deliveries`: faqat xona boshqaruvchisi uchun yetkazish holatlari.
- `POST /api/rooms/UUID/deliveries/DELIVERY_UUID/retry`: ruxsatlarni qayta tekshirgan holda yetkazilmaganlarga qayta yuborish.
- `POST /api/rooms/UUID/members/USER_ID` {action:restore}: a'zoga qayta kirish ruxsati.
- `POST /api/rooms/UUID/invite/revoke`: joriy takliflarni yopish.

## VPS ishga tushirish

Linux VPS, Docker Engine + Compose v2, domen va ishonchli TLS sertifikat kerak. Ushbu ishchi kompyuterga Docker o‘rnatilmagan; VPS deploy bu yerda bajarilmadi.

1. `.env.example` dan `.env` yarating. Barcha secret/password qiymatlarini almashtiring. `TEACHER_IDS` — asosiy o‘qituvchilarning Telegram raqamlari emas, sonli Telegram user ID ro‘yxati.
2. `lessons.example.com` va `rtc.example.com` DNS A yozuvlarini VPS public IP manziliga yo‘naltiring. IPv6 sozlanmagan bo‘lsa AAAA yozuv qo‘ymang.
3. `deploy/nginx.conf` dagi domenlarni almashtiring. Ikkala domenni qoplaydigan sertifikatni `deploy/certs/fullchain.pem` va `deploy/certs/privkey.pem` joyiga qo‘ying. Sertifikatni VPS’da ACME mijoz bilan yangilang va nginx reload qiling.
4. `.env` dagi `APP_URL`, `LIVEKIT_PUBLIC_URL`, `ALLOWED_HOSTS`, `BOT_USERNAME`, `BOT_TOKEN` ni to‘ldiring. `BOT_USERNAME` boshida @ bo‘lmasin. `BOT_WEBHOOK_SECRET` faqat A–Z, a–z, 0–9, _ va - belgilaridan iborat bo‘lsin.
5. `LIVEKIT_API_KEY` ni o‘zgartirsangiz `deploy/livekit.yaml > webhook.api_key` ni ham aynan moslang. Secret `LIVEKIT_KEYS` environment orqali uzatiladi.
6. Firewall: TCP 80/443, TCP 7881 va UDP 50000–50100 ni oching. PostgreSQL, Redis, backend va LiveKit signal porti internetga chiqarilmagan.
7. BotFather: `/setdomain` orqali Mini App domenini, Main Mini App URL ni va `/setinline` orqali inline rejimini sozlang.
8. Ishga tushiring:

```bash
cp .env.example .env
# Yuqoridagi sozlamalarni to‘ldiring
docker compose build
docker compose up -d
docker compose logs --tail=80 backend bot livekit nginx
```

Migration alohida bir martalik konteynerda backend’dan oldin bajariladi. `backend/venv` avvalgi lokal muhit bo‘lib, image ichiga olinmaydi. Eski SQLite DB yangi custom user modelga avtomatik ko‘chirilmaydi.

Bot Telegram webhook ishlatadi; davriy HTTP polling yo‘q. LiveKit eventlari webhook va SDK eventlari orqali keladi. Bitta bot nusxasini yuriting.

## Foydalanish

- Teacher botda `/start`, keyin `/create Dars nomi` yoki Mini App’da xona yaratadi.
- `/invite ROOM_UUID` maxfiy `https://t.me/BOT?start=join_TOKEN` va AccessKey yaratadi. Kalit faqat hash ko‘rinishida DB’da saqlanadi. Yangi taklif eskisini bekor qiladi; mavjud a’zolik saqlanadi.
- Student havolani ochadi, botga kalit kiritadi, so‘ng Mini App’ga kiradi.
- Teacher/admin kompyuterda bot bergan 90 soniyalik bir martalik desktop havolasini ochishi mumkin. Havola faqat shaxsiy kirish uchun; ulashilmasin. Session 8 soat amal qiladi.
- UI’dan mikrofonni yoqing va ekran ulashing. Teacher/admin ekranni ulashganda mikrofon ham yoqiladi va lokal yozuv avtomatik boshlanadi. Brauzer ruxsatlarini tasdiqlash kerak.
- Ekran yozish uchun desktop Chrome/Edge tavsiya etiladi. Telegram mobil WebView ko‘pincha getDisplayMedia/MediaRecorder’ni qo‘llamaydi; u holda UI desktop kirishni ko‘rsatadi. HTTPS majburiy (localhost bundan mustasno).
- Student mikrofon/ekranni faqat berilgan ruxsat bilan yoqa oladi. `grant_mic` mikrofonni masofadan majburan yoqmaydi; student o‘zi yoqadi. `mute` publish ruxsatini olib, faol audio trekini ham SFU’da to‘xtatadi.
- Teacher UI’da admin berishi/olishi yoki botda `/promote ROOM_UUID TELEGRAM_ID`, `/demote ROOM_UUID TELEGRAM_ID` yuborishi mumkin. Oddiy foydalanuvchi avval botni /start qilgan bo‘lishi kifoya. Admin teacher rolini va boshqa admin tayinlash huquqini ololmaydi.
- Botni guruhga administrator qilib qo‘shing; xona boshqaruvchisi, shu bilan birga guruh administratori guruh ichida `/bind ROOM_UUID` yuboradi. Xonaga istalgan begona guruhni bog‘lashga ruxsat berilmaydi.
- Yozuv/materialni o‘zingizga, bog‘langan guruhga yoki shu xonaning ruxsatli a’zosiga yuboring. Shaxsiy qabul qiluvchi avval botni ishga tushirgan bo‘lishi kerak.

## Yozuv va resurslar

MediaRecorder VP8/Opus yozadi; server hech qanday encoding yoki render qilmaydi. LiveKit ovoz uchun Opus speech preset, echo cancellation, noise suppression va auto gain ishlatadi.

Yozuv taxminan 1,8 GB ga yetguncha bitta WebM faylda davom etadi. Chegarada yangi MediaRecorder va alohida fayl ochiladi; qismlar bir yozuv sessiyasi ID va tartib raqamiga ega. Avvalgi 2 daqiqalik yoki 32 MiB bo‘lib tashlash qaytarilmagan. OPFS worker/IndexedDB orqali diskka bosqichma-bosqich saqlash saqlanadi.

Yozuv ekran videosi, o‘z mikrofoningiz va shu mijoz obuna bo‘lgan remote audio treklaridan yig‘iladi. Screen audio mavjud bo‘lsa ham aralashtiriladi. Brauzer ulashilayotgan tab ovozini va remote ovozni bir vaqtda tutsa, takroriy audio kelmasligi uchun butun tizim ovozini tanlamang; LiveKit xonasining o‘z tabini system audio bilan yozmang.

Yozuvni to‘xtatish oxirgi ma’lumotni kutadi, faylni yopadi va keyin tayyor deb belgilaydi. Brauzer qulab tushsa, oldin flush qilingan ma’lumotlar qolishi mumkin, lekin yakunlanmagan videoning to‘liq ochilishi kafolatlanmaydi. Bunday yozuv “yakunlanmagan” deb ko‘rsatiladi va avtomatik yuborilmaydi. Muhim yozuvni kompyuterga yuklab oling; sayt ma’lumotlarini tozalash lokal nusxalarni o‘chiradi.

Cloud Telegram Bot API limitidan past turish uchun har bir yuklama maksimum 45 MiB. Katta tashqi fayllarni foydalanuvchi oldindan bo‘lishi kerak; server ularni qayta ishlamaydi. WebM sendDocument bilan original fayl sifatida ketadi, MP4 ga konvertatsiya qilinmaydi.

Backend faylni disk-backed upload handler bilan /tmp ga oladi va shu request davomida Aiogram orqali uzatadi. Alohida og‘ir worker yo‘q. Muvaffaqiyatda ham, xatoda ham vaqtinchalik fayl yopilib o‘chiriladi. Brauzerdagi yozuv faqat muvaffaqiyatli yuborilgach o‘chadi. Tarmoq javobi yo‘qolsa qayta yuborish Telegram’da dublikat yaratishi mumkin; exactly-once delivery da’vo qilinmaydi.

Compose /tmp ni cheklangan tmpfs sifatida ajratadi, Docker log rotation yoqilgan. Tmpfs RAM hisobidan ishlaydi; diskni to‘ldirmaydi. PostgreSQL va Redis volume’lari doimiydir. Ularni backup qiling. Telegram fayllari DB yoki VPS diskida arxivlanmaydi.

## API

Barcha tashqi auth so‘rovlari JSON, fayl upload multipart. Mini App initData HMAC va vaqt bo‘yicha serverda tekshiriladi. Olingan session keyingi so‘rovlarda `Authorization: Bearer TOKEN` bo‘ladi.

| Usul | URL | Payload / vazifa |
|---|---|---|
| POST | /api/auth/telegram | {init_data} |
| POST | /api/auth/desktop | {code}, bir martalik |
| GET/POST | /api/rooms | ro‘yxat / {title} |
| POST | /api/join | {token,key} |
| GET | /api/rooms/UUID | xona va a’zolar |
| POST | /api/rooms/UUID/invite | {require_key:true,hours:24} |
| POST | /api/rooms/UUID/token | qisqa muddatli LiveKit JWT |
| POST | /api/rooms/UUID/members/USER_ID | {action} |
| POST | /api/rooms/UUID/admins | {telegram_id,enabled}, faqat teacher |
| POST | /api/rooms/UUID/bind | {chat_id}, guruh huquqlari tekshiriladi |
| POST | /api/rooms/UUID/upload | file + target=self/group/USER_ID |
| POST | /api/rooms/UUID/end | darsni yopish, takliflarni bekor qilish |

action: mute, grant_mic, grant_screen, revoke_screen, kick, promote, demote.

RoomMembership roli faqat shu xona uchun amal qiladi. Yangi modullar LessonRoom va RoomMembership’ga FK bilan ulanishi mumkin. API’da global admin rol yo‘q; teacher ID’lari operator sozlamasidan keladi.

JWT 60 soniyalik. Self-hosted LiveKit’da oldingi JWT’ni darhol revoke qilish kafolati yo‘q: signed participant_joined webhook qayta kirishda amaldagi DB ruxsatini tiklaydi yoki kicked foydalanuvchini chiqaradi. Webhook yetib kelguncha qisqa ulanish oynasi bo‘lishi mumkin. To‘liq darhol revocation talab qilinsa, tanlangan LiveKit versiyasida revocation imkoniyatini alohida tekshirish kerak.

UDP bloklangan korporativ tarmoqlarda embedded TURN’ni sozlash kerak; minimal Compose TURN yoqmaydi. 7881 TCP fallback ba’zi tarmoqlarda yetarli. VPS SFU bandwidth talabi ishtirokchilar soniga bog‘liq; CPU encodingdan ozod bo‘lsa ham trafik bepul emas. Konteyner limitlari taxminan 2 GiB dan oshadi; boshlash uchun 4 GiB VPS va haqiqiy yuk sinovi ma’qul.

## Tekshirish

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:DJANGO_SECRET_KEY='local-check-only'
$env:SQLITE_TEST='1'
.\.venv\Scripts\python.exe backend/manage.py check
.\.venv\Scripts\python.exe backend/manage.py test classrooms users
cd frontend
npm.cmd ci
npm.cmd run build
```

SQLite faqat lokal avtomatlashtirilgan testlar uchun. Production PostgreSQL.

Real integratsion tekshiruv: ikkita Telegram hisobida xonaga kiring; noto‘g‘ri kalit va eski taklifni sinang; student mikrofon/ekran ruxsatlarini bering/oling; admin tayinlang/qaytaring; teacher’ni kick qilish taqiqlanganini tekshiring; ikkita mijoz ovozini yozib WebM’ni tinglang; ekran ulashishni brauzerning Stop sharing tugmasi orqali to‘xtating; guruhga yozuv yuboring; Telegram xatosida lokal fayl qolishini tekshiring; kicked hisob qayta kira olmasligini tekshiring.

Amaliy API manbalari:
- [Telegram Mini Apps initData](https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app)
- [LiveKit participant permissions](https://docs.livekit.io/intro/basics/rooms-participants-tracks/participants/)
- [LiveKit room service](https://docs.livekit.io/reference/other/roomservice-api/)
- [Aiogram Bot API](https://docs.aiogram.dev/en/latest/api/index.html)

## Screen share va lokal screen record: lokal sinov

`start-tunnel.cmd` bilan asosiy servislar ishlayotgan bo‘lsin. So‘ng loyiha papkasida:

1. `media-teacher.cmd` ni oching.
2. `media-student.cmd` ni oching.
3. Edge ikkita alohida profil bilan `http://127.0.0.1:5174` dagi **Lokal media sinovi** xonasini ochadi. Xona va demo a’zoliklar avtomatik tayyorlanadi; ID yoki AccessKey kiritilmaydi.
4. Ikkala oynada **Jonli darsga ulanish** tugmasini bosing. Teacher oynasida **Ekran ulashish**ni bosing, mikrofon ruxsatini bering va boshqa tab/oyna/ekranni tanlang.
5. Student oynasida tasvir va ovozni tekshiring. Student mikrofoni dastlab yopiq; teacher ruxsat bergach student uni o‘zi yoqadi. Ikkita oynani bitta qurilmada sinaganda quloqchin ishlating, student ovozini kerak bo‘lmaganda o‘chiring.
6. Teacher oynasida **Yozuvni saqlab to‘xtatish**ni bosing. Ekran ulashish davom etadi. **Yozuvni boshlash** bilan yana yozish mumkin.
7. **Fayl va yozuvlarni ulashish → Yuklab olish** orqali WebM faylini yuklab, ekran va ovozlarni eshitib ko‘ring. Brauzerning **Stop sharing** tugmasi ham oxirgi yozuv bo‘lagini saqlashi kerak.
8. Faqat media sinov servislarini to‘xtatish: `stop-media.cmd`. Telegram bot va tunnel ishlashda davom etadi.

Yozuvda lokal mikrofon, obuna bo‘lingan boshqa qatnashchilar ovozi va mavjud bo‘lsa screen-share audio aralashtiriladi. Tab ovozi uchun boshqa brauzer tabini tanlab **Share tab audio**ni belgilang; bu brauzer/tizimga bog‘liq. Dars oynasining o‘zini audio bilan ulashish aks-sado berishi mumkin.

Demo foydalanuvchilarning Telegram IDlari manfiy: ularga Telegram orqali fayl yuborilmaydi. Bu rejimda WebM yuklab olishni sinang. Telegramga yetkazishni haqiqiy hisoblar bilan alohida tekshiring.

### Muhitlar qanday ajratilgan

- Asosiy backend: `127.0.0.1:8000`; tunnel faqat shu backendga boradi, demo kirish yopiq.
- Media backend: `127.0.0.1:8001`; frontend `127.0.0.1:5174`; ikkalasi loopbackga bog‘langan.
- Media sessiyalari `.local/media-session.key` bilan alohida imzolanadi. Asosiy backend ularni qabul qilmaydi. Asosiy `.env`dagi demo flaglar o‘zgartirilmaydi.
- Lokal SQLite va lokal LiveKit umumiy ishlatiladi; yangi worker, Redis yoki boshqa servis talab qilinmaydi.
- Production Compose demo/lokal flaglarni majburan o‘chiradi. Demo rejim bilan ommaviy APP_URL yoki tunnel birgalikda ishlatilsa backend ishga tushmaydi.
- Frontend va recorder kodi ikkala muhit uchun bir xil; localhost uchun media mexanizmi almashtirilmaydi.

### Yozuv saqlanishi va chegaralar

Video o‘qituvchining brauzerida VP8/Opus WebM qilib yoziladi: screen share 720p/15fps, yozuv bitrate maqsadi taxminan 964 kbit/s. Kichik dars bitta fayl, uzun dars esa taxminan 1,8 GB lik mustaqil ochiladigan qismlarda saqlanadi. Serverda encoding/egress ishlamaydi.

Tugallangan bo‘laklar IndexedDBga saqlanadi. Xotira/kvota xatosida oxirgi bo‘lak vaqtinchalik RAM nusxa sifatida ko‘rsatiladi: darhol yuklab oling. Bu nusxa sahifa yopilsa yo‘qoladi. Brauzer/quvvat kutilmaganda uzilsa hali tugallanmagan joriy bo‘lak yo‘qolishi mumkin. InPrivate rejimida saqlash doimiyligiga tayanmang.

IndexedDB sayt manziliga bog‘liq: `127.0.0.1:5174`, `127.0.0.1:5173` va har xil tunnel domenlari alohida xotiraga ega. Tunnelni almashtirishdan oldin o‘sha manzildagi yozuvlarni yuklab oling. Productionda barqaror HTTPS domen ishlating.

### Production media talablari

Productionda `APP_URL=https://<app-domain>`, `LIVEKIT_PUBLIC_URL=wss://<rtc-domain>`; backend uchun ichki `LIVEKIT_URL=http://livekit:7880` bo‘ladi. Nginx server_name va ishonchli TLS sertifikatlari haqiqiy domenlarga mos bo‘lsin. `deploy/livekit.yaml`dagi webhook.api_key `.env`dagi LIVEKIT_API_KEY bilan bir xil bo‘lishi kerak.

VPS firewall/NAT: HTTPS/signaling TCP 443, RTC TCP 7881 va konfiguratsiyadagi UDP 50000–50100 ochiladi. LiveKit public IPni to‘g‘ri e’lon qilishi kerak. Oddiy HTTPS Quick Tunnel faqat veb/signaling proxy bo‘lib, ushbu WebRTC media yo‘llarining o‘rnini bosmaydi. Cheklangan korporativ/mobil tarmoqlarda ishonchli ulanish uchun LiveKit TURN ham sozlanadi; hozirgi Compose TURNni yoqmaydi.

VPSga joylashdan oldin konfiguratsiya tekshiruvi:
```sh
docker compose run --rm backend python manage.py check_media_config
```
Bu buyruq demo flaglari, HTTPS/WSS, PostgreSQL/Redis va media credential sozlamalarini tekshiradi; TLS, firewall va haqiqiy audio/video sifatini tasdiqlamaydi. Bularni ikki alohida qurilmada, Wi-Fi va mobil internetda sinash kerak.

Lokal avtomatik integratsion tekshiruv:
```powershell
.\.venv\Scripts\python.exe scripts/check_media.py
```
Bu teacher/student kirishi, imzolangan media tokeni va publish/subscribe ruxsatlari hamda demo sessiyalarning asosiy backendda rad etilishini tekshiradi. Haqiqiy ekran/mikrofonni yozmaydi va Telegramga xabar yubormaydi.

API manbalari: [LiveKit screen sharing](https://docs.livekit.io/transport/media/screenshare/), [LiveKit ports/firewall](https://docs.livekit.io/transport/self-hosting/ports-firewall/), [MediaRecorder stop/dataavailable](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/stop).


### Lokal `could not establish pc connection` xatosi

Windowsdagi lokal LiveKitni `--node-ip 127.0.0.1` bilan majburan ishga tushirmang: WebRTC brauzerning LAN interfeysidan foydalanishi, serverning UDP soketi esa boshqa interfeysda turishi mumkin. Lokal launcher endi haqiqiy interfeyslarni avtomatik tanlaydi va `rtc.enable_loopback_candidate: true` bilan loopback nomzodlarini ham qo‘shadi. HTTP/signaling baribir `127.0.0.1:7880` da qoladi. Production `deploy/livekit.yaml` bundan alohida.

Faqat lokal LiveKitni tunnel/botni o‘chirmasdan qayta yoqish:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/local.ps1 -Action reload-livekit -NoBrowser
```

Signaling tekshiruvi haqiqiy ICE/DTLS ulanishi ishlashini kafolatlamaydi. Ixtiyoriy, faqat development uchun sintetik audio va screen-video testi:
```powershell
.\.venv\Scripts\python.exe -m pip install --target .local/rtc-probe -r scripts/requirements-media-test.txt
.\.venv\Scripts\python.exe scripts/check_rtc.py
```
Bu ikki alohida test qatnashchisi o‘rtasida audio namunalari va screen-share video kadrlarini uzatadi, vaqtinchalik xonani tozalaydi. Haqiqiy mikrofon/ekranni olmaydi, ochiq demo xonasidagi qatnashchilarni uzmaydi va Telegramga xabar yubormaydi. SDK production konteynerlariga qo‘shilmaydi. Brauzerning ekran tanlash/ruxsat oynasini esa qo‘lda sinash kerak.

Teacher ulanishdan keyin ekran ulasha oladi. Student uchun shu tugma o‘qituvchi ekran ruxsatini bermaguncha o‘chiq turishi kutilgan holat.

Manba: [LiveKit 1.13.11 rasmiy konfiguratsiya namunasi](https://github.com/livekit/livekit/blob/v1.13.11/config-sample.yaml).


## Bir mobil hotspotda 2–3 qurilma bilan sinov

Bu rejimda backend/LiveKit Windows kompyuterida ishlaydi. Kompyuter va boshqa qurilmalar bitta hotspotga ulangan bo‘lsin. Internet Telegram va HTTPS/WSS tunnel uchun kerak; ovoz/ekran paketi esa lokal tarmoq orqali LiveKit’ga boradi. Hotspot qurilmalar orasidagi aloqani cheklasa (client/AP isolation), boshqa hotspot yoki oddiy Wi-Fi router bilan sinash kerak.

1. Asosiy servislar o‘chiq bo‘lsa `start-tunnel.cmd`ni oching.
2. `start-hotspot.cmd`ni oching. U mavjud tunnelni saqlab, `HOTSPOT_ENABLED=1` va tunnelga mos `LIVEKIT_PUBLIC_URL=wss://...`ni sozlaydi. Haqiqiy Telegram kirishi qoladi; demo kirish ochilmaydi.
3. `setup-hotspot-firewall.cmd`ni ishga tushirib Windows administrator so‘rovini tasdiqlang. U faqat `.local/tools/livekit-server.exe` uchun, joriy hotspot interfeysi va IP manzilida, `LocalSubnet`dan keladigan UDP 7882 va TCP 7881 ulanishlariga ruxsat beradi. Windows Firewall o‘chirilmaydi va tarmoq profili almashtirilmaydi.
4. Har bir qurilmada Telegram botni oching va o‘z haqiqiy hisobingiz bilan kiring. `media-teacher.cmd` / `media-student.cmd` faqat bitta kompyuterdagi alohida demo uchun; telefon sinovida ulardan foydalanilmaydi.
5. Haqiqiy teacher xonani yaratsin yoki mavjud xonani ochsin va tayyor taklifni boshqa hisoblar bilan ulashsin.
6. Qurilmalarda **Jonli darsga ulanish**ni bosing. Teacher desktop Chrome/Edge’da **Ekran ulashish**ni bosadi; studentlar ekran va ovozni tekshiradi.
7. Teacher studentga mikrofon ruxsatini beradi; student mikrofonni o‘zi yoqadi. Ekran ruxsati ham alohida beriladi.
8. Yozuvni to‘xtatib WebM’ni yuklab oling va ekran hamda ikki tomon ovozini tekshiring. Qurilmalar yonma-yon bo‘lsa quloqchin ishlating.
9. Telefonda Mini App muhiti media API’larini cheklasa, botdagi bir martalik brauzer kirish havolasidan foydalanib, oddiy brauzerda sinang. Ekran ulashishni dastlab desktop brauzerda tekshiring.

Hozirgi hotspot IP yoki tarmoq o‘zgarganda `setup-hotspot-firewall.cmd`ni yana ishga tushiring. Kompyuter uxlab qolsa yoki internet/hotspot uzilsa dars uziladi.

### Avtomatik tekshiruvlar

```powershell
.\.venv\Scripts\python.exe scripts/check_hotspot.py
.\.venv\Scripts\python.exe scripts/check_rtc.py --public
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/hotspot-firewall.ps1 -Action status
```

Birinchisi tashqi WSS orqali imzolangan kirish, noto‘g‘ri tokenni rad etish va boshqaruv API yopiq qolishini tekshiradi. Ikkinchisi ixtiyoriy native test SDK (`scripts/requirements-media-test.txt`) orqali tashqi WSS va real ICE/DTLS, sintetik audio va screen-share video kadrlarini tekshiradi. Haqiqiy mikrofon/ekran olinmaydi va Telegramga xabar yuborilmaydi. Bu testlar server kompyuterida bajariladi; boshqa fizik qurilmalarning hotspot orqali ulanishi alohida qo‘lda tekshiriladi.

### Proxy va production chegarasi

Veb/API uchun o‘sha mavjud HTTPS tunnel ishlatiladi. Gateway faqat `/rtc`, `/rtc/v1` va ularga tegishli `/validate` yo‘llarini LiveKit’ga uzatadi; `/twirp`, ichki Django yo‘llari yoki admin API ochilmaydi. LiveKit imzolangan JWTni o‘zi tekshiradi. Query ichidagi tokenlar logga yozilmaydi. WebSocket uchun alohida servis yoki video encoding qo‘shilmaydi.

HOTSPOT_ENABLED lokal muhitga tegishli. Production Compose bu flagni majburan o‘chiradi va oldingi Nginx + alohida WSS domen + public media portlari sxemasidan foydalanadi. Mobil internet yoki boshqa Wi-Fi orqali kirishni shu hotspot rejimi kafolatlamaydi; buning uchun public media/TURN sozlamalari kerak.

Firewall qoidalarini olib tashlash uchun administrator PowerShell’da:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/hotspot-firewall.ps1 -Action disable
```
Bu faqat OnlineDars nomli ikkita qoida uchun amal qiladi.

Manbalar: [Cloudflare Tunnel WebSocket qo‘llovi](https://developers.cloudflare.com/cloudflare-one/faq/cloudflare-tunnels-faq/), [LiveKit portlari](https://docs.livekit.io/transport/self-hosting/ports-firewall/).


## Oddiy brauzerda Telegram orqali kirish

Mini App tashqarisida ochilgan brauzerda Telegram initData avtomatik kelmaydi. Kirish sahifasida **Telegram orqali kirish** tugmasidan foydalaning:

1. Tugma brauzerga tegishli 3 daqiqalik so‘rov yaratib, Telegram botni ochadi. Popup bloklansa sahifadagi **Telegram’da tasdiqlash** havolasini bosing.
2. Brauzer va botdagi olti xonali raqamni solishtiring. Botda **Kirishni tasdiqlash** yoki **Rad etish**ni tanlang. So‘rovni ochishning o‘zi kirishga ruxsat bermaydi.
3. Aynan kirishni boshlagan brauzer tabiga qayting. Fokus/ko‘rinish hodisasida kirish yakunlanadi; zarur bo‘lsa **Tasdiqladim — kirish** tugmasini bosing. Doimiy polling yo‘q.
4. Muddati tugasa yangi so‘rov boshlang. Avval ochilgan xona identifikatori URLda qoladi va kirishdan keyin a’zolik ruxsatlari bilan tekshiriladi.

Brauzer siri sessionStorage’da qoladi; Telegram havolasi va callback tugmalari uni o‘z ichiga olmaydi. Backend faqat uning SHA-256 xeshini saqlaydi. Tasdiqlangan hisobga bir martalik sessiya berish tranzaksiya va holatni shartli yangilash bilan himoyalangan. Tasdiqni faqat botning maxfiy ichki API’si bera oladi; bu endpoint tunnel va Nginx orqali ochilmaydi. Teacher/admin huquqi login orqali oshirilmaydi.

So‘rovlar bazada qisqa metadata sifatida turadi, 24 soatdan oshgan eskilari keyingi yaratish so‘rovlarida cheklangan partiyalar bilan tozalanadi. Qo‘shimcha worker kerak emas. Productionda migratsiyani odatdagi Compose migrate servisi bajaradi; `bot/Dockerfile` yangi menyu modulini ham paketlaydi.

Endpointlar:
- `POST /api/auth/browser`: so‘rov, brauzer siri, solishtirish raqami va bot havolasi.
- `POST /api/auth/browser/complete`: brauzer siri bilan yakunlash; tasdiq kutilsa 202, muvaffaqiyatda sessiya.
- `GET/POST /api/internal/browser-login/<id>`: faqat haqiqiy hisob nomidan maxfiy bot bridge orqali ko‘rish/tasdiqlash/rad etish.

Tekshirish:
```powershell
.\.venv\Scripts\python.exe scripts/check_browser_login.py
```
Bu vaqtinchalik hisob bilan HTTPS API va ichki bridge orqali oqimni tekshiradi; Telegramga xabar yubormaydi va test ma’lumotlarini o‘chiradi. Botdagi haqiqiy tugmani bosish va brauzerga qaytish qo‘lda sinovdan o‘tkaziladi.

Manbalar: [Telegram bot deep-linklari](https://core.telegram.org/bots/features#deep-linking), [Django tranzaksiyalari](https://docs.djangoproject.com/en/5.2/topics/db/transactions/).


## Media ulanishining barqarorligi

Frontend har bir ochilgan dars uchun bitta `Room` obyektini saqlaydi. Ulanish niyati faqat token/manzil o‘zgarganda bajariladi; tugma holati, xabar, taymer yoki a’zolar ro‘yxati yangilanishi `connect()`ni takrorlamaydi. Connect/disconnect amallari navbat bilan bajariladi, eski ulanishning xatosi yangi sessiyaga ta’sir qilmaydi. Room unmount bo‘lsa kutilayotgan ulanish bekor qilinadi va resurslar tozalanadi.

Mikrofon va ekran foydalanuvchi amallari bilan boshqariladi. Signal qayta ulanganda ularni majburan false holatiga qaytaradigan komponent hook’i ishlatilmaydi; SDK o‘z reconnect jarayonini bajaradi. Qayta ulanish paytida ko‘rinib turgan video faqat UI holati uchun olib tashlanmaydi.

Hozirgi LiveKit 1.9.x uchun `singlePeerConnection:false` tanlangan. Bu qo‘llanmaydigan `/rtc/v1` yo‘lini sinab, keyin `/rtc`ga fallback qilishni oldini oladi. Frontenddagi sinovdan o‘tgan `livekit-client` va React komponent versiyalari package.json/lockfile’da qat’iy belgilangan. Serverni kelajakda yangilaganda bu parametrni moslik sinovlaridan keyin o‘zgartirish mumkin.

Oddiy SDK info/debug loglari chiqarilmaydi; warn/error loglari saqlanadi. Terminal uzilishda yangi ulanish foydalanuvchi tugmasi orqali yangi token bilan boshlanadi. Bir xil Telegram hisobi boshqa oynada ayni xonaga kirsa, bu sabab alohida ko‘rsatiladi. Qatnashchilarni sinashda har qurilma alohida Telegram hisobidan foydalansin.

Uzoq sinovlar (fizik mikrofon/ekran olinmaydi):
```powershell
.\.venv\Scripts\python.exe scripts/check_rtc.py --public --duration 120
.\.venv\Scripts\python.exe scripts/check_rtc_stability.py --duration 90
```
Ikkinchi buyruq ayni xonada bitta audio/video publisher va ikkita tomoshabin bilan ishlaydi. Uzilishlar va 5 soniyadan ortiq qabul to‘xtashini tekshiradi, kadrlar soni va qabul oralig‘ini chiqaradi. Bu native test clientlari server kompyuterida ishlaydi; uchta fizik qurilmadagi brauzer/hotspot holatini to‘liq almashtirmaydi. React controller testlari interfeys qayta chizilishi va parallel connect/disconnect regressiyalarini alohida tekshiradi.

Frontendni yangilab sinashdan oldin davom etayotgan yozuvni **saqlab to‘xtating**, so‘ng barcha qurilmalarda sahifani qayta yuklang.


## Darsni qayta faollashtirish va a’zolarni saqlash

Teacher yoki shu xonadagi admin tugagan darsni ochib, **Darsni qayta faollashtirish** tugmasini bosadi. `POST /api/rooms/<room_id>/reopen` shu xona yozuvining `ended_at` maydonini tozalaydi; yangi xona yoki a’zoliklar yaratilmaydi.

Avvalgi a’zolar **Mening xonalarim** (yoki botdagi `/rooms`) orqali yana kiradi. Yangi taklif/AccessKey talab qilinmaydi. Eski taklif orqali kirgan avvalgi a’zo ham o‘z saqlangan a’zoligidan foydalanadi. Xona UUID’si, teacher/admin/student rollari, mikrofon/ekran ruxsatlari va Telegram guruhi bog‘lanishi saqlanadi.

Chiqarilgan a’zoning `kicked` holati o‘zgarmaydi. Yopilganda bekor qilingan takliflar qayta yoqilmaydi; hali a’zo bo‘lmagan yangi foydalanuvchilar uchun boshqaruvchi yangi taklif yaratadi. Bu eski maxfiy havolani yangi odamlarga tasodifan ochib yubormaydi.

Qayta ochish teacher/admin ruxsatini tekshiradigan tranzaksiyada bajariladi va takroriy so‘rov xavfsiz: xona allaqachon faol bo‘lsa holat qayta o‘zgartirilmaydi. LiveKit xonasi ruxsatli qatnashchi jonli darsga ulanganda qayta yaratiladi. Qo‘shimcha servis yoki migratsiya kerak emas.

Student yopilgan dars oynasini ochiq qoldirgan bo‘lsa, o‘sha oynaga qaytganda yoki **Yangilash**ni bosganda yangi holatni oladi. Yopiq xonalar uchun doimiy polling yoki avtomatik Telegram xabarlari qo‘shilmaydi.

Lokal HTTPS sinovi:
```powershell
.\.venv\Scripts\python.exe scripts/check_reopen.py
```
Bu alohida vaqtinchalik xonada yopish/qayta ochish, eski studentning yangi taklifsiz token olishi va chiqarilgan foydalanuvchi rad etilishini tekshiradi. Mavjud darslarga tegmaydi va Telegramga xabar yubormaydi.


## Haqiqiy qurilmadagi uzilishni tekshirish

Mahalliy preview ham qotayotgan bo‘lsa, muammoni faqat SFU yoki internet bilan izohlash yetarli emas. Capture, encoder, render va operatsion tizim xotira bosimini alohida o‘lchash kerak. Native sintetik test fizik qurilmadagi browser capture muammosini to‘liq takrorlamaydi.

Dars ichidagi **Ulanishni tekshirish → Uzilishni o‘lchash** 45 soniya davomida faqat brauzerning WebRTC counters’larini o‘qiydi. So‘ng **Natijani nusxalash** bilan texnik natijani olish mumkin. Bu davomiy analytics/polling servisi emas: bosilmaguncha ishlamaydi, serverga ma’lumot yubormaydi va ekran/ovozni yozmaydi. Natijada JWT, xona/foydalanuvchi identifikatorlari, candidate IP manzillari yoki media mazmuni yo‘q.

Natijada paket yo‘qolishi, audio concealed samples, RTT, real yuborish/qabul FPS, encoder CPU/bandwidth cheklovi, kodlash vaqti, local preview FPS hamda brauzer timer kechikishi ko‘rinadi. Ko‘rinmay qolgan sahifa yoki SFU pauzasi alohida belgilanadi; statik slayd/intentional audio silence o‘z-o‘zidan uzilish deb hisoblanmaydi.

Test davomida ekran video qismini ko‘rinadigan holda saqlang. Teacher va student natijalarini bir xil vaqt oralig‘ida olish yuborish va qabul muammolarini ajratishga yordam beradi. Diagnostika ma’lumoti olinmagan holat uchun “aniq sabab topildi” yoki “mutlaqo uzilishsiz” degan xulosa chiqarilmaydi.

### Yuklamani kamaytirish

- Ekran uchun bitta video oqim kodlanadi: `simulcast:false`. Uch qurilmali testda qo‘shimcha simulcast encoder yukini olib tashlaydi; buning evaziga har bir tomoshabin uchun alohida past o‘lchamli qatlam yuborilmaydi.
- `degradationPreference: maintain-framerate` bandwidth/encoder cheklanganda resolution evaziga ravonlikni ustuvor qiladi.
- Yozuvlar ro‘yxati video Blob’larini ushlamaydi. IndexedDB v2 metadata store’dan faqat ID, vaqt, xona va hajm olinadi. Video faqat yuklab olish/yuborish paytida bittadan o‘qiladi.
- Eski v1 yozuvlar o‘chirilmaydi: metadata alohida indeksga ko‘chiriladi. Boshqa eski tab upgrade’ni bloklasa, avval uning yozuvini saqlab to‘xtatib, shu saytning eski tablarini yoping.
- Public tunnel rejimida foydalanilmaydigan Vite 5173 preview avtomatik ishga tushirilmaydi. Bir kompyuterdagi demo sinovi `media-teacher.cmd` orqali alohida yoqiladi.

Hotspot sinovida demo oynalari ishlatilmayotganiga ishonch hosil qilgach, faqat ortiqcha preview servislarini o‘chirish:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/local.ps1 -Action trim-preview -NoBrowser
```
Bu backend 8000, bot, gateway va LiveKit’ga tegmaydi. Chrome/Edge oynalari yoki boshqa dasturlar o‘chirilmaydi.

WebRTC counters manbalari: [qualityLimitationReason](https://developer.mozilla.org/en-US/docs/Web/API/RTCOutboundRtpStreamStats/qualityLimitationReason), [concealedSamples](https://developer.mozilla.org/en-US/docs/Web/API/RTCInboundRtpStreamStats/concealedSamples).


Media diagnostics v2: the local 45-second report now retains per-interval FPS,
zero-frame intervals, remote RTCP loss/RTT, receiver decode time and jitter-buffer
delay. Static screens can legitimately produce zero new frames; compare against
a moving source, page visibility, paused subscriptions and reconnect events.
A bounded 60-event in-memory room history records signaling versus full reconnects
even before the measurement starts. A local-track snapshot reports capture state
and attached preview elements when the teacher preview is missing. No identities,
JWTs, SDP, device IDs or media content are included.

The local signaling gateway writes one `rtc_relay_closed` JSON record per socket
to `.local/gateway.out.log`, including UTC time, duration, the side that ended first,
WebSocket close codes and exception class names. Query strings, authentication
headers, close-message text and user identities are excluded. A browser-or-tunnel
close narrows the affected hop; it does not by itself distinguish browser failure
from tunnel/network failure. Compare its time against the browser report and
cloudflared logs. A signaling reconnect is different from a full media reconnect;
frontend rerenders and memory pressure alone do not establish the cause.


LiveKit server/browser compatibility fix (2026-12-02): server 1.9.0 returned
SDP answer ID 0 for publisher offer ID 7. The installed JS SDK 2.25.0 resolves
negotiation only after an acknowledged offer ID greater than its checkpoint.
An unnumbered answer therefore left negotiation pending until timeout even when
RTP had already started. Local publication registration and the teacher preview
could remain incomplete while viewers briefly received media.

Both local Windows SFU and Docker Compose now use LiveKit 1.13.11, which was
verified in an isolated room to return answer ID 7 for offer ID 7. Keep the
browser SDK at its pinned version and the server at the tested version.
The launcher refuses an older binary. This fixes the reproduced compatibility
failure; physical hotspot packet loss remains a separate possible cause.

Install/upgrade the Windows SFU without changing the tunnel URL:
```powershell
.venv/Scripts/python.exe scripts/install_livekit.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/local.ps1 -Action upgrade-livekit -NoBrowser
```
The installer verifies the official release SHA256, and the launcher rechecks the
staged executable hash before stopping the owned SFU process. A rollback binary
is retained at `.local/tools/livekit-server.rollback.exe`. Active RTC sessions
briefly disconnect during activation; Django rooms and memberships are preserved.

Regression probes (isolated room, no microphone, screen or Telegram messages):
```powershell
node scripts/check_sdk_negotiation.mjs
.venv/Scripts/python.exe scripts/check_legacy_negotiation.py
```
The first runs the installed SDK negotiation code with unnumbered and matching
answers. The second verifies the running server echoes offer IDs.


Bitta faylli yozuvning saqlash va eksport talablari:
- HTTPS va MediaRecorder/AudioContext qo‘llaydigan desktop brauzer kerak.
- OPFS sync access qo‘llansa, yozuv diskka Web Worker orqali yoziladi. Qo‘llanmasa, ma’lumotlar IndexedDBda tartib bilan saqlanadi va eksportda bitta fayl hosil qilinadi.
- IndexedDB fallback uchun Save File Picker mavjud bo‘lsa, eksport ham ketma-ket diskka yoziladi. Picker bo‘lmasa, brauzer Blob eksportidan foydalaniladi; katta fayl eksporti qo‘shimcha brauzer xotirasi talab qilishi mumkin.
- Diskka yozishni kutayotgan ma’lumotlar 32 MiB dan oshsa, yozuv nazorat bilan to‘xtaydi va yakunlanmagan nusxa belgilanadi. Bu yakuniy faylning hajm chegarasi emas; odatdagi tez diskda yozuv undan katta bo‘lsa ham bo‘linmaydi.
- Storage migratsiyasi v3 eski v1/v2 videolarini saqlaydi. Upgrade bloklansa, shu saytning eski boshqa oynalarini yoping va yangilang. Oldingi alohida WebM fayllar avtomatik birlashtirilmaydi.
- Bot orqali yuborish limiti loyihada 45 MiB. Undan katta yozuv avtomatik yuklanmaydi yoki bo‘linmaydi; bitta lokal fayl sifatida qoladi va Telegram ilovasi orqali yuborish uchun yuklab olinadi. Telegram cloud Bot API hozir 50 MB gacha yangi fayl oladi: https://core.telegram.org/bots/api#senddocument
- Lokal yozuvlar origin (sayt manzili)ga bog‘langan. Quick Tunnel manzilini almashtirishdan oldin muhim yozuvlarni yuklab oling. Productionda bir xil HTTPS domen ishlating.
- Yozuv xatosi ishdagi screen share/mikrofon manbasini o‘chirmaydi.


Bir nechta ekran va audio manbalari:
- Teacher/admin bir vaqtda ekran ulashishi mumkin; ekranlar alohida kartalarda ko‘rsatiladi.
- Ekran ulashish mikrofonni avtomatik yoqmaydi. Masalan, admin can_screen=True, can_mic=False bo‘lsa, ekran va uning audiosi ishlaydi, mikrofon esa ruxsatsiz publish qilinmaydi.
- Tugmalar amaldagi SFU canPublish/canPublishSources ruxsatlarini ham tekshiradi. Mikrofon va ekran ruxsatlari bir-biridan mustaqil.
- Har bir tomoshabin bir ekran audiosini tanlaydi; odatda teacher audiosi ustuvor. “Ovozini eshitish” tanlovi faqat shu tomoshabinga tegishli, boshqa foydalanuvchilar ruxsati yoki audiosini o‘zgartirmaydi. Mikrofonlar suhbat uchun alohida eshitiladi.
- Lokal yozuv o‘z ekranining audiosi va xonadagi mikrofonlarni oladi. Boshqa ekran trackining audiosi yozuvga avtomatik qo‘shilmaydi.
- Ekran egasining asl video oynasi brauzer ijrosidan mustaqil ovoz chiqarishi mumkin. Butun tizim audiosi yoki dars oynasi capture qilinsa, boshqa ovozlar manbaning o‘ziga aralashishi mumkin. Video uchun alohida brauzer tabini “Share tab audio” bilan ulashish va bir hotspotdagi sinovda quloqchin ishlatish qulayroq.


If a Quick Tunnel expires with `Tunnel not found`, refresh it without restarting
the SFU:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/local.ps1 -Action refresh-tunnel -NoBrowser
```
This keeps the LiveKit and gateway processes, rotates the temporary public URL,
and reloads backend/bot configuration. The bot menu follows the new URL. Save and
download important recordings from the old open page before closing it; browser
recording storage belongs to that origin.


Jonli kamera:
- Teacher/admin uchun can_camera alohida permission. 0004 migratsiyasi mavjud teacher/admin a’zoliklariga kamera huquqini beradi; studentlar faqat tomosha qiladi.
- Kamera foydalanuvchi “Kamerani yoqish”ni bosganda ochiladi, mikrofonni avtomatik yoqmaydi. Profil: 640x360, 15 FPS, maksimal 500 kbit/s, bitta video qatlam.
- Bir nechta kamera bo‘lsa, yoqilgach qurilma tanlash ro‘yxati chiqadi. Kamera o‘chirilsa capture to‘xtaydi, muted kameraning eski kadri ko‘rsatilmaydi.
- Teacher adminning kamera huquqini boshqaradi. Studentga kamera grant berilmaydi; admin o‘ziga bekor qilingan huquqni qayta bera olmaydi. Demote kamera huquqini ham olib tashlaydi.
- Kamera videolari xonadagi barcha a’zolarga ko‘rinadi; screen share va uning audio tanlovi alohida ishlaydi. Lokal yozuv hozircha ekran videosini yozadi, kamerani qo‘shmaydi.
- Yangilash: backend migratsiyalarini qo‘llang, frontendni build qiling, backendni reload qiling. Avval ulangan brauzerlar yangi camera JWT granti uchun sahifani yangilab, jonli darsga qayta ulansin.


Katta yozuvlarni davomli qismlarga ajratish:
- Chegara: frontend/src/recordingParts.js ichidagi RECORDING_PART_BYTES = 1_800_000_000 (decimal GB). Bu oddiy Telegram ilovasidagi 2 GB chegarasigacha zaxira qoldiradi.
- Qism hajmi MediaRecorder bergan haqiqiy Blob.size bo‘yicha hisoblanadi. Audio va ekran manbasi to‘xtatilmaydi. Keyingi encoder boshlanib, keyin oldingi encoder to‘xtatiladi; eski fayl diskka yakunlanishini kutib yozuv pauza qilinmaydi.
- Har bir qism alohida recorder sessiyasi va WebM headeriga ega. Bitta WebM oqimini baytlardan kesib, ochilmaydigan fayllar yasalmaydi.
- Bir xil sessionId, sessionCreated va part maydonlari lokal metadatada saqlanadi. Fayllar lesson-<vaqt>-<session>-part-001.webm, part-002.webm shaklida nomlanadi. Eski yozuv nomlari va ma’lumotlari saqlanadi.
- Avtomatik qism yakunlanganda UI’dagi “yozilmoqda” holati davom etadi. Foydalanuvchi Stop bossa, barcha yozilayotgan/yakunlanayotgan qismlar kutiladi; tayyorlanayotgan bo‘sh keyingi qism o‘chiriladi.
- Disk/quota/encoder xatosida cheksiz qayta urinish yo‘q. Yozuv nazorat bilan tugatiladi, mavjud fayllar saqlanadi, jonli ekran manbasi o‘chirilmaydi.
- MediaRecorder timeslice qat’iy taymer emas. Brauzer juda kech va katta Blob qaytarsa yoki qurilma muzlasa, kesish hajmi aniq 1,8 GB bo‘lishi hamda kadrlar mutlaqo uzilmasligi kafolatlanmaydi. 2 GB gacha qoldirilgan zaxira odatiy flush/stop kechikishlari uchun.
- Bu o‘zgarish cloud bot upload limitini oshirmaydi: loyihadagi bot API hali 45 MiB gacha qabul qiladi. Katta qismlar Telegram ilovasidan yuboriladi. Bot orqali 2000 MB gacha yuborish alohida Local Bot API Server va upload/proxy konfiguratsiyasini talab qiladi; u hozir qo‘shilmagan.
- Testlar katta faylni RAM/diskda yaratmasdan kichik hajm chegarasida ayni algoritmni ishlatadi: rotatsiya, takroriy qismlar, stop paytidagi poyga, sekin close va quota xatolari tekshiriladi. Haqiqiy 3–4 soatlik brauzer sinovi alohida bajariladi.
# OnlineDarsBot
