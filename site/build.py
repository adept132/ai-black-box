"""Build a self-contained bilingual site from approved assets and sample data."""

import argparse
import json
import re
import shutil
import tomllib
from html import escape
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, SubElement, tostring

from ai_black_box.report import render, sample

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
COPY = json.loads((HERE / "content.json").read_text("utf8"))
PAGES = {row[0]: row[1:] for row in COPY["pages"]}
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"][
    "version"
]
LANGS = ("en", "ru")
GITHUB_PRIVACY = "https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages"
REPO_PATTERN = r"[\w.-]+/[\w.-]+"


def route(lang, slug):
    return ("ru/" if lang == "ru" else "") + (slug + "/" if slug else "")


def metadata(lang, slug, base):
    i = 0 if lang == "en" else 2
    title, desc = PAGES[slug][i : i + 2]
    text = escape(title + " · AI Black Box")
    meta = f'<meta name="description" content="{escape(desc)}"><meta property="og:title" content="{text}"><meta property="og:description" content="{escape(desc)}"><meta property="og:type" content="website">'
    if base:
        url = base + route(lang, slug)
        meta += f'<link rel="canonical" href="{url}"><meta property="og:url" content="{url}"><meta property="og:image" content="{base}assets/og-image.png"><meta name="twitter:card" content="summary_large_image">'
        for locale in LANGS:
            meta += f'<link rel="alternate" hreflang="{locale}" href="{base}{route(locale, slug)}">'
        meta += f'<link rel="alternate" hreflang="x-default" href="{base}{route("en", slug)}">'
    else:
        meta += '<meta name="robots" content="noindex">'
    return text, meta


