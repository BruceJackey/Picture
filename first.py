from openai import OpenAI
import base64
import re

LITELLM_PROXY_API_BASE = 'http://8.219.58.57:4000'
LITELLM_PROXY_API_KEY = 'sk-wkoYjaXTNkoArrHBDzy-CA'

client = OpenAI(
    api_key=LITELLM_PROXY_API_KEY,
    base_url=LITELLM_PROXY_API_BASE
)

prompt = "Create a picture of a nano banana dish in a fancy restaurant with a Gemini theme"
response = client.chat.completions.create(
    model="gemini-3-pro-image-preview",
    messages=[{"role": "user", "content": prompt}],
)

# 提取并保存图片
message = response.choices[0].message
if hasattr(message, 'images') and message.images:
    for idx, image_item in enumerate(message.images):
        url = image_item['image_url']['url']
        match = re.search(r'data:image/([^;]+);base64,([A-Za-z0-9+/=]+)', url)
        
        if match:
            image_format = match.group(1)
            base64_data = match.group(2)
            image_data = base64.b64decode(base64_data)
            
            filename = f"generated_image_{idx+1}.{image_format}" if len(message.images) > 1 else f"generated_image.{image_format}"
            with open(filename, 'wb') as f:
                f.write(image_data)
            print(f"图片已保存为: {filename}")
