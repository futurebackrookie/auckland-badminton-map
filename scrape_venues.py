"""
🏸 奥克兰羽毛球场馆数据抓取脚本
================================
从 OpenStreetMap (免费、合法) 自动抓取奥克兰所有羽毛球场馆的:
  - 名称
  - 经纬度 (用于地图显示)
  - 地址
  - 电话 (如果有)
  - 官网 (如果有)
  - 营业时间 (如果有)

只需要运行一次,生成 badminton.json 文件。

依赖:
    pip install requests

运行:
    python scrape_venues.py
"""
import requests
import json
import time

# ─── Overpass API: OpenStreetMap 的查询接口 ───
# 这是个免费公开的 API,任何人都能用,不用账号、不用 key
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# 奥克兰的大致经纬度边界框 (south, west, north, east)
# 涵盖整个大奥克兰地区
AUCKLAND_BBOX = "-37.10,174.40,-36.50,175.05"


def build_query():
    """
    构造 Overpass 查询语句。
    我们要找标签是 'sport=badminton' 或场馆类型相关的所有 POI。
    包括:
      - 节点 (node): 单个标记的场馆
      - 路径 (way): 一栋建筑物
      - 关系 (relation): 复杂建筑群
    """
    query = f"""
    [out:json][timeout:60];
    (
      node["sport"="badminton"]({AUCKLAND_BBOX});
      way["sport"="badminton"]({AUCKLAND_BBOX});
      relation["sport"="badminton"]({AUCKLAND_BBOX});

      node["leisure"="sports_centre"]["sport"~"badminton"]({AUCKLAND_BBOX});
      way["leisure"="sports_centre"]["sport"~"badminton"]({AUCKLAND_BBOX});

      node["name"~"badminton",i]({AUCKLAND_BBOX});
      way["name"~"badminton",i]({AUCKLAND_BBOX});
    );
    out center tags;
    """
    return query


def fetch_venues():
    """从 Overpass API 抓数据"""
    print('🔍 正在从 OpenStreetMap 查询奥克兰羽毛球场馆...')
    print('   (这可能需要 10-30 秒,请耐心等待)')

    response = requests.post(
        OVERPASS_URL,
        data={'data': build_query()},
        timeout=90
    )

    if response.status_code != 200:
        print(f'❌ 请求失败: HTTP {response.status_code}')
        print(response.text[:500])
        return None

    data = response.json()
    return data.get('elements', [])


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

    # 按名字排序
    venues.sort(key=lambda x: x['name'])

    print(f'✓ 整理完成,共 {len(venues)} 个场馆\n')
    print('─── 场馆列表 ───')
    for v in venues:
        flags = []
        if v['website']: flags.append('🌐')
        if v['phone']: flags.append('📞')
        if v['address']: flags.append('📍')
        print(f"  {' '.join(flags) or '  '} {v['name']}")

    # 保存
    with open('badminton.json', 'w', encoding='utf-8') as f:
        json.dump(venues, f, ensure_ascii=False, indent=2)

    print(f'\n✅ 已保存到 badminton.json')
    print('💡 OpenStreetMap 数据可能不完整,建议手动检查并补全官网/电话')
    print('   编辑 badminton.json 即可,JSON 格式很简单')


if __name__ == '__main__':
    main()
