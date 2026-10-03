"""Materialize the 60-record semantic reference set from reviewed decisions.

The decisions below were made from ``blind_eval_60.json`` before legacy labels
were inspected.  This file is intentionally explicit and reviewable; it is not
a classifier and must not be expanded by pattern matching.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BLIND = ROOT / "data" / "evaluation" / "blind_eval_60.json"
OUTPUT = ROOT / "data" / "evaluation" / "reference_answers_60.json"

# n: (direct namesake, object type, category, concise conclusion, formation,
#     direct language form, etymology, language status, ambiguity)
R = {
 2084:("东京天文台冈山观测站","天文台/观测站","机构与团体","直接纪念安放日本1.9米反射镜的东京天文台冈山站；发现地点和提出者只是背景。","采用站名 Okayama。",None,None,"尚无法确定","引文未说明 Okayama 的语言形式或词源。"),
 31109:("Jan Palouš","现实人物","人物纪念","直接纪念天文学家 Jan Palouš；其任职机构不是命名对象。","采用被纪念者姓名。",None,None,"尚无法确定","捷克背景不能单独证明名称语言。"),
 35170:("Chisato Mizuno","现实人物","人物纪念","直接纪念日本业余天文学家 Chisato Mizuno；仓敷天文台只是其事迹。","姓氏与名字的拉丁字母形式。",None,None,"尚无法确定","不得据罗马字补写未经来源确认的汉字。"),
 3593:("David J. Osip","现实人物","人物纪念","直接纪念 David J. Osip；MIT 与 Lowell Observatory 是履历背景。","采用姓氏 Osip。",None,None,"尚无法确定","引文不解释姓氏语言。"),
 296968:("Ignatianum 耶稣会哲学与教育大学","大学","机构与团体","直接以克拉科夫的 Ignatianum 大学命名，不以克拉科夫市命名。","采用大学专名 Ignatianum。",None,None,"尚无法确定","校址和波兰背景不等于名称语言证据。"),
 6204:("Norman MacKenzie","现实人物","人物纪念","直接纪念学者 Norman MacKenzie；大学和研究对象均为背景。","采用姓氏 MacKenzie。",None,None,"尚无法确定","引文不提供姓名词源。"),
 13286:("Christiane Adam Chauvin","现实人物","人物纪念","直接纪念 Christiane Adam Chauvin；巴黎天文台是任职机构。","由 Adam Chauvin 的姓名形式构成。",None,None,"尚无法确定","引文不说明压缩方式或语言。"),
 4828:("Misenus","神话人物","神话人物","直接取自《埃涅阿斯纪》中的号手 Misenus；Misenum 地名是后续背景。","采用神话人物名。",None,None,"有依据的推断","拉丁文学语境支持拉丁形式推断，但引文未直接作语言声明。"),
 2347:("Vinata","神话人物","神话人物","直接取自印度神话人物 Vinata。","采用神话人物名。",None,None,"有依据的推断","印度神话背景支持文化来源，不能单独确定直接语言形式。"),
 3990:("Heimdal","神话人物","神话人物","直接以北欧神话中的光明与黎明之神 Heimdal 命名。","采用神名 Heimdal。",None,None,"有依据的推断","北欧神话背景不等同于古诺尔斯语词形证明。"),
 2202:("Pele","神话人物","神话人物","直接以夏威夷传说中的火山女神 Pele 命名。","采用神名 Pele。",None,None,"有依据的推断","文化背景支持夏威夷语候选，但引文未明确词形语言。"),
 11284:("Belenus","神话人物","神话人物","直接以高卢光明神 Belenus 命名。","采用神名 Belenus。",None,None,"有依据的推断","高卢文化背景不能单独确定现用形式的语言层次。"),
 12923:("Zephyros 之名衍生的普通词 zephyr","神话人物名衍生词","神话人物","引文明示 zephyr 一词源自古希腊西风神 Zephyros；直接对象可能是该神名，也可能是其衍生词。","英语词形 zephyr，追溯至神名 Zephyros。","英语","古希腊语神名","有依据的推断","引文没有用 named for 明确选择神本人还是衍生词。"),
 2025:("Nortia","神话人物","神话人物","直接以伊特鲁里亚命运女神 Nortia 命名。","采用神名 Nortia。",None,None,"有依据的推断","伊特鲁里亚文化归属不等于直接词形语言证据。"),
 7497:("光彩事业（Glory Project / Guangcai Shiye）","扶贫项目","机构与团体","直接以中国扶贫项目“光彩事业”命名，不是以项目参与者命名。","Guangcai Shiye 是项目中文名的拉丁字母转写。","汉语（推断）",None,"有依据的推断","引文给出中国项目及转写，但未明确转写体系。"),
 238817:("漫画《Titeuf》及同名少年主角","作品与虚构角色","文化与艺术","引文同时把 Titeuf 说明为漫画标题和同名主角，须保留两个直接对象。","同一专名同时指作品与角色。",None,None,"尚无法确定","不能由瑞士作者国籍推出角色名语言。"),
 25954:("Donald “Don” Trantow","现实人物","人物纪念","直接纪念 Donald Trantow；Lowell Observatory 是其支持和服务对象。","采用姓氏 Trantow。",None,None,"尚无法确定","引文不提供姓名语言或词源。"),
 83464:("Nellie Elizabeth “Irish” McCalla","现实人物","人物纪念","直接纪念演员兼艺术家 Irish McCalla；电影和绘画是履历。","采用艺名/昵称与姓氏中的 Irishmccalla 组合。",None,None,"有依据的推断","拼接方式可见，但引文未正式解释大小写合并。"),
 23937:("Léo Delibes","现实人物","人物纪念","直接纪念作曲家 Léo Delibes；芭蕾和歌剧是其作品。","采用姓氏 Delibes。",None,None,"尚无法确定","法国国籍不能单独证明姓氏语言。"),
 2200:("Pasadena 市","城市","地理地名","直接以加州 Pasadena 市命名；当地天文机构是背景。","采用城市名 Pasadena。",None,None,"尚无法确定","引文未说明地名词源。"),
 8379:("J. Michael Straczynski","现实人物","人物纪念","直接纪念 J. Michael Straczynski；《Babylon 5》是其创作履历。","采用姓氏 Straczynski。",None,None,"尚无法确定","作者国籍与作品语言不能确定姓氏语言。"),
 4680:("Wilhelm Gotthelf Lohrmann","现实人物","人物纪念","直接纪念业余天文学家 Lohrmann；以他命名的研究所是背景。","采用姓氏 Lohrmann。",None,None,"尚无法确定","引文不说明姓氏词源。"),
 4102:("Gergana Georgieva Gelkova；并兼纪念 Georgy 与 Ana","多位现实人物","人物纪念","主对象是发现者的侄孙女 Gergana，同时明确以 Georgy 与 Ana 两个名字的拼接纪念发现者父母。","Gergana 本名，同时可拆为 Georgy + Ana。",None,None,"尚无法确定","多重命名不能压缩成单一对象；语言未明示。"),
 2739:("Taguacipa","神话人物","神话人物","直接以印加神话中的欺骗者 Taguacipa 命名。","采用神话人物名。",None,None,"有依据的推断","印加文化语境不等于具体语言词形证明。"),
 6258:("Auguste Rodin","现实人物","人物纪念","直接纪念法国雕塑家 Auguste Rodin；作品名只是履历。","采用姓氏 Rodin。",None,None,"尚无法确定","法国背景不足以单独确认姓氏语言。"),
 4077:("日本飞鸟时代","历史时期","事件与概念","直接以日本历史上的飞鸟时代命名；飞鸟地区和当时首都位置是名称背景。","采用时代名 Asuka。","日语（推断）",None,"有依据的推断","引文说明日本时代，但未作词源分析。"),
 4253:("Wolfgang Märker","现实人物","人物纪念","直接纪念 Wolfgang Märker；水泥厂和 Ries 撞击坑是事迹背景。","采用姓氏 Märker。",None,None,"尚无法确定","德国背景不足以单独确认姓氏语言。"),
 3187:("大连市","城市","地理地名","直接以中国东北城市大连命名。","Dalian 为城市名的拉丁字母形式。","汉语（推断）",None,"有依据的推断","引文没有说明拼音体系。"),
 594913:("Luiseño 语短语 ‘Venus Girl’","词语/短语","事件与概念","直接采用意为“金星女孩”的 Luiseño 语名称，寓意其轨道完全位于金星轨道内。","原住民语言短语，含特殊拼写符号。","Luiseño 语",None,"直接证据支持","具体语素拆分未在引文中给出。"),
 299792:("拉丁词 celeritas（速度），关联真空光速 c","科学概念与词语","科学与技术","名称直接采用意为“速度”的拉丁词 celeritas，并以编号和字母 c 关联真空光速。","拉丁普通词 celeritas。","拉丁语",None,"直接证据支持","命名对象兼有词义和物理常数关联。"),
 189011:("Ogmios","神话人物","神话人物","直接以凯尔特神祇 Ogmios 命名。","采用神名 Ogmios。",None,None,"有依据的推断","Celtic 是文化范围，未说明直接语言形式。"),
 14566:("夏威夷语 Hōkūleʻa（大角星）；兼指同名双体航海独木舟","词语与文化器物","文化与艺术","引文同时给出夏威夷语星名含义和同名传统航海独木舟，两个关联均须保留。","夏威夷语词 Hōkūleʻa，含变音符号。","夏威夷语",None,"直接证据支持","主对象在星名词语与独木舟之间未被唯一化。"),
 61344:("JICA 志愿队（Jicakyoryokutai）","志愿组织","机构与团体","直接以日本国际协力机构的志愿队命名。","引文明示 Jicakyoryokutai 意为 JICA volunteer。","日语",None,"直接证据支持","引文未给出日文原字形和具体罗马字拆分。"),
 18286:("Sebastian Kneipp","现实人物","人物纪念","直接纪念德国神父和自然疗法倡导者 Sebastian Kneipp；其论文语言不是名称语言证据。","采用姓氏 Kneipp。",None,None,"尚无法确定","国籍与译文传播不能确定姓氏词源。"),
 348239:("Società Dante Alighieri 协会","协会","机构与团体","直接以推广意大利文化与语言的 Società Dante Alighieri 协会命名；Dante 是该协会名称的来源而非本小行星直接纪念对象。","缩短采用协会名称 Società Dante。","意大利语（推断）",None,"有依据的推断","引文展示意大利语组织名，但没有正式语言声明。"),
 52271:("Le Corbusier","现实人物","人物纪念","直接纪念建筑师和城市规划师 Le Corbusier；城市规划是职业领域。","采用职业名 Le Corbusier 的合写形式。",None,None,"尚无法确定","Swiss-French 身份不能单独确定名称语言。"),
 724932:("Danas Pozniakas","现实人物","人物纪念","直接纪念立陶宛拳击运动员 Danas Pozniakas；比赛城市是履历。","采用姓氏 Pozniakas。",None,None,"尚无法确定","国籍不足以证明姓氏的语言层次。"),
 3083:("Observatorio Astronómico Félix Aguilar（OAFA）","天文台","机构与团体","直接纪念 OAFA 天文台；大学、省份和分站为背景。","采用天文台西班牙语名的首字母缩写 OAFA。","西班牙语（推断）",None,"有依据的推断","引文给出全称和缩写，但未显式标注语言。"),
 13126:("Calbuco 火山","火山/地理实体","地理地名","直接以智利南部 Calbuco 层状火山命名；2015 年喷发是背景事件。","采用火山地名 Calbuco。",None,None,"尚无法确定","智利位置不能单独确认地名词源。"),
 10125:("Stenkyrka 教区","行政/宗教地理区域","地理地名","直接以 Gotland 的 Stenkyrka 海岸教区命名；教堂及墓碑是背景。","采用教区地名 Stenkyrka。",None,None,"尚无法确定","引文未说明地名语言或词源。"),
 7788:("筑波市（Tsukuba）","城市","地理地名","直接以筑波市命名；筑波大学与实验室是城市背景。","城市名 Tsukuba 的拉丁字母形式。","日语（推断）",None,"有依据的推断","引文未提供日文写法或转写说明。"),
 2078:("南京市（Nanking）","城市","地理地名","直接以南京市命名；紫金山天文台位于其郊外只是背景。","采用旧式拉丁字母地名形式 Nanking。","汉语（推断）",None,"有依据的推断","引文未说明具体转写体系。"),
 13433:("Kels Gordon Phelps","现实人物","人物纪念","直接纪念学生 Kels Gordon Phelps；学校和竞赛是背景。","采用姓氏 Phelps。",None,None,"尚无法确定","引文不提供姓氏词源。"),
 15407:("Kiyoo Uda","现实人物","人物纪念","直接纪念陶艺家和业余天文学家 Kiyoo Uda。","由姓氏 Uda 与名字 Kiyoo 的拉丁字母形式拼接。",None,None,"尚无法确定","不得据罗马字补写未经确认的日文汉字。"),
 15922:("Masaji Saito","现实人物","人物纪念","直接纪念业余天文学家 Masaji Saito。","名字与姓氏的拉丁字母形式拼接。",None,None,"尚无法确定","不得据罗马字补写未经确认的日文汉字。"),
 33376:("Enrico Medi","现实人物","人物纪念","直接纪念物理学家 Enrico Medi；研究机构和职务是履历。","采用姓氏 Medi。",None,None,"尚无法确定","意大利身份不能单独证明姓氏语言。"),
 303648:("Kálmán Mikszáth","现实人物","人物纪念","直接纪念匈牙利作家 Kálmán Mikszáth；小说内容是履历。","采用姓氏 Mikszáth。",None,None,"尚无法确定","匈牙利国籍不足以单独证明姓名词源。"),
 12158:("Walter Tape","现实人物","人物纪念","直接纪念数学家 Walter Tape；书名和研究主题是履历。","采用姓氏 Tape。",None,None,"尚无法确定","引文不提供姓氏词源。"),
 12446:("Julia Bryant","现实人物","人物纪念","直接纪念天体物理学家 Julia Bryant。","名字与姓氏拼接为 Juliabryant。",None,None,"尚无法确定","澳大利亚国籍不决定姓名语言。"),
 24533:("Gulchekhra I. Kokhirova","现实人物","人物纪念","直接纪念科学家 Kokhirova；流星事件是其研究数据。","采用姓氏 Kokhirova。",None,None,"尚无法确定","任职国不能单独确定姓名语言。"),
 20030:("Daniel C. Bawtenheimer","现实人物","人物纪念","直接纪念加拿大业余天文学家 Bawtenheimer；组织和活动是履历。","采用姓氏 Bawtenheimer。",None,None,"尚无法确定","国籍不足以确认姓氏语言。"),
 3855:("Pasadena Symphony","交响乐团","机构与团体","直接纪念 Pasadena Symphony 乐团；60 周年是命名时机而非对象。","Pasadena 与 symphonia 的组合式专名。",None,None,"有依据的推断","引文未解释为何使用 symphonia 形式。"),
 1768:("瑞士 Appenzell 州","州/行政区","地理地名","直接纪念 Appenzell 州；学校 150 周年只是命名时机。","由 Appenzell 形成 Appenzella。",None,None,"有依据的推断","词尾变化未由引文解释。"),
 19183:("Amati 制琴家族","多位现实人物/家族","人物纪念","直接纪念 Amati 制琴家族，不能只保留 Niccolò Amati 一人。","采用家族姓氏 Amati。",None,None,"尚无法确定","意大利背景不足以单独证明姓氏词源。"),
 249516:("Aretha Franklin","现实人物","人物纪念","直接纪念歌手 Aretha Franklin；歌曲和奖项是履历。","采用名字 Aretha。",None,None,"尚无法确定","美国国籍与英语歌曲不证明名字词源。"),
 4130:("Srinivasa Ramanujan","现实人物","人物纪念","直接纪念数学家 Srinivasa Ramanujan；数学理论是履历。","采用姓氏 Ramanujan。",None,None,"尚无法确定","印度背景不足以确定姓名的具体语言来源。"),
 1:(None,"未确定","来源未考证","盲审包没有正式命名引文，不能仅凭熟知候选把命名关系写成已核验。","名称构成待权威命名史来源核验。",None,None,"尚无法确定","Ceres 的常识性候选需要另行实际核验来源。"),
 2:(None,"未确定","来源未考证","盲审包没有正式命名引文，参考答案保留争议而不强设唯一对象。","名称构成待权威命名史来源核验。",None,None,"尚无法确定","Pallas 存在多个神话指称，尤其需要来源。"),
 3:(None,"未确定","来源未考证","盲审包没有正式命名引文，不能把传统对应当作本轮已访问证据。","名称构成待权威命名史来源核验。",None,None,"尚无法确定","Juno 的候选虽著名，但本轮原始包无命名关系证据。"),
 4:(None,"未确定","来源未考证","盲审包没有正式命名引文，不能把传统对应当作本轮已访问证据。","名称构成待权威命名史来源核验。",None,None,"尚无法确定","Vesta 的候选虽著名，但本轮原始包无命名关系证据。"),
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--blind", type=Path, default=BLIND)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    blind = json.loads(args.blind.read_text(encoding="utf-8"))
    if {x["n"] for x in blind["records"]} != set(R):
        raise ValueError("review table and blind packet differ")
    answers = []
    for record in blind["records"]:
        n = record["n"]
        namesake, obj_type, category, summary, formation, direct_lang, etymology, lang_status, ambiguity = R[n]
        citation = record["raw_evidence"]["official_naming_citation"]
        object_status = "尚无法确定" if namesake is None else ("有依据的推断" if n in {12923} else "直接证据支持")
        category_status = "尚无法确定" if category == "来源未考证" else ("有依据的推断" if n in {12923} else "直接证据支持")
        answers.append({
            "n": n, "name": record["name"], "split": record["split"],
            "direct_namesake": namesake, "object_type": obj_type, "primary_category": category,
            "explanation_zh": summary, "name_formation": formation,
            "language": {"namesake_context": None, "direct_name_form": direct_lang,
                         "earlier_etymology": etymology, "transliteration_or_blend": formation,
                         "status": lang_status},
            "evidence_status": {"namesake": object_status, "category": category_status,
                                "language": lang_status},
            "key_quote": citation,
            "sources": [{"url": record["raw_evidence"].get("catalog_source_url"),
                         "authority": "MPC/WGSBN/JPL citation embedded in local catalog" if citation else "none in blind packet",
                         "accessed_in_this_review": False,
                         "material_actually_read": "catalog-embedded citation" if citation else "no citation",
                         "supports": ["direct_namesake", "object_type", "primary_category"] if citation else []}],
            "ambiguity": ambiguity, "alternatives": [] if ambiguity == "" else [ambiguity],
            "review_method": "model-semantic-reading-of-blind-raw-evidence",
            "model_info": {"family": "OpenAI GPT-5 via Codex", "exact_deployment_id": "not exposed",
                           "review_date": str(date.today())},
        })
    payload = {"schema_version": 1, "record_count": len(answers),
               "notes": ["Reference answers may abstain or preserve multiple objects.",
                         "Numeric confidence is intentionally omitted; evidence status is assessed separately."],
               "records": answers}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(answers)} reference answers to {args.output}")


if __name__ == "__main__":
    main()
