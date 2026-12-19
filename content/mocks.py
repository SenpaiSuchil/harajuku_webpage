"""Original local content. It remains available while PostgreSQL is prepared."""

HOME_HERO = [
    {"image": "mock/foto1.jpg", "alt": "Harajuku 1"},
    {"image": "mock/foto2.jpg", "alt": "Harajuku 2"},
    {"image": "mock/foto3.jpg", "alt": "Harajuku 3"},
]

HOME_FEATURED = {
    "title": "Harajuku GDL 2026: Básicos de Otoño",
    "excerpt": "Descubre las últimas coordenadas de la escena local. Desde el Lolita clásico hasta el Decora moderno en Guadalajara.",
    "image": "mock/revista.jpg",
    "image_alt": "Revista Oriens",
    "label": "NUEVO",
    "slug": None,
}

SNAP_FEATURED = {
    "title": "Snap Session #12 — Parque Agua Azul",
    "cover": "mock/snap-featured.jpg",
    "date": "15 oct 2026",
    "location": "Parque Agua Azul",
    "photo_count": 42,
}

SNAP_SESSIONS = [
    {
        "title": "Snap Session #11 — Centro Histórico",
        "cover": "mock/snap-1.jpg",
        "date": "02 oct 2026",
        "location": "Centro GDL",
    },
    {
        "title": "Snap Session #10 — Coord Meetup",
        "cover": "mock/snap-2.jpg",
        "date": "18 sep 2026",
        "location": "Chapultepec",
    },
    {
        "title": "Snap Session #09 — Lolita Tea Party",
        "cover": "mock/snap-3.jpg",
        "date": "04 sep 2026",
        "location": "Zapopan",
    },
    {
        "title": "Snap Session #08 — Jirai Kei Night",
        "cover": "mock/snap-4.jpg",
        "date": "22 ago 2026",
        "location": "Andares",
    },
    {
        "title": "Snap Session #07 — Visual Kei Live",
        "cover": "mock/snap-5.jpg",
        "date": "10 ago 2026",
        "location": "Bar Americas",
    },
    {
        "title": "Snap Session #06 — Verano Decora",
        "cover": "mock/snap-6.jpg",
        "date": "28 jul 2026",
        "location": "Tlaquepaque",
    },
]

BEAUTY_PRODUCTS = [
    {
        "title": "Rom&nd Juicy Lasting Tint",
        "excerpt": "El labial coreano que se volvió viral. Textura ligera, acabado jugoso y larga duración sin sentirse pegajoso.",
        "image": "mock/beauty-1.jpg",
        "author": "Karin S.",
        "category": "Labiales",
        "brand": "Rom&nd",
        "price": "$280 MXN",
    },
    {
        "title": "Heroine Make Long & Curl Mascara",
        "excerpt": "El rímel japonés que aguanta todo: lágrimas, sudor, conciertos. Larga las pestañas sin grumos.",
        "image": "mock/beauty-2.jpg",
        "author": "Yuki T.",
        "category": "Ojos",
        "brand": "Kiss Me",
        "price": "$320 MXN",
    },
    {
        "title": "Rutina de skincare coreano para piel mixta",
        "excerpt": "Guía paso a paso con 5 productos accesibles para el clima de Guadalajara. Sí, incluye protector solar.",
        "image": "mock/beauty-3.jpg",
        "author": "Mariana R.",
        "category": "Piel",
        "brand": None,
        "price": None,
    },
    {
        "title": "Esmaltes holográficos para coord Jirai Kei",
        "excerpt": "Selección de esmaltes en tonos rosa, negro y holográficos que combinan perfecto con la estética Jirai.",
        "image": "mock/beauty-4.jpg",
        "author": "Diego M.",
        "category": "Uñas",
        "brand": "Varios",
        "price": "desde $90 MXN",
    },
    {
        "title": "Cómo lograr el look Gyaru: cabello y maquillaje",
        "excerpt": "Tutorial completo de maquillaje Gyaru: ojos grandes, rubor marcado y cabello con volumen.",
        "image": "mock/beauty-5.jpg",
        "author": "Sayuri H.",
        "category": "Cabello",
        "brand": None,
        "price": None,
    },
    {
        "title": "Accesorios de cabello estilo Lolita",
        "excerpt": "Donde conseguir bonnets, listones y broches para completar un coord Lolita sin gastar de más.",
        "image": "mock/beauty-6.jpg",
        "author": "Mariana R.",
        "category": "Accesorios",
        "brand": "Varios",
        "price": "desde $150 MXN",
    },
]

