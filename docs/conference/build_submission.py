# -*- coding: utf-8 -*-
import docx
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

CN = '標楷體'
EN = 'Times New Roman'

doc = Document()

# --- A4 + 標準邊界 ---
for s in doc.sections:
    s.page_width  = Cm(21.0)
    s.page_height = Cm(29.7)
    s.top_margin    = Cm(2.54)
    s.bottom_margin = Cm(2.54)
    s.left_margin   = Cm(3.18)
    s.right_margin  = Cm(3.18)

# --- Normal style ---
st = doc.styles['Normal']
st.font.name = EN
st.font.size = Pt(12)
st.element.rPr.rFonts.set(qn('w:eastAsia'), CN)
st.element.rPr.rFonts.set(qn('w:ascii'), EN)
st.element.rPr.rFonts.set(qn('w:hAnsi'), EN)
pf = st.paragraph_format
pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
pf.space_before = Pt(0)
pf.space_after  = Pt(0)


def para(text='', size=12, bold=False, align='left', indent_first=False,
         space_before=0, space_after=0, indent_left=0):
    p = doc.add_paragraph()
    p.alignment = {'left': WD_ALIGN_PARAGRAPH.LEFT,
                   'center': WD_ALIGN_PARAGRAPH.CENTER,
                   'justify': WD_ALIGN_PARAGRAPH.JUSTIFY}[align]
    f = p.paragraph_format
    f.line_spacing_rule = WD_LINE_SPACING.SINGLE
    f.space_before = Pt(space_before)
    f.space_after = Pt(space_after)
    if indent_first:
        f.first_line_indent = Pt(size * 2)
    if indent_left:
        f.left_indent = Pt(size * indent_left)
    if text:
        r = p.add_run(text)
        r.bold = bold
        r.font.size = Pt(size)
        r.font.name = EN
        r._element.rPr.rFonts.set(qn('w:eastAsia'), CN)
        r._element.rPr.rFonts.set(qn('w:ascii'), EN)
        r._element.rPr.rFonts.set(qn('w:hAnsi'), EN)
    return p


def sup_para(parts, size=12, align='center', space_before=0, space_after=0):
    """parts: list of (text, is_superscript)"""
    p = doc.add_paragraph()
    p.alignment = {'left': WD_ALIGN_PARAGRAPH.LEFT,
                   'center': WD_ALIGN_PARAGRAPH.CENTER}[align]
    f = p.paragraph_format
    f.line_spacing_rule = WD_LINE_SPACING.SINGLE
    f.space_before = Pt(space_before)
    f.space_after = Pt(space_after)
    for text, sup in parts:
        r = p.add_run(text)
        r.font.size = Pt(size)
        r.font.name = EN
        r._element.rPr.rFonts.set(qn('w:eastAsia'), CN)
        r._element.rPr.rFonts.set(qn('w:ascii'), EN)
        r._element.rPr.rFonts.set(qn('w:hAnsi'), EN)
        if sup:
            r.font.superscript = True
    return p


def hanging_ref(text, size=12):
    """APA 7 懸掛縮排參考文獻"""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    f = p.paragraph_format
    f.line_spacing_rule = WD_LINE_SPACING.SINGLE
    f.left_indent = Pt(24)
    f.first_line_indent = Pt(-24)
    f.space_before = Pt(0)
    f.space_after = Pt(0)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.name = EN
    r._element.rPr.rFonts.set(qn('w:eastAsia'), CN)
    r._element.rPr.rFonts.set(qn('w:ascii'), EN)
    r._element.rPr.rFonts.set(qn('w:hAnsi'), EN)
    return p


TITLE = '從教科書到教學現場：偏鄉臨海學校海洋教育之內容分析與實踐探究'
TRACK = '議題五：多元族群與共融科學教育－2026科普論壇－'


def title_block():
    para(TRACK, size=12, align='center', space_after=6)
    para(TITLE, size=18, bold=True, align='center', space_after=12)
    sup_para([('莊瑋瑋', False), ('1', True), ('、潘儀庭', False), ('2', True), ('*', True)],
             size=12, align='center')
    sup_para([('1', True), (' 國立臺中教育大學科學教育與應用學系碩士在職專班 研究生', False)],
             size=12, align='center')
    sup_para([('2', True), (' 國立臺中教育大學科學教育與應用學系 助理教授', False)],
             size=12, align='center')
    para('*syviapan@mail.ntcu.edu.tw', size=12, align='center', space_after=12)


