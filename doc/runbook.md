# 运行手册

## 0. 环境

```bash
cd /home/user/data/2025/wen/rag_assistant/rag_pdf_cloud
source .venv/bin/activate

python -c "import docling, pypdf, torch; print('docling', docling.__version__, '| pypdf', pypdf.__version__, '| cuda', torch.cuda.is_available())"
```

- 必须是项目 `.venv`；系统 Python 通常没有 docling，`--prefer auto` 会回退 pypdf。
- `DOCLING_DEVICE` 建议留空（auto）；不要为快而设 `cpu`。
- 扫描件需要 `DOCLING_OCR=1`（默认）。
- 运行时缓存由 `runtime_env.py` 固定在项目内；`RAG_KEEP_EXTERNAL_CACHES=1` 可放开。

## 1. 全量重建正式数据集

推荐先建新目录，验证后再切换，避免破坏旧缓存。

```bash
mkdir -p data/paper_cache_v2

python -m utils.read_utils \
  --dir data \
  --cache data/paper_cache_v2 \
  --prefer auto \
  2>&1 | tee data/paper_cache_v2_run.log
```

- 全部 `data/*.pdf`；Docling 优先，pypdf 兜底。
- 每篇产物：`data/paper_cache_v2/<paperId>/{original.pdf,paper.md,chunk.json,metadata.json,result.json}`。
- 新目录为空，所以不会复用旧 `paper.md`，10 篇都会真正重新解析。

验证：

```bash
python - <<'PY'
import json, pathlib
for d in sorted(pathlib.Path("data/paper_cache_v2").iterdir()):
    r = d/"result.json"
    if not r.is_file():
        print("NO result.json:", d.name); continue
    p = json.loads(r.read_text(encoding="utf-8"))
    parse = p.get("parse") or {}; chunk = p.get("chunk") or {}
    print(f"{d.name[:36]:<38} ok={p.get('ok')} parser={parse.get('parser') or '-'} "
          f"pages={parse.get('pages')} chunks={chunk.get('count')} notes={parse.get('notes')}")
PY
```

切换：

```bash
mv data/paper_cache "data/paper_cache_before_$(date +%Y%m%d_%H%M)"
mv data/paper_cache_v2 data/paper_cache
```

## 2. 只重做某一篇

```bash
# 强制重新解析：删掉该篇缓存
rm -rf "data/paper_cache/<paperId>"

python -m utils.read_utils "data/<文件名>.pdf" \
  --cache data/paper_cache --prefer auto
```

如果 `paper.md` 已存在，CLI 会复用解析结果，只重做 metadata/chunk；这是更新元数据时的推荐方式。

## 3. 修改元数据（sidecar）

编辑 `data/<pdf_stem>.meta.json`：

```json
{
  "title": "…",
  "authors": ["…"],
  "year": 2026,
  "venue": "…",
  "doi": "…"
}
```

支持中文键：`标题 / 作者 / 年份 / 期刊 / 会议`。

然后只重跑那一篇：

```bash
python -m utils.read_utils "data/<文件名>.pdf" --cache data/paper_cache --prefer auto
```

会命中 `paper.md` 缓存，不重跑 Docling；更新 `metadata.json`、`paper.md` 头和 `chunk.json` 的 `paper` 块。

## 4. 质量检查

```bash
python - <<'PY'
import json, pathlib, re
REF = re.compile(r"(?m)^#{0,6}\s*(?:References?|Bibliography|参\s*考\s*文\s*献|参考文献)\s*[:：]?\s*$", re.I)
for d in sorted(pathlib.Path("data/paper_cache").iterdir()):
    cj = d/"chunk.json"
    if not cj.is_file(): continue
    c = json.loads(cj.read_text(encoding="utf-8"))
    chunks = c["chunks"]; ids = [x["chunkId"] for x in chunks]
    body = "\n".join(x["content"] for x in chunks)
    print(f"{d.name[:34]:<36} chunks={len(chunks):>3} "
          f"unique={len(ids)==len(set(ids))} "
          f"sections={len({x['section'] for x in chunks}):>2} "
          f"refs_left={bool(REF.search(body))}")
PY
```

人工看某一篇：

```text
data/paper_cache/<paperId>/paper.md
data/paper_cache/<paperId>/chunk.json
```

## 5. 评测（可选）

### 5.1 解析质量评测

`eval/run_eval.py` 是解析质量评测工具，产物在 `eval/work` 和 `eval/results`，不是正式数据集。

```bash
# 只跑指定文件，结果单独写到 results_rest.json
python eval/run_eval.py \
  "data/某论文.pdf" \
  --prefer auto \
  --out eval/results/results_rest.json
```

注意：

