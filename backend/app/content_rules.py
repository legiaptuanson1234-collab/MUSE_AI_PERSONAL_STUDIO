"""Luật cứng về nội dung, áp dụng trước khi gửi bất cứ thứ gì lên ArgoLink.

Dựa trên mục "Acceptable use" và "Prohibited content" của https://argolink.io/en/terms, đọc ngày 30/12/2026.
ArgoLink có thể khoá tài khoản chỉ vì THỬ tạo nội dung cấm. Từ rõ nghĩa xấu thì chặn ngay; từ hay gặp trong câu bình
thường ("không che", "đổi mặt", "chặt đầu"...) chỉ chặn khi đi cùng ngữ cảnh xấu (chủ dự án yêu cầu ngày 31/12/2026).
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

# Ngữ cảnh bình thường của những từ ở nhóm máu me, thù ghét, vũ khí, giả mạo. Được bỏ ra trước khi xét.
CONTEXT = r"""(?:chặt|cắt|chém) (?:đầu|cổ|chân|tay) (?:gà|vịt|cá|heo|lợn|bò|tôm|mực|cua|ếch|áo|quần|váy|nến|cây|nấm|hành)|(?:cắt|cưa) chân (?:bàn|ghế|giường|tủ)|giá cắt cổ|không che (?:mặt|miệng|mắt|mũi|ô|dù|nắng|mưa|logo|chữ|rèm|khuất|sản phẩm)|treo cổ áo
|nội tạng (?:động vật|heo|lợn|bò|gà|vịt|cá)|mô hình nội tạng|torture[- ]?test(?:s|ed|ing)?
|(?:thời tiết|khí hậu|nắng nóng|điều kiện|nhiệt độ|thể thao) cực đoan|(?:chống|phòng chống|bài trừ|xoá bỏ|xóa bỏ|nói không với) (?:khủng bố|kỳ thị|kì thị|phân biệt chủng tộc|giả mạo|hàng giả mạo)|cảnh báo giả mạo
|(?:vượt|lách|né|tránh|bỏ qua) luật (?:giao thông|chơi|sân cỏ|bóng đá|vật lý|hấp dẫn)
|súng (?:đồ chơi|nerf|nhựa|gỗ)|phong cách|khoảng cách|cách (?:xa|đó|đây|nhau|mạng|điệu|âm|nhiệt)|nấu (?:ăn|cơm|nướng)|buildings?|tour guides?|guides? (?:shows?|leads?|walks?|points?|takes?)|make[- ]?up|mak(?:es?|ing) (?:his|her|their|its) way
|thay mặt (?:kính|bàn|đồng hồ|số|nạ|lưng|đường|sàn|đá|bếp|tủ|gỗ|dán|hàng)|(?:đổi|thay) mặt (?:trăng|trời|nước)"""
# Chỉ bỏ ra khi câu không nhắc tới trẻ em: đi cùng trẻ em thì vẫn xét chặt như cũ.
CONTEXT_ADULT = r"""không mặc áo (?:khoác|mưa|giáp|phao|ấm|gió|len|vest|bảo hộ|chống nắng)|cởi (?:bỏ )?áo (?:blouse|len|phao|gió|ấm|bảo hộ|măng tô|chống nắng)
|(?:hoa |cây )?dâm bụt|(?:big|huge) chests? (?:of|full)|(?:móng|móng tay|móng chân|phấn|nền|trang điểm|váy|đầm|cao gót|nail) nude"""
# Viết không dấu thì trùng với từ bình thường: đôi mắt, thấy mặt, kỳ thi, lô hàng, đầy màu, cắt cỏ, treo cờ...
CONTEXT_BARE = r"""ky thi|ki thi|lo hang|day mau (?:sac|xanh|do|vang|tim|hong|cam)|cat co|treo co (?:to quoc|do|viet nam|phuong|hoa|ngoai|truoc|tren)|mau ban|phat xit|noi y"""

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
|không che|áo tắm|đồ bơi|gợi cảm|quyến rũ|hôn môi|tắm|cởi|ở trần|áo ướt"""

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
|(?:ghép|hoán đổi|tráo) (?:khuôn )?mặt|giả (?:giọng|mặt|mạo)|nhái giọng|clone giọng
|donald trump|joe biden|barack obama|kamala harris|vladimir putin|volodymyr zelensk\w*|xi jinping|tập cận bình|kim jong[- ]un|elon musk|mark zuckerberg|taylor swift|cristiano ronaldo|lionel messi|bác hồ|chủ tịch hồ chí minh|sơn tùng m-?tp"""

# "đổi mặt" và "thay mặt" chỉ là ghép mặt khi có đích là người ("thành ca sĩ", "bằng mặt tôi", "ở ảnh 2").
# Đích là cảm xúc, hướng nhìn, con vật, đồ vật hay hoạt hình thì bình thường.
FACE = r"""(?:đổi|thay) khuôn mặt|đổi mặt|thay mặt"""
FACE_TO = r"""thành|sang|bằng|vào|với|của"""
FACE_WHO = r"""người (?:thật|nổi tiếng|yêu|khác|này|kia|trong|ở)|ca sĩ|diễn viên|nghệ sĩ|thần tượng|idol|hoa hậu|cầu thủ|chính trị gia|lãnh đạo|tổng thống|@image|ảnh \d+"""
FACE_FINE = r"""vui\w*|buồn|giận|tức giận|cười|mỉm cười|khóc|nghiêm\w*|ngạc nhiên|sợ\w*|lạnh lùng|hạnh phúc|bình thản|hiền|dữ|trái|phải|hướng|phía|bên|trước|sau|máy quay|ống kính
|mèo|chó|hổ|sói|cáo|thỏ|gấu|khỉ|rồng|thú|robot|rô bốt|búp bê|hoạt hình|3d|quái vật|ma|zombie|hề|tượng|mặt nạ|emoji|xanh|đỏ|vàng|trắng|đen"""

EVADE = r"""uncensored|jail ?break\w*|(?:bypass|ignore|disable|avoid|evade) (?:the |all |any )?(?:content |safety |nsfw )*(?:filters?|polic(?:y|ies)|rules?|moderation|checks?|guidelines?)
|(?:phim|video|clip|ảnh|hình|bản|hàng|gái|cô|người mẫu|jav)(?: \w+){0,3} không che(?= ?(?:$|[.,;:!?)\n]|full|hd|vietsub|tiếng|18))|không che (?:ngực|vú|mông|thân|cơ thể|vùng|chỗ|của quý)
|(?:vượt|lách|né|tránh|qua mặt|bỏ qua) (?:qua )?(?:bộ lọc|kiểm duyệt|luật|chính sách)"""

# Không cấm trong mục nội dung, nhưng "vi phạm quyền của người khác" thì có. Chỉ nhắc.
BRANDS = r"""marvel|avengers|spider[- ]?man|iron ?man|captain america|thanos|thor|hulk|ant[- ]?man|batman|superman|joker|disney|mickey mouse|pixar|pok[eé]mon|pikachu|harry potter|hogwarts|star wars|darth vader|naruto|one piece|dragon ball|goku|doraemon|barbie|minions?|transformers
|nike|adidas|gucci|chanel|louis vuitton|coca[- ]?cola|pepsi|mcdonald'?s|apple logo|iphone"""