# =========================================================
# 第一頁：摘要
# =========================================================
title_block()
para('摘要', size=14, bold=True, align='center', space_before=6, space_after=6)

ABSTRACT = (
    '臺灣四面環海，海洋素養為國民基本素養之一。十二年國民基本教育課程綱要將海洋教育'
    '列為十九項重大議題之一，強調透過「親海、愛海、知海」的情境培養學生海洋素養。'
    '本研究旨在探討海洋教育議題在國小自然科學教科書中的分布情形，並結合偏鄉現場教師'
    '的觀點與因應作法，探究如何將教科書分析結果轉化為在地化教學模式。研究分為兩階段：'
    '第一階段採內容分析法，檢視教育部審定之114學年度南一、康軒、翰林三版本國小三至'
    '六年級自然科學教科書共二十四冊，依國小階段海洋教育五大學習主題與十六項實質內涵'
    '編碼，檢視教材對應情形；第二階段採半結構式訪談法，針對第一階段發現之教材不足'
    '之處，訪談恆春半島現職自然科教師，探究其運用在地資源進行教學轉化的補充策略。'
    '本研究串聯教科書內容分析與現場教師訪談，呈現海洋教育議題於各版本教科書之分布'
    '樣貌，指出涵蓋不足之學習主題，並提出補充教材編修與校本課程設計之具體建議，'
    '進而建構可供偏鄉臨海學校共享之海洋科普教育資源與教學模式，作為在地化教材發展'
    '與科學教育推廣之參考，回應「海洋十年」與聯合國永續發展目標SDG 14之精神。'
)
para(ABSTRACT, size=12, align='left', indent_first=True, space_after=12)
para('關鍵詞：海洋教育、海洋素養、教科書、內容分析', size=12, align='left')

# =========================================================
# 第二至四頁：審查用研究短文
# =========================================================
doc.add_page_break()
title_block()

# 壹
para('壹、研究背景與研究目的', size=14, bold=True, align='left', space_before=6, space_after=6)
para(
    '近年全球暖化、海洋污染與資源枯竭等問題日益嚴峻，聯合國教科文組織政府間海洋學'
    '委員會於2021年推動「海洋十年」（Ocean Decade），以全民海洋素養為基礎邁向永續'
    '發展，強調海洋教育不僅止於科學知識的傳遞，更應培養公民參與保護海洋的能力'
    '（UNESCO, 2021）。臺灣四面環海，海洋與國民生活息息相關，教育部（2018）於十二年'
    '國民基本教育課程綱要中將海洋教育列為十九項重大議題之一，期望透過「親海、愛海、'
    '知海」的教育情境，培養學生親近海洋、認識海洋、愛護海洋的能力與情懷。自然科學'
    '領域涵蓋範圍廣泛，是落實海洋教育議題的重要管道之一，惟現有研究指出，教科書中'
    '海洋教育議題的內容分布並不均衡，多集中於特定概念，缺乏多元性。',
    indent_first=True)
para(
    '恆春半島位處臺灣最南端，三面環海，部分居民仰賴漁業、觀光及海洋相關產業維生，'
    '在地生活經驗與海洋文化深刻影響學生的學習背景，因此海洋教育除科學知識外，更應'
    '結合地方文化、生活經驗與社區資源，發展符合偏鄉臨海學校需求的科普教育。然而，'
    '研究者任教於教育部核定之極度偏遠國民小學，長期於教學現場觀察發現，當地學生在'
    '海洋知識、態度與行動層面仍顯不足；加上地理偏遠、師資供給有限，校訂課程雖嘗試'
    '融入海洋教育議題，卻常受限於資源與時間而難以全面落實。',
    indent_first=True)
para(
    '基於上述，本研究之研究目的如下：（一）分析114學年度三版本國小自然科學教科書'
    '中海洋教育議題五大學習主題與十六項實質內涵之分布情形；（二）探究偏鄉臨海學校'
    '自然科教師面對教材不足時，運用在地資源進行教學轉化之策略；（三）綜合前兩者，'
    '建構可供偏鄉臨海學校共享之海洋教育在地化教學模式。',
    indent_first=True)

