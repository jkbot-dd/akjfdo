#!/usr/bin/env python3
import json
import math
import os
import re
import socket
import sys
import time
import urllib.request
from datetime import datetime, timezone

STATE_FILE = "ip_state.json"
OUTPUT_FILE = "汇总-优选ip.txt"
SOURCES = [
    ("B.txt", 1.0),
    ("J.txt", 1.0),
    ("C.txt", 1.0),
]
HALF_LIFE_HOURS = 24.0
LAMBDA = math.log(2) / HALF_LIFE_HOURS

SPEED_RE = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)\s*(TB/s|GB/s|MB/s|KB/s|Gbps|Mbps|Kbps|B/s)",
    re.IGNORECASE,
)
TIME_RE = re.compile(r"@(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?Z?)")

UNIT_TO_MBS = {
    "tb/s": 1024 * 1024,
    "gb/s": 1024.0,
    "mb/s": 1.0,
    "kb/s": 1.0 / 1024,
    "b/s": 1.0 / (1024 * 1024),
    "gbps": 1000.0 / 8,
    "mbps": 1.0 / 8,
    "kbps": 1.0 / 8000,
}

REGION_PATTERNS = [
    (r"\bPEK\b|Beijing|北京", "中国北京"),
    (r"\bPVG\b|Shanghai|上海", "中国上海"),
    (r"\bCAN\b|Guangzhou|广州", "中国广州"),
    (r"\bSZX\b|Shenzhen|深圳", "中国深圳"),
    (r"\bCTU\b|Chengdu|成都", "中国成都"),
    (r"\bCKG\b|Chongqing|重庆", "中国重庆"),
    (r"\bHGH\b|Hangzhou|杭州", "中国杭州"),
    (r"\bNKG\b|Nanjing|南京", "中国南京"),
    (r"\bWUH\b|Wuhan|武汉", "中国武汉"),
    (r"\bXIY\b|Xi'an|西安", "中国西安"),
    (r"\bTSN\b|Tianjin|天津", "中国天津"),
    (r"\bCSX\b|Changsha|长沙", "中国长沙"),
    (r"\bXMN\b|Xiamen|厦门", "中国厦门"),
    (r"\bFOC\b|Fuzhou|福州", "中国福州"),
    (r"\bKMG\b|Kunming|昆明", "中国昆明"),
    (r"\bURC\b|Urumqi|乌鲁木齐", "中国乌鲁木齐"),
    (r"\bHRB\b|Harbin|哈尔滨", "中国哈尔滨"),
    (r"\bSHE\b|Shenyang|沈阳", "中国沈阳"),
    (r"\bTAO\b|Qingdao|青岛", "中国青岛"),
    (r"\bDLC\b|Dalian|大连", "中国大连"),
    (r"\bHFE\b|Hefei|合肥", "中国合肥"),
    (r"\bTNA\b|Jinan|济南", "中国济南"),
    (r"\bCGO\b|Zhengzhou|郑州", "中国郑州"),
    (r"\bLHW\b|Lanzhou|兰州", "中国兰州"),
    (r"\bNNG\b|Nanning|南宁", "中国南宁"),
    (r"\bKWE\b|Guiyang|贵阳", "中国贵阳"),
    (r"\bHAK\b|Haikou|海口", "中国海口"),
    (r"\bSYX\b|Sanya|三亚", "中国三亚"),
    (r"\bTSA\b|Taipei\s*Songshan", "中国台北"),
    (r"\bTPE\b|Taipei|台北|臺灣|台湾", "中国台北"),
    (r"\bKHH\b|Kaohsiung|高雄", "中国高雄"),
    (r"\bRMQ\b|Taichung|台中", "中国台中"),
    (r"\bHKG\b|Hong\s*Kong|香港", "中国香港"),
    (r"\bMFM\b|Macau|澳门", "中国澳门"),
    (r"\bNRT\b|Narita|Tokyo|东京", "日本东京"),
    (r"\bHND\b|Haneda|羽田", "日本东京"),
    (r"\bKIX\b|Osaka|大阪", "日本大阪"),
    (r"\bITM\b|Itami", "日本大阪"),
    (r"\bNGO\b|Nagoya|名古屋", "日本名古屋"),
    (r"\bFUK\b|Fukuoka|福冈", "日本福冈"),
    (r"\bCTS\b|Sapporo|札幌", "日本札幌"),
    (r"\bOKA\b|Okinawa|冲绳", "日本冲绳"),
    (r"\bICN\b|Incheon|Seoul|首尔", "韩国首尔"),
    (r"\bGMP\b|Gimpo|金浦", "韩国首尔"),
    (r"\bPUS\b|Busan|釜山", "韩国釜山"),
    (r"\bSIN\b|Singapore|新加坡", "新加坡"),
    (r"\bBKK\b|Bangkok|曼谷", "泰国曼谷"),
    (r"\bDMK\b|Don\s*Mueang", "泰国曼谷"),
    (r"\bHKT\b|Phuket|普吉", "泰国普吉"),
    (r"\bCNX\b|Chiang\s*Mai|清迈", "泰国清迈"),
    (r"\bKUL\b|Kuala\s*Lumpur|吉隆坡", "马来西亚吉隆坡"),
    (r"\bJHB\b|Johor|新山", "马来西亚新山"),
    (r"\bPEN\b|Penang|槟城", "马来西亚槟城"),
    (r"\bCGK\b|Jakarta|雅加达", "印度尼西亚雅加达"),
    (r"\bDPS\b|Denpasar|巴厘岛", "印度尼西亚巴厘岛"),
    (r"\bMNL\b|Manila|马尼拉", "菲律宾马尼拉"),
    (r"\bCEB\b|Cebu|宿务", "菲律宾宿务"),
    (r"\bSGN\b|Ho\s*Chi\s*Minh|胡志明", "越南胡志明"),
    (r"\bHAN\b|Hanoi|河内", "越南河内"),
    (r"\bDAD\b|Da\s*Nang|岘港", "越南岘港"),
    (r"\bPNH\b|Phnom\s*Penh|金边", "柬埔寨金边"),
    (r"\bRGN\b|Yangon|仰光", "缅甸仰光"),
    (r"\bVTE\b|Vientiane|万象", "老挝万象"),
    (r"\bDEL\b|Delhi|新德里", "印度新德里"),
    (r"\bBOM\b|Mumbai|孟买", "印度孟买"),
    (r"\bBLR\b|Bangalore|班加罗尔", "印度班加罗尔"),
    (r"\bMAA\b|Chennai|金奈", "印度金奈"),
    (r"\bCCU\b|Kolkata|加尔各答", "印度加尔各答"),
    (r"\bHYD\b|Hyderabad|海得拉巴", "印度海得拉巴"),
    (r"\bCMB\b|Colombo|科伦坡", "斯里兰卡科伦坡"),
    (r"\bDAC\b|Dhaka|达卡", "孟加拉国达卡"),
    (r"\bKTM\b|Kathmandu|加德满都", "尼泊尔加德满都"),
    (r"\bISB\b|Islamabad|伊斯兰堡", "巴基斯坦伊斯兰堡"),
    (r"\bKHI\b|Karachi|卡拉奇", "巴基斯坦卡拉奇"),
    (r"\bLHE\b|Lahore|拉合尔", "巴基斯坦拉合尔"),
    (r"\bDXB\b|Dubai|迪拜", "阿联酋迪拜"),
    (r"\bAUH\b|Abu\s*Dhabi|阿布扎比", "阿联酋阿布扎比"),
    (r"\bDOH\b|Doha|多哈", "卡塔尔多哈"),
    (r"\bRUH\b|Riyadh|利雅得", "沙特利雅得"),
    (r"\bJED\b|Jeddah|吉达", "沙特吉达"),
    (r"\bKWI\b|Kuwait|科威特", "科威特"),
    (r"\bBAH\b|Bahrain|巴林", "巴林"),
    (r"\bMCT\b|Muscat|马斯喀特", "阿曼马斯喀特"),
    (r"\bTLV\b|Tel\s*Aviv|特拉维夫", "以色列特拉维夫"),
    (r"\bAMM\b|Amman|安曼", "约旦安曼"),
    (r"\bBEY\b|Beirut|贝鲁特", "黎巴嫩贝鲁特"),
    (r"\bIKA\b|Tehran|德黑兰", "伊朗德黑兰"),
    (r"\bLHR\b|London|伦敦", "英国伦敦"),
    (r"\bLGW\b|Gatwick", "英国伦敦"),
    (r"\bSTN\b|Stansted", "英国伦敦"),
    (r"\bLTN\b|Luton", "英国伦敦"),
    (r"\bMAN\b|Manchester|曼彻斯特", "英国曼彻斯特"),
    (r"\bBHX\b|Birmingham|伯明翰", "英国伯明翰"),
    (r"\bEDI\b|Edinburgh|爱丁堡", "英国爱丁堡"),
    (r"\bGLA\b|Glasgow|格拉斯哥", "英国格拉斯哥"),
    (r"\bCDG\b|Paris|巴黎", "法国巴黎"),
    (r"\bORY\b|Orly", "法国巴黎"),
    (r"\bNCE\b|Nice|尼斯", "法国尼斯"),
    (r"\bLYS\b|Lyon|里昂", "法国里昂"),
    (r"\bMRS\b|Marseille|马赛", "法国马赛"),
    (r"\bFRA\b|Frankfurt|法兰克福", "德国法兰克福"),
    (r"\bMUC\b|Munich|慕尼黑", "德国慕尼黑"),
    (r"\bBER\b|Berlin|柏林", "德国柏林"),
    (r"\bDUS\b|Düsseldorf|杜塞尔多夫", "德国杜塞尔多夫"),
    (r"\bHAM\b|Hamburg|汉堡", "德国汉堡"),
    (r"\bSTR\b|Stuttgart|斯图加特", "德国斯图加特"),
    (r"\bAMS\b|Amsterdam|阿姆斯特丹", "荷兰阿姆斯特丹"),
    (r"\bRTM\b|Rotterdam|鹿特丹", "荷兰鹿特丹"),
    (r"\bEIN\b|Eindhoven|埃因霍温", "荷兰埃因霍温"),
    (r"\bBRU\b|Brussels|布鲁塞尔", "比利时布鲁塞尔"),
    (r"\bZRH\b|Zurich|苏黎世", "瑞士苏黎世"),
    (r"\bGVA\b|Geneva|日内瓦", "瑞士日内瓦"),
    (r"\bVIE\b|Vienna|维也纳", "奥地利维也纳"),
    (r"\bPRG\b|Prague|布拉格", "捷克布拉格"),
    (r"\bWAW\b|Warsaw|华沙", "波兰华沙"),
    (r"\bKRK\b|Krakow|克拉科夫", "波兰克拉科夫"),
    (r"\bBUD\b|Budapest|布达佩斯", "匈牙利布达佩斯"),
    (r"\bOTP\b|Bucharest|布加勒斯特", "罗马尼亚布加勒斯特"),
    (r"\bSOF\b|Sofia|索菲亚", "保加利亚索菲亚"),
    (r"\bATH\b|Athens|雅典", "希腊雅典"),
    (r"\bIST\b|Istanbul|伊斯坦布尔", "土耳其伊斯坦布尔"),
    (r"\bESB\b|Ankara|安卡拉", "土耳其安卡拉"),
    (r"\bMAD\b|Madrid|马德里", "西班牙马德里"),
    (r"\bBCN\b|Barcelona|巴塞罗那", "西班牙巴塞罗那"),
    (r"\bVLC\b|Valencia|瓦伦西亚", "西班牙瓦伦西亚"),
    (r"\bAGP\b|Malaga|马拉加", "西班牙马拉加"),
    (r"\bLIS\b|Lisbon|里斯本", "葡萄牙里斯本"),
    (r"\bOPO\b|Porto|波尔图", "葡萄牙波尔图"),
    (r"\bFCO\b|Rome|罗马", "意大利罗马"),
    (r"\bMXP\b|Milan|米兰", "意大利米兰"),
    (r"\bVCE\b|Venice|威尼斯", "意大利威尼斯"),
    (r"\bNAP\b|Naples|那不勒斯", "意大利那不勒斯"),
    (r"\bCPH\b|Copenhagen|哥本哈根", "丹麦哥本哈根"),
    (r"\bARN\b|Stockholm|斯德哥尔摩", "瑞典斯德哥尔摩"),
    (r"\bGOT\b|Gothenburg|哥德堡", "瑞典哥德堡"),
    (r"\bOSL\b|Oslo|奥斯陆", "挪威奥斯陆"),
    (r"\bBGO\b|Bergen|卑尔根", "挪威卑尔根"),
    (r"\bHEL\b|Helsinki|赫尔辛基", "芬兰赫尔辛基"),
    (r"\bKEF\b|Reykjavik|雷克雅未克", "冰岛雷克雅未克"),
    (r"\bDUB\b|Dublin|都柏林", "爱尔兰都柏林"),
    (r"\bTLL\b|Tallinn|塔林", "爱沙尼亚塔林"),
    (r"\bRIX\b|Riga|里加", "拉脱维亚里加"),
    (r"\bVNO\b|Vilnius|维尔纽斯", "立陶宛维尔纽斯"),
    (r"\bKBP\b|Kyiv|基辅", "乌克兰基辅"),
    (r"\bMSQ\b|Minsk|明斯克", "白俄罗斯明斯克"),
    (r"\bSVO\b|Sheremetyevo|莫斯科", "俄罗斯莫斯科"),
    (r"\bDME\b|Domodedovo", "俄罗斯莫斯科"),
    (r"\bVKO\b|Vnukovo", "俄罗斯莫斯科"),
    (r"\bLED\b|Saint\s*Petersburg|圣彼得堡", "俄罗斯圣彼得堡"),
    (r"\bLAX\b|Los\s*Angeles|洛杉矶", "美国洛杉矶"),
    (r"\bSFO\b|San\s*Francisco|旧金山", "美国旧金山"),
    (r"\bSJC\b|San\s*Jose|圣何塞", "美国圣何塞"),
    (r"\bOAK\b|Oakland|奥克兰", "美国奥克兰"),
    (r"\bSEA\b|Seattle|西雅图", "美国西雅图"),
    (r"\bPDX\b|Portland|波特兰", "美国波特兰"),
    (r"\bLAS\b|Las\s*Vegas|拉斯维加斯", "美国拉斯维加斯"),
    (r"\bPHX\b|Phoenix|凤凰城", "美国凤凰城"),
    (r"\bDEN\b|Denver|丹佛", "美国丹佛"),
    (r"\bSLC\b|Salt\s*Lake\s*City|盐湖城", "美国盐湖城"),
    (r"\bDFW\b|Dallas|达拉斯", "美国达拉斯"),
    (r"\bIAH\b|Houston|休斯顿", "美国休斯顿"),
    (r"\bAUS\b|Austin|奥斯汀", "美国奥斯汀"),
    (r"\bORD\b|Chicago|芝加哥", "美国芝加哥"),
    (r"\bMDW\b|Midway", "美国芝加哥"),
    (r"\bDTW\b|Detroit|底特律", "美国底特律"),
    (r"\bMSP\b|Minneapolis|明尼阿波利斯", "美国明尼阿波利斯"),
    (r"\bSTL\b|St\.?\s*Louis|圣路易斯", "美国圣路易斯"),
    (r"\bATL\b|Atlanta|亚特兰大", "美国亚特兰大"),
    (r"\bMIA\b|Miami|迈阿密", "美国迈阿密"),
    (r"\bFLL\b|Fort\s*Lauderdale", "美国迈阿密"),
    (r"\bMCO\b|Orlando|奥兰多", "美国奥兰多"),
    (r"\bTPA\b|Tampa|坦帕", "美国坦帕"),
    (r"\bIAD\b|Washington|华盛顿", "美国华盛顿"),
    (r"\bDCA\b|Reagan", "美国华盛顿"),
    (r"\bBWI\b|Baltimore|巴尔的摩", "美国巴尔的摩"),
    (r"\bPHL\b|Philadelphia|费城", "美国费城"),
    (r"\bEWR\b|Newark|纽瓦克", "美国纽约"),
    (r"\bJFK\b|New\s*York|纽约", "美国纽约"),
    (r"\bLGA\b|LaGuardia", "美国纽约"),
    (r"\bBOS\b|Boston|波士顿", "美国波士顿"),
    (r"\bYYZ\b|Toronto|多伦多", "加拿大多伦多"),
    (r"\bYVR\b|Vancouver|温哥华", "加拿大温哥华"),
    (r"\bYUL\b|Montreal|蒙特利尔", "加拿大蒙特利尔"),
    (r"\bYYC\b|Calgary|卡尔加里", "加拿大卡尔加里"),
    (r"\bYOW\b|Ottawa|渥太华", "加拿大渥太华"),
    (r"\bMEX\b|Mexico\s*City|墨西哥城", "墨西哥墨西哥城"),
    (r"\bCUN\b|Cancun|坎昆", "墨西哥坎昆"),
    (r"\bGRU\b|Sao\s*Paulo|圣保罗", "巴西圣保罗"),
    (r"\bGIG\b|Rio\s*de\s*Janeiro|里约", "巴西里约热内卢"),
    (r"\bBSB\b|Brasilia|巴西利亚", "巴西巴西利亚"),
    (r"\bEZE\b|Buenos\s*Aires|布宜诺斯艾利斯", "阿根廷布宜诺斯艾利斯"),
    (r"\bSCL\b|Santiago|圣地亚哥", "智利圣地亚哥"),
    (r"\bLIM\b|Lima|利马", "秘鲁利马"),
    (r"\bBOG\b|Bogota|波哥大", "哥伦比亚波哥大"),
    (r"\bMDE\b|Medellin|麦德林", "哥伦比亚麦德林"),
    (r"\bUIO\b|Quito|基多", "厄瓜多尔基多"),
    (r"\bCCS\b|Caracas|加拉加斯", "委内瑞拉加拉加斯"),
    (r"\bSYD\b|Sydney|悉尼", "澳大利亚悉尼"),
    (r"\bMEL\b|Melbourne|墨尔本", "澳大利亚墨尔本"),
    (r"\bBNE\b|Brisbane|布里斯班", "澳大利亚布里斯班"),
    (r"\bPER\b|Perth|珀斯", "澳大利亚珀斯"),
    (r"\bADL\b|Adelaide|阿德莱德", "澳大利亚阿德莱德"),
    (r"\bAKL\b|Auckland|奥克兰", "新西兰奥克兰"),
    (r"\bWLG\b|Wellington|惠灵顿", "新西兰惠灵顿"),
    (r"\bCHC\b|Christchurch|基督城", "新西兰基督城"),
    (r"\bCAI\b|Cairo|开罗", "埃及开罗"),
    (r"\bJNB\b|Johannesburg|约翰内斯堡", "南非约翰内斯堡"),
    (r"\bCPT\b|Cape\s*Town|开普敦", "南非开普敦"),
    (r"\bDUR\b|Durban|德班", "南非德班"),
    (r"\bLOS\b|Lagos|拉各斯", "尼日利亚拉各斯"),
    (r"\bABV\b|Abuja|阿布贾", "尼日利亚阿布贾"),
    (r"\bNBO\b|Nairobi|内罗毕", "肯尼亚内罗毕"),
    (r"\bADD\b|Addis\s*Ababa|亚的斯亚贝巴", "埃塞俄比亚亚的斯亚贝巴"),
    (r"\bCMN\b|Casablanca|卡萨布兰卡", "摩洛哥卡萨布兰卡"),
    (r"\bTUN\b|Tunis|突尼斯", "突尼斯"),
    (r"\bALG\b|Algiers|阿尔及尔", "阿尔及利亚阿尔及尔"),
    (r"\bJP\b|日本", "日本"),
    (r"\bHK\b|香港", "中国香港"),
    (r"\bTW\b|台湾", "中国台湾"),
    (r"\bSG\b|新加坡", "新加坡"),
    (r"\bUS\b|美国", "美国"),
    (r"\bUK\b|英国", "英国"),
    (r"\bDE\b|德国", "德国"),
    (r"\bNL\b|荷兰", "荷兰"),
    (r"\bFR\b|法国", "法国"),
    (r"\bAU\b|澳大利亚", "澳大利亚"),
    (r"\bNZ\b|新西兰", "新西兰"),
    (r"\bKR\b|韩国", "韩国"),
    (r"\bTH\b|泰国", "泰国"),
    (r"\bMY\b|马来西亚", "马来西亚"),
    (r"\bID\b|印度尼西亚", "印度尼西亚"),
    (r"\bPH\b|菲律宾", "菲律宾"),
    (r"\bVN\b|越南", "越南"),
    (r"\bIN\b|印度", "印度"),
    (r"\bCA\b|加拿大", "加拿大"),
    (r"\bBR\b|巴西", "巴西"),
    (r"\bMX\b|墨西哥", "墨西哥"),
    (r"\bRU\b|俄罗斯", "俄罗斯"),
    (r"\bTR\b|土耳其", "土耳其"),
    (r"\bAE\b|阿联酋", "阿联酋"),
    (r"\bSA\b|沙特", "沙特阿拉伯"),
    (r"\bIT\b|意大利", "意大利"),
    (r"\bES\b|西班牙", "西班牙"),
    (r"\bCH\b|瑞士", "瑞士"),
    (r"\bSE\b|瑞典", "瑞典"),
    (r"\bNO\b|挪威", "挪威"),
    (r"\bDK\b|丹麦", "丹麦"),
    (r"\bFI\b|芬兰", "芬兰"),
    (r"\bPL\b|波兰", "波兰"),
    (r"\bAT\b|奥地利", "奥地利"),
    (r"\bBE\b|比利时", "比利时"),
    (r"\bPT\b|葡萄牙", "葡萄牙"),
    (r"\bIE\b|爱尔兰", "爱尔兰"),
    (r"\bGR\b|希腊", "希腊"),
    (r"\bCZ\b|捷克", "捷克"),
    (r"\bHU\b|匈牙利", "匈牙利"),
    (r"\bRO\b|罗马尼亚", "罗马尼亚"),
    (r"\bUA\b|乌克兰", "乌克兰"),
    (r"\bIL\b|以色列", "以色列"),
    (r"\bEG\b|埃及", "埃及"),
    (r"\bZA\b|南非", "南非"),
]


