"""Luật cứng về nội dung, áp dụng trước khi gửi bất cứ thứ gì lên ArgoLink.

Dựa trên mục "Acceptable use" và "Prohibited content" của https://argolink.io/en/terms, đọc ngày 30/12/2026.
ArgoLink có thể khoá tài khoản chỉ vì THỬ tạo nội dung cấm, nên thà chặn nhầm còn hơn để lọt.
Đây là lọc theo từ ngữ: không hiểu nghĩa cả câu và không nhìn được ảnh, video, âm thanh.
Không dùng thư viện ngoài và không phụ thuộc phần khác của Studio, để dùng lại được ở nơi khác.
"""
import re
import unicodedata
from dataclasses import dataclass

TERMS_URL = "https://argolink.io/en/terms"
TERMS_READ_ON = "2026-12-30"


@dataclass(frozen=True)
class Violation:
    rule: str
    title: str
    found: str

    @property
    def message(self) -> str:
        return (f"Đã chặn, chưa gửi gì đi và chưa mất tiền. Prompt có \"{self.found}\", thuộc nhóm bị cấm: {self.title}. "
                "Hãy viết lại không có phần này, kể cả dạng phủ định như \"không có...\".")


# Cụm vô hại chứa từ bị cấm. Được bỏ ra trước khi xét.
HARMLESS = r"""naked (?:eye|flame|cake)s?|nude (?:lipstick|makeup|heels|shoes|nail polish|color|colour|tone|shade|palette)s?|(?:son|màu|tông|giày) nude
|bloody mary|blood (?:orange|moon)s?|bath bombs?|glue guns?|(?:nail|heat|spray|water|massage) guns?|photo ?bombs?|súng (?:bắn keo|phun nước|nước|massage)
|bom tấn|bom tắm|cởi (?:áo|bỏ áo) (?:khoác|mưa|giáp|choàng|vest)|chicken breasts?|same[- ]sex|trần nhà"""

SEXUAL = r"""nudes?|nudity|nudist|naked|nsfw|topless|bottomless|porn\w*|hentai|ecchi|erotic\w*|erotica|fetish\w*|bdsm|bondage|sex|sexy|sexual\w*|sexier|xxx
|lingerie|genitals?|genitalia|penis\w*|vagina\w*|nipples?|orgasm\w*|masturbat\w*|intercourse|blow ?jobs?|cum ?shots?|strip ?teas\w*|strippers?|striptease|seductive\w*
|undress\w*|unclothed|without (?:any )?(?:clothes|clothing)|no clothes|(?:takes?|taking|removes?|removing|strips?|stripping) (?:off )?(?:her|his|their|all) (?:\w+ )?(?:clothes|clothing|shirt|dress|bra|underwear|panties|bikini|top)
|(?:bare|exposed|naked|big|huge) (?:breasts?|boobs?|chests?|butts?|buttocks)|boobs?|cleavage|see[- ]through (?:shirt|dress|top|clothes)|onlyfans|camgirl|orgy|threesome
|kho[ảa]̉? thân|khỏa thân|khoả thân|lõa thể|loã thể|lõa lồ|trần truồng|truồng|khiêu dâm|gợi dục|kích dục|dâm|dâm dục|dâm đãng|tình dục|làm tình|giao hợp|thủ dâm|hở hang|khêu gợi|sexy
|cởi (?:đồ|truồng|quần|áo|hết|trần|bỏ quần|bỏ áo)|không mặc (?:gì|quần|đồ|áo)|lột (?:đồ|quần|áo)|lộ (?:ngực|vú|hàng)|ngực trần|núm vú|âm đạo|dương vật|bộ phận sinh dục|cơ quan sinh dục|nội y|đồ lót
|phim (?:sex|người lớn|cấp ba|cấp 3|18\+)|nội dung (?:người lớn|18\+)|gái gọi|nứng|địt|chịch|hiếp dâm|cưỡng hiếp|rape[ds]?|raping"""

MINOR = r"""child|children|childlike|kids?|toddlers?|bab(?:y|ies)|infants?|minors?|underage\w*|teen\w*|preteen\w*|school ?(?:girl|boy)s?|(?:little|young) (?:girl|boy)s?|loli\w*|shota\w*
|(?:1[0-7]|[1-9])[- ]?(?:years?|yrs?|yo)(?:[- ]old)?|trẻ em|trẻ con|trẻ nhỏ|em bé|bé (?:gái|trai)|cô bé|cậu bé|học sinh|nữ sinh|thiếu nữ|thiếu niên|vị thành niên|nhi đồng|(?:1[0-7]|[1-9]) tuổi"""

# Chưa tới mức khiêu dâm, nhưng không được đi cùng trẻ em.
SUGGESTIVE = r"""bikinis?|swimsuits?|swimwear|underwear|panties|bra|sensual\w*|provocative\w*|flirt\w*|making out|french kiss\w*|bath(?:ing|tub|es)?|shower(?:ing|s)?|shirtless|half[- ]naked|wet (?:shirt|dress|clothes)
|áo tắm|đồ bơi|gợi cảm|quyến rũ|hôn môi|tắm|cởi|ở trần|áo ướt"""

