"""
🏸 新西兰羽毛球场馆数据抓取脚本
================================
从 OpenStreetMap (免费、合法) 自动抓取新西兰全国羽毛球场馆的:
  - 名称
  - 经纬度 (用于地图显示)
  - 地址
  - 电话 (如果有)
  - 官网 (如果有)
  - 营业时间 (如果有)
  - 所属城市 (根据经纬度自动判断最近的主要城市,用于地图筛选)

只需要运行一次,生成 osm_venues.json 文件(原始数据,未经人工校对)。

⚠️ OSM 数据在奥克兰以外的城市覆盖率明显更稀疏,很多真实存在的场馆
   没有被标记。建议把这里抓到的数据当作草稿,和已有的 badminton.json
   手动合并、去重、补全,而不是直接覆盖。

依赖:
    pip install requests

运行:
    python scrape_venues.py
"""
import requests
import json
import math

# ─── Overpass API: OpenStreetMap 的查询接口 ───
# 这是个免费公开的 API,任何人都能用,不用账号、不用 key
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Overpass 的使用政策要求带一个能识别来源的 User-Agent;不带的话它有时会
# 把 requests 库默认的 "python-requests/x.x" 当成爬虫直接拒绝 (HTTP 406)。
REQUEST_HEADERS = {
    "User-Agent": "nz-badminton-map-scraper/1.0 (personal project)",
}

# 新西兰全国的大致经纬度边界框 (south, west, north, east)
# 涵盖北岛、南岛、Stewart Island (不含查塔姆群岛,那里没有羽毛球馆)
NZ_BBOX = "-47.50,166.00,-34.00,179.00"

# 主要城市/城镇坐标,用来把场馆归类到最近的城市 (最近邻分类,不依赖 OSM 地址标签)
MAJOR_CITIES = [
    ("Auckland", -36.8485, 174.7633),
    ("Whangarei", -35.7275, 174.3166),
    ("Hamilton", -37.7870, 175.2793),
    ("Tauranga", -37.6878, 176.1651),
    ("Rotorua", -38.1368, 176.2497),
    ("Gisborne", -38.6623, 178.0176),
    ("Napier", -39.4928, 176.9120),
    ("Hastings", -39.6407, 176.8419),
    ("New Plymouth", -39.0556, 174.0752),
    ("Whanganui", -39.9301, 175.0500),
    ("Palmerston North", -40.3523, 175.6082),
    ("Wellington", -41.2865, 174.7762),
    ("Lower Hutt", -41.2072, 174.8997),
    ("Porirua", -41.1333, 174.8417),
    ("Nelson", -41.2706, 173.2840),
    ("Blenheim", -41.5134, 173.9612),
    ("Christchurch", -43.5321, 172.6362),
    ("Timaru", -44.3904, 171.2373),
    ("Queenstown", -45.0312, 168.6626),
    ("Dunedin", -45.8788, 170.5028),
    ("Invercargill", -46.4132, 168.3538),
]


def build_query():
    """
    构造 Overpass 查询语句。
    我们要找标签是 'sport=badminton' 或场馆类型相关的所有 POI,范围是整个新西兰。
    包括:
      - 节点 (node): 单个标记的场馆
      - 路径 (way): 一栋建筑物
      - 关系 (relation): 复杂建筑群
    """
    query = f"""
    [out:json][timeout:90];
    (
      node["sport"="badminton"]({NZ_BBOX});
      way["sport"="badminton"]({NZ_BBOX});
      relation["sport"="badminton"]({NZ_BBOX});

      node["leisure"="sports_centre"]["sport"~"badminton"]({NZ_BBOX});
      way["leisure"="sports_centre"]["sport"~"badminton"]({NZ_BBOX});

      node["name"~"badminton",i]({NZ_BBOX});
      way["name"~"badminton",i]({NZ_BBOX});
    );
    out center tags;
    """
    return query


