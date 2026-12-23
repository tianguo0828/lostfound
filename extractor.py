# -*- coding: utf-8 -*-
"""信息抽取：把一段口语化物品描述转为结构化字段。

优先调用大模型（OpenAI 兼容接口），失败或无 Key 时降级为规则抽取，
保证系统在离线状态下仍能运行。
"""
import json
import os
import re

MODEL_NAME = os.environ.get('LLM_MODEL', 'deepseek-chat')
API_BASE = os.environ.get('LLM_BASE', 'https://api.deepseek.com/v1')
API_KEY = os.environ.get('LLM_KEY', '')

PROMPT_TEMPLATE = """你是一个信息抽取程序，不做任何推断和补全。
输入：一段中文物品描述。
输出：严格 JSON，包含 category、color、brand、place、time 五个字段。
规则：
1. category 只能从[证件卡类, 电子设备, 雨具, 水杯, 钥匙, 书籍资料, 衣物, 其他]中选一个；
2. 原文没有提到的字段填 ""，禁止猜测；
3. 不要输出解释、不要用 Markdown 代码块包裹。
描述：{text}"""

CATEGORY_KEYS = {
    '证件卡类': ['校园卡', '学生证', '身份证', '一卡通', '饭卡', '银行卡', '证件'],
    '电子设备': ['手机', '耳机', '充电宝', '电脑', '平板', '笔记本', '数据线', '充电器', 'U盘'],
    '雨具': ['雨伞', '伞', '雨衣'],
    '水杯': ['水杯', '杯子', '保温杯', '水壶'],
    '钥匙': ['钥匙', '钥匙串'],
    '书籍资料': ['书', '教材', '笔记本', '资料', '讲义'],
    '衣物': ['外套', '衣服', '卫衣', '围巾', '帽子', '手套'],
}
COLOR_WORDS = ['黑', '白', '红', '蓝', '绿', '黄', '灰', '粉', '紫', '橙', '棕', '银色', '金色']
TIME_PATTERN = re.compile(
    r'(\d{1,2}\s*月\s*\d{1,2}\s*[日号]|\d{1,2}[:：]\d{2}|今天|昨天|前天|上午|下午|晚上|中午|早上)')


def _rule_extract(text, place=''):
    """规则兜底抽取：按关键词命中，不猜未出现的信息。"""
    data = {'category': '其他', 'color': '', 'brand': '', 'place': place or '', 'time': ''}

    for cat, keys in CATEGORY_KEYS.items():
        if any(k in text for k in keys):
            data['category'] = cat
            break

    for c in COLOR_WORDS:
        if c in text:
            data['color'] = c if c.endswith('色') else c + '色'
            break

    m = re.search(r'(华为|小米|苹果|iPhone|联想|戴尔|惠普|vivo|OPPO|荣耀|罗技|膳魔师|希诺)', text)
    if m:
        data['brand'] = m.group(1)

    m = TIME_PATTERN.search(text)
    if m:
        data['time'] = m.group(1)

    if not data['place']:
        m = re.search(r'(图书馆|食堂|教学楼|宿舍|操场|体育馆|实验楼|校门口|[一二三四五六七八九]号楼)', text)
        if m:
            data['place'] = m.group(1)
    return data


def _clean_schema(data):
    """校验模型输出：字段齐全、类别合法，多余字段丢弃。"""
    allowed = {'证件卡类', '电子设备', '雨具', '水杯', '钥匙', '书籍资料', '衣物', '其他'}
    out = {}
    for k in ('category', 'color', 'brand', 'place', 'time'):
        v = data.get(k, '')
        out[k] = str(v).strip() if v is not None else ''
    if out['category'] not in allowed:
        out['category'] = '其他'
    for k in out:
        if len(out[k]) > 30:
            out[k] = out[k][:30]
    return out


def extract_fields(text, place=''):
    """对外接口：返回 (字段字典, 抽取来源)。"""
    if not API_KEY:
        return _rule_extract(text, place), 'rule'

    try:
        import urllib.request
        body = json.dumps({
            'model': MODEL_NAME,
            'messages': [{'role': 'user', 'content': PROMPT_TEMPLATE.format(text=text)}],
            'temperature': 0,
            'response_format': {'type': 'json_object'},
        }).encode('utf-8')
        req = urllib.request.Request(
            API_BASE.rstrip('/') + '/chat/completions', data=body,
            headers={'Content-Type': 'application/json',
                     'Authorization': 'Bearer ' + API_KEY})
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode('utf-8'))
        content = payload['choices'][0]['message']['content']
        content = re.sub(r'^```(json)?|```$', '', content.strip(), flags=re.M).strip()
        return _clean_schema(json.loads(content)), 'llm'
    except Exception:
        # 模型超时、额度不足、返回非法 JSON 时降级
        return _rule_extract(text, place), 'rule'


if __name__ == '__main__':
    print(extract_fields('昨天下午在图书馆三楼丢了一个白色的华为充电宝，上面贴着蓝色贴纸'))
