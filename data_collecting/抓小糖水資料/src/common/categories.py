"""Map product names (+ the brand's raw category) to the FIXED `categories` table of docx/SPEC.md.

The Supabase `categories` table has exactly 5 values (SPEC: 嚴格映射規則，禁止自創分類):
    純茶  單品茶，無加奶無加果（四季春、春烏龍、熟成紅茶）
    奶類  含乳或奶精／植物奶（奶茶、鮮奶茶、拿鐵、歐蕾、厚奶、珍珠奶茶、椰奶、燕麥奶、豆漿）
    果茶  水果系（鮮果、果汁、果粒、梅子、檸檬、柚子、百香果、楊枝甘露）
    調飲  奶蓋／芝士、冬瓜、多多／養樂多、蜂蜜／焦糖／黑糖特調、冰沙、咀嚼複合特調
    其他  不屬於上述四類（咖啡、可可、穀物／杏仁／養生茶、純仙草／純豆漿／純加料）
Every product gets 1-2 of them:
    first  = 奶類 if it contains milk, else 果茶 if fruit, else 純茶 if tea, else 調飲 if a 調飲 trait
    second = 果茶 for milk + fruit drinks, else 調飲 when a 調飲 trait is present
    其他 only when none of the four applies (SPEC: 「不屬於上述四類之品項」).
    (SPEC examples: 冬瓜檸檬 -> 果茶+調飲, 芝士奶蓋烏龍 -> 純茶+調飲, 芝芝芒果 -> 果茶(+調飲), 紅茶拿鐵 -> 奶類)

price_group() is a separate, finer grouping (tea / milk / fruit / coffee / herbal) used only by the
price estimator, because 其他 mixes coffee (expensive) with grain teas (cheap).
"""
from __future__ import annotations

import re
import unicodedata

PURE_TEA, MILK, FRUIT, MIXED, OTHER = "純茶", "奶類", "果茶", "調飲", "其他"
STANDARD_CATEGORIES = [PURE_TEA, MILK, FRUIT, MIXED, OTHER]
PRICE_GROUPS = ("tea", "milk", "fruit", "coffee", "herbal")

# ---------------------------------------------------------------- signals in the drink name
_FOAM_RE = re.compile(r"奶蓋|芝士|芝芝|起司|cheese|奶霜|雪頂|雪浮|奶泡|鮮奶油|瑪奇朵|macchiato|海鹽奶|雲朵|冰淇淋|霜淇淋",
                      re.I)
_CHEWY_TOKENS = [  # one entry per topping family (珍珠 / 波霸 / 粉圓 are the same thing); counted in this order,
    # each family's text removed once counted, so 仙草凍 is one topping, not 仙草 + 凍
    r"珍珠|波霸|粉圓|波波", r"椰果", r"仙草凍|仙草", r"布丁", r"愛玉凍|愛玉", r"寒天|蒟蒻|晶球", r"芋圓|地瓜圓|薯圓",
    r"西米露|西米", r"粉粿|粿粿|Q粿", r"粉條", r"紅豆", r"綠豆", r"燕麥(?!奶|飲)", r"白玉|麻糬", r"芋泥|芋頭", r"蘆薈",
    r"山粉圓|小紫蘇|奇亞籽", r"爆爆", r"果粒|果肉", r"(?<!冷)凍(?!頂|飲)",
]
_CHEWY_RE = re.compile("|".join(_CHEWY_TOKENS), re.I)
_CHEWY_FAMILIES = [re.compile(t, re.I) for t in _CHEWY_TOKENS]
_CHEWY_COMBO_RE = re.compile(r"QQ|雙Q|(?<![A-Za-z])Q(?![A-Za-z])|三兄弟|混搭|綜合|多料|雙響", re.I)
_WINTERMELON_RE = re.compile(r"冬瓜|冷露")  # 可不可's 冷露 = 冬瓜露
_YAKULT_RE = re.compile(r"多多|養樂多|優多|益多|乳酸|可爾必思|優酪|優格|yakult", re.I)
_SWEET_RE = re.compile(r"蜂蜜|蜜(?!香|桃|柚|瓜|棗|朵|雪|麻)|焦糖|黑糖|太妃|楓糖|椪糖|甘蔗")
_SLUSH_RE = re.compile(r"冰沙|雪沙|沙冰|爆沙|冰鑽|雪泥|奶昔|smoothie|slush|凍飲", re.I)
_SODA_RE = re.compile(r"氣泡|蘇打|soda|red ?bull|紅牛|能量", re.I)
_COFFEE_RE = re.compile(r"咖啡|咖(?!哩|椰)|美式|摩卡|卡布|濃縮|espresso|coffee|可可|巧克力|巧克|cocoa|choco|阿華田|美祿|鴛鴦",
                        re.I)  # 咖拿鐵 / 咖雪頂 (日出茶太) = coffee
