"""自動截圖（新資料版）：公開頁面＋用 Demo 帳號登入後的三個頁面。

前置：後端 uvicorn 在 127.0.0.1:8000、前端 vite 在 127.0.0.1:5173（連正式資料庫）。
只用網址直接前往頁面，不點首頁卡片、不按搜尋，也不按任何新增、修改、刪除或收藏的按鈕。
已知的副作用（與一般使用者瀏覽相同）：進入店家頁、店主後台會讓該店的月瀏覽數 +1；
Demo 帳號登入成功會把該帳號的登入失敗次數歸零。
密碼取自 data_collecting 交接包 README_FOR_TEAMMATE.md 公開列出的 Demo 帳號。
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5173"
OUT = Path(__file__).resolve().parent.parent / "figures" / "screenshots"
STORE = 22                 # 清心福全 新長春店（評分最多的分店）
REVIEW_DRINK = "珍珠紅茶拿鐵"  # 這家店評分最多的飲品


def login(page, user_id, password):
    page.goto(f"{BASE}/login", wait_until="networkidle")
    page.get_by_placeholder("2~50 字元").first.fill(user_id)
    page.get_by_placeholder("至少 6 碼").first.fill(password)
    page.get_by_role("button", name="登入", exact=True).click()
    page.wait_for_url(f"{BASE}/", timeout=15000)
    page.wait_for_timeout(1500)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2, locale="zh-TW")
        # 隱藏 vite 開發模式的浮動工具按鈕（只影響截圖，不改程式）
        ctx.add_init_script(
            "document.addEventListener('DOMContentLoaded', () => {"
            " const s = document.createElement('style');"
            " s.textContent = 'devframes-dock-embedded{display:none!important}';"
            " document.head.appendChild(s); });"
        )
        page = ctx.new_page()

        # 只重拍部分畫面：python take_screenshots.py --only=menu,reviews,favorites
        # 名稱：home、menu、reviews、login、favorites、history、owner；不給 --only 就全部重拍
        only = {x for a in sys.argv[1:] if a.startswith("--only=") for x in a[len("--only="):].split(",") if x}

        def want(name):
            return not only or name in only

        # 1. 首頁：熱門跑馬燈 + 店家卡片
        if want("home"):
            page.goto(f"{BASE}/", wait_until="networkidle")
            page.wait_for_timeout(3000)
            page.screenshot(path=OUT / "home.png", clip={"x": 0, "y": 0, "width": 1440, "height": 520})
            page.screenshot(path=OUT / "home_full.png", full_page=True)

        # 2. 店家菜單（只列出上架中的飲料）；3. 評論抽屜，篩選一杯飲品
        if want("menu") or want("reviews"):
            page.goto(f"{BASE}/stores/{STORE}", wait_until="networkidle")
            page.wait_for_selector(".el-table__row")
            page.wait_for_timeout(2500)
            if want("menu"):
                page.screenshot(path=OUT / f"store{STORE}_menu.png")
            if want("reviews"):
                page.get_by_role("button", name="顧客評論").click()
                drawer = page.locator(".el-drawer")
                drawer.wait_for()
                page.wait_for_timeout(2500)
                drawer.locator(".el-select").first.click()
                page.locator(".el-select-dropdown__item", has_text=REVIEW_DRINK).first.click()
                page.wait_for_timeout(1500)
                page.screenshot(path=OUT / f"store{STORE}_reviews.png")

        # 4. 登入 / 註冊頁
        if want("login"):
            page.goto(f"{BASE}/login", wait_until="networkidle")
            page.wait_for_timeout(800)
            page.screenshot(path=OUT / "login.png", clip={"x": 0, "y": 0, "width": 1440, "height": 460})

        # 5. 一般使用者 demo_user_1：我的最愛（已下架的收藏會標示）、評論歷史
        if want("favorites") or want("history"):
            login(page, "demo_user_1", "Boba#2026u1")
            if want("favorites"):
                page.goto(f"{BASE}/favorites", wait_until="networkidle")
                page.wait_for_timeout(2500)
                page.screenshot(path=OUT / "favorites.png")
            if want("history"):
                page.goto(f"{BASE}/history", wait_until="networkidle")
                page.wait_for_timeout(3000)
                page.screenshot(path=OUT / "history.png")

        # 6. 店主 demo_owner_1：店主後台（自動選第一間名下分店：德行東店）
        if want("owner"):
            page.evaluate("localStorage.clear()")
            login(page, "demo_owner_1", "Owner#2026o1")
            page.goto(f"{BASE}/owner", wait_until="networkidle")
            page.wait_for_selector(".el-table__row", timeout=20000)
            page.wait_for_timeout(2500)
            page.screenshot(path=OUT / "owner.png")
        page.evaluate("localStorage.clear()")
        browser.close()
    for f in sorted(OUT.glob("*.png")):
        print(f.name, f.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
