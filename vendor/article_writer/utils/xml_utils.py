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

def remove_xml_wrapper(xml_text: str):
    pattern = re.compile(r"```[^\n]*\s*(.*?)\s*```\s*$", re.DOTALL)
    match = pattern.search(xml_text.strip())
    if match:
        xml_text = match.group(1).strip()
    return xml_text


def dict_to_etree(tag: str, d):
    """
    Converts a dictionary to an lxml Element tree.

    Args:
        tag: The tag name for the element
        d: The dictionary or value to convert

    Returns:
        An lxml.etree.Element
    """
    elem = etree.Element(tag)

    # Handle simple string/number values
    if isinstance(d, (str, int, float, bool)):
        elem.text = str(d)
        return elem

    # Handle None
    if d is None:
        return elem

    # Handle dictionaries
    if isinstance(d, dict):
        for key, value in d.items():
            # Handle text content
            if key == '#text':
                elem.text = str(value)
            # Handle attributes (keys starting with @)
            elif key.startswith('@'):
                attr_name = key[1:]  # Remove @ prefix
                elem.set(attr_name, str(value))
            # Handle child elements
            else:
                # Handle lists (multiple children with same tag)
                if isinstance(value, list):
                    for item in value:
                        child = dict_to_etree(key, item)
                        elem.append(child)
                else:
                    child = dict_to_etree(key, value)
                    elem.append(child)
        return elem

    # Handle lists (shouldn't normally happen at this level)
    if isinstance(d, list):
        for item in d:
            child = dict_to_etree(tag, item)
            elem.append(child)
        return elem

    # Fallback for other types
    elem.text = str(d)
    return elem

def dict_to_xml(d: dict, root_tag: str = None, pretty_print: bool = True, xml_declaration: bool = False) -> str:
    """
    Converts a dictionary to XML string.

    Args:
        d: Dictionary to convert
        root_tag: Optional root tag name. If None, uses the first key in the dict as root
        pretty_print: Whether to format the XML with indentation
        xml_declaration: Whether to include <?xml version="1.0"?> declaration

    Returns:
        XML string
    """
    if not d:
        return ""

    # Determine root element
    if root_tag:
        root = dict_to_etree(root_tag, d)
    else:
        # Use first key as root tag
        if len(d) == 1:
            root_tag = list(d.keys())[0]
            root = dict_to_etree(root_tag, d[root_tag])
        else:
            # Multiple top-level keys, wrap in a default root
            root = etree.Element("root")
            for key, value in d.items():
                child = dict_to_etree(key, value)
                root.append(child)

    # Convert to string
    # Note: When xml_declaration=True, we must use byte encoding, not 'unicode'
    if xml_declaration:
        xml_bytes = etree.tostring(
            root,
            encoding='utf-8',
            pretty_print=pretty_print,
            xml_declaration=True
        )
        return xml_bytes.decode('utf-8')
    else:
        xml_string = etree.tostring(
            root,
            encoding='unicode',
            pretty_print=pretty_print,
            xml_declaration=False
        )
        return xml_string


def xml_to_dict_with_root(xml_text: str, unwrap_default_root: bool = True) -> dict:
    """
    Converts XML string to dictionary, preserving the root element tag.
    This is a wrapper around xml_to_dict that includes the root tag in the result.

    Args:
        xml_text: XML string to convert
        unwrap_default_root: If True and root tag is "root", return content directly
                            instead of wrapping in {"root": ...}. This handles the
                            case where dict_to_xml added a default root wrapper.

    Returns:
        Dictionary with root tag as the key, or None if parsing fails
    """
    try:
        non_breaking_space = '\u00A0'
        regular_space = ' '
        xml_text = xml_text.replace(non_breaking_space, regular_space)
        xml_text = remove_xml_wrapper(xml_text)

        # Try parsing without escape_xml_text first (for well-formed XML like our generated output)
        parser = etree.XMLParser(recover=True)
        try:
            t = etree.fromstring(xml_text.encode('utf-8'), parser=parser)
        except:
            # If direct parsing fails, try with escape_xml_text
            xml_text = escape_xml_text(xml_text)
            t = etree.fromstring(xml_text.encode('utf-8'), parser=parser)

        # Get the root tag name and content
        root_tag = t.tag
        root_content = etree_to_dict(t)

        # If root tag is "root" (default wrapper) and unwrap is enabled,
        # return the content directly to match original structure
        if unwrap_default_root and root_tag == "root" and isinstance(root_content, dict):
            return root_content

        # Otherwise, return with root tag preserved
        return {root_tag: root_content}
    except Exception as e:
        print(f"Error parsing XML: {e}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == '__main__':
    xml_text = """
```
<hands_on>
<problem>problem</problem>
<solution>solutions</solution>
<answer>
```python
def test():
'''docstring'''
    print('test')
test()
```
</answer>
</hands_on>
```

    """
    print(xml_to_dict_with_root(xml_text))
