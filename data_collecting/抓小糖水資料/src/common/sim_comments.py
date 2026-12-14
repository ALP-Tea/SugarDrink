"""Template-based Traditional Chinese short reviews for the simulated product_ratings.comment column.

Every phrase below was written for this project; no real user review was collected (CLAUDE.md: 不抓真實網友
個資). A comment is assembled from three things, so the text always matches the row it belongs to:
  * the drink's features (tea / milk / fruit / pearls and other toppings / foam / coffee / herbal ...),
    taken from its name and its categories;
  * the order: a sugar level and an ice level (or 熱的 / 溫的 for hot drinks);
  * a tone from the score on the 1-10 scale: >= 9 great, 7-8 good, 5-6 mixed, <= 4 bad.
"""
from __future__ import annotations

import re

import numpy as np

SUGAR = ["無糖", "一分糖", "微糖", "二分糖", "三分糖", "半糖", "少糖", "七分糖", "全糖"]
SUGAR_P = [0.12, 0.07, 0.20, 0.05, 0.10, 0.22, 0.12, 0.06, 0.06]
HIGH_SUGAR = {"少糖", "七分糖", "全糖"}
LOW_SUGAR = {"無糖", "一分糖"}
ICE = ["去冰", "微冰", "少冰", "正常冰"]
ICE_P = [0.34, 0.22, 0.32, 0.12]
HOT = ["熱的", "溫的"]

TOPPINGS = ["粉粿", "芋圓", "仙草", "布丁", "椰果", "愛玉", "寒天", "蒟蒻"]
_HOT_RE = re.compile(r"熱|暖|燒|薑")
_PEARL_RE = re.compile(r"珍珠|波霸|粉圓|白玉")
_FOAM_RE = re.compile(r"奶蓋|芝士|芝芝|起司|奶霜|雪頂|雪浮|奶泡")
_COFFEE_RE = re.compile(r"咖啡|美式|摩卡|濃縮|咖(?!哩|椰)")
_COCOA_RE = re.compile(r"可可|巧克力")
_WINTERMELON_RE = re.compile(r"冬瓜|冷露")
_YAKULT_RE = re.compile(r"多多|養樂多|優多|益多")
_TEA_RE = re.compile(r"茶|紅玉|烏龍|鐵觀音|四季春|金萱|翡翠|普洱|東方美人")
_PAREN_RE = re.compile(r"[（(][^）)]*[）)]")

# feature -> (positive phrases, negative phrases)
ASPECTS: dict[str, tuple[list[str], list[str]]] = {
    "tea": (["茶味很香", "茶香很濃郁", "尾韻會回甘", "茶湯清爽不苦澀", "喝得出茶葉的香氣", "茶味很乾淨", "茶底很順口"],
            ["茶味太淡", "有點苦澀", "茶味被糖蓋過去", "喝起來像糖水", "茶好像泡太久有點澀"]),
    "milk": (["奶香很濃", "奶茶比例剛好", "鮮奶很新鮮", "奶味醇厚又不膩", "茶跟奶很融合"],
             ["奶味太淡", "喝得出奶精味", "喝到後面有點膩", "奶跟茶沒有融合", "鮮奶給得很少"]),
    "fruit": (["果香很足", "果肉給很多", "酸甜剛好", "喝得出是新鮮水果", "很解膩", "果汁感很濃"],
              ["果味像糖漿", "果肉很少", "太酸了", "水果不夠新鮮", "果香有點假"]),
    "pearl": (["珍珠很Q彈", "珍珠有黑糖香", "珍珠軟Q剛好", "珍珠份量很多"],
              ["珍珠偏硬", "珍珠煮太久糊糊的", "珍珠沒什麼味道", "珍珠有點少"]),
    "foam": (["奶蓋鹹甜剛好", "奶蓋很綿密", "奶蓋濃郁不膩"], ["奶蓋太鹹", "奶蓋一下就塌了", "奶蓋有點膩"]),
    "coffee": (["咖啡味很濃", "咖啡香氣很足", "苦甜很平衡"], ["咖啡有點酸", "咖啡味太淡", "咖啡喝起來很水"]),
    "cocoa": (["可可味很濃", "巧克力香很足"], ["可可太甜", "可可味很淡"]),
    "wintermelon": (["冬瓜很有古早味", "冬瓜甜度剛好"], ["冬瓜味太甜", "冬瓜有點焦苦味"]),
    "yakult": (["多多酸甜很涮嘴", "多多跟茶很搭"], ["多多味太重", "喝起來太酸"]),
    "herbal": (["很順口", "喝起來很清爽", "味道很溫和"], ["味道有點怪", "喝起來很水"]),
    "粉粿": (["粉粿軟嫩又Q", "粉粿很有彈性"], ["粉粿有點硬", "粉粿黏成一團"]),
    "芋圓": (["芋圓很有嚼勁", "芋圓芋香很足"], ["芋圓有點硬", "芋圓給得很少"]),
    "仙草": (["仙草很滑順", "仙草香很濃"], ["仙草沒什麼味道", "仙草有點苦"]),
    "布丁": (["布丁很滑嫩", "布丁蛋香很濃"], ["布丁有點腥"]),
    "椰果": (["椰果脆脆的很好嚼"], ["椰果給太多了"]),
    "愛玉": (["愛玉很清爽"], ["愛玉給很少"]),
    "寒天": (["寒天口感很涼爽"], ["寒天沒什麼味道"]),
    "蒟蒻": (["蒟蒻很Q"], ["蒟蒻太硬"]),
    "generic": (["很順口", "味道很平衡"], ["味道很普通", "沒什麼記憶點"]),
}
CLOSERS = {
    "great": ["會一直回購", "大推", "每次來必點", "已經是固定班底", "招牌果然名不虛傳", "喝完心情很好", "CP值超高",
              "朋友也說好喝"],
    "good": ["會再回購", "整體不錯", "CP值高", "店員很親切", "出餐速度很快", "價格合理", "下次想試試別的口味",
             "推薦給大家"],
    "mixed": ["還可以", "普普通通", "價格有點高", "等了快二十分鐘", "跟上次喝的味道不太一樣", "沒有想像中好喝",
              "可以再改進", "見仁見智"],
    "bad": ["不會再點了", "踩雷了", "跟以前比退步很多", "等超久還做錯", "有點失望", "不推", "覺得浪費錢"],
}
MINOR_ISSUES = ["價格有點高", "冰塊有點多", "等有點久", "杯子有點漏", "外送送到有點融冰"]
SHORT = {"great": ["好喝！", "必點！", "推推", "超好喝", "大推！"], "good": ["好喝", "不錯喝", "還不錯"],
         "mixed": ["普通", "還行", "中規中矩"], "bad": ["雷", "不好喝", "很失望"]}
