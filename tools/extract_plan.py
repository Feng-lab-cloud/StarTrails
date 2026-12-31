import re, html, sys

src = sys.argv[1]
dst = sys.argv[2]
raw = open(src, 'r', encoding='utf-8', errors='ignore').read()

# Drop script/style blocks
raw = re.sub(r'<script[\s\S]*?</script>', ' ', raw)
raw = re.sub(r'<style[\s\S]*?</style>', ' ', raw)
# Keep block-level separation
raw = re.sub(r'</(p|div|section|article|li|h1|h2|h3|h4|tr|table|ul|ol|header|footer)>', '\n', raw)
raw = re.sub(r'<br\s*/?>', '\n', raw)
raw = re.sub(r'<[^>]+>', ' ', raw)
text = html.unescape(raw)
lines = [re.sub(r'\s+', ' ', l).strip() for l in text.split('\n')]
lines = [l for l in lines if l]
out = '\n'.join(lines)
open(dst, 'w', encoding='utf-8').write(out)
print(len(out), 'chars', len(lines), 'lines')
