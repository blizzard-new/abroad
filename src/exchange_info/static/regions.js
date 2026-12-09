/* Which part of the world each country is in, so a student can look for "東歐" or "Europe" and not only for one country.
   DOM-free: the school list uses it for the region filter, the grouped country list and the search words. */
(function (root) {
  "use strict";

  // [Chinese name, English name, ...other words a student might type]
  const COUNTRIES = {
    "east-asia": [
      ["台灣", "Taiwan", "臺灣", "中華民國"],
      ["大陸地區", "China", "中國", "中國大陸", "中国", "大陸", "中華人民共和國", "mainland", "mainland china", "prc"],
      ["香港", "Hong Kong", "香港特別行政區", "hk"], ["澳門", "Macau", "Macao", "澳門特別行政區"], ["日本", "Japan"],
      ["韓國", "South Korea", "Korea", "南韓", "大韓民國"], ["蒙古", "Mongolia"],
    ],
    "southeast-asia": [
      ["越南", "Vietnam", "Viet Nam"], ["泰國", "Thailand"], ["印尼", "Indonesia", "印度尼西亞"], ["菲律賓", "Philippines"], ["馬來西亞", "Malaysia", "大馬"],
      ["新加坡", "Singapore", "星國"], ["柬埔寨", "Cambodia"], ["緬甸", "Myanmar", "Burma"], ["寮國", "Laos"], ["汶萊", "Brunei"],
    ],
    "south-asia": [["印度", "India"], ["孟加拉", "Bangladesh", "孟加拉國"], ["斯里蘭卡", "Sri Lanka"], ["尼泊爾", "Nepal"], ["巴基斯坦", "Pakistan"]],
    "west-asia": [
      ["哈薩克", "Kazakhstan", "哈薩克斯坦", "中亞"], ["烏茲別克", "Uzbekistan", "中亞"], ["吉爾吉斯", "Kyrgyzstan", "中亞"],
      ["土耳其", "Turkey", "Türkiye", "Turkiye", "土耳其共和國", "歐亞"], ["以色列", "Israel"], ["約旦", "Jordan"], ["阿拉伯聯合大公國", "UAE", "United Arab Emirates", "阿聯", "阿聯酋"],
      ["沙烏地阿拉伯", "Saudi Arabia", "沙烏地"], ["卡達", "Qatar"], ["伊朗", "Iran"], ["喬治亞", "Georgia"], ["亞美尼亞", "Armenia"],
    ],
    "eastern-europe": [
      ["波蘭", "Poland"], ["捷克", "Czech Republic", "Czechia", "捷克共和國"], ["斯洛伐克", "Slovakia", "斯洛法克"], ["匈牙利", "Hungary"], ["羅馬尼亞", "Romania"],
      ["保加利亞", "Bulgaria"], ["立陶宛", "Lithuania", "波羅的海"], ["拉脫維亞", "Latvia", "波羅的海"], ["愛沙尼亞", "Estonia", "波羅的海"],
      ["俄羅斯", "Russia", "俄羅斯聯邦", "Russian Federation"], ["烏克蘭", "Ukraine"], ["白俄羅斯", "Belarus"], ["阿爾巴尼亞", "Albania", "巴爾幹"], ["塞爾維亞", "Serbia", "巴爾幹"],
      ["克羅埃西亞", "Croatia", "巴爾幹"], ["斯洛維尼亞", "Slovenia", "巴爾幹"], ["波士尼亞", "Bosnia", "巴爾幹"], ["北馬其頓", "North Macedonia", "巴爾幹"],
      ["蒙特內哥羅", "Montenegro", "巴爾幹"], ["摩爾多瓦", "Moldova"], ["科索沃", "Kosovo", "巴爾幹"],
    ],
    "western-europe": [
      ["法國", "France"], ["德國", "Germany", "中歐"], ["荷蘭", "Netherlands", "Holland", "尼德蘭"], ["比利時", "Belgium"], ["盧森堡", "Luxembourg"], ["摩納哥", "Monaco"],
      ["奧地利", "Austria", "中歐"], ["瑞士", "Switzerland", "中歐"], ["列支敦士登", "Liechtenstein", "列支敦斯登", "中歐"],
      ["英國", "United Kingdom", "UK", "England", "Britain", "Great Britain", "聯合王國", "大不列顛", "英格蘭", "蘇格蘭"], ["愛爾蘭", "Ireland"],
    ],
    "northern-europe": [["瑞典", "Sweden", "Scandinavia"], ["挪威", "Norway", "Scandinavia"], ["丹麥", "Denmark", "Scandinavia"], ["芬蘭", "Finland"], ["冰島", "Iceland"]],
    "southern-europe": [["西班牙", "Spain"], ["義大利", "Italy", "意大利"], ["葡萄牙", "Portugal"], ["希臘", "Greece"], ["馬爾他", "Malta"], ["賽普勒斯", "Cyprus"]],
    "north-america": [["美國", "United States", "USA", "US", "America", "美利堅合眾國"], ["加拿大", "Canada"], ["墨西哥", "Mexico"], ["巴哈馬", "Bahamas", "加勒比海", "Caribbean"]],
    "latin-america": [
      ["巴西", "Brazil"], ["阿根廷", "Argentina"], ["智利", "Chile"], ["哥倫比亞", "Colombia"], ["秘魯", "Peru"], ["烏拉圭", "Uruguay"],
      ["厄瓜多", "Ecuador"], ["古巴", "Cuba"], ["巴拿馬", "Panama"], ["哥斯大黎加", "Costa Rica"], ["瓜地馬拉", "Guatemala"],
      ["巴拉圭", "Paraguay"],
    ],
    "oceania": [["澳洲", "Australia", "澳大利亞"], ["紐西蘭", "New Zealand"], ["斐濟", "Fiji"]],
    "africa": [
      ["摩洛哥", "Morocco"], ["南非", "South Africa"], ["埃及", "Egypt"], ["肯亞", "Kenya"], ["迦納", "Ghana"], ["突尼西亞", "Tunisia"],
      ["奈及利亞", "Nigeria"], ["衣索比亞", "Ethiopia"], ["坦尚尼亞", "Tanzania"], ["塞內加爾", "Senegal"],
      ["馬拉威", "Malawi"],
    ],
  };

  const REGION_TAGS = new Set(["中亞", "歐亞", "波羅的海", "巴爾幹", "中歐", "scandinavia", "加勒比海", "caribbean"]);

  const COUNTRY_SLUGS = {
    "日本": "japan", "韓國": "south-korea", "德國": "germany", "美國": "united-states", "英國": "united-kingdom",
    "法國": "france", "大陸地區": "mainland-china", "香港": "hong-kong", "新加坡": "singapore", "加拿大": "canada",
    "澳洲": "australia", "荷蘭": "netherlands", "瑞士": "switzerland", "瑞典": "sweden", "西班牙": "spain",
    "義大利": "italy", "奧地利": "austria", "比利時": "belgium", "波蘭": "poland", "捷克": "czechia",
    "馬來西亞": "malaysia", "泰國": "thailand", "越南": "vietnam", "紐西蘭": "new-zealand", "芬蘭": "finland",
    "丹麥": "denmark", "挪威": "norway", "愛爾蘭": "ireland", "葡萄牙": "portugal", "匈牙利": "hungary",
    "土耳其": "turkey", "俄羅斯": "russia", "印度": "india", "印尼": "indonesia", "菲律賓": "philippines",
    "墨西哥": "mexico", "巴西": "brazil", "立陶宛": "lithuania", "拉脫維亞": "latvia", "羅馬尼亞": "romania",
    "斯洛伐克": "slovakia", "哈薩克": "kazakhstan", "蒙古": "mongolia", "澳門": "macau", "冰島": "iceland",
    "愛沙尼亞": "estonia", "阿拉伯聯合大公國": "united-arab-emirates", "希臘": "greece", "南非": "south-africa",
    "智利": "chile", "以色列": "israel", "盧森堡": "luxembourg",
  };

  // Display order. A region with `parent` sits under that group in the drop-down; a group (`kids`) selects all of its regions.
  const REGIONS = [
    { id: "europe", label: "歐洲（全部）", kids: ["eastern-europe", "western-europe", "northern-europe", "southern-europe"], words: ["歐洲", "europe", "european"], also: ["土耳其"] },
    { id: "eastern-europe", label: "東歐／中歐", parent: "europe", words: ["東歐", "中歐", "eastern europe", "central europe", "central and eastern europe", "cee"] },
    { id: "western-europe", label: "西歐", parent: "europe", words: ["西歐", "western europe"] },
    { id: "northern-europe", label: "北歐", parent: "europe", words: ["北歐", "northern europe", "nordic"] },
    { id: "southern-europe", label: "南歐", parent: "europe", words: ["南歐", "southern europe"] },
    { id: "asia", label: "亞洲（全部）", kids: ["east-asia", "southeast-asia", "south-asia", "west-asia"], words: ["亞洲", "asia", "asian"] },
    { id: "east-asia", label: "東亞", parent: "asia", words: ["東亞", "east asia"] },
    { id: "southeast-asia", label: "東南亞", parent: "asia", words: ["東南亞", "southeast asia", "south-east asia", "asean"] },
    { id: "south-asia", label: "南亞", parent: "asia", words: ["南亞", "south asia"] },
    { id: "west-asia", label: "中亞／西亞", parent: "asia", words: ["西亞", "中亞", "west asia", "central asia", "middle east", "中東"] },
    { id: "americas", label: "美洲（全部）", kids: ["north-america", "latin-america"], words: ["美洲", "americas"] },
    { id: "north-america", label: "北美", parent: "americas", words: ["北美", "north america"] },
    { id: "latin-america", label: "中南美洲", parent: "americas", words: ["中南美", "南美", "拉丁美洲", "latin america", "south america"] },
    { id: "oceania", label: "大洋洲", words: ["大洋洲", "oceania", "紐澳"] },
    { id: "africa", label: "非洲", words: ["非洲", "africa"] },
  ];
  const OTHER = { id: "other", label: "其他地區", words: [] };

  const byId = new Map([...REGIONS, OTHER].map((region) => [region.id, region]));
  const regionOfCountry = new Map();
  const wordsOfCountry = new Map();
  const canonicalByAlias = new Map();
  const normalize = (value) => String(value ?? "").toLowerCase().replace(/\s+/g, " ").trim();

  for (const [regionId, rows] of Object.entries(COUNTRIES)) {
    for (const [name, ...words] of rows) {
      if (!regionOfCountry.has(name)) regionOfCountry.set(name, regionId);
      wordsOfCountry.set(name, [...(wordsOfCountry.get(name) || []), name, ...words]);
      canonicalByAlias.set(normalize(name), name);
      for (const word of words) {
        const key = normalize(word);
        if (key && !REGION_TAGS.has(key) && !canonicalByAlias.has(key)) {
          canonicalByAlias.set(key, name);
        }
      }
    }
  }
  const alsoIn = new Map();
  for (const region of REGIONS) for (const country of region.also || []) alsoIn.set(country, [...(alsoIn.get(country) || []), region.id]);

  function canonicalCountry(country) {
    const raw = String(country ?? "").trim();
    if (!raw) return "";
    return canonicalByAlias.get(normalize(raw)) || raw;
  }

  function matchesCountry(itemCountry, selectedCountry) {
    if (!selectedCountry) return true;
    const left = canonicalCountry(itemCountry);
    const right = canonicalCountry(selectedCountry);
    return Boolean(left && right) && left === right;
  }

  function countrySlug(queryOrCountry) {
    const canon = canonicalCountry(queryOrCountry);
    return COUNTRY_SLUGS[canon] || "";
  }

  const isRegion = (id) => byId.has(id) && id !== "other";
  const leafOf = (country) => regionOfCountry.get(canonicalCountry(country)) || "other";

  /** The ids a country counts under: its own region, that region's group, and any group it is also listed in. */
  function idsOf(country) {
    const canon = canonicalCountry(country);
    const leaf = leafOf(canon);
    const ids = [leaf];
    const parent = byId.get(leaf)?.parent;
    if (parent) ids.push(parent);
    return [...ids, ...(alsoIn.get(canon) || [])];
  }

  function inRegion(country, regionId) {
    return !regionId || idsOf(country).includes(regionId);
  }

  /** Region names, their everyday words and the English country name, lower-cased, for the search box to match against. */
  function searchText(country) {
    const canon = canonicalCountry(country);
    const parts = [];
    for (const id of idsOf(canon)) {
      const region = byId.get(id);
      parts.push(region.label, ...region.words);
    }
    parts.push(canon, ...(wordsOfCountry.get(canon) || []));
    return normalize(parts.join(" "));
  }

  /** The region drop-down: groups of options, only for regions that have at least one of these countries. */
  function regionGroups(countries) {
    const present = new Set();
    for (const country of countries) for (const id of idsOf(country)) present.add(id);
    const groups = [];
    for (const region of REGIONS) {
      if (!present.has(region.id)) continue;
      if (region.kids) groups.push({ id: region.id, label: region.label.replace("（全部）", ""), options: [{ id: region.id, label: region.label }] });
      else if (region.parent) groups.find((group) => group.id === region.parent).options.push({ id: region.id, label: region.label });
      else groups.push({ id: region.id, label: region.label, options: [{ id: region.id, label: region.label }] });
    }
    // A group with a single region in it ("美洲" with only 北美) needs no "all of it" line.
    for (const group of groups) {
      if (group.options.length === 2 && byId.get(group.id)?.kids) group.options.shift();
    }
    return groups;
  }

  /** The country drop-down: the countries split by region, in the order of the region list. */
  function countryGroups(countries) {
    const buckets = new Map();
    const canonicalSet = new Set(countries.map(canonicalCountry).filter(Boolean));
    for (const country of [...canonicalSet].sort((a, b) => a.localeCompare(b, "zh-Hant"))) {
      const id = leafOf(country);
      if (!buckets.has(id)) buckets.set(id, []);
      buckets.get(id).push(country);
    }
    const order = [...REGIONS.filter((region) => !region.kids), OTHER];
    return order.filter((region) => buckets.has(region.id)).map((region) => ({ id: region.id, label: region.label, countries: buckets.get(region.id) }));
  }

  const api = {
    REGIONS,
    COUNTRIES,
    COUNTRY_SLUGS,
    canonicalCountry,
    matchesCountry,
    countrySlug,
    isRegion,
    regionOf: leafOf,
    inRegion,
    searchText,
    regionGroups,
    countryGroups,
  };
  root.UniWayRegions = api;
  if (typeof module !== "undefined") module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
