import re
from typing import Dict

def generate_html_from_index(data: Dict):
    """
    Generates the final HTML string from the parsed data structure.
    """
    # HTML head with all the required CSS styles
    html_head = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>""" + data.get('title', 'Topics') + """</title>
    <style>
        body {
            font-family: sans-serif;
            line-height: 1.5;
            padding: 1em;
        }
        .wikitable {
            background-color: #f8f9fa;
            color: #202122;
            margin: 1em 0;
            border: 1px solid #a2a9b1;
            border-collapse: collapse;
            width: 100%;
        }
        .wikitable th,
        .wikitable td {
            border: 1px solid #a2a9b1;
            padding: 0.5em 0.7em;
            vertical-align: top;
        }
        .wikitable th {
            background-color: #eaecf0;
            font-weight: bold;
            text-align: center;
        }
        .wikitable caption {
            font-weight: bold;
            font-size: 1.2em;
            padding-bottom: 0.5em;
            caption-side: top;
            text-align: left;
        }
        .row-header {
            background-color: #eaecf0;
            font-weight: bold;
            text-align: center;
            vertical-align: middle !important;
            width: 10%;
        }
        .sub-category {
            font-weight: bold;
            background-color: #f8f9fa;
            width: 20%;
        }
        .item-list {
            list-style: none;
            padding: 0;
            margin: 0;
            font-size: 0.9em;
        }
        .item-list li {
            display: inline;
        }
        .item-list li:not(:last-child)::after {
            content: " • ";
            white-space: pre;
        }
        .item-list a {
            text-decoration: none;
            color: #0645ad;
        }
        .item-list a:hover {
            text-decoration: underline;
        }
    </style>
</head>
<body>
"""

    # Start table and caption
    # Add "(Astrophysics)" to match the desired output exactly.
    table_start = f"""
    <table class="wikitable">
        <caption>{data.get('title', 'Topics')} </caption>
        <tbody>
"""

    table_rows = []
    # Iterate over main categories to build the rows
    for category in data['category']:
        rowspan = len(category.get('sub_category', []))
        is_first_sub_cat = True
        for sub_cat in category.get('sub_category', []):
            row_parts = ['            <tr>']
            # The first sub-category row gets the main category cell with rowspan
            if is_first_sub_cat:
                row_parts.append(f'                <td rowspan="{rowspan}" class="row-header">{category.get("name", "")}</td>')
                is_first_sub_cat = False
            
            # Sub-category cell
            row_parts.append(f'                <td class="sub-category">{sub_cat.get("name", "")}</td>')
            
            # Items cell
            items_html = '                <td>\n                    <ul class="item-list">\n'
            for item in sub_cat.get('item', []):
                item = item.get('item', '')
                # Check for markdown links and convert to <a> tags
                link_match = re.match(r'\[(.*?)\]\((.*?)\)', item)
                if link_match:
                    text, url = link_match.groups()
                    items_html += f'                        <li><a href="{url}">{text}</a></li>\n'
                else:
                    items_html += f'                        <li>{item}</li>\n'
            items_html += '                    </ul>\n                </td>'
            row_parts.append(items_html)

            row_parts.append('            </tr>')
            table_rows.append("\n".join(row_parts))

    table_end = """
        </tbody>
    </table>
</body>
</html>
"""
    
    return html_head + table_start + "\n".join(table_rows) + table_end

if __name__ == "__main__":
    with open("article_writer/test_articles/Heat_and_Thermodynamics_Undergraduate/index.xml", "r", encoding="utf-8") as f:
        data = f.read()
    with open("article_writer/test_articles/Heat_and_Thermodynamics_Undergraduate/index.html", "w", encoding="utf-8") as f:
        f.write(generate_html_from_index(data))