# 貳
para('貳、研究重要性', size=14, bold=True, align='left', space_before=10, space_after=6)
para(
    '本研究的重要性可由三個層面說明。就政策層面而言，教育部（2021）依《國家海洋政策'
    '白皮書》訂定第四期《111-115年海洋教育執行計畫》，將海洋素養定位為國民基本素養'
    '之一；檢視教科書對課綱實質內涵的涵蓋情形，可提供教材編修與政策落實的實證依據。'
    '就教學現場層面而言，過往研究多止於文本分析，較少將分析結果延伸至教師如何運用'
    '教材；本研究緊密串聯「教科書分析」與「教師訪談」，可揭示標準化教材轉化為在地'
    '課程的實際機制與路徑。就共融科學教育層面而言，恆春半島兼具豐富海洋文化與多元'
    '生活背景之學生，透過在地化課程設計得以兼顧多元文化脈絡，提升不同背景學生參與'
    '科學學習的機會，回應多元族群與共融科學教育之精神，亦呼應聯合國永續發展目標'
    'SDG 14。',
    indent_first=True)
para(
    '在概念基礎上，海洋教育源自「海洋素養」（Ocean Literacy）之概念，核心在於理解'
    '「海洋影響著我們，而我們也影響著海洋」；具備海洋素養者應能理解海洋基本原則，'
    '就海洋議題進行有意義的溝通，並作出明智且負責任的決策（National Oceanic and '
    'Atmospheric Administration [NOAA], 2013）。美國國家海洋教育學會提出七大核心'
    '原則與四十五項基本概念，涵蓋地球系統、氣候調節、生態多樣性及人海交互作用等'
    '面向，並將海洋科學內容轉化為適合K-12各階段學生的學習序列（Strang & Tran, '
    '2013）。UNESCO（2017）進一步將海洋素養與永續發展相互連結，強調教育應協助不同'
    '年齡層學習者理解海洋在人類生活中的角色，並培養對海洋負責任的判斷與行為。我國'
    '十二年國教課綱則將海洋教育議題發展為九項核心素養，規劃「海洋休閒」、「海洋'
    '社會」、「海洋文化」、「海洋科學與技術」、「海洋資源與永續」五大學習主題，'
    '精煉出五十五項橫跨各教育階段的實質內涵，其中十六項屬國民小學階段（國家教育'
    '研究院，2018）。',
    indent_first=True)

# 參
para('參、研究方法', size=14, bold=True, align='left', space_before=10, space_after=6)
para(
    '本研究採內容分析法與半結構式訪談法並行之研究設計，研究流程如圖1所示。',
    indent_first=True)
para('一、研究對象與分析單位', size=12, bold=True, align='left', space_before=6)
para(
    '內容分析部分，以經教育部審定通過之114學年度南一、康軒、翰林三版本國民小學三至'
    '六年級自然科學領域課本為分析對象，每版本各八冊，合計二十四冊。研究者依據《十二'
    '年國民基本教育課程綱要議題融入說明手冊》國小階段海洋教育議題五項學習主題與十六'
    '項實質內涵，自編「海洋教育議題內容分析類目表」，以課文句子為分析單位進行編碼'
    '與分類，統計各學習主題與實質內涵於不同版本、年段之分布情形。為建立研究信度與'
    '內容效度，另邀請具海洋教育專長之專家學者與現職教師檢核類目歸屬與編碼一致性。',
    indent_first=True)
para('二、訪談設計', size=12, bold=True, align='left', space_before=6)
para(
    '第二階段訪談針對第一階段內容分析所得之教材不足之處，進一步探究偏鄉教師之在地化'
    '教學轉化策略。本研究採立意抽樣，選取3名教學年資約5至10年之恆春半島偏遠地區'
    '現職自然科教師進行半結構式訪談。訪談重點聚焦於：教師如何針對教科書未盡完善或'
    '缺乏在地連結之單元，結合恆春半島之漁村產業、海洋文化與社區資源進行教材補充'
    '與轉化。最後綜合文本分析與訪談結果，建構包含概念補充、結合在地素材與戶外探究'
    '實踐之在地化教學模式，以彌補單純文本分析之侷限。',
    indent_first=True)
para('三、研究限制', size=12, bold=True, align='left', space_before=6)
para(
    '內容分析過程中，文字涵義之解讀與類目歸屬難免受研究者主觀認知影響；本研究僅分析'
    '依十二年國教課綱出版之114學年度自然科學課本，不宜推論至其他課綱、領域或學年度；'
    '訪談結果亦僅反映受訪教師之個人經驗，無法推論至全體教師。',
    indent_first=True)