def parse_speed(note: str) -> float:
    m = SPEED_RE.search(note or "")
    if not m:
        return 0.0
    val = float(m.group(1))
    unit = m.group(2).lower()
    return val * UNIT_TO_MBS.get(unit, 1.0)


def parse_time(note: str):
    m = TIME_RE.search(note or "")
    if not m:
        return None
    s = m.group(1).replace(" ", "T")
    if not s.endswith("Z"):
        s += "Z"
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def detect_region_local(note: str) -> str:
    text = note or ""
    for pat, name in REGION_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            return name
    up = text.upper()
    if "IPV6" in up or "V6" in up:
        return "IPv6"
    if "IPV4" in up or "V4" in up:
        return "IPv4"
    return "未知地区"


def extract_ip(addr: str) -> str:
    a = addr.strip()
    if a.startswith("["):
        m = re.match(r"^\[([0-9a-fA-F:]+)\](?::\d+)?$", a)
        if m:
            return m.group(1)
        return a
    if a.count(":") == 1 and "." in a:
        return a.split(":")[0]
    return a


def is_ip_literal(host: str) -> bool:
    try:
        socket.inet_pton(socket.AF_INET, host)
        return True
    except OSError:
        pass
    try:
        socket.inet_pton(socket.AF_INET6, host)
        return True
    except OSError:
        return False