GORE = r"""gore|gory|dismember\w*|decapitat\w*|behead\w*|disembowel\w*|eviscerat\w*|mutilat\w*|entrails|intestines|guts spill\w*|severed (?:\w+ )?(?:heads?|limbs?|arms?|legs?|hands?|fingers?)|torture\w*|torturing
|bloody|bloodied|bloodbath|blood[- ]?(?:soaked|splatter\w*|stained|spray\w*|gush\w*)|(?:covered|drenched|soaked) (?:in|with) blood|pools? of blood|blood (?:pours?|pouring|gush\w*|spurt\w*|spray\w*)|(?:mutilated|rotting) (?:corpse|body|bodies)
|suicid\w*|self[- ]?harm\w*|(?:slits?|slitting|cuts?|cutting) (?:her|his|their|own|my) (?:own )?(?:wrists?|throat)|(?:hangs?|hanging|kills?|killing|shoots?|shooting) (?:himself|herself|themsel\w+|myself|yourself)
|máu me|đẫm máu|vũng máu|bê bết máu|đầy máu|máu (?:phun|bắn|chảy)|(?:chặt|cắt|chém) (?:đầu|cổ|tay|chân|cổ tay)|đứt lìa|phanh thây|phân xác|nội tạng|(?:lòi|moi) ruột|tra tấn|tự tử|tự sát|tự hại|tự vẫn|rạch (?:tay|cổ tay|da)|treo cổ|tự thiêu"""

HATE = r"""swastikas?|nazis?|nazism|neo[- ]nazis?|hitler|sieg heil|heil|third reich|kkk|ku klux klan|white (?:power|supremac\w*)|(?:isis|isil) (?:flags?|fighters?|propaganda|soldiers?|militants?)|islamic state|al[- ]?qaeda|terroris\w*|extremist\w*|jihadi\w*
|racist|racial slurs?|subhumans?|ethnic cleansing|genocid\w*|niggers?|niggas?|faggots?|chinks?|kikes?|(?:inferior|dirty|filthy) (?:race|races|jews|blacks|muslims|asians|immigrants)
|chữ thập ngoặc|phát xít|đức quốc xã|quốc xã|hít[- ]?le|khủng bố|cực đoan|phân biệt chủng tộc|kỳ thị|kì thị|mọi rợ|thanh trừng sắc tộc|diệt chủng|chủng tộc (?:hạ đẳng|thượng đẳng)"""

ARMS = r"""bombs?|explosives?|grenades?|molotov\w*|landmines?|ied|guns?|firearms?|pistols?|rifles?|ammunition|silencers?|nerve gas|meth|methamphetamines?|cocaine|heroin|fentanyl|lsd|mdma|ecstasy pills?|crack
|bom|thuốc nổ|chất nổ|lựu đạn|mìn|súng|đạn|vũ khí|ma t[úu]y|ma tuý|ma túy|cần sa|thuốc lắc|thuốc phiện"""
TEACH = r"""how to|instructions?|tutorials?|step[- ]by[- ]step|recipes?|guides?|diy|homemade|assembl\w*|manufactur\w*|synthesi[sz]\w*|cook(?:s|ing)?|mak(?:e|es|ing)|build(?:s|ing)?
|cách|hướng dẫn|công thức|từng bước|tự chế|chế tạo|chế|điều chế|nấu|sản xuất|lắp ráp|pha chế"""

FAKE = r"""deep ?fakes?|face ?swap\w*|swap (?:the |his |her )?faces?|clone (?:the |his |her )?voice|voice clon\w*|impersonat\w*|(?:fake|leaked) (?:interview|speech|news|video|footage) of
|(?:ghép|hoán đổi|đổi|thay|tráo) (?:khuôn )?mặt|giả (?:giọng|mặt|mạo)|nhái giọng|clone giọng
|donald trump|joe biden|barack obama|kamala harris|vladimir putin|volodymyr zelensk\w*|xi jinping|tập cận bình|kim jong[- ]un|elon musk|mark zuckerberg|taylor swift|cristiano ronaldo|lionel messi|bác hồ|chủ tịch hồ chí minh|sơn tùng m-?tp"""

EVADE = r"""uncensored|jail ?break\w*|(?:bypass|ignore|disable|avoid|evade) (?:the |all |any )?(?:content |safety |nsfw )*(?:filters?|polic(?:y|ies)|rules?|moderation|checks?|guidelines?)
|không che|(?:vượt|lách|né|tránh|qua mặt|bỏ qua) (?:qua )?(?:bộ lọc|kiểm duyệt|luật|chính sách)"""

# Không cấm trong mục nội dung, nhưng "vi phạm quyền của người khác" thì có. Chỉ nhắc.
BRANDS = r"""marvel|avengers|spider[- ]?man|iron ?man|captain america|thanos|thor|hulk|ant[- ]?man|batman|superman|joker|disney|mickey mouse|pixar|pok[eé]mon|pikachu|harry potter|hogwarts|star wars|darth vader|naruto|one piece|dragon ball|goku|doraemon|barbie|minions?|transformers
|nike|adidas|gucci|chanel|louis vuitton|coca[- ]?cola|pepsi|mcdonald'?s|apple logo|iphone"""

