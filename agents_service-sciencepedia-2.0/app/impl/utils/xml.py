from lxml import etree
import re

def etree_to_dict(t: etree.Element):
    if not list(t) and t.text:
        if t.attrib:
            d = {t.tag: t.text.strip()}
            d.update(t.attrib)
            return d
        return t.text.strip()
    
    d = {}
    for child in list(t):
        child_dict = etree_to_dict(child)
        if child.tag in d:
            if not isinstance(d[child.tag], list):
                d[child.tag] = [d[child.tag]]
            d[child.tag].append(child_dict)
        else:
            d[child.tag] = child_dict
            
    if t.attrib:
        d.update(t.attrib)
        
    if t.text and t.text.strip():
        d.update({'#text': t.text.strip()})
        
    return d

# 用于匹配未转义的 &，避免匹配到已经转义的实体，如&amp; &lt; &gt; &quot; &apos; &#123; &#x1A3;
_entity_re = re.compile(r'&(?!#\d+;|#x[0-9A-Fa-f]+;|[A-Za-z_:][A-Za-z0-9._:-]*;)')

def _escape_text_segment(txt: str) -> str:
    txt = _entity_re.sub('&amp;', txt)  # 转义裸的 &
    txt = txt.replace('<', '&lt;').replace('>', '&gt;') # 转义 < 和 >
    return txt

def escape_xml_text(s: str) -> str:
    # 匹配 XML 标签，且保证 <> 内不能出现 <(否则会误把小于号当作标签的开始)
    tag_re = re.compile(
        r'<!--.*?-->|'                              # 注释
        r'<\?.*?\?>|'                               # 声明或处理指令
        r'</?[A-Za-z_:][\w:.-]*(?:\s+[^<>]*)?/?>',  # 开始/结束/自闭合标签，其中不能包括 <
        re.DOTALL
    )

    parts = tag_re.split(s)
    tags = tag_re.findall(s)

    result = []
    for i, part in enumerate(parts):
        # 转义文本段
        result.append(_escape_text_segment(part))
        # 追加匹配到的标签
        if i < len(tags):
            result.append(tags[i])
    return ''.join(result)

def xml_to_dict(xml_text: str):
    try:
        non_breaking_space = '\u00A0'
        regular_space = ' '
        xml_text = xml_text.replace(non_breaking_space, regular_space)
        xml_text = remove_xml_wrapper(xml_text)
        xml_text = escape_xml_text(xml_text)
        parser = etree.XMLParser(recover=True)
        t = etree.fromstring(xml_text.encode('utf-8'), parser=parser)
        return etree_to_dict(t)
    except Exception as e:
        print(f"Error parsing XML: {e}")
        return None

def remove_xml_wrapper(xml_text: str):
    pattern = re.compile(r"```[^\n]*\s*(.*?)\s*```\s*$", re.DOTALL)
    match = pattern.search(xml_text.strip())
    if match:
        xml_text = match.group(1).strip()
    return xml_text