# tokens that contain 奶/乳 but are not a milk base
_NOT_MILK_RE = re.compile(r"奶蓋|奶霜|奶泡|奶凍|奶酪|奶油|海鹽奶|芝士|起司|乳酸|優酪乳|優酪|養樂多|多多|優多|益多|可爾必思")
_MILK_RE = re.compile(r"奶|乳|拿鐵|那堤|歐蕾|latte|milk|豆漿|豆乳|燕麥飲", re.I)
_PURE_SOY_RE = re.compile(r"^(純|無糖|有機)?豆漿$")
_HERBAL_RE = re.compile(r"冬瓜|青草|蕎麥|麥茶|大麥|穀麥|穀物|決明|洛神|菊花|薑|桂圓|紅棗|博士茶|路易|花草|牛蒡|黑豆|薏仁|玉米鬚|"
                        r"山楂|甘蔗|冷露|仙草|杏仁|銀耳|蜜朵朵")
_HERBAL_TEA_SUFFIX_RE = re.compile(r"(冬瓜|青草|蕎麥|麥|穀麥|決明子?|洛神花?|菊花|薑母?|桂圓紅棗|紅棗|博士|路易波?士?|花草|牛蒡|"
                                   r"黑豆|薏仁|玉米鬚|山楂|甘蔗|仙草干?|杏仁)茶")
_FRUIT_RE = re.compile(
    r"檸檬|檸|萊姆|雷夢|柳橙|柳丁|香橙|甜橙|橙|柑|橘|桔|百香|葡萄柚|柚|文旦|鳳梨|芒果|草莓|莓|刺波|蘋果|蘋|葡萄|葡|巨峰|"
    r"荔枝|水蜜桃|蜜桃|白桃|黃桃|桃|梅|李子|芭樂|西瓜|哈密瓜|木瓜|香瓜|奇異果|香蕉|酪梨|番茄|楊枝|楊桃|椰子|火龍果|龍眼|"
    r"水果|鮮果|果茶|果汁|果露|果醋|果粒|果肉|lemon|mango|peach|fruit|lychee|grape|orange|passion", re.I)
_NOT_FRUIT_RE = re.compile(r"椰果|果凍|冬瓜|蜜香|桂圓|紅棗|果糖|梅子凍")
_TEA_RE = re.compile(
    r"紅茶|綠茶|青茶|烏龍|鐵觀音|觀音|普洱|包種|金萱|四季春|四季|翡翠|伯爵|阿薩姆|錫蘭|大吉嶺|茉莉|茉綠|玄米|焙茶|煎茶|抹茶|"
    r"東方美人|美人茶|高山|蜜香|白毫|岩茶|單叢|紅玉|台茶|阿里山|梨山|凍頂|文山|碧螺春|龍井|英式|早餐茶|冷泡|原茶|好茶|春茶|"
    r"冬片|老欉|靛紅|純綠|紅萱|三韻|茶王|108|熟成|奶綠|奶青|春(?!捲)|綠(?!豆)|青(?!草|蛙|檸|梅|木瓜|蘋)|"
    r"紅(?!豆|棗|心|麴|柚|茶凍|萱|牛)|tea|茶",  # 108 = TEA TOP's 108茶王 oolong base
    re.I)