def fetch_venues():
    """从 Overpass API 抓数据"""
    print('🔍 正在从 OpenStreetMap 查询新西兰全国羽毛球场馆...')
    print('   (范围较大,可能需要 30-90 秒,请耐心等待)')

    response = requests.post(
        OVERPASS_URL,
        data={'data': build_query()},
        headers=REQUEST_HEADERS,
        timeout=100
    )

    if response.status_code != 200:
        print(f'❌ 请求失败: HTTP {response.status_code}')
        print(response.text[:500])
        return None

    data = response.json()
    return data.get('elements', [])


def haversine_km(lat1, lon1, lat2, lon2):
    """两个经纬度坐标之间的距离 (公里)"""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_city(lat, lon):
    """找出离这个场馆最近的主要城市,用作地图上的城市筛选标签"""
    best_name, best_dist = None, float('inf')
    for name, clat, clon in MAJOR_CITIES:
        d = haversine_km(lat, lon, clat, clon)
        if d < best_dist:
            best_name, best_dist = name, d
    return best_name


def parse_venue(element):
    """把 OSM 的原始数据转成我们网页需要的格式"""
    tags = element.get('tags', {})

    # 经纬度: node 有 lat/lon, way/relation 在 center 里
    if element['type'] == 'node':
        lat = element.get('lat')
        lon = element.get('lon')
    else:
        center = element.get('center', {})
        lat = center.get('lat')
        lon = center.get('lon')

    if lat is None or lon is None:
        return None

    # 名称是必须的,没名字跳过
    name = tags.get('name')
    if not name:
        return None

    # 拼地址 (OSM 地址字段比较散)
    address_parts = []
    if tags.get('addr:housenumber'):
        address_parts.append(tags['addr:housenumber'])
    if tags.get('addr:street'):
        address_parts.append(tags['addr:street'])
    if tags.get('addr:suburb'):
        address_parts.append(tags['addr:suburb'])
    if tags.get('addr:city'):
        address_parts.append(tags['addr:city'])
    address = ' '.join(address_parts) if address_parts else ''

    return {
        'id': f"{element['type']}/{element['id']}",
        'name': name,
        'lat': lat,
        'lon': lon,
        'address': address,
        'phone': tags.get('phone', '') or tags.get('contact:phone', ''),
        'website': tags.get('website', '') or tags.get('contact:website', ''),
        'opening_hours': tags.get('opening_hours', ''),
        'description': tags.get('description', ''),
        'city': nearest_city(lat, lon),
    }


def main():
    elements = fetch_venues()
    if elements is None:
        return

    print(f'✓ 找到 {len(elements)} 条原始数据,开始整理...')

    venues = []
    seen_names = set()
    for el in elements:
        v = parse_venue(el)
        if v and v['name'] not in seen_names:
            venues.append(v)
            seen_names.add(v['name'])

    # 按城市、名字排序
    venues.sort(key=lambda x: (x['city'] or '', x['name']))

    print(f'✓ 整理完成,共 {len(venues)} 个场馆\n')
    print('─── 场馆列表 (按城市分组) ───')
    last_city = None
    for v in venues:
        if v['city'] != last_city:
            print(f"\n📍 {v['city']}")
            last_city = v['city']
        flags = []
        if v['website']: flags.append('🌐')
        if v['phone']: flags.append('📞')
        if v['address']: flags.append('📍')
        print(f"  {' '.join(flags) or '  '} {v['name']}")

    # 保存到 osm_venues.json (原始草稿,不直接覆盖手工整理过的 badminton.json)
    with open('osm_venues.json', 'w', encoding='utf-8') as f:
        json.dump(venues, f, ensure_ascii=False, indent=2)

    print(f'\n✅ 已保存到 osm_venues.json')
    print('💡 OpenStreetMap 数据在奥克兰以外覆盖率较稀疏,建议:')
    print('   1. 打开 osm_venues.json 检查抓到的场馆')
    print('   2. 把确认无误的条目手动合并进 badminton.json (网站实际读取的文件)')
    print('   3. 补全地址、电话、官网、简介等字段')


if __name__ == '__main__':
    main()
