"""What the daily reminder and the weekly summary say, in the user's interface
language: something true about their own studying first, then a nudge to come
and review.

The numbers are the ones the app shows (same streak rule, same days). Where a
language changes the noun with the number, the text avoids putting them
together, so there are no plural forms to pick.
"""
from __future__ import annotations

import datetime

from django.db.models import Count
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.accounts.languages import DEFAULT_UI_LANGUAGE
from apps.cards.activity import ONE_DAY, streak_detail
from apps.cards.models import ReviewLog

# Same window as the streak in the app (ReviewActivityView).
STREAK_DAYS = 119
# Below these a number doesn't sound like something to be proud of.
MIN_STREAK, MIN_WEEK, MIN_MONTH = 2, 10, 20

# language -> kind -> [(title, body), ...]. Every language has the same kinds,
# each with the same number of variants (tested).
REMINDERS = {
    "en": {
        "done": [("Already {today} reviews today 👏", "Still got some energy? Come back for one more quick round.")],
        "frozen": [
            ("Your {streak}-day streak is frozen 🥶", "You missed yesterday. Get up and thaw it with a few cards!"),
            ("🚨 {streak}-day streak in danger", "Today is the last chance. Five minutes of review saves it!"),
        ],
        "streak": [
            ("🔥 {streak} days in a row!", "Who's going to stop you? Come and add today."),
            ("{streak} days and still going 😎", "Up you get, let's make it {next}!"),
            ("Your streak is hungry 🔥", "You've fed it for {streak} days. It would like a few cards today, too!"),
        ],
        "week": [
            ("{week} words in one week 💪", "Your brain is building muscle. Come and do one more set!"),
            ("🧠 {week} words this past week", "A few more are hiding in your decks. Come and catch them!"),
        ],
        "month": [
            ("📚 {month} words this month!", "Your pockets are full of words. There's room for a few more!"),
            ("{month} words, just this month 🤯", "The words are starting to fear you. Time to review!"),
        ],
        "comeback": [
            ("Your cards miss you 🥺", "They promise to go easy on you. Just five minutes!"),
            ("Psst… remember us? 👋", "Your cards kept your seat warm. Come and start a new streak!"),
        ],
        "nudge": [("A word is trying to escape 🏃", "Get up and catch it before it leaves your head!")],
        "fresh": [("Your first card is waiting 👀", "Come and meet it. Your streak can start today!")],
    },
    "fa": {
        "done": [("امروز {today} تا مرور زدی، دمت گرم! 👏", "هنوز جون داری؟ بیا یه دور کوتاه دیگه.")],
        "frozen": [
            ("زنجیرهٔ {streak} روزه‌ات یخ زده 🥶", "دیروز نیومدی. پاشو با چند تا کارت یخش رو آب کن!"),
            ("🚨 زنجیرهٔ {streak} روزه‌ات در خطره", "امروز آخرین فرصته. پنج دقیقه مرور نجاتش می‌ده!"),
        ],
        "streak": [
            ("🔥 {streak} روز پشت سر هم!", "کی می‌تونه جلوتو بگیره؟ پاشو بیا امروز رو هم اضافه کن."),
            ("{streak} روزه که ول‌کن نیستی 😎", "پاشو بیا مرور، بذار بشه {next} روز!"),
            ("زنجیره‌ات گرسنه‌ست 🔥", "{streak} روز بهش رسیدی. امروز هم چند تا کارت بهش بده!"),
        ],
        "week": [
            ("{week} کلمه تو یک هفته 💪", "مغزت داره عضله می‌سازه. پاشو بیا یه ست دیگه بزن!"),
            ("🧠 تو هفته‌ای که گذشت {week} کلمه خوندی", "چند تا دیگه هم تو دسته‌هات قایم شدن. بیا شکارشون کن!"),
        ],
        "month": [
            ("📚 این ماه {month} کلمه خوندی!", "جیب‌هات پر از کلمه‌ست. پاشو بیا، هنوز جا داره!"),
            ("{month} کلمه، فقط تو همین ماه 🤯", "کلمه‌ها دیگه دارن ازت می‌ترسن. وقت مروره!"),
        ],
        "comeback": [
            ("کارت‌هات دلشون برات تنگ شده 🥺", "قول می‌دن بهت سخت نگیرن. فقط پنج دقیقه بیا!"),
            ("پیس پیس… ما رو یادته؟ 👋", "کارت‌هات جات رو نگه داشتن. پاشو بیا یه زنجیرهٔ تازه بساز!"),
        ],
        "nudge": [("یه کلمه داره از ذهنت فرار می‌کنه 🏃", "پاشو بیا تا دور نشده بگیرش!")],
        "fresh": [("اولین کارتت منتظرته 👀", "پاشو بیا باهاش آشنا شو. زنجیره‌ات از همین امروز شروع می‌شه!")],
    },
    "de": {
        "done": [("Heute schon {today}-mal wiederholt 👏", "Noch Energie übrig? Komm auf eine kurze Runde vorbei.")],
        "frozen": [
            ("Deine Serie ist eingefroren 🥶 Tage: {streak}", "Gestern warst du nicht da. Tau sie mit ein paar Karten wieder auf!"),
            ("🚨 Deine Serie ist in Gefahr. Tage: {streak}", "Heute ist die letzte Chance. Fünf Minuten Wiederholen retten sie!"),
        ],
        "streak": [
            ("🔥 {streak} Tage in Folge!", "Wer soll dich noch aufhalten? Komm und häng heute dran."),
            ("{streak} Tage und kein Ende 😎", "Auf geht's, mach {next} draus!"),
            ("Deine Serie hat Hunger 🔥", "Seit {streak} Tagen fütterst du sie. Gib ihr heute auch ein paar Karten!"),
        ],
        "week": [
            ("{week} Wörter in einer Woche 💪", "Dein Gehirn baut Muskeln auf. Komm, noch ein Satz!"),
            ("🧠 {week} Wörter in den letzten 7 Tagen", "In deinen Decks verstecken sich noch ein paar. Komm und fang sie!"),
        ],
        "month": [
            ("📚 {month} Wörter in diesem Monat!", "Deine Taschen sind voller Wörter. Ein paar passen noch rein!"),
            ("{month} Wörter, nur diesen Monat 🤯", "Langsam haben die Wörter Angst vor dir. Zeit zum Wiederholen!"),
        ],
        "comeback": [
            ("Deine Karten vermissen dich 🥺", "Sie versprechen, nett zu sein. Nur fünf Minuten!"),
            ("Psst… kennst du uns noch? 👋", "Deine Karten haben dir den Platz freigehalten. Komm und starte eine neue Serie!"),
        ],
        "nudge": [("Ein Wort will abhauen 🏃", "Schnapp es dir, bevor es aus deinem Kopf verschwindet!")],
        "fresh": [("Deine erste Karte wartet 👀", "Komm und lern sie kennen. Deine Serie kann heute beginnen!")],
    },
    "ar": {
        "done": [("أحسنت! مراجعات اليوم: {today} 👏", "ما زالت لديك طاقة؟ تعال إلى جولة قصيرة أخرى.")],
        "frozen": [
            ("تجمّدت سلسلة أيامك ({streak}) 🥶", "لم تأتِ أمس. قم وأذب الجليد ببضع بطاقات!"),
            ("🚨 سلسلة أيامك ({streak}) في خطر", "اليوم آخر فرصة. خمس دقائق من المراجعة تنقذها!"),
        ],
        "streak": [
            ("🔥 أيامك المتتالية: {streak}!", "من يستطيع إيقافك؟ تعال وأضف اليوم أيضًا."),
            ("سلسلتك وصلت إلى {streak} وما زلت مستمرًا 😎", "هيا إلى المراجعة، لنجعلها {next}!"),
            ("سلسلة أيامك جائعة 🔥", "أطعمتها حتى وصلت إلى {streak}. أعطها بضع بطاقات اليوم أيضًا!"),
        ],
        "week": [
            ("كلماتك في أسبوع واحد: {week} 💪", "عقلك يبني عضلاته. تعال إلى جولة أخرى!"),
            ("🧠 كلماتك في الأيام السبعة الماضية: {week}", "ما زالت كلمات أخرى مختبئة في مجموعاتك. تعال واصطدها!"),
        ],
        "month": [
            ("📚 كلماتك هذا الشهر: {month}!", "جيوبك مليئة بالكلمات، وما زال فيها متسع!"),
            ("هذا الشهر فقط: {month} من الكلمات 🤯", "بدأت الكلمات تخاف منك. حان وقت المراجعة!"),
        ],
        "comeback": [
            ("بطاقاتك اشتاقت إليك 🥺", "تعدك بأن تكون لطيفة معك. خمس دقائق فقط!"),
            ("هل تتذكرنا؟ 👋", "بطاقاتك حجزت لك مكانك. تعال وابدأ سلسلة جديدة!"),
        ],
        "nudge": [("كلمة تحاول الهرب من ذهنك 🏃", "قم وأمسك بها قبل أن تبتعد!")],
        "fresh": [("بطاقتك الأولى في انتظارك 👀", "تعال وتعرّف عليها. يمكن أن تبدأ سلسلتك اليوم!")],
    },
    "tr": {
        "done": [("Bugün şimdiden {today} tekrar 👏", "Hâlâ enerjin var mı? Kısa bir tur daha at.")],
        "frozen": [
            ("{streak} günlük serin dondu 🥶", "Dün gelmedin. Kalk, birkaç kartla buzunu çöz!"),
            ("🚨 {streak} günlük serin tehlikede", "Bugün son şans. Beş dakikalık tekrar onu kurtarır!"),
        ],
        "streak": [
            ("🔥 Üst üste {streak} gün!", "Seni kim durdurabilir? Gel, bugünü de ekle."),
            ("{streak} gündür durmak yok 😎", "Hadi tekrara, bunu {next} yapalım!"),
            ("Serin acıktı 🔥", "Onu {streak} gündür besliyorsun. Bugün de birkaç kart ver!"),
        ],
        "week": [
            ("Bir haftada {week} kelime 💪", "Beynin kas yapıyor. Gel, bir set daha!"),
            ("🧠 Son 7 günde {week} kelime", "Destelerinde birkaç tane daha saklanıyor. Gel, yakala!"),
        ],
        "month": [
            ("📚 Bu ay {month} kelime!", "Ceplerin kelime dolu. Birkaç tanesine daha yer var!"),
            ("Sadece bu ay {month} kelime 🤯", "Kelimeler senden korkmaya başladı. Tekrar zamanı!"),
        ],
        "comeback": [
            ("Kartların seni özledi 🥺", "Sana nazik davranacaklarına söz veriyorlar. Sadece beş dakika!"),
            ("Pişt… bizi hatırladın mı? 👋", "Kartların yerini tuttu. Gel, yeni bir seri başlat!"),
        ],
        "nudge": [("Bir kelime aklından kaçıyor 🏃", "Kalk, uzaklaşmadan yakala!")],
        "fresh": [("İlk kartın seni bekliyor 👀", "Gel, tanış. Serin bugün başlayabilir!")],
    },
}