SWEET_OK = ["剛剛好", "甜度剛好", "很順口", "很適合我"]
SWEET_HIGH = ["還是偏甜", "有點太甜", "甜到有點膩"]
SWEET_LOW = ["有點淡", "喝起來有點澀"]

PATTERNS = {
    "great": ["{order}{sweet_ok}，{pos}，{closer}", "{pos}，{pos2}，{closer}", "{short}", "{pos}！{closer}",
              "第一次喝{name}，{pos}，{closer}"],
    "good": ["{order}，{pos}，{closer}", "{pos}，{closer}", "{order}{sweet_ok}，{pos}", "{short}，{pos}",
             "這杯{name}，{pos}，{closer}"],
    "mixed": ["{pos}，但是{issue}", "{order}{sweet_bad}，{issue}，{closer}", "{closer}，{issue}", "{short}，{issue}",
              "這杯{name}{closer}，{issue}"],
    "bad": ["{neg}，{closer}", "{order}還是{neg}，{closer}", "{closer}，{neg}，{neg2}", "{short}，{neg}",
            "點了{name}，{neg}，{closer}"],
}
ENDINGS = {"great": ["", "！", "！", "～"], "good": ["", "", "！", "。"], "mixed": ["", "。", "…"],
           "bad": ["", "。", "…"]}


def drink_features(name: str, categories: list[str]) -> list[str]:
    """Ordered aspect keys a review of this drink can talk about (most specific first)."""
    f: list[str] = []
    if _PEARL_RE.search(name):
        f.append("pearl")
    f += [t for t in TOPPINGS if t in name]
    if _FOAM_RE.search(name):
        f.append("foam")
    if _COCOA_RE.search(name):
        f.append("cocoa")
    elif _COFFEE_RE.search(name):
        f.append("coffee")
    if "奶類" in categories:
        f.append("milk")
    if "果茶" in categories:
        f.append("fruit")
    if _WINTERMELON_RE.search(name):
        f.append("wintermelon")
    if _YAKULT_RE.search(name):
        f.append("yakult")
    if "純茶" in categories or (_TEA_RE.search(name) and "coffee" not in f and "cocoa" not in f):
        f.append("tea")
    if not f:
        f.append("herbal" if "其他" in categories else "generic")
    return f


def tone_of(score: int) -> str:
    return "great" if score >= 9 else "good" if score >= 7 else "mixed" if score >= 5 else "bad"


class CommentWriter:
    def __init__(self, rng: np.random.Generator) -> None:
        self.rng = rng

    def _pick(self, seq: list[str]) -> str:
        return seq[int(self.rng.integers(len(seq)))]

    def write(self, name: str, features: list[str], score: int) -> str:
        rng, tone = self.rng, tone_of(score)
        keys = [k for k in features if k in ASPECTS] or ["generic"]
        main = keys[0] if rng.random() < 0.5 else self._pick(keys)
        pos, neg = self._pick(ASPECTS[main][0]), self._pick(ASPECTS[main][1])
        other_pos = [p for k in keys for p in ASPECTS[k][0] if p != pos] or ["味道很平衡"]
        other_neg = [p for k in keys for p in ASPECTS[k][1] if p != neg] or ["沒什麼記憶點"]
        # a mixed review praises one aspect and criticises another one (never the same aspect)
        issue_pool = [p for k in keys if k != main for p in ASPECTS[k][1]] or MINOR_ISSUES
        sugar = SUGAR[int(rng.choice(len(SUGAR), p=SUGAR_P))]
        hot = bool(_HOT_RE.search(name)) and rng.random() < 0.8
        ice = self._pick(HOT) if hot else ICE[int(rng.choice(len(ICE), p=ICE_P))]
        sweet_bad = SWEET_LOW if sugar in LOW_SUGAR else SWEET_HIGH
        short_name = _PAREN_RE.sub("", name).strip()
        patterns = [p for p in PATTERNS[tone] if "{name}" not in p or 2 <= len(short_name) <= 10]
        text = self._pick(patterns).format(
            order=sugar + ice, sweet_ok=self._pick(SWEET_OK), sweet_bad=self._pick(sweet_bad), pos=pos,
            pos2=self._pick(other_pos), neg=neg, neg2=self._pick(other_neg), issue=self._pick(issue_pool),
            closer=self._pick(CLOSERS[tone]), short=self._pick(SHORT[tone]), name=short_name)
        if text[-1] not in "！。…～":
            text += self._pick(ENDINGS[tone])
        return text