FEATURED_ARTICLE = {
    "slug": "el-regreso-del-gyaru-en-guadalajara",
    "title": "El regreso del Gyaru en Guadalajara",
    "excerpt": "Del kogal noventero al gyaru moderno: cómo una subcultura que parecía extinta está resurgiendo en la escena local con una nueva generación de entusiastas.",
    "image": "mock/fashion-6.jpg",
    "author": "Yuki Tanaka",
    "date": "15 oct 2026",
    "tag": "Gyaru",
    "is_coord": False,
    "body": """
        <p>Introducción larga sobre el regreso del Gyaru en Guadalajara...</p>
        <h2>Un poco de historia</h2>
        <p>Más texto aquí...</p>
        <blockquote>Una cita de alguien de la escena.</blockquote>
        <p>Y así sigue el artículo...</p>
    """,
    "tags": ["gyaru", "gdl", "otonio", "tendencias"],
    "credits": {
        "fotos": "@fotografo_gdl",
        "modelo": "@yuki_gdl",
        "coord": "@quien_armo_el_coord",
    },
}

FASHION_ARTICLES = [
    {
        "slug": "coord-lolita-clasico-en-el-centro",
        "title": "Coord: Lolita clásico en el centro",
        "excerpt": "Un coord armado con piezas de BTSSB e Innocent World, fotografiado en el centro de Guadalajara.",
        "image": "mock/fashion-1.jpg",
        "author": "Mariana R.",
        "date": "12 oct 2026",
        "tag": "Lolita",
        "is_coord": True,
        "body": "<p>Este coord fue armado para un meetup de la comunidad lolita en el centro...</p>",
        "tags": ["lolita", "coord", "gdl"],
        "credits": {"fotos": "@fotografo_gdl", "modelo": "@mariana_r"},
    },
    {
        "slug": "Como-empezar-en-Decora-sin-morir-en-el-intento",
        "title": "Cómo empezar en Decora sin morir en el intento",
        "excerpt": "Los básicos: colores, capas, accesorios y dónde conseguir piezas sin arruinarte.",
        "image": "mock/fashion-2.jpg",
        "author": "Diego M.",
        "date": "10 oct 2026",
        "tag": "Guías",
        "category": "Decora",
        "category_slug": "decora",
        "kind": "guide",
        "is_coord": False,
        "body": "<p>Este coord fue armado para un meetup de la comunidad lolita en el centro...</p>",
        "tags": ["lolita", "coord", "gdl"],
        "credits": {"fotos": "@fotografo_gdl", "modelo": "@mariana_r"},
    },
    {
        "slug": "Coord-Jira-Kei-para-ir-a-un-concierto",
        "title": "Coord: Jirai Kei para ir a un concierto",
        "excerpt": "Un coord oscuro con toques rosa, pensado para aguantar toda la noche de pie en un live.",
        "image": "mock/fashion-3.jpg",
        "author": "Karin S.",
        "date": "08 oct 2026",
        "tag": "Jirai Kei",
        "is_coord": True,
        "body": "<p>Este coord fue armado para un meetup de la comunidad lolita en el centro...</p>",
        "tags": ["lolita", "coord", "gdl"],
        "credits": {"fotos": "@fotografo_gdl", "modelo": "@mariana_r"},
    },
    {
        "slug": "Visual-Kei-la-subcultura-que-no-muere",
        "title": "Visual Kei: la subcultura que no muere",
        "excerpt": "De X Japan a las bandas locales: por qué el Visual Kei sigue teniendo un lugar en GDL.",
        "image": "mock/fashion-4.jpg",
        "author": "Andrés K.",
        "date": "05 oct 2026",
        "tag": "Visual Kei",
        "is_coord": False,
        "body": "<p>Este coord fue armado para un meetup de la comunidad lolita en el centro...</p>",
        "tags": ["lolita", "coord", "gdl"],
        "credits": {"fotos": "@fotografo_gdl", "modelo": "@mariana_r"},
    },
    {
        "slug": "Coverage-Meetup-de-otoño-en-Parque-Agua-Azul",
        "title": "Coverage: Meetup de otoño en Parque Agua Azul",
        "excerpt": "Lo que pasó, quién asistió y las mejores fotos del meetup más grande del año.",
        "image": "mock/fashion-5.jpg",
        "author": "Equipo HPGDL",
        "date": "02 oct 2026",
        "tag": "Eventos",
        "is_coord": False,
        "body": "<p>Este coord fue armado para un meetup de la comunidad lolita en el centro...</p>",
        "tags": ["lolita", "coord", "gdl"],
        "credits": {"fotos": "@fotografo_gdl", "modelo": "@mariana_r"},
    },
    {
        "slug": "Coord-Sweet-Lolita-para-cumpleaños",
        "title": "Coord: Sweet Lolita para cumpleaños",
        "excerpt": "Pasteles, encaje y mucho rosa: un coord dulce para una ocasión especial.",
        "image": "mock/fashion-6.jpg",
        "author": "Sayuri H.",
        "date": "30 sep 2026",
        "tag": "Lolita",
        "is_coord": True,
        "body": "<p>Este coord fue armado para un meetup de la comunidad lolita en el centro...</p>",
        "tags": ["lolita", "coord", "gdl"],
        "credits": {"fotos": "@fotografo_gdl", "modelo": "@mariana_r"},
    },
]