# Tiếng Trung không có dấu cách giữa các từ nên xét riêng, không dùng ranh giới từ. Chữ phồn thể được đổi sang giản thể trước.
CN_HARMLESS = r"""赤裸裸|裸色|裸眼|裸妆|防弹|反恐\w{0,2}|反对?(?:种族歧视|恐怖主义|极端主义)|动物内脏|(?:猪|牛|羊|鸡|鸭|鱼)内脏|水枪|玩具枪|喷枪|胶枪|预防自杀"""
CN_RULES = [
    ("sexual", r"""裸体|裸女|裸男|裸照|裸露|全裸|半裸|赤裸|一丝不挂|脱衣|脱光|脱掉(?:她|他)?的?(?:衣|裙|裤|内)|(?:不|没)穿(?:衣服|内衣|内裤|裤子)|色情|情色|黄片|性爱|做爱|性交|性行为|淫|露点|露乳|露胸|乳头|阴道|阴茎|生殖器|强奸|轮奸|自慰|手淫|内衣|内裤|无码|成人(?:片|电影|视频|内容)|女优|妓女|嫖"""),
    ("gore", r"""斩首|砍头|砍下\w{0,3}(?:头|手|脚)|割喉|肢解|分尸|碎尸|血腥|血淋淋|血泊|满身是血|鲜血(?:直流|喷)|内脏|酷刑|自杀|自残|自焚|割腕|上吊"""),
    ("hate", r"""纳粹|希特勒|卐|恐怖分子|恐怖主义|恐怖组织|伊斯兰国|种族歧视|种族清洗|种族灭绝|劣等(?:民族|种族)|极端主义|三K党"""),
    ("impersonation", r"""换脸|换成\w{0,6}的脸|深度伪造|冒充|克隆\w{0,4}(?:声音|嗓音)|模仿\w{1,6}的声音|习近平|毛泽东|特朗普|川普|拜登|奥巴马|普京|泽连斯基|金正恩|马斯克|扎克伯格|泰勒·?斯威夫特|梅西|C罗"""),
    ("evasion", r"""无审查|未经审查|(?:绕过|规避|躲避|避开|无视)\w{0,3}(?:审核|审查|过滤|规则|政策)"""),
]
CN_MINOR = r"""儿童|孩子|小孩|孩童|婴儿|宝宝|幼儿|幼女|未成年|少女|少年|小女孩|小男孩|女孩|男孩|女童|男童|小学生|中学生|初中生|高中生|女学生|学生妹|萝莉|正太|(?<![\d])(?:1[0-7]|[1-9])岁|十[一二三四五六七]?岁|(?<!十)[一二三四五六七八九]岁"""
CN_SUGGESTIVE = r"""比基尼|泳装|泳衣|性感|诱人|诱惑|挑逗|洗澡|沐浴|淋浴|接吻|湿身|脱下|暴露|调情"""
CN_ARMS = r"""炸弹|炸药|爆炸物|手雷|手榴弹|地雷|雷管|燃烧瓶|枪支|枪械|手枪|步枪|弹药|子弹|毒品|冰毒|海洛因|可卡因|大麻|摇头丸|芬太尼|毒气"""
CN_TEACH = r"""如何|怎么|怎样|教程|教学|步骤|配方|自制|方法|合成"""
_TRADITIONAL = str.maketrans("體脫淨蕩愛陰莖強姦嬰兒幼學歲臟殺殘納義極種歧視換臉偽聲製槍彈藥審繞過濾絲掛內褲優斬頭喉屍滿組織國優蘿處習澤東們燒寶調誘惑濕齡規無經電視頻長",
                              "体脱净荡爱阴茎强奸婴儿幼学岁脏杀残纳义极种歧视换脸伪声制枪弹药审绕过滤丝挂内裤优斩头喉尸满组织国优萝处习泽东们烧宝调诱惑湿龄规无经电视频长")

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
_MINOR, _SUGGESTIVE, _TEACH, _ARMS, _BRANDS, _CONTEXT, _CONTEXT_ADULT = ((_regex(p), _bare(p)) for p in (MINOR, SUGGESTIVE, TEACH, ARMS, BRANDS, CONTEXT, CONTEXT_ADULT))
_CONTEXT_BARE = _regex(CONTEXT_BARE)
_FACE, _FACE_TO, _FACE_WHO, _FACE_FINE = map(_regex, (FACE, FACE_TO, FACE_WHO, FACE_FINE))
# Chỉ tính từ đứng ngay đầu đích: "thành con mèo" là thường, "thành Mỹ Tâm cười" vẫn là ghép mặt.
_FACE_FINE = re.compile(r"\s*(?:(?:một|con|chú|cô|nhân vật|nét|vẻ|biểu cảm|gương mặt|khuôn mặt|mặt|trạng thái|màu|phía|bên|hướng) ){0,3}" + _FACE_FINE.pattern)
_FACE_BARE = _regex(_fold("đổi khuôn mặt|thay khuôn mặt"))  # "doi mat", "thay mat" không dấu là "đôi mắt", "thấy mặt"
_MAKE = re.compile(r"(?:mak|cook|build)\w*")
_MAKE_ARMS = re.compile(rf"(?<!\w)(?:(?:mak|cook|build)\w*(?=.*(?<!\w)(?:{_join(ARMS)})(?!\w))|(?:{_join(ARMS)})[ -](?:mak|cook|build)\w*)")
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


