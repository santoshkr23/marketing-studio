from sqlalchemy import text

from .campaigns import enqueue_render
from .search_imports import rank_campaigns


TOURS = {
    "en": ("Explore {tool}", "Open the tool", "Here is a quick look at this page.",
           "See the options available and find the instructions on the same page.",
           "Visit the website to explore the tool."),
    "es": ("Explora {tool}", "Abre la herramienta", "Veamos rápidamente esta página.",
           "Revisa las opciones disponibles y consulta las instrucciones en la misma página.",
           "Visita el sitio web para explorar la herramienta."),
    "hi": ("{tool} को देखें", "टूल खोलें", "आइए इस पेज को जल्दी से देखें।",
           "इस पेज पर दिए गए विकल्प और निर्देश देखें।",
           "टूल को देखने के लिए वेबसाइट पर जाएँ।"),
}

JPG = {
    "en": ("Convert a JPG to PDF", "Try JPG to PDF", "Open the JPG to PDF tool.",
           "Choose a JPG image and select Make PDF.", "When the PDF is ready, download it."),
    "es": ("Convierte una imagen JPG a PDF", "Prueba JPG a PDF", "Abre la herramienta de JPG a PDF.",
           "Elige una imagen JPG y crea el PDF.", "Cuando el PDF esté listo, descárgalo."),
    "hi": ("जेपीजी को पीडीएफ में बदलें", "जेपीजी से पीडीएफ बनाएँ", "जेपीजी से पीडीएफ बनाने वाला टूल खोलें।",
           "एक जेपीजी तस्वीर चुनें और पीडीएफ बनाएँ।", "पीडीएफ तैयार होने पर उसे डाउनलोड करें।"),
}


def candidates(catalog, discovery):
    for tool in sorted(catalog.get("tools", []), key=lambda item: (item["slug"] != "jpg-to-pdf", item["slug"])):
        for locale in TOURS:
            if locale not in tool["variants"]:
                continue
            recipe = "jpg" if discovery == "pdf-tools" and tool["slug"] == "jpg-to-pdf" else "tour"
            title, cta, *lines = (JPG if recipe == "jpg" else TOURS)[locale]
            yield ({
                "slug": tool["slug"], "locale": locale, "recipe": recipe, "format": "portrait",
                "title": title.format(tool=tool["name"])[:90], "cta": cta, "description": lines[0],
            }, tool["variants"][locale], lines)


def plan(conn, profile_key, profile, queue, enqueue_discovery):
    state = conn.execute(text("""
        SELECT profile FROM campaign_automation WHERE profile=:profile AND enabled AND next_run <= now()
        FOR UPDATE SKIP LOCKED
    """), {"profile": profile_key}).mappings().first()
    if state is None:
        return

    def defer(status, seconds):
        conn.execute(text("""
            UPDATE campaign_automation SET status=:status, next_run=now()+:seconds*interval '1 second'
                WHERE profile=:profile
        """), {"status": status, "seconds": seconds, "profile": profile_key})

    catalog = conn.execute(text("SELECT data FROM catalog WHERE profile=:profile"),
                           {"profile": profile_key}).scalar()
    if not catalog:
        recent = conn.execute(text("""
            SELECT 1 FROM jobs WHERE profile=:profile AND kind='discover'
            AND (state IN ('queued','running') OR created_at > now()-interval '1 hour') LIMIT 1
        """), {"profile": profile_key}).scalar()
        if not recent:
            enqueue_discovery(conn, profile_key)
        defer("Waiting for website discovery", 60)
        return

    backlog = conn.execute(text("""
        SELECT count(*) FROM jobs WHERE profile=:profile AND automated
        AND (state IN ('queued','running') OR (state='succeeded' AND approved_at IS NULL AND dismissed_at IS NULL))
    """), {"profile": profile_key}).scalar()
    if backlog >= 3:
        defer("Paused while three campaigns await processing or review", 60)
        return

    imports = dict(conn.execute(text(
        "SELECT kind, rows FROM search_imports WHERE profile=:profile"
    ), {"profile": profile_key}).tuples().all())
    options = rank_campaigns(list(candidates(catalog, profile["discovery"])), imports)
    completed = {
        (row.slug, row.locale)
        for row in conn.execute(text("""
            SELECT c.slug,c.locale FROM content c JOIN jobs j ON j.content_id=c.id
            WHERE j.profile=:profile AND j.automated
        """), {"profile": profile_key})
    }
    option = next((candidate for candidate in options
                   if (candidate[0]["slug"], candidate[0]["locale"]) not in completed), None)
    if option is None:
        defer("Waiting for new catalog entries with English, Spanish or Hindi pages", 3600)
        return
    campaign, url, lines = option
    enqueue_render(conn, {**campaign, "profile": profile_key}, profile, url, lines, queue, automated=True)
    defer("Campaign queued. Next run in 24 hours", 86400)
