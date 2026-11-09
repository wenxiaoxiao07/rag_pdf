把 PDF 放在这个目录下。

可选：放一个与 PDF 同名的 sidecar 来补充书目信息，例如
  LLMs作黑客：自主Linux特权升级攻击.meta.json

内容：
{
  "title": "LLMs as Hackers: Autonomous Linux Privilege Escalation Attacks",
  "authors": ["Andreas Happe", "Aaron Kaplan", "Jürgen Cito"],
  "year": 2026,
  "venue": "SN Computer Science",
  "doi": "10.1007/s10664-025-10758-3"
}

也支持中文键：标题 / 作者 / 年份 / 期刊 / 会议。
不写 sidecar 也可以，脚本会从 paper.md 首页自动提取标题、作者和年份；
抽取不可靠时会留空，并在命令行提示用 --authors / --year 补充。