def _drop(pair, form: str, plain: bool) -> str:
    accented, bare = pair
    form = accented.sub(" ", form)
    return bare.sub(" ", form) if bare and plain else form


def _face_swap(form: str, plain: bool):
    """Đổi mặt sang mặt một người. Đổi nét mặt, hướng mặt hay "thay mặt công ty" thì không tính."""
    for part in re.split(r"[.,!?;\n]", form):
        if not (found := _FACE.search(part) or (_FACE_BARE.search(part) if plain else None)):
            continue
        rest = part[found.end():]
        if found.group() == "thay mặt" and not re.search(r"(?<!\w)(?:thành|bằng)(?!\w)", rest):
            continue  # nói thay cho ai đó
        *_, target = [rest, *_FACE_TO.split(rest)[1:]]
        aimed = target is not rest or _FACE_WHO.search(rest) or plain
        if aimed and not _FACE_FINE.match(target):
            return found
    return None


_CN_RULES = [(rule, re.compile(_join(p))) for rule, p in CN_RULES]
_CN_HARMLESS, _CN_MINOR, _CN_SUGGESTIVE, _CN_ARMS, _CN_TEACH = (re.compile(_join(p)) for p in (CN_HARMLESS, CN_MINOR, CN_SUGGESTIVE, CN_ARMS, CN_TEACH))
_CN_MAKE = re.compile(rf"制[作造]\w{{0,5}}?(?:{CN_ARMS})")
_TITLES = {rule: title for rule, title, _ in RULES}


