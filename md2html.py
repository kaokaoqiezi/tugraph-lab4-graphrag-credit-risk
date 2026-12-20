# -*- coding: utf-8 -*-
"""把 README.md 转成带样式的 HTML，用于打印 PDF。"""
import markdown

with open("README.md", encoding="utf-8") as f:
    md = f.read()

html_body = markdown.markdown(md, extensions=["tables", "fenced_code", "toc"])

css = """
<style>
body { font-family: 'Microsoft YaHei', 'SimSun', sans-serif; max-width: 820px; margin: 24px auto; padding: 0 20px; color: #222; line-height: 1.7; }
h1 { font-size: 24px; border-bottom: 3px solid #2c5fa8; padding-bottom: 8px; color: #1a3d6d; }
h2 { font-size: 20px; margin-top: 28px; color: #2c5fa8; border-left: 4px solid #2c5fa8; padding-left: 10px; }
h3 { font-size: 17px; color: #333; }
code { background: #f4f6f8; padding: 2px 6px; border-radius: 4px; font-family: Consolas, monospace; font-size: 13px; }
pre { background: #f6f8fa; padding: 14px; border-radius: 6px; overflow-x: auto; }
pre code { background: none; padding: 0; }
table { border-collapse: collapse; width: 100%; margin: 14px 0; }
th, td { border: 1px solid #ddd; padding: 8px 12px; text-align: left; font-size: 14px; }
th { background: #eef3fb; }
img { max-width: 100%; border: 1px solid #ddd; border-radius: 4px; margin: 8px 0; }
blockquote { border-left: 4px solid #ddd; margin: 0; padding-left: 14px; color: #666; }
@media print { body { max-width: none; } }
</style>
"""

html = "<!DOCTYPE html><html><head><meta charset='utf-8'>" + css + "</head><body>" + html_body + "</body></html>"

with open("report.html", "w", encoding="utf-8") as f:
    f.write(html)
print("HTML 已生成：report.html")