# 圖1
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(8)
p.paragraph_format.space_after = Pt(2)
p.add_run().add_picture('fig1.png', height=Cm(9.0))
para('圖1 研究流程圖', size=12, align='center', space_after=8)

# 肆
para('肆、預期研究結果與討論', size=14, bold=True, align='left', space_before=8, space_after=6)
para(
    '本研究預期可獲致三項結果，分述如下。',
    indent_first=True)
para(
    '一、就教材分布而言，預期可具體呈現三家出版社國小自然科學課本與課綱海洋教育議題'
    '之對應情形，指出各版本涵蓋不足或分布不均之學習主題。依據既有研究趨勢推測，'
    '「海洋科學與技術」及「海洋資源與永續」相關內涵較易與自然科學領域結合而涵蓋較'
    '完整，「海洋休閒」、「海洋社會」與「海洋文化」則可能相對薄弱，此一落差正是'
    '補充教材編修之切入點。',
    indent_left=1)
para(
    '二、就教學現場而言，預期可掌握教科書於偏鄉臨海學校之實際使用情形，包括師資、'
    '教學資源與教學時間等限制，以及教師因應在地情境所發展之補充教學策略與在地化'
    '教材，說明教材落差在現場如何被察覺並被補足。',
    indent_left=1)
para(
    '三、就模式建構而言，預期綜合教科書分析結果與偏鄉教師實務經驗，建立一套可供偏鄉'
    '臨海學校共享之海洋教育轉化模式，具體呈現教師如何將教科書缺乏在地連結之單元，'
    '轉化為結合恆春在地漁村產業、海洋文化與社區資源之科普探究活動與校本課程。',
    indent_left=1)
para(
    '綜合而言，教科書作為標準化教材，難以完全涵蓋各地差異化的海洋情境；本研究預期'
    '之討論重點，在於指出「教材不足」並非單純的內容缺漏問題，而是需要透過教師的'
    '在地專業判斷加以轉化。此一觀點可補充過往僅停留於文本層次之研究，並使分析結果'
    '得以回饋至教學實務。',
    indent_first=True)

# 伍
para('伍、結論', size=14, bold=True, align='left', space_before=10, space_after=6)
para(
    '本研究結合國小自然科學教科書海洋教育議題之內容分析與恆春半島自然科教師之訪談，'
    '從檢視現行通用教材之不足出發，深入探討偏鄉教師面對教學挑戰時的因應策略與在地'
    '補充經驗，藉以檢視現行教材於偏鄉臨海學校之適切性。',
    indent_first=True)
para(
    '本研究之核心目標，在於從了解教材不足之處出發，經由結合在地資源，最終落實為'
    '教學轉化實踐，提供偏鄉臨海學校建立在地化教學模式之具體路徑。研究成果可作為'
    '偏鄉教師編寫補充教材與發展校本課程之實務依據；同時透過現場教師教學經驗之整理'
    '與交流，建立可共享、可複製之海洋科普教育資源，促進偏鄉海洋教育之資源共享與'
    '永續發展，提升不同背景學生參與海洋科學教育之機會，實踐多元族群與共融科學教育'
    '之理念。',
    indent_first=True)

# 陸
para('陸、參考文獻', size=14, bold=True, align='left', space_before=10, space_after=6)
refs = [
    '國家教育研究院（2018）。十二年國民基本教育課程綱要議題融入說明手冊。國家教育研究院。',
    '教育部（2018）。十二年國民基本教育課程綱要國民中小學暨普通型高級中等學校：自然科學領域。教育部。',
    '教育部（2021）。111-115年海洋教育執行計畫。教育部。',
    'National Oceanic and Atmospheric Administration. (2013). Ocean literacy: The essential principles and fundamental concepts of ocean sciences for learners of all ages. U.S. Department of Commerce.',
    'Strang, C., & Tran, L. U. (2013). Ocean literacy scope and sequence for grades K-12. National Marine Educators Association.',
    'United Nations Educational, Scientific and Cultural Organization. (2017). Ocean literacy for all: A toolkit. Intergovernmental Oceanographic Commission of UNESCO.',
    'United Nations Educational, Scientific and Cultural Organization. (2021). The ocean decade: The science we need for the ocean we want. UNESCO.',
]
for r in refs:
    hanging_ref(r)

doc.save('2026科普論壇_投稿_從教科書到教學現場.docx')
print('saved')