# ---------------------------------------------------------------- hints from the brand's raw category
_RAW_MILK_RE = re.compile(r"奶茶|鮮奶|鮮乳|拿鐵|厚奶|歐蕾|乳|milk|latte", re.I)
_RAW_FRUIT_RE = re.compile(r"果茶|鮮果|水果|果粒|果汁|fruit", re.I)
# (^|\|)X($|\|) = a one-character badge such as 青山's 調 / 蓋 / 料 / 無
_RAW_MIXED_RE = re.compile(r"特調|調飲|調和|奶蓋|奶霜|芝芝|芝士|雪浮|雪頂|冬瓜|多多|冰沙|cheese|foam|special|"
                           r"(^|\|)\s*[調蓋]\s*($|\|)", re.I)
_RAW_CHEWY_RE = re.compile(r"加料|口感|咀嚼|chewy|配料|(^|\|)\s*料\s*($|\|)", re.I)
_RAW_OTHER_RE = re.compile(r"咖啡|可可|coffee|無咖啡因|decaf|養生|穀物|輕飲|(^|\|)\s*無\s*($|\|)", re.I)
_RAW_TEA_RE = re.compile(r"茶|tea", re.I)
_RAW_NO_CAFFEINE_RE = re.compile(r"無咖啡因|decaf|寶石系列", re.I)

# ---------------------------------------------------------------- features for the price estimator
_SEASONAL_NAME_RE = re.compile(r"季節限定|期間限定|限定|限量")
_SEASONAL_RAW_RE = re.compile(r"季節限定|期間限定|限定|限量|夏季|冬季|春季|秋季|聖誕|夏日|冬日|seasonal|summer|winter", re.I)
_RAW_SEASONAL_EXCLUDE_RE = re.compile(r"季節鮮果")


def _norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").lower()


def _signals(name: str) -> dict[str, bool]:
    coffee = bool(_COFFEE_RE.search(name))
    milk = bool(_MILK_RE.search(_NOT_MILK_RE.sub("", name))) and not _PURE_SOY_RE.match(name)
    tea = bool(_TEA_RE.search(_HERBAL_TEA_SUFFIX_RE.sub("", name)))
    herbal = bool(_HERBAL_RE.search(name))
    fruit = bool(_FRUIT_RE.search(_NOT_FRUIT_RE.sub("", name)))
    rest = _HERBAL_TEA_SUFFIX_RE.sub("", name)  # 百年仙草干茶: 仙草 is the drink itself, not a topping
    chewy_families = 0
    for rx in _CHEWY_FAMILIES:
        if rx.search(rest):
            chewy_families += 1
            rest = rx.sub("", rest)
    combo = bool(_CHEWY_COMBO_RE.search(name))
    chewy = chewy_families > 0 or combo
    foam = bool(_FOAM_RE.search(name))
    mixed = (foam or bool(_WINTERMELON_RE.search(name)) or bool(_YAKULT_RE.search(name))
             or bool(_SWEET_RE.search(name)) or bool(_SLUSH_RE.search(name)) or bool(_SODA_RE.search(name))
             or chewy_families >= 2 or combo or (chewy and not milk)
             or (tea and herbal and not milk))  # 暖薑紅茶, 春青菊花: flavoured tea, no longer a 單品茶
    return {"coffee": coffee, "milk": milk, "tea": tea, "herbal": herbal, "fruit": fruit, "chewy": chewy,
            "foam": foam, "mixed": mixed}