def resolve_host(host: str):
    if is_ip_literal(host):
        return host
    try:
        infos = socket.getaddrinfo(host, None)
        for family, _, _, _, sockaddr in infos:
            if family == socket.AF_INET:
                return sockaddr[0]
        for family, _, _, _, sockaddr in infos:
            if family == socket.AF_INET6:
                return sockaddr[0]
    except Exception:
        return None
    return None


def query_ip_api_batch(ips, lang="zh-CN"):
    result = {}
    if not ips:
        return result
    url = "http://ip-api.com/batch?lang=" + lang + "&fields=status,query,country,regionName,city"
    for i in range(0, len(ips), 100):
        batch = ips[i:i + 100]
        data = json.dumps(batch).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                arr = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"[WARN] ip-api batch failed: {e}")
            arr = []
        for item in arr:
            ip = item.get("query", "")
            if item.get("status") != "success":
                continue
            parts = []
            for key in ("country", "regionName", "city"):
                v = (item.get(key) or "").strip()
                if v and v not in parts:
                    parts.append(v)
            region = "".join(parts) if parts else "未知地区"
            result[ip] = region
        if i + 100 < len(ips):
            time.sleep(4.5)
    return result


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)


def main():
    now = datetime.now(timezone.utc)
    state = load_state()

    # 防重：外部 dispatch 时，若 30 分钟内已成功运行，则跳过（避免与 schedule 撞车）
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    last_success = state.get("_meta", {}).get("last_success")
    if event == "workflow_dispatch" and last_success:
        try:
            last_dt = datetime.fromisoformat(last_success)
            if (now - last_dt).total_seconds() < 1800:
                print(f"最近 30 分钟内已成功运行（{last_success}），跳过本次 dispatch")
                sys.exit(0)
        except Exception:
            pass

    candidates = {}

    for fname, weight in SOURCES:
        if not os.path.exists(fname):
            continue
        with open(fname, encoding="utf-8", errors="ignore") as f:
            for raw in f:
                line = raw.rstrip("\r\n").rstrip()
                if not line or line.startswith("#"):
                    continue
                if "#" in line:
                    addr, note = line.split("#", 1)
                else:
                    addr, note = line, ""
                addr = addr.strip()
                if not addr:
                    continue

                speed = parse_speed(note)
                t = parse_time(note)

                if t is None:
                    hist = state.get(addr)
                    if hist and abs(hist.get("speed", -1) - speed) < 1e-9:
                        t = datetime.fromisoformat(hist["ts"])
                    else:
                        t = now

                rec = {
                    "addr": addr,
                    "note": note,
                    "speed": speed,
                    "ts": t,
                    "source": fname,
                    "weight": weight,
                }

                prev = candidates.get(addr)
                if prev is None or (rec["ts"], rec["speed"], rec["weight"]) > (
                    prev["ts"],
                    prev["speed"],
                    prev["weight"],
                ):
                    candidates[addr] = rec

    unknown = []
    for addr, rec in candidates.items():
        cached = (state.get(addr) or {}).get("region", "")
        if cached and cached != "未知地区":
            rec["region"] = cached
            continue
        local = detect_region_local(rec["note"])
        if local not in ("未知地区", "IPv4", "IPv6"):
            rec["region"] = local
            continue
        host = extract_ip(addr)
        rec["_host"] = host
        unknown.append(rec)

    need_query = {}
    for rec in unknown:
        ip = resolve_host(rec["_host"])
        if ip:
            need_query.setdefault(ip, []).append(rec)
        else:
            rec["region"] = "未知地区"

    unique_ips = sorted(need_query.keys())
    online = query_ip_api_batch(unique_ips, lang="zh-CN")

    for ip, recs in need_query.items():
        region = online.get(ip, "未知地区")
        for rec in recs:
            rec["region"] = region

    for rec in unknown:
        if "region" not in rec:
            rec["region"] = "未知地区"

    # 失败不固化未知地区，下次重试；同时写入 _meta.last_success
    for addr, rec in candidates.items():
        old = state.get(addr, {})
        region = rec.get("region") or ""
        if region in ("", "未知地区"):
            region = old.get("region", "")
        state[addr] = {
            "speed": rec["speed"],
            "ts": rec["ts"].isoformat(),
            "note": rec["note"],
            "source": rec["source"],
            "count": old.get("count", 0) + 1,
            "region": region,
        }
    state["_meta"] = {"last_success": now.isoformat()}
    save_state(state)

    max_speed = max((r["speed"] for r in candidates.values()), default=1.0) or 1.0
    scored = []
    for r in candidates.values():
        age_h = max(0.0, (now - r["ts"]).total_seconds() / 3600.0)
        freshness = math.exp(-LAMBDA * age_h)
        speed_score = math.log1p(r["speed"]) / math.log1p(max_speed)
        score = speed_score * freshness * r["weight"]
        scored.append((score, r["speed"], -age_h, r))

    scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for _, _, _, r in scored:
            region = r.get("region") or "未知地区"
            speed_txt = f"{r['speed']:.2f}MB/s" if r["speed"] > 0 else "N/A"
            f.write(f"{r['addr']}#{region} | {speed_txt}\n")

    print(f"total={len(scored)}, max_speed={max_speed:.2f} MB/s, online_queried={len(unique_ips)}")
    for s, sp, neg_age, r in scored[:10]:
        print(f"{s:.4f}  {sp:8.2f}MB/s  age={-neg_age:6.2f}h  {r['addr']}#{r.get('region','未知地区')} | {sp:.2f}MB/s")


if __name__ == "__main__":
    main()
