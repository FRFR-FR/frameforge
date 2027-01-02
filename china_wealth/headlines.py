"""Screenshot real news headlines (masthead + headline), one image per article."""
import json, os
from playwright.sync_api import sync_playwright
U = {
 "h_lai": ["https://www.occrp.org/en/news/china-executes-former-banking-official-for-graft", "https://www.caixinglobal.com/2021-01-29/former-head-of-state-owned-financial-giant-executed-101657874.html"],
 "h_lai2": ["https://www.occrp.org/en/news/china-banker-hid-3-tons-of-bribe-money-in-his-flat", "https://www.inkl.com/news/chinese-banker-caught-with-42m-in-cash-in-cupboards-that-he-was-too-scared-to-spend"],
 "h_lai3": ["https://www.ibtimes.com/china-court-sentences-ex-banker-death-260m-bribes-bigamy-3114810", "https://www.dawn.com/news/1599934"],
 "h_wei": ["https://www.foxnews.com/world/in-record-seizure-33-million-in-cash-found-at-home-of-suspected-corrupt-chinese-official", "https://www.ksl.com/article/32167826/chinese-official-allegedly-hides-33m-in-bribes"],
 "h_xu": ["https://www.occrp.org/en/news/china-top-general-caught-with-ton-of-cash", "https://focustaiwan.tw/cross-strait/201411200033", "https://slate.com/business/2014/11/corrupt-chinese-general-it-took-12-trucks-to-haul-away-all-the-cash-he-hid-in-his-home.html"],
 "h_milk": ["https://www.aljazeera.com/news/2009/11/24/two-executed-for-china-milk-scandal", "https://www.swissinfo.ch/eng/china-executes-two-for-tainted-milk-scandal/7711588"],
 "h_kidney": ["https://www.npr.org/sections/thetwo-way/2012/04/07/150195037/chinese-teen-sells-kidney-for-ipad-and-iphone", "https://www.aljazeera.com/news/2012/4/7/arrests-made-in-china-kidney-for-iphone-case"],
 "h_ezubao": ["https://www.foxnews.com/world/china-company-accused-of-fleecing-nearly-1-million-investors-of-7-6-billion", "https://fortune.com/2016/02/01/china-ponzi-scheme-ezubao", "https://www.financemagnates.com/fintech/p2p/fraud-on-a-chinese-scale-900000-investors-deprived-of-7-6-bln/"],
 "h_evergrande": ["https://www.npr.org/2026/08/20/nx-s1-5939335/chinese-sentence-founder-evergrande", "https://www.irishtimes.com/business/2026/08/20/founder-of-collapsed-chinese-property-giant-given-life-sentence/", "https://www.thejakartapost.com/world/2026/08/20/china-evergrande-founder-sentenced-to-life-in-prison"],
 "h_yang": ["https://www.ucanews.com/news/china-executes-former-official-in-330-mn-corruption-case/116632", "https://www.1news.co.nz/2026/12/10/china-executes-former-official-in-rare-case-involving-bribery/", "https://www.channelstv.com/2026/12/09/china-executes-former-official-in-330m-corruption-case/"],
 "h_flaunt": ["https://www.nbcnews.com/news/world/china-banning-wealth-flaunting-behavior-social-media-rcna154240", "https://fortune.com/asia/2024/05/27/china-influencer-crackdown-show-off-wealth-social-media-lavish-lifestyle-wang-hongquanxing/", "https://www.sixthtone.com/news/1015206"],
 "h_temple": ["https://news.yahoo.com/people-china-worried-economy-asking-070645938.html", "https://www.sixthtone.com/news/1012524/young-chinese-embrace-temple-visits-to-evade-lifes-pressures", "https://www.thestandard.com.hk/china/article/201794/Young-people-visit-temples-to-catch-the-trend-relieve-pressure"],
 "h_lottery": ["https://dunyanews.tv/en/Business/759236-china's-lottery-ticket-sales-soar-amid-weak-economy,-job-prospects", "https://agbrief.com/news/china/03/02/2026/china-lottery-sales-hit-record-904b-in-2025-growth-slows-to-0-7/", "https://english.news.cn/20260129/643563828fa141a9b74ae9d1f15dd83d/c.html"],
 "h_bmw": ["https://www.mediaite.com/tv/chinese-reality-tv-star-becomes-state-enemy-after-she-jokes-about-liking-bmws/", "https://honisoit.com/?p=29088"],
 "h_dama": ["https://qz.com/115539/what-kept-gold-from-completely-crashing-last-quarter-chinese-aunties", "https://jingdaily.com/chinas-unstoppable-gold-buying-aunties-move-onto-bitcoins/"],
}
os.makedirs("shots", exist_ok=True); info = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for tag, urls in U.items():
        for n, url in enumerate(urls):
            pg = b.new_page(viewport={"width": 1100, "height": 900}, device_scale_factor=2)
            try:
                resp = pg.goto(url, wait_until="domcontentloaded", timeout=45000); pg.wait_for_timeout(5000)
                if not resp or resp.status >= 400: raise RuntimeError(f"status {resp and resp.status}")
                pg.evaluate("""() => document.querySelectorAll('body *').forEach(e => { const s = getComputedStyle(e);
                    if (s.position === 'fixed' || s.position === 'sticky') e.style.display = 'none'; })""")
                h = pg.locator("h1").filter(visible=True).first; h.scroll_into_view_if_needed(timeout=8000)
                pg.evaluate("() => window.scrollBy(0, 0)")
                box = h.bounding_box(); sy = pg.evaluate("window.scrollY")
                top = max(0, box["y"] + sy - 170)
                name = f"{tag}__{n}.png"
                pg.screenshot(path="shots/" + name, full_page=True, clip={"x": 0, "y": top, "width": 1100, "height": 620})
                info[name] = {"url": url, "headline": h.inner_text(), "box": [box["x"], box["y"] + sy - top, box["width"], box["height"]]}
                print("OK", name, info[name]["headline"])
            except Exception as e: print("::warning::", tag, url, str(e)[:160])
            pg.close()
json.dump(info, open("shots/info.json", "w"), indent=1)