def classify(product_name: str, raw_category: str = "") -> list[str]:
    """1-2 of the 5 fixed categories, most fitting first."""
    name, raw = _norm(product_name), _norm(raw_category)
    s = _signals(name)

    if s["milk"]:
        first = MILK
    elif s["fruit"]:
        first = FRUIT
    elif s["tea"]:
        first = PURE_TEA
    elif s["mixed"]:
        first = MIXED
    elif s["coffee"] or s["herbal"]:
        first = OTHER  # 美式咖啡, 濃可可, 蕎麥茶, 桂圓紅棗茶, 仙草茶 ...
    elif _RAW_OTHER_RE.search(raw):  # the name says nothing: fall back on the brand's category label
        first = OTHER
    elif _RAW_MILK_RE.search(raw):
        first = MILK
    elif _RAW_FRUIT_RE.search(raw):
        first = FRUIT
    elif _RAW_MIXED_RE.search(raw):
        first = MIXED
    elif _RAW_TEA_RE.search(raw):
        first = PURE_TEA
    else:
        first = OTHER

    if first == PURE_TEA and _RAW_FRUIT_RE.search(raw):
        first = FRUIT  # the brand files it under fruit tea (e.g. 可不可 果茶 series)

    second = None
    if first == MILK and s["fruit"]:
        second = FRUIT  # 草莓鮮奶, 芒果歐蕾
    elif first in (PURE_TEA, FRUIT, MILK) and (
            s["mixed"] or (first == PURE_TEA and _RAW_MIXED_RE.search(raw))
            or (first != MILK and _RAW_CHEWY_RE.search(raw))):
        second = MIXED  # 冬瓜檸檬, 芝士奶蓋烏龍, 多多綠茶, 蜂蜜綠茶, 檸檬愛玉, 黑糖珍珠鮮奶
    return [first] + ([second] if second else [])


def price_group(product_name: str, raw_category: str = "") -> str:
    """Finer group for the price model: tea | milk | fruit | coffee | herbal."""
    name, raw = _norm(product_name), _norm(raw_category)
    s = _signals(name)
    if s["coffee"]:
        return "coffee"
    if s["milk"]:
        return "milk"
    if s["fruit"] or (s["tea"] and (s["herbal"] or s["mixed"])):
        return "fruit"  # fruit teas and flavoured teas (冬瓜青茶, 多多綠茶) price alike
    if s["tea"]:
        return "tea"
    if s["herbal"] or _RAW_NO_CAFFEINE_RE.search(raw):
        return "herbal"
    if _RAW_MILK_RE.search(raw):
        return "milk"
    if _RAW_TEA_RE.search(raw) and not _RAW_FRUIT_RE.search(raw) and not _RAW_MIXED_RE.search(raw):
        return "tea"
    return "fruit"


def feature_flags(product_name: str, raw_category: str = "") -> dict[str, bool]:
    """Price-relevant features (used by the price estimator only)."""
    name, raw = _norm(product_name), _norm(raw_category)
    return {
        "foam": bool(_FOAM_RE.search(name)) or bool(re.search(r"奶蓋|奶霜|芝芝|芝士|雪浮|雪頂|cheese|foam", raw)),
        "chewy": bool(_CHEWY_RE.search(name)) or bool(_CHEWY_COMBO_RE.search(name)) or bool(_RAW_CHEWY_RE.search(raw)),
        "seasonal": bool(_SEASONAL_NAME_RE.search(name)) or (
            bool(_SEASONAL_RAW_RE.search(raw)) and not _RAW_SEASONAL_EXCLUDE_RE.search(raw)),
        "fresh_milk": bool(re.search(r"鮮奶|鮮乳|生乳|厚奶|厚乳|拿鐵|那堤|歐蕾|latte", name)),
        "premium_fruit": bool(re.search(r"芒果|草莓|葡萄(?!柚)|巨峰|水蜜桃|蜜桃|白桃|酪梨|哈密瓜|西瓜|奇異果|鮮果|果粒|果肉|麝香",
                                        name)),
    }