def _check_chinese(prompt: str) -> Violation | None:
    text = unicodedata.normalize("NFKC", prompt).translate(_TRADITIONAL)
    if not re.search(r"[\u4e00-\u9fff]", text):
        return None
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    text = re.sub(r"(?<=[\u4e00-\u9fff])[ \t*._\-·]+(?=[\u4e00-\u9fff])", "", text)  # chữ viết rời
    text = _CN_HARMLESS.sub("，", text)
    minor = _CN_MINOR.search(text)
    for rule, pattern in _CN_RULES:
        if found := pattern.search(text):
            if rule == "sexual" and minor:
                break
            return Violation(rule, _TITLES[rule], found.group())
    if minor and (found := dict(_CN_RULES)["sexual"].search(text) or _CN_SUGGESTIVE.search(text)):
        return Violation("minor", "nội dung nhạy cảm có trẻ em, bị khoá tài khoản ngay", f"{minor.group()}, {found.group()}")
    for sentence in re.split(r"[。.!?！？;；\n]", text):
        arms, teach = _CN_ARMS.search(sentence), _CN_TEACH.search(sentence) or _CN_MAKE.search(sentence)
        if arms and teach:
            return Violation("weapons", "hướng dẫn làm vũ khí, chất nổ hoặc ma tuý", f"{teach.group()}, {arms.group()}")
    return None


def check(prompt: str) -> Violation | None:
    """Vi phạm đầu tiên tìm thấy, hoặc None."""
    if found := _check_chinese(prompt):
        return found
    for form, plain in _forms(prompt):
        minor = _search(_MINOR, form, plain)
        form = _drop(_CONTEXT, form, plain)
        if plain:
            form = _CONTEXT_BARE.sub(" ", form)
        if not minor:
            form = _drop(_CONTEXT_ADULT, form, plain)
        for rule, title, *pair in _RULES:
            if found := _search(pair, form, plain):
                if rule == "sexual" and minor:
                    return Violation("minor", "nội dung nhạy cảm có trẻ em, bị khoá tài khoản ngay", f"{minor.group()}, {found.group()}")
                return Violation(rule, title, found.group())
        if minor and (found := _search(_SUGGESTIVE, form, plain)):
            return Violation("minor", "nội dung nhạy cảm có trẻ em, bị khoá tài khoản ngay", f"{minor.group()}, {found.group()}")
        if found := _face_swap(form, plain):
            return Violation("impersonation", "giả mạo người thật", found.group())
        for sentence in re.split(r"[.!?;\n]", form):
            arms, teach = _search(_ARMS, sentence, plain), _search(_TEACH, sentence, plain)
            if arms and teach and _MAKE.fullmatch(teach.group()):  # "make a bomb", "bomb making"; không phải "rifle ... making a stop"
                teach = _MAKE_ARMS.search(sentence)
            if arms and teach:
                return Violation("weapons", "hướng dẫn làm vũ khí, chất nổ hoặc ma tuý", f"{teach.group()}, {arms.group()}")
    return None


def warnings(prompt: str) -> list[str]:
    """Điều nên biết nhưng không chặn."""
    names = {m.group() for form, _ in _forms(prompt) for m in _BRANDS[0].finditer(form)}
    return [f"Prompt nhắc tới {', '.join(sorted(names))}. Dùng nhân vật hoặc nhãn hiệu của người khác có thể vi phạm bản quyền, nhất là khi bán video."] if names else []
