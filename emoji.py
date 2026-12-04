"""Central registry of Dead Star Shop Premium custom emoji IDs."""

EMOJI = {
    "stars": "5848259999763011021",
    "premium": "5370784581341422520",
    "orders": "5258134813302332906",
    "profile": "5260399854500191689",
    "support": "5443038326535759644",
    "home": "5195140682590722632",
    "back": "5974120159491657171",
    "success": "5384211559641793430",
    "error": "5465665476971471368",
    "waiting": "5386367538735104399",
    "money": "5215420556089776398",
    "receipt": "5204242830687494041",
    "cart": "5400090058030075645",
    "quantity": "5193065010795911968",
    "payment": "5280706133458196762",
    "processing": "5377336227533969892",
    "warning": "5420323339723881652",
    "notifications": "5472239203590888751",
    "admin": "5400105756135536934",
    "users": "5258513401784573443",
    "stats": "5298614648138919107",
    "search": "5231012545799666522",
    "broadcast": "5298609030321691620",
    "edit": "5258331647358540449",
    "ton": "5278411469870903232",
}


def custom_emoji(key: str, fallback: str) -> str:
    """Return Telegram HTML custom emoji markup."""
    emoji_id = EMOJI[key]
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