def render_page(lang, slug, base, repo, release, report):
    en = lang == "en"

    def t(a, b):
        return a if en else b

    other = t("ru", "en")
    prefix = "../" * route(lang, slug).count("/")

    def link(page, locale=lang):
        path = prefix + route(locale, page)
        return (path or "./") if base else path + "index.html"

    labels = dict(
        zip(
            PAGES,
            t(
                [
                    "Home",
                    "Get started",
                    "Docs",
                    "Methodology",
                    "Privacy",
                    "FAQ",
                    "Live demo",
                ],
                [
                    "Главная",
                    "Установка",
                    "Инструкции",
                    "Методика",
                    "Приватность",
                    "Вопросы",
                    "Демо",
                ],
            ),
            strict=True,
        )
    )
    title, meta = metadata(lang, slug, base)
    assets = prefix + "assets/"
    if slug == "demo":
        html = render(report, demo=True, lang=lang)
        html = html.replace("<html lang=", "<html data-site lang=", 1)
        html = re.sub(
            r"<title>.*?</title>", f"<title>{title}</title>{meta}", html, count=1
        )
        return html.replace(
            '<a id="language" href="?lang=en">',
            f'<a id="siteHome" href="{link("")}">← {labels[""]}</a><a id="language" href="{link(slug, other)}">',
            1,
        )
    name, description = PAGES[slug][0:2] if en else PAGES[slug][2:4]

    def nav_item(key):
        current = ' aria-current="page"' if key == slug else ""
        return f'<a href="{link(key)}"{current}>{labels[key]}</a>'

    nav = "".join(nav_item(k) for k in ("docs", "methodology", "privacy", "faq"))
    langlink = f'<a class="language" hreflang="{other}" lang="{other}" href="{link(slug, other)}">{t("Русский", "English")}</a>'
    github = f'<a href="https://github.com/{repo}">GitHub ↗</a>' if repo else ""
    install = link("getting-started")
    download = (
        f"https://github.com/{repo}/releases/download/{release}/AI-Black-Box-{release}-Windows-x64.zip"
        if release
        else install
    )
    cta = (
        t("Download for Windows", "Скачать для Windows")
        if release
        else labels["getting-started"]
    )
    actions = f'<div class="actions"><a href="{link("demo")}" class="primary">{t("Try the demo", "Открыть демо")} <span aria-hidden="true">→</span></a><a class="secondary" href="{download}">{cta}</a></div>'
    if not slug:
        heading = t(
            "See where your<br><em>Codex tokens</em> go.",
            "На что уходят<br><em>токены Codex?</em>",
        )
        pictures = assets + lang + "-"
        body = f"""<div class="hero"><div class="wrap intro">
        <div class="copy"><div class="tag"><span></span>{t("Local session analysis", "Локальный анализ сеансов")}</div>
        <h1>{heading}</h1><p>{escape(description)}</p>{actions}
        <small>{t("Synthetic demo · No account or installation needed", "Синтетические данные · Без регистрации и установки")}</small></div>
        <div class="art"><img src="{assets}box.svg" width="510" height="540" alt=""></div></div></div>
        <section class="wrap guide"><h2>{t("Follow a spike through three calls", "Сравните три соседних вызова")}</h2>
        <p>{t("In the demo, call 15 reads 138,000 uncached tokens. Compare it with its neighbors, then check the project's other conversations.", "В демо вызов 15 получил 138 000 токенов вне кеша. Сравните его с соседними вызовами и проверьте другие диалоги проекта.")}</p>
        <div class="switch" hidden>"""
        views = [
            ("overview", t("Overview", "Обзор")),
            ("episode", t("Call details", "Карточка вызова")),
            ("projects", t("Projects", "Проекты")),
        ]
        for i, (key, caption) in enumerate(views):
            body += f'<button type="button" aria-pressed="{str(i == 0).lower()}" data-src="{pictures}{key}.png">{caption}</button>'
        body += f"""</div><a class="preview" href="{link("demo")}" aria-label="{labels["demo"]}"><img id="screen" width="1366" height="884" src="{pictures}overview.png" alt="{views[0][1]}"></a></section>
        <section class="wrap steps"><div><h2>{t("Run it locally", "Запустите локально")}</h2><p>{t("Start with the built-in demo. When you are ready, scan your own logs offline.", "Начните с демо. Когда освоитесь, проверьте свои журналы без сети.")}</p><a href="{install}">{t("Installation guide", "Инструкция по установке")} →</a></div>
        <div><h2>{t("Know what you share", "Проверьте, чем делитесь")}</h2><p>{t("A local report includes exact times. Review what goes into exports and optional Codex requests.", "Отчёт содержит точное время. Проверьте состав экспорта и запросов для Codex.")}</p><a href="{link("privacy")}">{labels["privacy"]} →</a></div></section>"""
    else:
        side = "".join(nav_item(k) for k in PAGES if k)
        body = f'<div class="wrap reading"><aside>{side}</aside><article><h1>{escape(name)}</h1><p class="lede">{escape(description)}</p>'
        if slug == "getting-started":
            if release:
                body += (
                    actions
                    + f'<a href="https://github.com/{repo}/releases/tag/{release}">{t("Release notes and SHA-256", "Описание выпуска и SHA-256")}</a>'
                )
            else:
                body += f'<p class="notice">{t("No public Windows download is linked in this preview.", "В этом варианте сайта нет ссылки на публичную загрузку Windows.")}</p>'
        for row in COPY["chapters"][slug]:
            q, a = row[0:2] if en else row[2:4]
            if slug == "faq":
                body += f"<details><summary>{escape(q)}</summary><p>{escape(a)}</p></details>"
            else:
                body += f"<h2>{escape(q)}</h2><p>{escape(a)}</p>"
            if len(row) > 4:
                body += f'<pre tabindex="0"><code>{escape(row[4].format(lang=lang))}</code></pre>'
        if slug == "privacy":
            body += f'<a href="{GITHUB_PRIVACY}">{t("GitHub Pages hosting details", "Документация GitHub Pages")} ↗</a>'
        body += f'<p><a class="primary" href="{link("demo")}">{labels["demo"]} →</a></p></article></div>'
    version = release or re.sub(r"rc(\d+)$", r"-rc.\1", VERSION)
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'">
<title>{title}</title>{meta}<link rel="icon" href="{assets}logo.svg"><link rel="stylesheet" href="{assets}site.css"><script src="{assets}site.js" defer></script></head>
<body><a href="#content" class="skip">{t("Skip to content", "К содержанию")}</a>
<header><div class="wrap bar"><a class="brand" href="{link("")}"><img alt="" width="34" height="34" src="{assets}logo-dark.svg">AI Black Box</a>
<nav>{nav}</nav><div class="utility">{langlink}<a class="start" href="{install}">{labels["getting-started"]}</a></div></div></header>
<main id="content">{body}</main>
<footer><div class="wrap end"><span>AI Black Box · {version}</span>{github}<a href="{assets}LICENSE.txt">Apache 2.0</a>{nav_item("privacy")}{nav_item("getting-started")}{nav_item("demo")}</div></footer></body></html>"""


def build(out, base="", repo="", release=""):
    if base:
        u = urlsplit(base)
        if (
            not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::\d+)?(?:/[\w./-]*)?", base)
            or ".." in u.path
            or not u.hostname
        ):
            raise ValueError("Invalid Pages URL")
        base = base.rstrip("/") + "/"
    if repo and not re.fullmatch(REPO_PATTERN, repo):
        raise ValueError("Invalid repository")
    if release and (
        not repo or not re.fullmatch(r"v\d+\.\d+\.\d+(?:\.\d+)?(?:-rc\.\d+)?", release)
    ):
        raise ValueError("Invalid release reference")
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Use an empty site output directory")
    assets = out / "assets"
    assets.mkdir()
    for filename in ["site.css", "site.js"]:
        shutil.copyfile(HERE / filename, assets / filename)
    for n in ["logo.svg", "logo-dark.svg"]:
        shutil.copyfile(ROOT / "assets/brand" / n, assets / n)
    shutil.copyfile(ROOT / "LICENSE", assets / "LICENSE.txt")
    shutil.copyfile(ROOT / "assets/social/og-image.png", assets / "og-image.png")
    # The illustration group in the original social vector contains no type.
    cover = (ROOT / "assets/social/cover.svg").read_text("utf8")
    art = cover[cover.index('<g transform="translate(979 352)"') :]
    (assets / "box.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="724 46 510 540">' + art,
        "utf8",
    )
    report = sample()
    urls = []
    for lang in LANGS:
        shots = ROOT / "assets/screenshots" / ("ru" if lang == "ru" else "")
        for n in ["overview", "episode", "projects"]:
            shutil.copyfile(shots / (n + ".png"), assets / (lang + "-" + n + ".png"))
        for slug in PAGES:
            folder = out / route(lang, slug)
            folder.mkdir(exist_ok=True, parents=True)
            (folder / "index.html").write_text(
                render_page(lang, slug, base, repo, release, report), "utf8"
            )
            urls.append(base + route(lang, slug))
    sitemap = Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    if base:
        for url in urls:
            SubElement(SubElement(sitemap, "url"), "loc").text = url
    (out / "sitemap.xml").write_bytes(
        tostring(sitemap, encoding="utf-8", xml_declaration=True)
    )
    robots = "Allow: /\nSitemap: " + base + "sitemap.xml" if base else "Disallow: /"
    (out / "robots.txt").write_text("User-agent: *\n" + robots + "\n", "utf8")
    (out / ".nojekyll").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--base-url", default="")
    parser.add_argument("--repo", default="")
    parser.add_argument("--release", default="")
    args = parser.parse_args()
    build(args.output, args.base_url, args.repo, args.release)