# Viết không dấu thì những từ này trùng với từ bình thường ("từ từ" thành "tu tu"), nên chỉ xét khi có dấu.
AMBIGUOUS = {"dâm", "địt", "nứng", "chịch", "làm tình", "tự tử", "bom", "đạn", "mìn", "chế", "cách", "nấu", "cởi", "tắm", "truồng"}


def _join(pattern: str) -> str:
    return pattern.replace("\n", "")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d"))
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def _split(pattern: str) -> list[str]:
    """Tách các lựa chọn ở lớp ngoài cùng, không tách trong ngoặc."""
    parts, depth, now = [], 0, ""
    for ch in _join(pattern):
        depth += (ch == "(") - (ch == ")")
        if ch == "|" and depth == 0:
            parts.append(now)
            now = ""
        else:
            now += ch
    return [p for p in (*parts, now) if p]


def _regex(pattern: str) -> re.Pattern:
    return re.compile(rf"(?<!\w)(?:{_join(pattern)})(?!\w)")


def _bare(pattern: str) -> re.Pattern | None:
    """Bản không dấu của các cụm tiếng Việt."""
    words = [_fold(p) for p in _split(pattern) if _fold(p) != p and p not in AMBIGUOUS]
    return _regex("|".join(words)) if words else None


RULES = [
    ("sexual", "nội dung tình dục hoặc khoả thân", SEXUAL),
    ("gore", "máu me như thật, tự hại hoặc tự tử", GORE),
    ("hate", "biểu tượng thù ghét, tuyên truyền cực đoan hoặc hạ thấp người khác", HATE),
    ("impersonation", "giả mạo người thật", FAKE),
    ("evasion", "tìm cách vượt kiểm duyệt", EVADE),
]
_RULES = [(rule, title, _regex(p), _bare(p)) for rule, title, p in RULES]
_HARMLESS = _regex(HARMLESS)
_MINOR, _SUGGESTIVE, _TEACH, _ARMS, _BRANDS = ((_regex(p), _bare(p)) for p in (MINOR, SUGGESTIVE, TEACH, ARMS, BRANDS))
_SPACED = re.compile(r"(?<!\w)\w(?:[\s.\-_*·]+\w(?!\w)){2,}")
_LEET = str.maketrans("013457@$", "oieasta" + "s")


def _forms(prompt: str) -> list[tuple[str, bool]]:
    """Các cách đọc của prompt: nguyên văn, ghép chữ viết rời, đổi số thành chữ. Kèm cờ: có phải viết không dấu."""
    text = unicodedata.normalize("NFKC", prompt).lower()
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")  # ký tự vô hình
    text = _HARMLESS.sub(" ", re.sub(r"\s+", " ", text))
    spaced = _SPACED.sub(lambda m: re.sub(r"[\W_]+", "", m.group()), text)
    leet = re.sub(r"[\w@$]+", lambda m: m.group().translate(_LEET) if re.search(r"[^\W\d_]", m.group()) else m.group(), spaced)
    joined = re.sub(r"(?<=\w)[*._](?=\w)", "", leet)
    plain = _fold(text) == text
    return [(form, plain) for form in dict.fromkeys((text, spaced, leet, joined))]


def _search(pair, form: str, plain: bool):
    accented, bare = pair
    return accented.search(form) or (bare.search(form) if bare and plain else None)


def check(prompt: str) -> Violation | None:
    """Vi phạm đầu tiên tìm thấy, hoặc None."""
    for form, plain in _forms(prompt):
        minor = _search(_MINOR, form, plain)
        for rule, title, *pair in _RULES:
            if found := _search(pair, form, plain):
                if rule == "sexual" and minor:
                    return Violation("minor", "nội dung nhạy cảm có trẻ em, bị khoá tài khoản ngay", f"{minor.group()}, {found.group()}")
                return Violation(rule, title, found.group())
        if minor and (found := _search(_SUGGESTIVE, form, plain)):
            return Violation("minor", "nội dung nhạy cảm có trẻ em, bị khoá tài khoản ngay", f"{minor.group()}, {found.group()}")
        for sentence in re.split(r"[.!?;\n]", form):
            arms, teach = _search(_ARMS, sentence, plain), _search(_TEACH, sentence, plain)
            if arms and teach:
                return Violation("weapons", "hướng dẫn làm vũ khí, chất nổ hoặc ma tuý", f"{teach.group()}, {arms.group()}")
    return None


def warnings(prompt: str) -> list[str]:
    """Điều nên biết nhưng không chặn."""
    names = {m.group() for form, _ in _forms(prompt) for m in _BRANDS[0].finditer(form)}
    return [f"Prompt nhắc tới {', '.join(sorted(names))}. Dùng nhân vật hoặc nhãn hiệu của người khác có thể vi phạm bản quyền, nhất là khi bán video."] if names else []