FASHION_CATEGORIES = [
    {"slug": "lolita", "name": "Lolita"},
    {"slug": "decora", "name": "Decora"},
    {"slug": "jirai-kei", "name": "Jirai Kei"},
    {"slug": "visual-kei", "name": "Visual Kei"},
    {"slug": "gyaru", "name": "Gyaru"},
]

BEAUTY_CATEGORIES = [
    {"slug": "labiales", "name": "Labiales"},
    {"slug": "ojos", "name": "Ojos"},
    {"slug": "piel", "name": "Piel"},
    {"slug": "unas", "name": "Uñas"},
    {"slug": "cabello", "name": "Cabello"},
    {"slug": "accesorios", "name": "Accesorios"},
]

CONTENT_KINDS = [
    {"slug": "coord", "name": "Coords"},
    {"slug": "guide", "name": "Guías"},
]

CONTRIBUTORS = [
    {
        "slug": "yuki-tanaka",
        "name": "Yuki Tanaka",
        "roles": ["writing", "model"],
        "bio": "Escribe sobre gyaru y la historia de las subculturas japonesas en GDL. También modela en los meetups de la comunidad.",
        "location": "Guadalajara",
        "photo": "mock/fashion-6.jpg",
        "links": [{"platform": "instagram", "url": "@yuki_gdl"}],
    },
    {
        "slug": "fotografo-gdl",
        "name": "Luis \u00b7 Fotógrafo GDL",
        "roles": ["photography"],
        "bio": "Fotografía de calle y sesiones Snap. Responsable de casi todas las fotos del Parque Agua Azul.",
        "location": "Zapopan",
        "photo": "mock/snap-1.jpg",
        "links": [
            {"platform": "instagram", "url": "@fotografo_gdl"},
            {"platform": "website", "url": "fotografogdl.example.com"},
        ],
    },
    {
        "slug": "mariana-r",
        "name": "Mariana R.",
        "roles": ["model", "styling"],
        "bio": "Lolita clásica desde 2018. Arma coords con marcas japonesas y piezas de diseñadoras locales.",
        "location": "Guadalajara",
        "photo": "mock/fashion-1.jpg",
        "links": [{"platform": "instagram", "url": "@mariana_r"}, {"platform": "tiktok", "url": "@mariana_r"}],
    },
    {
        "slug": "paola-mua",
        "name": "Paola MUA",
        "roles": ["makeup"],
        "bio": "Maquillaje jirai kei, gyaru y editorial para sesiones de la comunidad.",
        "location": "Tlaquepaque",
        "photo": "mock/beauty-2.jpg",
        "links": [{"platform": "instagram", "url": "@paola.mua"}],
    },
    {
        "slug": "kawaii-shop-gdl",
        "name": "Kawaii Shop GDL",
        "roles": ["brand"],
        "bio": "Tienda local de accesorios decora y cosmética coreana. Patrocina los meetups mensuales.",
        "location": "Chapultepec",
        "photo": "mock/beauty-4.jpg",
        "links": [{"platform": "instagram", "url": "@kawaiishopgdl"}, {"platform": "facebook", "url": "kawaiishopgdl"}],
    },
    {
        "slug": "diego-m",
        "name": "Diego M.",
        "roles": ["writing", "design"],
        "bio": "Guías de decora para principiantes y costura de accesorios hechos a mano.",
        "location": "Guadalajara",
        "photo": "mock/fashion-2.jpg",
        "links": [{"platform": "x", "url": "@diego_decora"}],
    },
]


def _linked(role, slug):
    person = next(person for person in CONTRIBUTORS if person["slug"] == slug)
    return {"role": role, "name": person["name"], "slug": slug, "is_published": True}


# Créditos enlazados de ejemplo: los mismos que en PostgreSQL vienen de entry_contributors/snap_contributors.
FEATURED_ARTICLE["linked_credits"] = [_linked("writing", "yuki-tanaka"), _linked("model", "yuki-tanaka")]
FEATURED_ARTICLE["credits"] = {"fotos": "@fotografo_gdl", "coord": "@quien_armo_el_coord"}
FASHION_ARTICLES[0]["linked_credits"] = [_linked("photography", "fotografo-gdl"), _linked("model", "mariana-r")]
FASHION_ARTICLES[0]["credits"] = {}
FASHION_ARTICLES[1]["linked_credits"] = [_linked("writing", "diego-m")]
FASHION_ARTICLES[1]["credits"] = {}
BEAUTY_PRODUCTS[0]["linked_credits"] = [_linked("makeup", "paola-mua"), _linked("brand", "kawaii-shop-gdl")]
SNAP_FEATURED["linked_credits"] = [
    _linked("photography", "fotografo-gdl"), _linked("model", "mariana-r"), _linked("makeup", "paola-mua"),
]
SNAP_SESSIONS[0]["linked_credits"] = [_linked("photography", "fotografo-gdl"), _linked("model", "yuki-tanaka")]