- `run_eval` 每次重新解析，并 `rmtree` 对应 `eval/work/<slug>`；
- 它不读 `data/paper_cache`；
- 直接 `python eval/run_eval.py` 前先确认 `venv=True docling=True`。
- PyMuPDF 未安装时 `raw_pymupdf` 列为空。

### 5.2 RAG 评测

评测集和别名在 `rag/eval_queries.jsonl`、`rag/eval_aliases.json`，产物在
`eval/rag_results/`（已 gitignore）。

```bash
# 只校验评测集与 gold 映射（不加载模型）
python eval/run_rag_eval.py --validate-only

# 检索指标
python eval/run_rag_eval.py --retrieval --top-k 5,10 --run-name baseline

# 检索 + 生成（Qwen3-1.7B / 8B 均可）
python eval/run_rag_eval.py --all --provider local \
  --model-path /abs/path/to/Qwen3-1.7B \
  --top-k 5,10 --answer-top-k 6 \
  --run-name baseline --summary doc/rag_eval_baseline.md

# 16GB 卡跑 8B：必须 4-bit
RAG_DEVICE=cuda PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
python eval/run_rag_eval.py --all --provider local \
  --model-path /home/user/data/2025/wen/Pre_Models/Qwen3_8B \
  --device cuda --load-in-4bit \
  --retrieval-mode vector --top-k 5,10 --answer-top-k 6 \
  --temperature 0 --max-tokens 2048 \
  --run-name v10_baseline_8b_4bit
```

指标定义见 [rag_eval.md](rag_eval.md)；当前结果见 [rag_eval_baseline.md](rag_eval_baseline.md)。

## 6. 为 RAG 建索引

只读：

```text
data/paper_cache/*/chunk.json
```

```bash
export RAG_EMBEDDING_MODEL=/abs/path/to/Qwen3-Embedding-0.6B   # 可选，config.py 已有默认值
python -m rag.build_index
```

索引记录字段由 `rag/build_index.py` 的 `load_records` 决定：`chunkId / content / paperId /
title / authors / keywords / year / venue / doi / section / section_path / section_level /
parent_chunk_id / page_start / page_end`。父块另存 `parents.jsonl`；检索命中后可用
`parent_chunk_id` 回填父块，或用 `previous_chunk_id`/`next_chunk_id` 扩上下文，
用 `page_start` 回查 `paper.md` 的 `<!-- page: N -->`。

不要从 `eval/work` 和 `data/paper_cache` 同时建索引。

## 7. Git

仓库已有多次提交（最新以 `git log` 为准），当前没有 remote。`.gitignore` 默认：

- 忽略：`.venv/`、`.hf/`、`.uvcache/`、`.pipcache/`、`.cache/`、`.tmp/`、`.python/`、
  `__pycache__/`、`*.pyc`、`eval/work/`、`eval/results/`、`*.log`、
  `data/*.pdf`、`data/paper_cache/*/original.pdf`、`web/node_modules/`、
  `web/.next/`、`web/.npm-cache/`、`web/.pnpm-store/`、`web/*.tsbuildinfo`；
- 追踪：代码、`doc/`、`deploy/`、`eval/*.py`、`data/*.meta.json`、`data/README.txt`、
  `data/paper_cache/*/paper.md`、`chunk.json`、`metadata.json`、`result.json`。

如果希望把 PDF 也纳入 git，删除 `.gitignore` 里的：

```gitignore
data/*.pdf
data/paper_cache/*/original.pdf
```

如果不想追踪解析产物，追加：

```gitignore
data/paper_cache/
```

提交前先跑测试，确认整理/改动没有破坏行为：

```bash
python -m unittest discover -s server/tests -v
python eval/test_chunk_types.py
python eval/test_parent_child.py
python eval/test_retrieval.py
python eval/test_rag_eval.py
python eval/test_parser_fallback.py
python eval/run_rag_eval.py --validate-only
```

## 8. 前端（TypeScript）

```bash
# 后端（默认 echo，不需要 GPU）
uvicorn server.main:app --host 127.0.0.1 --port 8000

# 前端
cd web
./scripts/dev.sh
```

首次安装依赖：

```bash
cd web
source scripts/env.sh
npm install
```

`web/.npmrc` 和 `web/scripts/env.sh` 会把 npm cache、logs、Next、Playwright、
node-gyp 等全部限制在 `web/` 内，`TMPDIR` 指向项目根目录 `.tmp/`。

## 9. 权限

如果以 root 运行过，产物会变成 root 属主。切换回 `user` 前执行：

```bash
chown -R user:user data/paper_cache data/*.meta.json data/*.log eval 2>/dev/null || true
```

否则用户态工具会因为写权限失败。
