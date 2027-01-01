/**
 * The privacy policy shown at /privacy, in Persian and English.
 *
 * It describes what the code really does. When a feature starts storing
 * something new, or sending data to another service, update both languages here
 * and the date below in the same change.
 */
/** The policy is written in fewer languages than the interface has: everyone
 * else reads the English one. */
export type PolicyLang = "en" | "fa";

export function asPolicyLang(lang: string | undefined): PolicyLang {
  return lang?.startsWith("fa") ? "fa" : "en";
}

export const PRIVACY_UPDATED = "2026-12-27";
export const CONTACT_EMAIL = "z.motemanni@gmail.com";
export const IMPRINT_URL = "https://nemowise.com/impressum.html";

type Block = string | { list: string[] };
export type PolicySection = { id: string; title: string; body: Block[] };

export const PRIVACY: Record<PolicyLang, PolicySection[]> = {
  en: [
    {
      id: "controller",
      title: "Who is responsible",
      body: [
        "Zahra Motemani Sharabyani (Nemo Wise), Donaustraße 77, 3421 Höflein an der Donau, Austria, is responsible for the data processed in Nemo Anki.",
        "This policy covers the Nemo Anki web app and installed app, its browser extension, its Telegram bot and the public grammar pages.",
      ],
    },
    {
      id: "data",
      title: "What we store",
      body: [
        {
          list: [
            "Account: your e-mail address, the name you give us, your interface language, the languages you know and are learning, and when you signed up. There is no password: we e-mail you a code that expires after 10 minutes.",
            "Learning: your decks, cards, card images, books and PDFs, podcast folders and the feed links in them, reviews, streaks, limits, placement tests, and your progress in podcasts and reels.",
            "Messages: what you write to support, and requests or reports you send from the app.",
            "AI limit: how many AI actions you use each day, your daily limit and how long it lasts, and any subscription request you sent when the app offered that. We don't collect card or bank details.",
            "Connections: your study buddy, teachers or students, who you share with, and who invited you.",
            "Reminders, if you turn them on: the time, your time zone, and your browser's push address or your Telegram chat ID.",
            "Technical data: our hosting provider processes your IP address, the time and your browser type when you use the app. We also use the IP address to limit repeated sign-in attempts.",
          ],
        },
        "You need to give an e-mail address to have an account. Everything else depends on the features you use.",
      ],
    },
    {
      id: "why",
      title: "Why, and on what legal basis",
      body: [
        {
          list: [
            "To run your account and the features you use: performance of our contract with you (Art. 6(1)(b) GDPR).",
            "To keep the app secure and working, load its typeface, and let our team know about sign-ups, messages and requests: our legitimate interest (Art. 6(1)(f) GDPR).",
            "Usage analytics, push notifications and Telegram reminders: only with your consent (Art. 6(1)(a) GDPR, and § 165(3) of the Austrian Telecommunications Act 2021). You can withdraw it at any time; what happened before stays lawful.",
          ],
        },
      ],
    },
    {
      id: "analytics",
      title: "Usage analytics (only if you agree)",
      body: [
        "If you agree, we record usage events in our own analytics system: the pages you open, how long the app is in use, sign-ins and a few actions such as creating a card or a deck. They include your user ID, e-mail address and name, or a random ID when you are not signed in. We use them to see which parts of the app are used and to improve it, not for advertising.",
        "If you say no, or don't answer, none of this is recorded and the app works exactly the same.",
      ],
    },
    {
      id: "ai",
      title: "AI features",
      body: [
        "When you use an AI feature, such as making or completing cards, reading text from a picture, transcribing a recording, checking your writing or practising a conversation, the text, picture or recording is sent to Google's Gemini service, which creates the answer. We don't add your name or e-mail address.",
        "Please don't put sensitive personal information, yours or anyone else's, into these features. AI answers can be wrong. We don't make decisions with legal or similarly significant effects about you by automated means.",
      ],
    },
    {
      id: "recipients",
      title: "Who receives data",
      body: [
        "These providers process data so that the app can work:",
        {
          list: [
            "Render: hosting and database, in the Frankfurt region.",
            "Cloudflare: storage and delivery of uploaded files and images. Uploaded files open through a web address, and anyone who has that exact address can open the file.",
            "Resend: sends the sign-in codes to your e-mail address.",
            "Google: Gemini for the AI features. When you play a word's pronunciation, your browser may load the audio from Google Translate, so Google receives that text and your IP address.",
            "Fontshare: your browser loads the app's typeface from there, so Fontshare receives your IP address.",
            "Openverse: receives search words made from a card when the app looks for a picture for it, without your details.",
            "Podcast publishers: when you open an episode from a podcast folder, your browser loads the audio from the publisher's server or its hosting provider, so they receive your IP address and browser type.",
            "YouTube (Google): some episodes have a video. Only when you tap to play it does your browser load YouTube's player, in its privacy-enhanced mode. Google then receives your IP address, browser type and which video you watch, and may store data in your browser under its own privacy policy.",
            "Telegram: carries our team's alerts, which contain your e-mail address and, for support, your message. If you connect the bot, it also carries what you write to it and the reminders it sends.",
            "Your browser's maker (such as Google, Apple or Mozilla): delivers push notifications and, if you practise speaking, may turn your speech into text.",
          ],
        },
        "Other people see something only when you connect or share with them. A study buddy, or a teacher you accepted, sees your e-mail address and study streak. People who can open a deck or book you share may see your e-mail address as its owner. When someone joins your deck or podcast folder through its share link, you see their name and e-mail address; they don't see yours. The link shows the name and size of the deck or folder to anyone who has it.",
        "We don't sell your data.",
      ],
    },
    {
      id: "transfers",
      title: "Data outside the EU",
      body: [
        "Some of these providers are based outside the European Economic Area, for example in the USA, or may process data there. Where the EU has not recognised the level of protection as adequate, transfers have to rely on safeguards such as the EU's standard contractual clauses. Write to us if you want details about a particular provider.",
      ],
    },
    {
      id: "browser",
      title: "What is kept in your browser",
      body: [
        "We don't use advertising cookies. The app keeps what it needs in your browser's storage: your sign-in, your answer about analytics, an invite code if you came through one, and settings such as your last deck or playback speed. It also stores app files so that it can work offline.",
        "Only if you agree to analytics does it also keep a random ID, a session number, and your user ID and e-mail address for these statistics. These are removed when you withdraw consent or sign out.",
      ],
    },
    {
      id: "retention",
      title: "How long we keep it",
      body: [
        "We keep your account and learning data for as long as you have an account. You can delete cards, decks and books yourself at any time.",
        "If you ask us to delete your account, we delete it and the data that belongs to it, except what the law requires us to keep, such as records of payments.",
      ],
    },
    {
      id: "rights",
      title: "Your rights",
      body: [
        "You can ask us for access to your data, a correction, deletion, restriction, or a copy to take elsewhere. You can object to processing that is based on our legitimate interest, and withdraw consent at any time.",
        "To use any of these rights, including deleting your account, write to us from the e-mail address of your account.",
        "If you think we are breaking data protection law, you can complain to a supervisory authority. In Austria this is the Datenschutzbehörde (dsb.gv.at).",
        "If you are under 14, please let a parent or guardian decide about the optional consents.",
      ],
    },
  ],
  fa: [
    {
      id: "controller",
      title: "مسئول داده‌ها",
      body: [
        "مسئول پردازش داده‌ها در نمو انکی \u2066Zahra Motemani Sharabyani (Nemo Wise)\u2069 است؛ نشانی: \u2066Donaustraße 77, 3421 Höflein an der Donau\u2069، اتریش.",
        "این متن دربارهٔ وب‌اپ و نسخهٔ نصب‌شدهٔ نمو انکی، افزونهٔ مرورگر، بات تلگرام و صفحه‌های عمومی گرامر است.",
      ],
    },
    {
      id: "data",
      title: "چه چیزی نگه می‌داریم",
      body: [
        {
          list: [
            "حساب: ایمیل، نامی که وارد می‌کنید، زبان برنامه، زبان‌هایی که می‌دانید و یاد می‌گیرید، و زمان ثبت‌نام. رمز عبوری در کار نیست؛ کدی به ایمیلتان می‌فرستیم که بعد از ۱۰ دقیقه منقضی می‌شود.",
            "یادگیری: دسته‌ها، کارت‌ها، تصویر کارت‌ها، کتاب‌ها و PDFها، پوشه‌های پادکست و لینک فیدهای داخلشان، مرورها، روزهای پیاپی، سقف‌ها، آزمون‌های تعیین سطح، و پیشرفتتان در پادکست‌ها و ریلزها.",
            "پیام‌ها: آنچه برای پشتیبانی می‌نویسید و درخواست‌ها یا گزارش‌هایی که از داخل برنامه می‌فرستید.",
            "سقف هوش مصنوعی: تعداد استفادهٔ روزانهٔ شما از هوش مصنوعی، سقف روزانه و مدت آن، و درخواست اشتراکی که شاید قبلاً، وقتی این گزینه در برنامه بود، فرستاده باشید. اطلاعات کارت یا حساب بانکی نمی‌گیریم.",
            "ارتباط‌ها: هم‌مطالعه، معلم‌ها یا شاگردها، کسانی که چیزی با آن‌ها به اشتراک گذاشته‌اید، و کسی که دعوتتان کرده است.",
            "یادآورها، اگر روشنشان کنید: ساعت، منطقهٔ زمانی، و نشانی اعلان مرورگر یا شناسهٔ گفت‌وگوی تلگرام.",
            "دادهٔ فنی: هنگام استفاده، شرکت میزبان ما نشانی IP، زمان و نوع مرورگر شما را پردازش می‌کند. از نشانی IP برای محدود کردن تلاش‌های پی‌درپی ورود هم استفاده می‌کنیم.",
          ],
        },
        "برای داشتن حساب، دادن ایمیل لازم است. بقیه به امکاناتی بستگی دارد که استفاده می‌کنید.",
      ],
    },
    {
      id: "why",
      title: "چرا، و بر چه مبنای قانونی",
      body: [
        {
          list: [
            "برای کار کردن حساب و امکاناتی که استفاده می‌کنید: اجرای قرارداد با شما (\u2066Art. 6(1)(b) GDPR\u2069).",
            "برای امن و سالم ماندن برنامه، بارگذاری فونت آن، و خبردار شدن تیم ما از ثبت‌نام‌ها، پیام‌ها و درخواست‌ها: منفعت مشروع ما (\u2066Art. 6(1)(f) GDPR\u2069).",
            "آمار استفاده، اعلان‌ها و یادآور تلگرام: فقط با رضایت شما (\u2066Art. 6(1)(a) GDPR\u2069 و \u2066§ 165(3) TKG 2021\u2069، قانون مخابرات اتریش). هر وقت بخواهید می‌توانید رضایتتان را پس بگیرید؛ پردازش‌های پیش از آن قانونی می‌ماند.",
          ],
        },
      ],
    },
    {
      id: "analytics",
      title: "آمار استفاده (فقط اگر موافق باشید)",
      body: [
        "اگر موافقت کنید، رویدادهای استفاده را در سیستم آمار خودمان ثبت می‌کنیم: صفحه‌هایی که باز می‌کنید، مدت استفاده، ورودها، و چند کار مثل ساختن کارت یا دسته. همراه آن‌ها شناسهٔ کاربری، ایمیل و نامتان ثبت می‌شود، یا اگر وارد نشده باشید یک شناسهٔ تصادفی. از این آمار می‌فهمیم کدام بخش‌ها استفاده می‌شوند تا برنامه را بهتر کنیم، نه برای تبلیغات.",
        "اگر موافقت نکنید یا جواب ندهید، هیچ‌کدام ثبت نمی‌شود و برنامه دقیقاً همان‌طور کار می‌کند.",
      ],
    },
    {
      id: "ai",
      title: "امکانات هوش مصنوعی",
      body: [
        "وقتی از امکانات هوش مصنوعی استفاده می‌کنید، مثل ساختن یا کامل کردن کارت، خواندن متن از روی عکس، نوشتن متنِ صدای ضبط‌شده، بررسی نوشته یا تمرین گفت‌وگو، همان متن، عکس یا صدا به سرویس Gemini گوگل فرستاده می‌شود تا جواب ساخته شود. ما نام یا ایمیل شما را به آن اضافه نمی‌کنیم.",
        "لطفاً اطلاعات شخصی حساس خودتان یا دیگران را در این بخش‌ها وارد نکنید. جواب هوش مصنوعی ممکن است اشتباه باشد. ما با روش خودکار دربارهٔ شما تصمیمی با اثر حقوقی یا اثر مهم مشابه نمی‌گیریم.",
      ],
    },
    {
      id: "recipients",
      title: "چه کسانی داده دریافت می‌کنند",
      body: [
        "این سرویس‌ها برای کار کردن برنامه داده پردازش می‌کنند:",
        {
          list: [
            "Render: میزبانی و پایگاه داده، در منطقهٔ فرانکفورت.",
            "Cloudflare: نگهداری و تحویل فایل‌ها و تصویرهای بارگذاری‌شده. این فایل‌ها با یک نشانی وب باز می‌شوند و هر کس همان نشانی دقیق را داشته باشد می‌تواند فایل را باز کند.",
            "Resend: کد ورود را به ایمیل شما می‌فرستد.",
            "Google: سرویس Gemini برای امکانات هوش مصنوعی. وقتی تلفظ کلمه‌ای را پخش می‌کنید، ممکن است مرورگرتان صدا را از Google Translate بگیرد؛ در این حالت گوگل آن متن و نشانی IP شما را دریافت می‌کند.",
            "Fontshare: مرورگرتان فونت برنامه را از آنجا می‌گیرد، پس Fontshare نشانی IP شما را دریافت می‌کند.",
            "Openverse: وقتی برنامه برای کارتی دنبال عکس می‌گردد، کلمه‌های جست‌وجوی ساخته‌شده از کارت را دریافت می‌کند، بدون مشخصات شما.",
            "ناشرهای پادکست: وقتی قسمتی را از یک پوشهٔ پادکست باز می‌کنید، مرورگرتان صدا را از سرور ناشر یا شرکت میزبان او می‌گیرد؛ پس نشانی IP و نوع مرورگر شما را دریافت می‌کنند.",
            "YouTube (گوگل): بعضی قسمت‌ها ویدیو دارند. فقط وقتی برای پخش ویدیو بزنید، مرورگرتان پخش‌کنندهٔ یوتیوب را در حالت حریم خصوصیِ بهبودیافتهٔ آن بارگذاری می‌کند. در این حالت گوگل نشانی IP، نوع مرورگر و ویدیویی را که می‌بینید دریافت می‌کند و ممکن است طبق سیاست حریم خصوصی خودش داده‌ای در مرورگرتان ذخیره کند.",
            "Telegram: هشدارهای تیم ما از راه تلگرام می‌رسد که ایمیل شما و، در پشتیبانی، پیامتان در آن هست. اگر بات را وصل کنید، آنچه برایش می‌نویسید و یادآورهایش هم از تلگرام می‌گذرد.",
            "سازندهٔ مرورگر شما (مثل Google، Apple یا Mozilla): اعلان‌ها را می‌رساند و اگر تمرین صحبت کردن داشته باشید، ممکن است گفتارتان را به متن تبدیل کند.",
          ],
        },
        "افراد دیگر فقط وقتی چیزی می‌بینند که خودتان به آن‌ها وصل شوید یا چیزی را به اشتراک بگذارید. هم‌مطالعه، یا معلمی که قبولش کرده‌اید، ایمیل و روزهای پیاپی مطالعهٔ شما را می‌بیند. کسانی که می‌توانند دسته یا کتاب اشتراکی شما را باز کنند ممکن است ایمیلتان را به‌عنوان صاحب آن ببینند. وقتی کسی با لینک اشتراک عضو دسته یا پوشهٔ پادکست شما شود، شما نام و ایمیل او را می‌بینید ولی او ایمیل شما را نمی‌بیند. هر کس لینک را داشته باشد نام دسته یا پوشه و تعداد کارت‌ها یا قسمت‌هایش را می‌بیند.",
        "ما دادهٔ شما را نمی‌فروشیم.",
      ],
    },
    {
      id: "transfers",
      title: "داده در خارج از اتحادیهٔ اروپا",
      body: [
        "بعضی از این سرویس‌ها خارج از منطقهٔ اقتصادی اروپا، مثلاً در آمریکا، هستند یا ممکن است داده را آنجا پردازش کنند. جایی که اتحادیهٔ اروپا سطح حفاظت را کافی نشناخته باشد، انتقال باید بر تضمین‌هایی مثل «بندهای قراردادی استاندارد» اتحادیه تکیه کند. اگر دربارهٔ سرویس خاصی جزئیات می‌خواهید، به ما بنویسید.",
      ],
    },
    {
      id: "browser",
      title: "چه چیزی در مرورگر شما می‌ماند",
      body: [
        "کوکی تبلیغاتی نداریم. برنامه چیزهایی را که لازم دارد در حافظهٔ مرورگرتان نگه می‌دارد: ورود شما، جوابتان دربارهٔ آمار، کد دعوت اگر با دعوت آمده باشید، و تنظیماتی مثل آخرین دسته یا سرعت پخش. فایل‌های برنامه را هم ذخیره می‌کند تا آفلاین کار کند.",
        "فقط اگر با آمار موافقت کنید، یک شناسهٔ تصادفی، یک شمارهٔ نشست، و شناسهٔ کاربری و ایمیلتان هم برای همین آمار نگه داشته می‌شود. با پس گرفتن رضایت یا خروج از حساب، این‌ها پاک می‌شوند.",
      ],
    },
    {
      id: "retention",
      title: "تا کی نگه می‌داریم",
      body: [
        "دادهٔ حساب و یادگیری را تا وقتی حساب دارید نگه می‌داریم. کارت‌ها، دسته‌ها و کتاب‌ها را هر وقت بخواهید خودتان می‌توانید پاک کنید.",
        "اگر بخواهید حسابتان را حذف کنیم، حساب و دادهٔ مربوط به آن را پاک می‌کنیم، مگر چیزهایی که قانون ما را به نگهداری‌شان ملزم کرده باشد، مثل سوابق پرداخت.",
      ],
    },
    {
      id: "rights",
      title: "حقوق شما",
      body: [
        "می‌توانید بخواهید داده‌هایتان را ببینید، اصلاح یا حذف کنید، پردازششان را محدود کنید، یا نسخه‌ای از آن‌ها بگیرید و جای دیگری ببرید. می‌توانید به پردازشی که بر مبنای منفعت مشروع ماست اعتراض کنید و رضایتتان را هر وقت خواستید پس بگیرید.",
        "برای هر کدام از این‌ها، از جمله حذف حساب، از همان ایمیلِ حسابتان به ما بنویسید.",
        "اگر فکر می‌کنید قانون حفاظت از داده را رعایت نمی‌کنیم، می‌توانید به نهاد نظارتی شکایت کنید. در اتریش این نهاد \u2066Datenschutzbehörde (dsb.gv.at)\u2069 است.",
        "اگر کمتر از ۱۴ سال دارید، بگذارید پدر، مادر یا سرپرستتان دربارهٔ رضایت‌های اختیاری تصمیم بگیرد.",
      ],
    },
  ],
};