# title; what was done; and, when there is something to say, how much was
# remembered and how many cards keep being forgotten. Then the two endings.
DIGESTS = {
    "en": {
        "title": "📊 Your week in review",
        "done": "Words: {words} · Reviews: {reviews}",
        "retention": "Remembered: {percent}%",
        "leeches": "Tricky cards: {leeches}",
        "cheer": "Nice work! Now come and start the new week 🚀",
        "quiet": "It was a quiet week 😴 Your cards are awake, though. Come and say hi!",
    },
    "fa": {
        "title": "📊 کارنامهٔ هفته‌ات",
        "done": "{words} کلمه · {reviews} مرور",
        "retention": "{percent}٪ یادت بود",
        "leeches": "{leeches} کارت بدقلق",
        "cheer": "دمت گرم! پاشو بیا هفتهٔ تازه رو شروع کن 🚀",
        "quiet": "این هفته خبری ازت نبود 😴 ولی کارت‌هات بیدارن. پاشو بیا یه سلامی بکن!",
    },
    "de": {
        "title": "📊 Deine Woche im Rückblick",
        "done": "Wörter: {words} · Wiederholungen: {reviews}",
        "retention": "Gewusst: {percent} %",
        "leeches": "Knifflige Karten: {leeches}",
        "cheer": "Stark! Komm und starte in die neue Woche 🚀",
        "quiet": "Das war eine ruhige Woche 😴 Deine Karten sind aber wach. Komm und sag Hallo!",
    },
    "ar": {
        "title": "📊 حصاد أسبوعك",
        "done": "الكلمات: {words} · المراجعات: {reviews}",
        "retention": "تذكّرت: {percent}%",
        "leeches": "بطاقات عنيدة: {leeches}",
        "cheer": "عمل رائع! تعال وابدأ الأسبوع الجديد 🚀",
        "quiet": "كان أسبوعًا هادئًا 😴 لكن بطاقاتك مستيقظة. تعال وألقِ التحية!",
    },
    "tr": {
        "title": "📊 Haftanın özeti",
        "done": "{words} kelime · {reviews} tekrar",
        "retention": "Hatırlama: %{percent}",
        "leeches": "Zorlu kartlar: {leeches}",
        "cheer": "Harikasın! Gel, yeni haftaya başla 🚀",
        "quiet": "Sessiz bir haftaydı 😴 Ama kartların uyanık. Gel, bir selam ver!",
    },
}


