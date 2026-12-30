"""Verified canonical institution alias registry for cross-school partner deduplication.

Consolidates:
1. Chinese-only partner entries (previously assigned legacy `inst-<12hex>` slugs)
   into their verified canonical English-slug institution entity (either merging
   with an existing English-slug peer or assigning a verified canonical English slug).
2. Verified cross-language / alternate-spelling duplicate pairs in the same country
   (e.g., Universitat Jaume I vs Jaume I University, Universität Konstanz vs
   University of Konstanz, SRM-2..7, ECE-2..3, etc.).

All historical slugs and `inst-<12hex>` IDs remain registered as aliases so requests
to legacy URLs return HTTP 301 to the single clean canonical path.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class CanonicalInstitutionAlias:
    country_slug: str
    canonical_slug: str
    school_name_en: str
    school_name_zh: str = ""
    aliases: tuple[str, ...] = ()


CANONICAL_INSTITUTION_ALIASES: tuple[CanonicalInstitutionAlias, ...] = (
    # --- Australia ---
    CanonicalInstitutionAlias(
        "australia",
        "macquarie-university",
        "Macquarie University",
        aliases=("馬奎里大學", "麥覺理大學", "inst-3713a5c5e40a"),
    ),
    CanonicalInstitutionAlias(
        "australia",
        "deakin-university",
        "Deakin University",
        aliases=("汀肯大學", "迪肯大學", "inst-aac069461c6c"),
    ),
    CanonicalInstitutionAlias(
        "australia",
        "the-university-of-adelaide",
        "The University of Adelaide",
        aliases=("阿德雷德大學", "阿得雷德大學", "university-of-adelaide", "inst-0eab59db1345"),
    ),
    CanonicalInstitutionAlias(
        "australia",
        "monash-university",
        "Monash University",
        "蒙納許大學",
        aliases=("蒙納許大學", "inst-b4e51301ac86"),
    ),
    # --- Austria ---
    CanonicalInstitutionAlias(
        "austria",
        "university-of-salzburg",
        "University of Salzburg",
        aliases=(
            "薩爾茲堡大學",
            "薩爾茨堡大學",
            "薩爾斯堡大學",
            "the-university-of-salzburg",
            "paris-lodron-university-of-salzburg",
            "Paris Lodron University of Salzburg",
        ),
    ),
    CanonicalInstitutionAlias(
        "austria",
        "mci-management-center-innsbruck",
        "MCI Management Center Innsbruck",
        aliases=(
            "mci-the-entrepreneurial-school",
            "the-mci-management-center-innsbruck",
            "MCI The Entrepreneurial School",
            "The MCI Management Center Innsbruck",
        ),
    ),
    CanonicalInstitutionAlias(
        "austria",
        "mozarteum-university-salzburg",
        "Mozarteum University Salzburg",
        aliases=("university-mozarteum-salzburg", "University Mozarteum Salzburg"),
    ),
    CanonicalInstitutionAlias(
        "austria",
        "university-of-applied-sciences-kufstein-tirol",
        "University of Applied Sciences Kufstein Tirol",
        aliases=(
            "university-of-applied-sciences-fachhochschule-kufstein-fh-tirol",
            "fachhochschule-kufstein-tirol-university-of-applied-sciences",
            "hochschule-kufstein-tirol-university-of-applied-sciences-kufstein",
            "university-of-applied-sciences-kufstein",
        ),
    ),
    # --- Brazil ---
    CanonicalInstitutionAlias(
        "brazil",
        "puc-rio",
        "Pontifical Catholic University of Rio de Janeiro",
        "里約熱內盧天主教大學",
        aliases=("里約熱內盧天主教大學", "inst-4a53eddb0579"),
    ),
    CanonicalInstitutionAlias(
        "brazil",
        "espm-brazil",
        "ESPM - Escola Superior de Propaganda e Marketing",
        "高等廣告與行銷學院",
        aliases=("高等廣告與行銷學院", "inst-ceef1ec3d3d3"),
    ),
    # --- Canada ---
    CanonicalInstitutionAlias(
        "canada",
        "simon-fraser-university",
        "Simon Fraser University",
        aliases=("西門菲沙大學", "西蒙菲莎大學", "inst-6e89371ce675"),
    ),
    CanonicalInstitutionAlias(
        "canada",
        "queen-s-university-at-kingston",
        "Queen's University at Kingston",
        aliases=("女王大學", "皇后大學", "inst-70b7b3bfd384"),
    ),
    CanonicalInstitutionAlias(
        "canada",
        "the-university-of-british-columbia",
        "The University of British Columbia",
        aliases=(
            "加拿大英屬哥倫比亞大學(卑詩大學)",
            "加拿大英屬哥倫比亞大學（卑詩大學）",
            "英屬哥倫比亞大學",
            "inst-ecab64acdad4",
        ),
    ),
    CanonicalInstitutionAlias(
        "canada",
        "laurentian-university",
        "Laurentian University",
        "勞倫森大學",
        aliases=("勞倫森大學", "inst-5f56f64e52d0"),
    ),
    # --- Colombia ---
    CanonicalInstitutionAlias(
        "colombia",
        "universidad-de-los-andes",
        "Universidad de los Andes",
        "哥倫比亞安地斯大學",
        aliases=("安地斯大學", "哥倫比亞安地斯大學", "inst-a6e14e293a06"),
    ),
    # --- Czechia ---
    CanonicalInstitutionAlias(
        "czechia",
        "palacky-university-in-olomouc",
        "Palacky University in Olomouc",
        aliases=("palacky-university-in-olomouci", "palacky-university"),
    ),
    CanonicalInstitutionAlias(
        "czechia",
        "vsb-technical-university-of-ostrava",
        "VSB - Technical University of Ostrava",
        aliases=("technical-university-of-ostrava-vsb-tuo",),
    ),
    # --- Finland ---
    CanonicalInstitutionAlias(
        "finland",
        "laurea-university-of-applied-sciences",
        "Laurea University of Applied Sciences",
        aliases=("拉瑞爾應用科技大學", "拉瑞爾科技應用大學", "inst-0e379a2d75ec"),
    ),
    # --- France ---
    CanonicalInstitutionAlias(
        "france",
        "universite-paris-ouest-nanterre-ladefense",
        "Université Paris Nanterre",
        aliases=("巴黎西大學農泰爾拉德芳斯(巴黎第十大學)", "巴黎西大學農泰爾拉德芳斯（巴黎第十大學）", "inst-55ea5fa2f4f7"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "universite-grenoble-alpes-uga",
        "Université Grenoble Alpes (UGA)",
        aliases=("科諾伯勒阿爾卑斯大學", "科諾伯勒大學", "universite-grenoble-alpes", "inst-5a77c8bd6db4"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "universite-sorbonne-paris-nord",
        "Université Sorbonne Paris Nord",
        aliases=("巴黎第十三大學(北巴黎大學)", "巴黎第十三大學（北巴黎大學）", "inst-7f82cfd65dd3"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "universite-jean-moulin-lyon3",
        "Université Jean Moulin Lyon 3",
        aliases=("尚慕蘭里昂第三大學", "里昂第三大學", "inst-af2ea0cc1d3a"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "epf-graduate-school-of-engineering",
        "EPF Graduate School of Engineering",
        "法國女性高等綜合理工學院",
        aliases=(
            "女性高等綜合理工學院",
            "法國女性高等綜合理工學院",
            "epf-epf-ecole-d-ingenieurs",
            "epf",
            "epf-2",
            "EPF École d'ingénieurs",
            "EPF Ecole d'ingenieurs",
            "inst-bc48f8882e29",
        ),
    ),
    CanonicalInstitutionAlias(
        "france",
        "sorbonne-universite",
        "Sorbonne Université",
        aliases=(
            "索邦大學(原皮耶及瑪麗居禮大學 )",
            "索邦大學（原皮耶及瑪麗居禮大學 )",
            "索邦大學(原皮耶及瑪麗居禮大學)",
            "sorbonne-university-universite-pierre-et-curie",
            "inst-defb3617fe07",
        ),
    ),
    CanonicalInstitutionAlias(
        "france",
        "agro-paristech",
        "AgroParisTech",
        aliases=("巴黎高等農業學院", "巴黎國立農學院", "agroparistech", "inst-ede1611390c3"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "university-of-rennes-1",
        "University of Rennes 1",
        aliases=("雷恩第一大學(原翰尼第一大學)", "雷恩第一大學（原翰尼第一大學）", "inst-332cdd725db0"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "universite-paris-saclay-centralesupelec",
        "Université Paris-Saclay (CentraleSupélec)",
        aliases=("巴黎中央理工學院-電力高等學院", "中央理工-高等電力學院", "inst-60ebfd9ce158"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "universite-paris-saclay",
        "Université Paris-Saclay",
        aliases=("university-of-paris-saclay", "paris-saclay-university"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "ecole-normale-superieure-psl",
        "École Normale Supérieure - PSL",
        "巴黎高等師範學院",
        aliases=("巴黎高等師範學院", "inst-79852560dbbf"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "ens-paris-saclay",
        "École Normale Supérieure Paris-Saclay",
        "巴黎薩克雷高等師範學校",
        aliases=("巴黎薩克雷高等師範學校", "inst-df57c2a43c91"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "mines-paris-psl",
        "Mines Paris - PSL",
        "巴黎高等礦業學院",
        aliases=("巴黎高等礦業學院", "inst-f993beaf86c5"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "ece-engineering-school",
        "ECE Engineering School",
        "巴黎高等工程師學院",
        aliases=(
            "ece",
            "ece-2",
            "ece-3",
            "ece-ecole-d-ingenieurs",
            "ece-paris-lyon-ecole-d-ingenieurs",
        ),
    ),
    CanonicalInstitutionAlias(
        "france",
        "edc-paris-business-school",
        "EDC Paris Business School",
        "EDC 巴黎商學院",
        aliases=("edc", "edc-2", "edc-business-school"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "icd-business-school",
        "ICD Business School",
        "ICD 國際商學院",
        aliases=("icd", "icd-2", "institut-international-du-commerce-et-du-developpement-icd-business-school"),
    ),
    CanonicalInstitutionAlias(
        "france",
        "universite-paris-viii",
        "Université Paris VIII (Vincennes-Saint-Denis)",
        aliases=("university-of-paris-8-vincennes-saint-denis",),
    ),
    # --- Germany ---
    CanonicalInstitutionAlias(
        "germany",
        "ruhr-universitat-bochum",
        "Ruhr-Universität Bochum",
        aliases=("魯耳波洪大學", "魯爾大學", "ruhr-universitaet-bochum", "inst-84ff7c2efeb2"),
    ),
    CanonicalInstitutionAlias(
        "germany",
        "rwth-aachen-university",
        "RWTH Aachen University",
        aliases=("亞亨工業大學", "亞琛工業大學", "inst-932592a0be14"),
    ),
    CanonicalInstitutionAlias(
        "germany",
        "friedrich-alexander-universitat-erlangen-nurnberg-fau",
        "Friedrich-Alexander-Universität Erlangen-Nürnberg (FAU)",
        aliases=("艾朗根紐倫堡大學", "inst-dd92b0fec0dc"),
    ),
    # --- Greece ---
    CanonicalInstitutionAlias(
        "greece",
        "national-and-kapodistrian-university-of-athens",
        "National and Kapodistrian University of Athens",
        "雅典大學",
        aliases=("雅典大學", "inst-536afbdb1ac1"),
    ),
    # --- Hungary ---
    CanonicalInstitutionAlias(
        "hungary",
        "corvinus-university-budapest",
        "Corvinus University of Budapest",
        aliases=("布達佩斯考文紐斯大學", "科維努斯布達佩斯大學", "inst-c2719c3c1b00"),
    ),
    # --- India ---
    CanonicalInstitutionAlias(
        "india",
        "indian-institute-of-technology-hyderabad-iith",
        "Indian Institute of Technology Hyderabad (IITH)",
        aliases=("印度理工學院海得拉巴分校", "印度理工學院海得拉巴校區", "inst-2c830e8a71f4"),
    ),
    CanonicalInstitutionAlias(
        "india",
        "karunya-institute-of-technology-and-sciences",
        "Karunya Institute of Technology and Sciences",
        aliases=("卡倫亞技術與科學研究所", "卡魯尼亞理工學院", "inst-871fc81d7ce6"),
    ),
    CanonicalInstitutionAlias(
        "india",
        "bennett-university",
        "Bennett University",
        "貝內特大學",
        aliases=("貝內特大學", "inst-cef7f233fbbd"),
    ),
    CanonicalInstitutionAlias(
        "india",
        "anurag-university",
        "Anurag University",
        "阿努拉格大學",
        aliases=("阿努拉格大學", "inst-f037050140f7"),
    ),
    CanonicalInstitutionAlias(
        "india",
        "srm-institute-of-science-and-technology",
        "SRM Institute of Science and Technology",
        "SRM 科學技術學院",
        aliases=("srm", "srm-2", "srm-3", "srm-4", "srm-5", "srm-6", "srm-7", "srm-university"),
    ),
    CanonicalInstitutionAlias(
        "india",
        "srm-university-ap",
        "SRM University AP",
        aliases=("srm-ap", "srm-srm-university-andhra-pradesh"),
    ),
    CanonicalInstitutionAlias(
        "india",
        "o-p-jindal-global-university",
        "O.P. Jindal Global University",
        aliases=("o-p-jindal-global-university-2",),
    ),
    CanonicalInstitutionAlias(
        "india",
        "vel-tech-dr-rr-dr-sr-technical-university",
        "Vel Tech Rangarajan Dr. Sagunthala R&D Institute of Science and Technology",
        aliases=("vel-tech-dr-pr-dr-sr-technical-university", "vel-tech-dr-rr-dr-sr"),
    ),
    # --- Indonesia ---
    CanonicalInstitutionAlias(
        "indonesia",
        "universitas-brawijaya",
        "Universitas Brawijaya",
        aliases=("university-of-brawijaya",),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "universitas-jenderal-soedirman",
        "Universitas Jenderal Soedirman",
        aliases=("jenderal-soedirman-university",),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "universitas-sriwijaya",
        "Universitas Sriwijaya",
        aliases=("sriwijaya-university",),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "universitas-tanjungpura",
        "Universitas Tanjungpura",
        aliases=("tanjungpura-university",),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "universitas-pendidikan-ganesha",
        "Universitas Pendidikan Ganesha",
        aliases=("ganesha-university-of-education",),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "universitas-negeri-malang",
        "Universitas Negeri Malang",
        aliases=("university-negeri-malang-unm", "state-university-of-malang-universitas-negeri-malang"),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "nommensen-hkbp-university",
        "Nommensen HKBP University",
        aliases=("hkbp", "hkbp-hkbp-nommensen-university", "university-of-hkbp-nommensen"),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "ipb-university",
        "IPB University",
        aliases=("ipb-university-bogor-agricultural-university",),
    ),
    CanonicalInstitutionAlias(
        "indonesia",
        "universitas-muhammadiyah-prof-dr-hamka",
        "Universitas Muhammadiyah Prof. Dr. HAMKA",
        aliases=("universitas-muhammadiyah-pro-f-dr-hamka", "universitas-muhammadiyah-prof-dr-hamka-uhamka"),
    ),
    # --- Israel ---
    CanonicalInstitutionAlias(
        "israel",
        "hebrew-university-of-jerusalem",
        "The Hebrew University of Jerusalem",
        "耶路撒冷希伯來大學",
        aliases=("耶路撒冷希伯來大學", "inst-50402454461a"),
    ),
    CanonicalInstitutionAlias(
        "israel",
        "tel-aviv-university",
        "Tel Aviv University",
        "臺拉維夫大學",
        aliases=("臺拉維夫大學", "台拉維夫大學", "inst-b343074724e0"),
    ),
    # --- Italy ---
    CanonicalInstitutionAlias(
        "italy",
        "university-of-bologna",
        "University of Bologna",
        aliases=("波隆納大學", "波隆那大學", "inst-e833f8053fa4"),
    ),
    CanonicalInstitutionAlias(
        "italy",
        "luiss-university",
        "Luiss University",
        aliases=("luiss",),
    ),
    CanonicalInstitutionAlias(
        "italy",
        "roma-tre-university",
        "Roma Tre University",
        aliases=("the-rector-of-roma-tre-university",),
    ),
    # --- Japan ---
    CanonicalInstitutionAlias(
        "japan",
        "university-of-shizuoka",
        "University of Shizuoka",
        "靜岡縣立大學",
        aliases=("靜岡縣立大學", "inst-09148437ba7e"),
    ),
    CanonicalInstitutionAlias(
        "japan",
        "shinshu-university-school-of-economics-and-law",
        "Shinshu University School of Economics and Law",
        "信州大學經法學部",
        aliases=("日本信州大學經法學部", "信州大學經法學部", "inst-04fef07966de"),
    ),
    CanonicalInstitutionAlias(
        "japan",
        "osaka-university-school-of-law",
        "Osaka University School of Law",
        "大阪大學法學部暨法學研究科",
        aliases=("大阪大學法學研究科、法學部、大學院高等司法研究科暨大學院國際公共政策研究科", "inst-827f165f2ecd"),
    ),
    # --- Kosovo ---
    CanonicalInstitutionAlias(
        "kosovo",
        "university-of-prishtina",
        "University of Prishtina",
        aliases=("普里斯汀納大學", "普里斯提納大學", "inst-908c7c7c12c0"),
    ),
    # --- Lithuania ---
    CanonicalInstitutionAlias(
        "lithuania",
        "ism-university-of-management-and-economics",
        "ISM University of Management and Economics",
        "ISM 管理與經濟大學",
        aliases=("ism", "ism-2"),
    ),
    # --- Luxembourg ---
    CanonicalInstitutionAlias(
        "luxembourg",
        "university-of-luxembourg",
        "University of Luxembourg",
        "盧森堡大學",
        aliases=("盧森堡大學", "inst-a89181ca4fdb"),
    ),
    # --- Mainland China ---
    CanonicalInstitutionAlias(
        "mainland-china",
        "shanghai-university-of-finance-and-economics",
        "Shanghai University of Finance and Economics",
        "上海財經大學",
        aliases=(
            "上海財經大學",
            "shanghai-university-of-fiance-and-economics",
            "Shanghai University of Fiance and Economics",
            "Shanghai University of Finance & Economics",
        ),
    ),
    CanonicalInstitutionAlias(
        "mainland-china",
        "shanghai-lixin-university-of-accounting-and-finance",
        "Shanghai Lixin University of Accounting and Finance",
        aliases=("上海立信會計金融學院", "上海立信會計學院", "inst-651d709bcce0"),
    ),
    CanonicalInstitutionAlias(
        "mainland-china",
        "east-china-university-of-technology",
        "East China University of Technology",
        "東華理工大學",
        aliases=("東華理工大學", "inst-bf773016ffcc"),
    ),
    # --- Malaysia ---
    CanonicalInstitutionAlias(
        "malaysia",
        "ucsi-university",
        "UCSI University",
        aliases=("ucsi",),
    ),
    # --- Morocco ---
    CanonicalInstitutionAlias(
        "morocco",
        "esca-ecole-de-management",
        "ESCA École de Management",
        "卡薩布蘭卡管理學院",
        aliases=("卡薩布蘭卡管理學院", "inst-bfc433220bea"),
    ),
    # --- Netherlands ---
    CanonicalInstitutionAlias(
        "netherlands",
        "utrecht-university",
        "Utrecht University",
        aliases=("烏特列茲大學", "烏特列支大學", "inst-1ee055f953fe"),
    ),
    CanonicalInstitutionAlias(
        "netherlands",
        "radboud-university",
        "Radboud University",
        aliases=("奈梅亨大學", "拉德堡德大學", "inst-85c5038a46dc"),
    ),
    CanonicalInstitutionAlias(
        "netherlands",
        "vrije-universiteit-amsterdam",
        "Vrije Universiteit Amsterdam",
        "阿姆斯特丹自由大學",
        aliases=("阿姆斯特丹自由大學", "inst-0e2802f72c1e"),
    ),
    CanonicalInstitutionAlias(
        "netherlands",
        "hanze-university-of-applied-sciences-groningen",
        "Hanze University of Applied Sciences Groningen",
        aliases=(
            "hanze-university-of-applied-science-groningen",
            "hanze-university-groningen-of-applied-sciences",
        ),
    ),
    # --- Norway ---
    CanonicalInstitutionAlias(
        "norway",
        "university-of-oslo-criminology-and-sociology-of-law",
        "University of Oslo (Department of Criminology and Sociology of Law)",
        "奧斯陸大學（犯罪學與社會學法系）",
        aliases=("奧斯陸大學(犯罪學與社會學法系)", "奧斯陸大學（犯罪學與社會學法系）", "inst-cae9b41d3157"),
    ),
    # --- Philippines ---
    CanonicalInstitutionAlias(
        "philippines",
        "university-of-santo-tomas",
        "University of Santo Tomas",
        aliases=("pontifical-and-royal-university-of-santo-tomas",),
    ),
    CanonicalInstitutionAlias(
        "philippines",
        "lyceum-of-the-philippines-university",
        "Lyceum of the Philippines University",
        aliases=("lyceum-of-the-philippines",),
    ),
    # --- Poland ---
    CanonicalInstitutionAlias(
        "poland",
        "gdansk-university-of-technology",
        "Gdańsk University of Technology",
        "格但斯克科技大學",
        aliases=("格但斯克科技大學", "inst-22e44789a40b"),
    ),
    CanonicalInstitutionAlias(
        "poland",
        "adam-mickiewicz-university-poznan",
        "Adam Mickiewicz University, Poznań",
        aliases=("adam-mickiewicz-university",),
    ),
    CanonicalInstitutionAlias(
        "poland",
        "nicolaus-copernicus-university-in-torun",
        "Nicolaus Copernicus University in Toruń",
        aliases=("nicolaus-copernicus-university",),
    ),
    # --- Portugal ---
    CanonicalInstitutionAlias(
        "portugal",
        "university-of-porto",
        "University of Porto",
        "波爾圖大學",
        aliases=("波爾圖大學", "inst-45e4d1f42d7f"),
    ),
    # --- Romania ---
    CanonicalInstitutionAlias(
        "romania",
        "west-university-of-timisoara",
        "West University of Timisoara",
        aliases=("蒂米什拉西部大學", "提米索拉西部大學", "inst-c64a8a91a0c1"),
    ),
    CanonicalInstitutionAlias(
        "romania",
        "ovidius-university-of-constanta",
        "Ovidius University of Constanța",
        "奧維第烏斯大學",
        aliases=("奧維第烏斯大學", "inst-19dd18cfbec3"),
    ),
    CanonicalInstitutionAlias(
        "romania",
        "babes-bolyai-university",
        "Babeș-Bolyai University",
        aliases=("babe-bolyai-university",),
    ),
    # --- South Africa ---
    CanonicalInstitutionAlias(
        "south-africa",
        "university-of-cape-town",
        "University of Cape Town",
        "開普敦大學",
        aliases=("開普敦大學", "inst-6de63389199f"),
    ),
    CanonicalInstitutionAlias(
        "south-africa",
        "stellenbosch-university",
        "Stellenbosch University",
        "斯泰倫博斯大學",
        aliases=("斯泰倫博斯大學", "inst-81155c0bb5cf"),
    ),
    # --- South Korea ---
    CanonicalInstitutionAlias(
        "south-korea",
        "sunchon-national-university",
        "Sunchon National University",
        aliases=("順天國立大學", "國立順天大學", "inst-1b9026719382"),
    ),
    CanonicalInstitutionAlias(
        "south-korea",
        "pusan-national-university",
        "Pusan National University",
        aliases=("國立釜山大學", "釜山大學", "inst-e85e60fd1a43"),
    ),
    CanonicalInstitutionAlias(
        "south-korea",
        "sookmyung-women-s-university",
        "Sookmyung Women's University",
        aliases=("sookmyung-woman-s-university",),
    ),
    # --- Spain ---
    CanonicalInstitutionAlias(
        "spain",
        "universidad-politecnica-de-madrid-upm",
        "Universidad Politécnica de Madrid (UPM)",
        aliases=("馬德里技術大學", "馬德里理工大學", "inst-6ff57de801b4"),
    ),
    CanonicalInstitutionAlias(
        "spain",
        "universidad-de-santiago-de-compostela",
        "Universidad de Santiago de Compostela",
        aliases=("聖地牙哥.孔波斯特拉大學", "聖地牙哥德孔波斯特拉大學", "inst-10336c2f42d7"),
    ),
    CanonicalInstitutionAlias(
        "spain",
        "jaume-i-university",
        "Jaume I University",
        aliases=("universitat-jaume-i", "海梅一世大學", "漢姆一世大學"),
    ),
    CanonicalInstitutionAlias(
        "spain",
        "universitat-pompeu-fabra",
        "Universitat Pompeu Fabra",
        aliases=("pompeu-fabra-university",),
    ),
    CanonicalInstitutionAlias(
        "spain",
        "universidad-de-valladolid",
        "Universidad de Valladolid",
        aliases=("university-of-valladolid",),
    ),
    CanonicalInstitutionAlias(
        "spain",
        "public-university-of-navarre",
        "Public University of Navarre",
        aliases=("universidad-publica-de-navarra",),
    ),
    CanonicalInstitutionAlias(
        "spain",
        "university-of-cordoba",
        "University of Córdoba",
        aliases=("university-of-cordova",),
    ),
    # --- Switzerland ---
    CanonicalInstitutionAlias(
        "switzerland",
        "eastern-switzerland-university-of-applied-sciences",
        "Eastern Switzerland University of Applied Sciences",
        aliases=("東部應用科技大學", "東瑞士應用科學大學", "inst-c658e80eeb02"),
    ),
    CanonicalInstitutionAlias(
        "switzerland",
        "university-of-st-gallen",
        "University of St. Gallen",
        "聖加倫大學",
        aliases=("聖加倫大學", "inst-2e515bc8d00a"),
    ),
    CanonicalInstitutionAlias(
        "switzerland",
        "swiss-education-group",
        "Swiss Education Group",
        aliases=("seg",),
    ),
    # --- Thailand ---
    CanonicalInstitutionAlias(
        "thailand",
        "king-mongkut-s-university-of-technology-thonburi-kmutt",
        "King Mongkut's University of Technology Thonburi (KMUTT)",
        aliases=("kmutt",),
    ),
    # --- Turkey ---
    CanonicalInstitutionAlias(
        "turkey",
        "altinbas-university",
        "Altınbaş University",
        aliases=("阿提巴斯大學", "阿爾滕巴斯大學", "阿爾滕巴什大學", "altinba-university", "alt-nbas-universitesi", "inst-72f81a47170e"),
    ),
    CanonicalInstitutionAlias(
        "turkey",
        "sabanci-university",
        "Sabanci University",
        aliases=("薩邦哲大學", "薩班哲大學", "inst-9ba114bc0c0f"),
    ),
    CanonicalInstitutionAlias(
        "turkey",
        "eskisehir-technical-university",
        "Eskişehir Technical University",
        "埃斯基謝希爾技術大學",
        aliases=("埃斯基謝希爾技術大學", "inst-0d6088ecf805"),
    ),
    CanonicalInstitutionAlias(
        "turkey",
        "ted-university",
        "TED University",
        aliases=("ted",),
    ),
    CanonicalInstitutionAlias(
        "turkey",
        "cukurova-university",
        "Çukurova University",
        aliases=("ukurova-university",),
    ),
    CanonicalInstitutionAlias(
        "turkey",
        "ozyegin-university",
        "Özyeğin University",
        aliases=("zyegin-university",),
    ),
    CanonicalInstitutionAlias(
        "turkey",
        "social-sciences-university-of-ankara",
        "Social Sciences University of Ankara",
        aliases=("ankara-social-science-university",),
    ),
    # --- United Kingdom ---
    CanonicalInstitutionAlias(
        "united-kingdom",
        "university-of-southampton",
        "University of Southampton",
        aliases=("南安普頓大學", "南安普敦大學", "inst-5eb804fbe7dc"),
    ),
    CanonicalInstitutionAlias(
        "united-kingdom",
        "university-of-east-anglia",
        "University of East Anglia",
        aliases=("東安格利亞大學", "東英吉利大學", "inst-d1371978767c"),
    ),
    CanonicalInstitutionAlias(
        "united-kingdom",
        "university-of-sussex",
        "University of Sussex",
        aliases=("薩塞克斯大學", "薩賽克斯大學", "inst-e282cc9dc27d"),
    ),
    CanonicalInstitutionAlias(
        "united-kingdom",
        "university-of-kent",
        "University of Kent",
        "肯特大學",
        aliases=("肯特大學", "inst-3446d4735a3a"),
    ),
    CanonicalInstitutionAlias(
        "united-kingdom",
        "queen-mary-university-of-london",
        "Queen Mary University of London",
        "倫敦大學瑪麗王后學院",
        aliases=("倫敦大學瑪麗王后學院", "inst-f22134a23889"),
    ),
    CanonicalInstitutionAlias(
        "united-kingdom",
        "brunel-university-london",
        "Brunel University London",
        aliases=("brunel-university-of-london",),
    ),
    # --- United States ---
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-hawai-i-at-manoa",
        "University of Hawai'i at Manoa",
        aliases=("夏威夷大學瑪諾亞分校", "馬諾亞夏威夷大學", "inst-3f686b9911c2"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-oklahoma",
        "University of Oklahoma",
        aliases=("奧克拉荷瑪大學", "奧克拉荷馬大學", "inst-50f91ef97eb2"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-hawai-i-at-hilo",
        "University of Hawai'i at Hilo",
        aliases=("夏威夷大學希羅分校", "夏威夷大學希羅校區", "inst-79909a7ffe5b"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-north-carolina-at-chapel-hill",
        "University of North Carolina at Chapel Hill",
        aliases=("北卡羅來納大學教堂山分校", "北卡羅萊納大學教堂山分校", "inst-af3dc191bf65"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "rutgers-the-state-university-of-new-jersey",
        "Rutgers, The State University of New Jersey",
        aliases=("新澤西州立羅格斯大學", "羅格斯大學", "inst-b243ac8bee9c"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "oregon-state-university",
        "Oregon State University",
        aliases=("奧瑞岡州立大學", "奧勒岡州立大學", "inst-b4c494146005"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-northern-iowa",
        "University of Northern Iowa",
        "北愛荷華大學",
        aliases=("北愛荷華大學", "inst-0ba49aa090b4"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "california-state-university-system",
        "California State University System",
        "加州州立大學系統",
        aliases=("加州州立大學", "inst-3c2bc8392311"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "northwestern-university",
        "Northwestern University",
        "西北大學",
        aliases=("西北大學", "inst-5a027a5266ad"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-missouri-college-of-arts-and-science",
        "University of Missouri College of Arts and Science",
        "密蘇里大學藝術與科學學院",
        aliases=("密蘇里大學藝術與科學學院", "inst-688b80655200"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-at-albany-suny",
        "University at Albany, SUNY",
        "紐約州立大學阿爾伯尼分校",
        aliases=("紐約州立大學阿爾伯尼分校", "inst-973ee80c036c"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-california-uceap",
        "University of California (UCEAP)",
        "加州大學系統",
        aliases=("加州大學", "inst-aa5e77fdbd9e"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "montana-state-university",
        "Montana State University",
        "蒙大拿州立大學",
        aliases=("蒙大拿州立大學", "inst-ee323714290c"),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "kutztown-university-of-pennsylvania",
        "Kutztown University of Pennsylvania",
        aliases=("kutztown-university",),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "university-of-illinois-at-urbana-champaign",
        "University of Illinois at Urbana-Champaign",
        aliases=("university-of-illinois-urbana-champaign-campus",),
    ),
    CanonicalInstitutionAlias(
        "united-states",
        "the-state-university-of-new-york-at-stony-brook",
        "The State University of New York at Stony Brook",
        aliases=("the-state-university-of-new-york-university-stony-brook",),
    ),
    # --- Vietnam ---
    CanonicalInstitutionAlias(
        "vietnam",
        "fpt-university",
        "FPT University",
        aliases=("fpt",),
    ),
    CanonicalInstitutionAlias(
        "vietnam",
        "can-tho-university-school-of-economics",
        "Can Tho University School of Economics",
        "芹苴大學經濟學院",
        aliases=("芹苴大學-經濟學院", "芹苴大學經濟學院", "inst-e7d9dfbe6c7c"),
    ),
)


def _alias_probe_key(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value or "")).strip()
    cleaned = re.sub(r"\s*\([^()]*(?:交換學生計畫|訪問學生計畫)[^()]*\)\s*$", "", cleaned).strip()
    return cleaned.lower()


_ALIAS_LOOKUP_BY_COUNTRY: dict[tuple[str, str], CanonicalInstitutionAlias] = {}
for _entry in CANONICAL_INSTITUTION_ALIASES:
    _keys = {
        _entry.canonical_slug.lower(),
        _alias_probe_key(_entry.school_name_en),
        *(_alias_probe_key(a) for a in _entry.aliases if a),
    }
    if _entry.school_name_zh:
        _keys.add(_alias_probe_key(_entry.school_name_zh))
    for _k in _keys:
        if _k:
            _ALIAS_LOOKUP_BY_COUNTRY[(_entry.country_slug, _k)] = _entry


def match_canonical_alias(
    country_slug: str,
    raw_name: str,
    *,
    zh: str = "",
    en: str = "",
    en_slug: str = "",
    legacy_slug: str = "",
    legacy_partner_id: str = "",
) -> CanonicalInstitutionAlias | None:
    """Return a verified CanonicalInstitutionAlias if any exact normalized probe matches."""
    probes = [
        _alias_probe_key(raw_name),
        _alias_probe_key(zh),
        _alias_probe_key(en),
        en_slug.lower() if en_slug else "",
        legacy_slug.lower() if legacy_slug else "",
        f"inst-{legacy_partner_id[:12]}" if legacy_partner_id else "",
    ]
    for probe in probes:
        if probe:
            hit = _ALIAS_LOOKUP_BY_COUNTRY.get((country_slug, probe))
            if hit is not None:
                return hit
    return None
