"""Portal copy, in Arabic and English.

All user-visible portal text lives here rather than in the templates, so a
missing translation is a loud KeyError at render time instead of an English
word left inside an Arabic page — and adding a string means adding it to both
languages in one place.

Keys are grouped by screen, dotted like ``documents.title``. Arabic is the
default culture of the product's market and is written first.
"""

from typing import Callable

SUPPORTED_LANGUAGES = ("ar", "en")
DEFAULT_LANGUAGE = "ar"

STRINGS: dict[str, dict[str, str]] = {
    "ar": {
        # Shared
        "app.title": "لوحة تحكم فيلوكس",
        "nav.documents": "معلومات البوت",
        "nav.test": "جرّب البوت",
        "nav.settings": "إعدادات المحل",
        "nav.conversations": "المحادثات",
        "nav.admin": "لوحة الإدارة",
        "common.save": "حفظ",
        "common.saving": "جارٍ الحفظ…",
        "common.publish": "نشر",
        "common.delete": "حذف",
        "common.cancel": "إلغاء",
        "common.edit": "تعديل",
        "common.back": "رجوع",
        "common.confirm_delete": "متأكد من الحذف؟",
        "common.loading": "لحظة…",
        "common.error": "حصل خطأ. جرّب تاني.",
        "language.toggle": "English",
        # Invalid-link page
        "invalid.title": "الرابط غير صالح",
        "invalid.body": (
            "الرابط ده مش شغال أو اتغير. كلّمنا على واتساب وهنبعتلك رابط جديد."
        ),
        # Documents screen
        "documents.title": "معلومات البوت",
        "documents.intro": (
            "البوت بيرد على العملاء من المعلومات دي. عدّل أي حاجة واضغط حفظ، "
            "والردود هتتغير فورًا."
        ),
        "documents.new": "مستند جديد",
        "documents.empty": "لسه مفيش معلومات. ابدأ بمستند واحد عن أسعارك وخدماتك.",
        "documents.status.published": "منشور",
        "documents.status.draft": "مسودة",
        "documents.draft_banner": (
            "المستند ده مسودة — البوت مش شايفه لحد ما تنشره."
        ),
        "documents.publish_hint": "راجع النص، وعدّل لو فيه غلطة، وبعدين انشر.",
        "documents.title_label": "عنوان المستند",
        "documents.content_label": "النص",
        "documents.deleted": "اتحدف.",
        "documents.saved": "اتحفظ.",
        "documents.published": "اتنشر — البوت بقى شايف النسخة الجديدة.",
        # Upload
        "upload.title": "ارفع قائمة الأسعار",
        "upload.intro": (
            "هقرا الملف وأطلع منه مسودة نص. المسودة لازم تتراجع قبل ما "
            "تنشرها — ما ينفعش يوصلك رقم غلط من ملف اتقرا غلط."
        ),
        "upload.choose": "اختر ملف",
        "upload.types": (
            "الأنواع المدعومة: PDF، Word، Excel، CSV، نص. الصور مش مدعومة — "
            "ابعتها لنا على واتساب وهندخلها إيد."
        ),
        "upload.pdf_warning": (
            "تنبيه: ملفات PDF العربية ساعات تطلع حروفها مفككة أو معكوسة. "
            "راجع المسودة كويس قبل النشر."
        ),
        "upload.too_large": "الملف كبير على الحد المسموح. ابعت ملف أصغر.",
        "upload.failed": "مقدرتش أقرا الملف ده. جرّب تحفظه كملف نص أو Excel.",
        # Test screen
        "test.title": "جرّب البوت",
        "test.intro": (
            "اكتب سؤال زي ما العميل هيكتبه، وشوف البوت هيرد إزاي. التجربة دي "
            "مش بتتحفظ في محادثات العملاء."
        ),
        "test.placeholder": "اكتب سؤال…",
        "test.ask": "اسأل",
        "test.sources": "المصادر اللي البوت رجع لها:",
        "test.no_sources": "البوت ملقاش معلومة عن السؤال ده.",
        "test.rate_limited": "جرّبت كتير. استنى شوية وحاول تاني.",
        "test.failed": "البوت معرفش يرد دلوقتي. حاول تاني.",
        # Settings screen
        "settings.title": "إعدادات المحل",
        "settings.intro": (
            "الاسم هو اللي البوت بيعرّف بيه نفسه للعملاء، واللهجة بتحدد أسلوب "
            "الرد."
        ),
        "settings.name_label": "اسم المحل",
        "settings.dialect_label": "اللهجة",
        "settings.dialect.egyptian": "مصري",
        "settings.dialect.gulf": "خليجي",
        "settings.saved": "اتحفظ. الردود الجديدة هتستخدم الإعدادات دي.",
        # Bot presentation
        "settings.bot_heading": "شكل البوت للعملاء",
        "settings.bot_hint": (
            "دي الحاجة اللي العميل بيشوفها قبل ما يسأل أي سؤال. من غيرها "
            "المحادثة بتبدأ فاضية والعميل مش عارف يسأل عن ايه."
        ),
        "settings.welcome_label": "رسالة الترحيب",
        "settings.welcome_hint": (
            "بتتبعت لما العميل يبدأ المحادثة. لو سيبتها فاضية، البوت هيستخدم "
            "رسالة جاهزة فيها اسم المحل."
        ),
        "settings.description_label": "وصف البوت",
        "settings.description_hint": (
            "بيظهر للعميل في تيليجرام قبل ما يكتب أي حاجة."
        ),
        "settings.menu_label": "الخدمات اللي البوت بيعرضها",
        "settings.menu_hint": (
            "الزرار هو اللي العميل بيقراه، والسؤال هو اللي البوت بيجاوب عليه. "
            "اكتب السؤال بالطريقة اللي العميل بيسأل بيها."
        ),
        "settings.menu_item_label": "الزرار",
        "settings.menu_item_question": "السؤال",
        "settings.menu_add": "أضف خدمة",
        "settings.menu_remove": "امسح",
        "settings.menu_limit": "أقصى عدد للخدمات {limit}.",
        "settings.profile_note": (
            "وصف البوت في تيليجرام بيتحدّث بأمر منفصل، مش مع كل حفظ."
        ),
        # Conversations screen
        "conversations.title": "المحادثات",
        "conversations.intro": (
            "المحادثات الحقيقية بين البوت وعملائك، من الأحدث للأقدم."
        ),
        "conversations.empty": "لسه مفيش محادثات.",
        "conversations.customer": "العميل",
        "conversations.channel": "القناة",
        "conversations.messages_count": "عدد الرسائل",
        "conversations.last_activity": "آخر نشاط",
        "conversations.view": "افتح المحادثة",
        "conversations.back_list": "رجوع للمحادثات",
        "conversations.older": "رسائل أقدم",
        "conversations.hidden_number": "رقم مخفي",
        "conversations.reveal": "أظهر الرقم",
        "conversations.role.user": "العميل",
        "conversations.role.assistant": "البوت",
        "pagination.next": "التالي",
        "pagination.prev": "السابق",
        # Admin panel
        "admin.title": "لوحة الإدارة",
        "admin.intro": (
            "نظرة سريعة على البوت: آخر المحادثات، والمعلومات اللي بيرد منها، "
            "وإضافة معلومات جديدة."
        ),
        "admin.conversations_title": "آخر المحادثات",
        "admin.conversations_hint": (
            "المحادثات الحقيقية من واتساب وتليجرام. الشات التجريبي في الموقع "
            "مش بيسجّل محادثات، فمش هيظهر هنا."
        ),
        "admin.conversations_empty": "لسه مفيش محادثات.",
        "admin.documents_title": "ملفات المعلومات",
        "admin.documents_empty": "لسه مفيش ملفات.",
        "admin.add_title": "إضافة معلومات",
        "admin.add_hint": (
            "اكتب المعلومة زي ما تحب تقولها للعميل. لو نشرتها، البوت هيبدأ "
            "يرد منها على طول."
        ),
        "admin.field_title": "العنوان",
        "admin.field_content": "المعلومات",
        "admin.field_publish": "انشر على طول",
        "admin.add_submit": "إضافة",
        "admin.added": "اتضافت.",
        "admin.col_peer": "العميل",
        "admin.col_channel": "القناة",
        "admin.col_status": "الحالة",
        "admin.col_updated": "آخر نشاط",
        "admin.col_file": "الملف",
        "admin.col_source": "المصدر",
        "admin.chars": "حرف",
    },
    "en": {
        # Shared
        "app.title": "Velox Dashboard",
        "nav.documents": "Bot knowledge",
        "nav.test": "Test the bot",
        "nav.settings": "Shop settings",
        "nav.conversations": "Conversations",
        "nav.admin": "Admin",
        "common.save": "Save",
        "common.saving": "Saving…",
        "common.publish": "Publish",
        "common.delete": "Delete",
        "common.cancel": "Cancel",
        "common.edit": "Edit",
        "common.back": "Back",
        "common.confirm_delete": "Delete this? There is no undo.",
        "common.loading": "One moment…",
        "common.error": "Something went wrong. Please try again.",
        "language.toggle": "العربية",
        # Invalid-link page
        "invalid.title": "This link is not valid",
        "invalid.body": (
            "This link is broken or has been replaced. Message us on WhatsApp "
            "and we'll send you a new one."
        ),
        # Documents screen
        "documents.title": "Bot knowledge",
        "documents.intro": (
            "The bot answers customers from this information. Edit anything and "
            "press save — replies change immediately."
        ),
        "documents.new": "New document",
        "documents.empty": (
            "Nothing here yet. Start with one document about your prices and "
            "services."
        ),
        "documents.status.published": "Published",
        "documents.status.draft": "Draft",
        "documents.draft_banner": (
            "This document is a draft — the bot cannot see it until you publish."
        ),
        "documents.publish_hint": (
            "Read the text, fix anything wrong, then publish."
        ),
        "documents.title_label": "Document title",
        "documents.content_label": "Text",
        "documents.deleted": "Deleted.",
        "documents.saved": "Saved.",
        "documents.published": "Published — the bot now sees the new version.",
        # Upload
        "upload.title": "Upload your price list",
        "upload.intro": (
            "We'll read the file and produce a text draft. The draft must be "
            "reviewed before publishing — a misread number must never reach a "
            "customer."
        ),
        "upload.choose": "Choose a file",
        "upload.types": (
            "Supported: PDF, Word, Excel, CSV, text. Images are not supported — "
            "send them to us on WhatsApp and we'll type them in."
        ),
        "upload.pdf_warning": (
            "Note: Arabic PDFs often extract with broken or reversed letters. "
            "Read the draft carefully before publishing."
        ),
        "upload.too_large": "That file is over the size limit. Send a smaller one.",
        "upload.failed": "We could not read that file. Try saving it as text or Excel.",
        # Test screen
        "test.title": "Test the bot",
        "test.intro": (
            "Write a question the way a customer would, and see the bot answer. "
            "Test questions are not saved into customer conversations."
        ),
        "test.placeholder": "Type a question…",
        "test.ask": "Ask",
        "test.sources": "The documents the bot used:",
        "test.no_sources": "The bot found no information for this question.",
        "test.rate_limited": "Too many tries. Wait a bit and try again.",
        "test.failed": "The bot could not answer right now. Try again.",
        # Settings screen
        "settings.title": "Shop settings",
        "settings.intro": (
            "The name is how the bot introduces itself to customers; the dialect "
            "sets how replies sound."
        ),
        "settings.name_label": "Shop name",
        "settings.dialect_label": "Dialect",
        "settings.dialect.egyptian": "Egyptian",
        "settings.dialect.gulf": "Gulf",
        "settings.saved": "Saved. New replies will use these settings.",
        # Bot presentation
        "settings.bot_heading": "How the bot presents itself",
        "settings.bot_hint": (
            "What a customer sees before they ask anything. Without it the "
            "chat opens empty and they have no idea what to ask."
        ),
        "settings.welcome_label": "Welcome message",
        "settings.welcome_hint": (
            "Sent when a customer starts the chat. Leave it blank and the bot "
            "uses a ready-made greeting naming the shop."
        ),
        "settings.description_label": "Bot description",
        "settings.description_hint": (
            "What a customer reads in Telegram before they type anything."
        ),
        "settings.menu_label": "Services the bot offers",
        "settings.menu_hint": (
            "The button is what the customer reads; the question is what the "
            "bot answers. Write the question the way a customer would ask it."
        ),
        "settings.menu_item_label": "Button",
        "settings.menu_item_question": "Question",
        "settings.menu_add": "Add a service",
        "settings.menu_remove": "Remove",
        "settings.menu_limit": "At most {limit} services.",
        "settings.profile_note": (
            "The Telegram profile blurb is published by a separate command, "
            "not on every save."
        ),
        # Conversations screen
        "conversations.title": "Conversations",
        "conversations.intro": (
            "Real conversations between the bot and your customers, newest first."
        ),
        "conversations.empty": "No conversations yet.",
        "conversations.customer": "Customer",
        "conversations.channel": "Channel",
        "conversations.messages_count": "Messages",
        "conversations.last_activity": "Last activity",
        "conversations.view": "Open conversation",
        "conversations.back_list": "Back to conversations",
        "conversations.older": "Older messages",
        "conversations.hidden_number": "Hidden number",
        "conversations.reveal": "Show number",
        "conversations.role.user": "Customer",
        "conversations.role.assistant": "Bot",
        "pagination.next": "Next",
        "pagination.prev": "Previous",
        # Admin panel
        "admin.title": "Admin panel",
        "admin.intro": (
            "A quick view of the bot: recent conversations, the knowledge it "
            "answers from, and a box to add more."
        ),
        "admin.conversations_title": "Recent conversations",
        "admin.conversations_hint": (
            "Real WhatsApp and Telegram conversations. The demo widget on the "
            "site does not record conversations, so it will not appear here."
        ),
        "admin.conversations_empty": "No conversations yet.",
        "admin.documents_title": "Knowledge files",
        "admin.documents_empty": "No files yet.",
        "admin.add_title": "Add knowledge",
        "admin.add_hint": (
            "Write it the way you would say it to a customer. Publish it and "
            "the bot answers from it immediately."
        ),
        "admin.field_title": "Title",
        "admin.field_content": "Content",
        "admin.field_publish": "Publish now",
        "admin.add_submit": "Add",
        "admin.added": "Added.",
        "admin.col_peer": "Customer",
        "admin.col_channel": "Channel",
        "admin.col_status": "Status",
        "admin.col_updated": "Last activity",
        "admin.col_file": "File",
        "admin.col_source": "Source",
        "admin.chars": "characters",
    },
}


def translator(lang: str) -> Callable[..., str]:
    """Build the ``t`` function a template gets.

    Args:
        lang: Language code; unknown codes fall back to the default.

    Returns:
        A lookup function that raises KeyError for a missing key rather than
        silently rendering the key itself — a raw key in a customer's page is
        a missing translation that should be caught, not hidden. Keyword
        arguments are substituted into the string with ``str.format``, so a
        number that also exists in the code (the menu size limit) can be
        stated in the copy without being written twice.
    """

    def t(key: str, **kwargs: object) -> str:
        text = STRINGS[lang][key]
        return text.format(**kwargs) if kwargs else text

    return t


def normalize_language(lang: str | None) -> str:
    """Map a request-provided language to a supported one.

    Args:
        lang: A language code from a cookie or query parameter, possibly None
            or unsupported.

    Returns:
        A key of ``STRINGS``; the default language when the input is unusable.
    """
    if lang in SUPPORTED_LANGUAGES:
        return lang
    return DEFAULT_LANGUAGE