def count_words(user, since: datetime.date) -> int:
    """Different cards answered since `since`. The two directions of a card are
    one word."""
    return ReviewLog.objects.filter(user=user, reviewed_at__date__gte=since).aggregate(
        n=Count(Coalesce("card__reverse_of", "card"), distinct=True)
    )["n"]


def reminder_text(user, *, digest_day: bool = False) -> tuple[str, str]:
    """(title, body) of today's reminder. It changes from day to day. On
    `digest_day` the weekly summary goes out as well, so this one doesn't talk
    about the week."""
    today = timezone.localdate()
    logs = ReviewLog.objects.filter(user=user)
    active = set(
        logs.filter(reviewed_at__date__gte=today - datetime.timedelta(days=STREAK_DAYS))
        .annotate(d=TruncDate("reviewed_at"))
        .order_by()
        .values_list("d", flat=True)
        .distinct()
    )
    streak, _ = streak_detail(active, today)
    numbers = {
        "today": logs.filter(reviewed_at__date=today).count(),
        "streak": streak,
        "next": streak + 1,
        "week": count_words(user, today - datetime.timedelta(days=6)),
        "month": count_words(user, today.replace(day=1)),
    }

    if today in active:
        kinds = ["done"]
    elif not active and not logs.exists():
        kinds = ["fresh"]
    elif streak >= MIN_STREAK and today - ONE_DAY not in active:
        # Yesterday is covered by the streak freeze; missing today as well
        # ends the streak, so this is what matters today.
        kinds = ["frozen"]
    else:
        kinds = [
            kind
            for kind, fits in (
                ("streak", streak >= MIN_STREAK),
                ("week", numbers["week"] >= MIN_WEEK and not digest_day),
                ("month", numbers["month"] >= max(MIN_MONTH, numbers["week"] + 1)),
                ("comeback", streak == 0),
            )
            if fits
        ] or ["nudge"]

    day = today.toordinal()
    kind = kinds[day % len(kinds)]
    texts = REMINDERS.get(user.ui_language, REMINDERS[DEFAULT_UI_LANGUAGE])[kind]
    title, body = texts[day // len(kinds) % len(texts)]
    return title.format(**numbers), body.format(**numbers)


def digest_text(user, stats: dict) -> tuple[str, str]:
    """(title, body) of the weekly summary."""
    t = DIGESTS.get(user.ui_language, DIGESTS[DEFAULT_UI_LANGUAGE])
    if not stats["reviews"]:
        return t["title"], t["quiet"]
    parts = [t["done"].format(**stats)]
    if stats["retention"] is not None:
        parts.append(t["retention"].format(percent=round(stats["retention"] * 100)))
    if stats["leeches"]:
        parts.append(t["leeches"].format(**stats))
    return t["title"], " · ".join(parts) + "\n" + t["cheer"]
